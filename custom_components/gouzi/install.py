"""Installation du dashboard « Bébé » et de son thème, sans rien copier.

« Bébé » est un dashboard ordinaire de HA : il se modifie avec le crayon ou
l'éditeur YAML, et une mise à jour n'écrase jamais une modification.

HA ne prévoit pas de moyen officiel pour créer un dashboard ou un thème. Si une
version future change ces fonctions, le dashboard déjà créé reste en place et
les saisies continuent.
"""

import hashlib
import inspect
import json
import logging
from pathlib import Path
from typing import Any

from homeassistant.components import lovelace, websocket_api
from homeassistant.components.frontend.helpers import DATA_THEMES
from homeassistant.components.lovelace.const import ConfigNotFound
from homeassistant.components.lovelace.dashboard import LovelaceConfig, LovelaceStorage
from homeassistant.const import EVENT_THEMES_UPDATED
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from homeassistant.util.yaml import load_yaml_dict, save_yaml

from .const import CONF_DASHBOARD, DOMAIN
from .export import FOLDER as EXPORTS
from .runtime import GouziConfigEntry

_LOGGER = logging.getLogger(__name__)

URL_PATH = "bebe-gouzi"
TITLE = "Bébé"
ICON = "mdi:baby-face-outline"
FOLDER = Path(__file__).parent / "dashboard"
ISSUE_NEW_DASHBOARD = "new_dashboard"
ISSUE_MISSING_CARD = "missing_card"
CHART_CARD = "statistics-graph-chart-card"


async def async_install_dashboard(hass: HomeAssistant, entry: GouziConfigEntry) -> None:
    """Ajouter le thème et le dashboard, sans jamais bloquer les saisies."""
    try:
        themes = await hass.async_add_executor_job(
            load_yaml_dict, str(FOLDER / "theme.yaml")
        )
        _install_theme(hass, entry, themes)
        await _install_dashboard(hass, entry)
    except Exception:
        _LOGGER.exception("Le dashboard Gouzi n'a pas pu être installé")


@callback
def async_check_chart_card(hass: HomeAssistant) -> None:
    """Signaler dans les réparations que la carte des graphiques manque."""
    data = hass.data.get(lovelace.LOVELACE_DATA)
    resources = data.resources if data else None
    if resources is None or not getattr(resources, "loaded", True):
        # HA n'a pas encore lu la liste des cartes : ne rien affirmer.
        return
    if any(CHART_CARD in item["url"].lower() for item in resources.async_items()):
        ir.async_delete_issue(hass, DOMAIN, ISSUE_MISSING_CARD)
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        ISSUE_MISSING_CARD,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=ISSUE_MISSING_CARD,
        learn_more_url="https://github.com/cataseven/Statistics-Graph-Chart-Card",
    )


@callback
def _install_theme(
    hass: HomeAssistant, entry: GouziConfigEntry, themes: dict[str, Any]
) -> None:
    """Ajouter le thème, et le remettre quand HA recharge les siens."""

    @callback
    def add(event: Event | None = None) -> None:
        known = hass.data[DATA_THEMES]
        missing = {name: theme for name, theme in themes.items() if name not in known}
        if missing:
            known.update(missing)
            hass.bus.async_fire(EVENT_THEMES_UPDATED)

    @callback
    def remove() -> None:
        known = hass.data[DATA_THEMES]
        for name, theme in themes.items():
            if known.get(name) is theme:
                del known[name]
        hass.bus.async_fire(EVENT_THEMES_UPDATED)

    add()
    # L'arrêt retire d'abord l'écoute, sinon le thème reviendrait aussitôt.
    entry.async_on_unload(remove)
    entry.async_on_unload(hass.bus.async_listen(EVENT_THEMES_UPDATED, add))


