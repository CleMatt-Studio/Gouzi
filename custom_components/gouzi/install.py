"""Installation du dashboard « Bébé » et de son thème, sans rien copier.

HA ne prévoit pas de moyen officiel pour cela. Si une version future change ces
fonctions, seul l'affichage est touché : les saisies continuent.
"""

import logging
from pathlib import Path
from typing import Any

from homeassistant.components import frontend, lovelace
from homeassistant.components.frontend.helpers import DATA_THEMES
from homeassistant.components.lovelace.dashboard import LovelaceYAML
from homeassistant.const import CONF_FILENAME, EVENT_THEMES_UPDATED
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.util.yaml import load_yaml_dict

from .runtime import GouziConfigEntry

_LOGGER = logging.getLogger(__name__)

URL_PATH = "bebe-gouzi"
TITLE = "Bébé"
ICON = "mdi:baby-face-outline"
FOLDER = Path(__file__).parent / "dashboard"


async def async_install_dashboard(hass: HomeAssistant, entry: GouziConfigEntry) -> None:
    """Ajouter le thème et le dashboard, sans jamais bloquer les saisies."""
    try:
        themes = await hass.async_add_executor_job(
            load_yaml_dict, str(FOLDER / "theme.yaml")
        )
        _install_theme(hass, entry, themes)
        _install_panel(hass, entry)
    except Exception:
        _LOGGER.exception("Le dashboard Gouzi n'a pas pu être installé")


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


@callback
def _install_panel(hass: HomeAssistant, entry: GouziConfigEntry) -> None:
    """Ajouter « Bébé » dans la barre latérale, pour tous les comptes."""
    dashboards = hass.data[lovelace.LOVELACE_DATA].dashboards
    if URL_PATH in dashboards or frontend.async_panel_exists(hass, URL_PATH):
        _LOGGER.warning("Un dashboard existe déjà à l'adresse /%s", URL_PATH)
        return

    dashboards[URL_PATH] = LovelaceYAML(
        hass,
        URL_PATH,
        {
            "mode": lovelace.const.MODE_YAML,
            lovelace.CONF_TITLE: TITLE,
            lovelace.CONF_ICON: ICON,
            lovelace.CONF_SHOW_IN_SIDEBAR: True,
            lovelace.CONF_REQUIRE_ADMIN: False,
            CONF_FILENAME: str(FOLDER / "bebe.yaml"),
        },
    )

    @callback
    def remove() -> None:
        dashboards.pop(URL_PATH, None)
        frontend.async_remove_panel(hass, URL_PATH, warn_if_unknown=False)

    entry.async_on_unload(remove)
    frontend.async_register_built_in_panel(
        hass,
        lovelace.DOMAIN,
        sidebar_title=TITLE,
        sidebar_icon=ICON,
        frontend_url_path=URL_PATH,
        config={"mode": lovelace.const.MODE_YAML},
    )
