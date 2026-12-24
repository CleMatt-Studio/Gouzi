"""Tests de l'installation automatique du dashboard et du thème."""

from typing import Any
from unittest.mock import patch

import pytest

from homeassistant.components import frontend
from homeassistant.components.frontend.helpers import DATA_THEMES
from homeassistant.components.lovelace import LOVELACE_DATA
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_THEMES_UPDATED
from homeassistant.core import HomeAssistant

from custom_components.gouzi.install import URL_PATH

from .conftest import install


async def test_dashboard_is_installed(
    hass: HomeAssistant,
    gouzi: Any,
    hass_ws_client: Any,
    hass_read_only_access_token: str,
) -> None:
    """Un compte sans droits administrateur voit le dashboard et son thème."""
    client = await hass_ws_client(hass, hass_read_only_access_token)

    async def ask(**message: Any) -> Any:
        await client.send_json_auto_id(message)
        response = await client.receive_json()
        assert response["success"], response
        return response["result"]

    panel = (await ask(type="get_panels"))[URL_PATH]
    assert (panel["component_name"], panel["title"]) == ("lovelace", "Bébé")
    config = await ask(type="lovelace/config", url_path=URL_PATH)
    assert [view["path"] for view in config["views"]][0] == "saisir"
    assert "modes" in (await ask(type="frontend/get_themes"))["themes"]["Gouzi"]
    listed = await ask(type="lovelace/dashboards/list")
    assert [item["title"] for item in listed if item["url_path"] == URL_PATH] == [
        "Bébé"
    ]


async def test_theme_survives_a_reload(hass: HomeAssistant, gouzi: Any) -> None:
    """Recharger les thèmes de HA ne fait pas disparaître celui de Gouzi."""
    hass.data[DATA_THEMES] = {"Autre": {}}
    hass.bus.async_fire(EVENT_THEMES_UPDATED)
    await hass.async_block_till_done()
    assert frontend.async_get_theme_names(hass) == ["Autre", "Gouzi"]


async def test_removed_and_reinstalled_with_the_integration(
    hass: HomeAssistant,
) -> None:
    """Rien ne reste après l'arrêt, et tout revient au redémarrage."""
    entry = await install(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert not frontend.async_panel_exists(hass, URL_PATH)
    assert URL_PATH not in hass.data[LOVELACE_DATA].dashboards
    assert frontend.async_get_theme_names(hass) == []

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert frontend.async_panel_exists(hass, URL_PATH)
    assert frontend.async_get_theme_names(hass) == ["Gouzi"]


async def test_existing_dashboard_is_left_alone(
    hass: HomeAssistant, gouzi: Any, caplog: pytest.LogCaptureFixture
) -> None:
    """Un dashboard de l'utilisateur à la même adresse n'est jamais remplacé."""
    [entry] = hass.config_entries.async_entries("gouzi")
    await hass.config_entries.async_unload(entry.entry_id)
    mine: Any = object()
    hass.data[LOVELACE_DATA].dashboards[URL_PATH] = mine
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.data[LOVELACE_DATA].dashboards.pop(URL_PATH) is mine
    assert "existe déjà" in caplog.text


async def test_failure_never_blocks_entries(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """Si HA change ces fonctions, les saisies continuent."""
    with patch(
        "custom_components.gouzi.install._install_theme", side_effect=AttributeError
    ):
        entry = await install(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert "n'a pas pu être installé" in caplog.text
    caplog.clear()
