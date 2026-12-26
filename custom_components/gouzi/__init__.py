"""Gouzi : suivi d'un nouveau-né, entièrement local."""

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import (
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BABY_NAME,
    CONF_BIRTH_DATE,
    CONF_DAD_USER,
    CONF_MUM_USER,
    DATABASE,
    DEFAULT_BABY_ID,
    DOMAIN,
    SETTING_INSTALLATION,
)
from .http import GouziPdfView
from .install import async_check_chart_card, async_install_dashboard
from .migrations import (
    DatabaseDamagedError,
    DatabaseTooNewError,
    LostEntriesError,
    MigrationError,
)
from .models import Baby
from .runtime import Gouzi, GouziConfigEntry
from .safety import recover
from .services import async_setup_services
from .settings import Settings
from .store import GouziStore
from .websocket import async_setup_websocket

CARD_URL = "/gouzi/gouzi.js"
PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.CALENDAR,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TIME,
]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Déclarer les actions, même si la base ne s'ouvre pas."""
    async_setup_services(hass)
    async_setup_websocket(hass)
    hass.http.register_view(GouziPdfView())
    folder = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths(
        [StaticPathConfig("/gouzi", str(folder))]
    )
    # Le numéro de version force les téléphones à prendre la nouvelle carte.
    integration = await async_get_integration(hass, DOMAIN)
    add_extra_js_url(hass, f"{CARD_URL}?v={integration.version}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: GouziConfigEntry) -> bool:
    """Ouvrir la base et démarrer Gouzi."""
    try:
        store, baby, settings = await hass.async_add_executor_job(
            _open, Path(hass.config.path(DATABASE)), entry
        )
    except DatabaseTooNewError as err:
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="database_too_new"
        ) from err
    except DatabaseDamagedError as err:
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="database_damaged"
        ) from err
    except LostEntriesError as err:
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="entries_missing"
        ) from err
    except MigrationError as err:
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="migration_failed"
        ) from err
    except (sqlite3.OperationalError, OSError) as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN, translation_key="database_unavailable"
        ) from err

    gouzi = Gouzi(hass, entry, store, baby, settings)
    try:
        await gouzi.async_config_entry_first_refresh()
        entry.runtime_data = gouzi
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        await hass.async_add_executor_job(store.close)
        raise

    async def refresh(now: datetime) -> None:
        """Suivre le dodo en cours et passer minuit."""
        async_check_chart_card(hass)
        await gouzi.async_refresh()

    entry.async_on_unload(
        async_track_time_change(hass, refresh, minute=range(0, 60, 5), second=0)
    )

    async def purge_trash(now: datetime) -> None:
        """Vider la corbeille de ce qui a plus de 10 jours."""
        await hass.async_add_executor_job(store.purge_trash, now)

    entry.async_on_unload(
        async_track_time_interval(hass, purge_trash, timedelta(days=1))
    )
    await async_install_dashboard(hass, entry)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: GouziConfigEntry) -> bool:
    """Arrêter Gouzi. Retirer l'intégration ne supprime jamais `gouzi.db`."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_shutdown()
        await hass.async_add_executor_job(entry.runtime_data.store.close)
    return unloaded


def _open(path: Path, entry: GouziConfigEntry) -> tuple[GouziStore, Baby, Settings]:
    """Ouvrir la base et y reporter les réponses d'une nouvelle installation."""
    recover(path)
    store = GouziStore(path)
    try:
        if store.settings().get(SETTING_INSTALLATION) != entry.entry_id:
            _save_answers(store, entry)
        store.purge_trash(dt_util.utcnow())
        [baby] = store.babies()
        return store, baby, Settings.load(store.settings())
    except BaseException:
        store.close()
        raise


def _save_answers(store: GouziStore, entry: GouziConfigEntry) -> None:
    """Reporter les réponses. Après une réinstallation, le reste est conservé."""
    known = next(iter(store.babies()), None)
    store.save_baby(
        Baby(
            id=known.id if known else DEFAULT_BABY_ID,
            name=entry.data[CONF_BABY_NAME],
            birth_date=entry.data.get(
                CONF_BIRTH_DATE, known.birth_date if known else None
            ),
            sex=known.sex if known else None,
        )
    )
    store.save_settings(
        {
            key: entry.data[key]
            for key in (CONF_DAD_USER, CONF_MUM_USER)
            if key in entry.data
        }
        | {SETTING_INSTALLATION: entry.entry_id}
    )
