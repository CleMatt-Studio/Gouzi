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
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import issue_registry as ir
from homeassistant.util.yaml import load_yaml_dict

from custom_components.gouzi.install import URL_PATH, async_check_chart_card

from .conftest import install

MINE = {"views": [{"title": "À moi", "cards": []}]}
NEW = {"views": [{"title": "Nouveau", "cards": []}]}


def _dashboard(hass: HomeAssistant) -> Any:
    """Le dashboard « Bébé » dans HA."""
    return hass.data[LOVELACE_DATA].dashboards[URL_PATH]


async def _restart(hass: HomeAssistant) -> None:
    """Recharger Gouzi."""
    [entry] = hass.config_entries.async_entries("gouzi")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()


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
    # L'onglet maison est tout à gauche. Il renvoie à Saisir, sauf si on le touche.
    assert [view["path"] for view in config["views"]][:2] == ["accueil", "saisir"]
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


async def test_theme_follows_the_integration(hass: HomeAssistant) -> None:
    """Le thème part à l'arrêt et revient. Le dashboard, lui, reste."""
    entry = await install(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert frontend.async_get_theme_names(hass) == []
    assert frontend.async_panel_exists(hass, URL_PATH)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert frontend.async_get_theme_names(hass) == ["Gouzi"]


async def test_dashboard_can_be_edited(
    hass: HomeAssistant, gouzi: Any, hass_ws_client: Any
) -> None:
    """L'éditeur de HA l'enregistre, et un redémarrage garde la modification."""
    client = await hass_ws_client(hass)
    assert hass.data[frontend.DATA_PANELS][URL_PATH].config == {"mode": "storage"}
    for message in (
        {"type": "lovelace/config/save", "url_path": URL_PATH, "config": MINE},
        {
            "type": "lovelace/dashboards/update",
            "dashboard_id": _dashboard(hass).config["id"],
            "title": "Mon titre",
        },
    ):
        await client.send_json_auto_id(message)
        assert (await client.receive_json())["success"]
    await _restart(hass)
    assert await _dashboard(hass).async_load(False) == MINE
    assert hass.data[frontend.DATA_PANELS][URL_PATH].sidebar_title == "Mon titre"


async def test_update_replaces_an_untouched_dashboard(
    hass: HomeAssistant, gouzi: Any
) -> None:
    """Sans modification, la nouvelle version est prise."""
    with patch("custom_components.gouzi.install._read_dashboard", return_value=NEW):
        await _restart(hass)
    assert await _dashboard(hass).async_load(False) == NEW
    assert not ir.async_get(hass).issues


async def test_update_keeps_an_edited_dashboard(hass: HomeAssistant, act: Any) -> None:
    """Modifié, il est gardé et signalé. Un parent peut prendre le nouveau."""
    await _dashboard(hass).async_save(MINE)
    with patch("custom_components.gouzi.install._read_dashboard", return_value=NEW):
        await _restart(hass)
        assert await _dashboard(hass).async_load(False) == MINE
        assert ir.async_get(hass).async_get_issue("gouzi", "new_dashboard")

        with pytest.raises(ServiceValidationError):
            await act("retablir_dashboard", "nanny")
        assert await _dashboard(hass).async_load(False) == MINE

        copy = (await act("retablir_dashboard"))["copy"]
        assert await _dashboard(hass).async_load(False) == NEW
        assert not ir.async_get(hass).async_get_issue("gouzi", "new_dashboard")
    assert load_yaml_dict(hass.config.path(copy)) == MINE


async def test_deleted_dashboard_stays_deleted(
    hass: HomeAssistant, act: Any, hass_ws_client: Any
) -> None:
    """Supprimé volontairement, il ne revient que si un parent le demande."""
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {
            "type": "lovelace/dashboards/delete",
            "dashboard_id": _dashboard(hass).config["id"],
        }
    )
    assert (await client.receive_json())["success"]
    await _restart(hass)
    assert not frontend.async_panel_exists(hass, URL_PATH)
    assert (await act("retablir_dashboard"))["copy"] is None
    assert frontend.async_panel_exists(hass, URL_PATH)


async def test_dashboard_of_someone_else_is_left_alone(hass: HomeAssistant) -> None:
    """Un dashboard déjà présent à cette adresse n'est jamais remplacé."""
    entry = await install(hass)
    await _dashboard(hass).async_save(MINE)
    await hass.config_entries.async_remove(entry.entry_id)
    await install(hass)
    assert await _dashboard(hass).async_load(False) == MINE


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


async def test_missing_chart_card_is_reported(hass: HomeAssistant, gouzi: Any) -> None:
    """Sans la carte des graphiques, les réparations disent quoi installer."""

    def reported() -> bool:
        async_check_chart_card(hass)
        issues = ir.async_get(hass)
        return issues.async_get_issue("gouzi", "missing_card") is not None

    resources = hass.data[LOVELACE_DATA].resources
    if not resources.loaded:
        assert not reported()
        await resources.async_get_info()
    assert reported()
    await resources.async_create_item(
        {
            "res_type": "module",
            "url": "/hacsfiles/Statistics-Graph-Chart-Card/"
            "statistics-graph-chart-card.js?hacstag=1",
        }
    )
    assert not reported()