async def _install_dashboard(hass: HomeAssistant, entry: GouziConfigEntry) -> None:
    """Créer « Bébé », ou le mettre à jour si personne ne l'a modifié."""
    shipped = await hass.async_add_executor_job(_read_dashboard)
    version, known = _fingerprint(shipped), entry.data.get(CONF_DASHBOARD)
    dashboard = hass.data[lovelace.LOVELACE_DATA].dashboards.get(URL_PATH)
    if dashboard is None:
        if known is None:
            await _write_dashboard(hass, entry, shipped)
        # Sinon il a été supprimé volontairement : ne pas le recréer.
        return

    current = await _load(dashboard)
    if isinstance(dashboard, LovelaceStorage) and (
        current is None or _fingerprint(current) == known != version
    ):
        await _write_dashboard(hass, entry, shipped)
        return

    if known != version:
        if known is not None:
            ir.async_create_issue(
                hass,
                DOMAIN,
                ISSUE_NEW_DASHBOARD,
                is_fixable=False,
                is_persistent=True,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_NEW_DASHBOARD,
            )
        _remember(hass, entry, version)


async def async_reset_dashboard(
    hass: HomeAssistant, entry: GouziConfigEntry
) -> str | None:
    """Remettre le dashboard livré. Renvoie la copie de la version remplacée."""
    dashboard = hass.data[lovelace.LOVELACE_DATA].dashboards.get(URL_PATH)
    current = await _load(dashboard) if dashboard else None
    copy = None
    if current is not None:
        folder = Path(hass.config.path(EXPORTS))
        copy = await hass.async_add_executor_job(_keep_copy, folder, current)
    await _write_dashboard(
        hass, entry, await hass.async_add_executor_job(_read_dashboard)
    )
    return copy


async def _write_dashboard(
    hass: HomeAssistant, entry: GouziConfigEntry, config: dict[str, Any]
) -> None:
    """Enregistrer le dashboard livré, comme le ferait l'éditeur de HA."""
    dashboards = hass.data[lovelace.LOVELACE_DATA].dashboards
    if URL_PATH not in dashboards:
        # HA ne donne accès à sa liste de dashboards que par cette commande.
        handler, _ = hass.data[websocket_api.DOMAIN]["lovelace/dashboards/create"]
        collection = inspect.unwrap(handler).__self__.storage_collection
        await collection.async_create_item(
            {
                lovelace.CONF_URL_PATH: URL_PATH,
                lovelace.CONF_TITLE: TITLE,
                lovelace.CONF_ICON: ICON,
                lovelace.CONF_SHOW_IN_SIDEBAR: True,
                lovelace.CONF_REQUIRE_ADMIN: False,
            }
        )
    await dashboards[URL_PATH].async_save(config)
    _remember(hass, entry, _fingerprint(config))
    ir.async_delete_issue(hass, DOMAIN, ISSUE_NEW_DASHBOARD)


@callback
def _remember(hass: HomeAssistant, entry: GouziConfigEntry, version: str) -> None:
    """Retenir la dernière version livrée, pour reconnaître une modification."""
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, CONF_DASHBOARD: version}
    )


async def _load(dashboard: LovelaceConfig) -> dict[str, Any] | None:
    """Lire le dashboard actuel, s'il a un contenu."""
    try:
        return await dashboard.async_load(False)
    except ConfigNotFound:
        return None


def _read_dashboard() -> dict[str, Any]:
    """Lire le dashboard livré, en types simples."""
    config: dict[str, Any] = json.loads(
        json.dumps(load_yaml_dict(str(FOLDER / "bebe.yaml")))
    )
    return config


def _fingerprint(config: dict[str, Any]) -> str:
    """Résumer un dashboard, sans tenir compte de l'ordre des clés."""
    text = json.dumps(config, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


def _keep_copy(folder: Path, config: dict[str, Any]) -> str:
    """Garder le dashboard remplacé, prêt à recoller dans l'éditeur de HA."""
    folder.mkdir(exist_ok=True)
    name = f"dashboard-{dt_util.now():%Y-%m-%d-%H%M%S}.yaml"
    save_yaml(str(folder / name), config)
    return f"{EXPORTS}/{name}"
