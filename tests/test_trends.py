"""Tests des graphiques : ce que Gouzi écrit dans les statistiques de HA."""

import json
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timedelta
from typing import Any
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
import yaml

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import (
    list_statistic_ids,
    statistics_during_period,
)
from homeassistant.const import UnitOfMass
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.gouzi.figures import Day, DayFigures
from custom_components.gouzi.store import GouziStore
from custom_components.gouzi.trends import TRENDS, daily_values

from .conftest import Act
from .test_dashboard import DASHBOARD
from .test_package import INTEGRATION

PARIS = ZoneInfo("Europe/Paris")
SEND = "custom_components.gouzi.trends.async_add_external_statistics"

# HA prépare son historique avant de lancer Gouzi : les tests aussi.
RECORDED = pytest.mark.usefixtures("recorder_mock")

type Curve = Callable[[str], Awaitable[dict[str, float]]]


@pytest.fixture
def mock_recorder_before_hass(async_test_recorder: Any) -> None:
    """Préparer l'historique de HA avant HA lui-même."""


@pytest.fixture
def curve(hass: HomeAssistant) -> Curve:
    """Relire une courbe comme le fait la carte des graphiques, jour par jour."""

    async def call(name: str) -> dict[str, float]:
        await hass.async_block_till_done(wait_background_tasks=True)
        await async_wait_recording_done(hass)
        statistic_id = f"gouzi:{name}"
        found = await get_instance(hass).async_add_executor_job(
            statistics_during_period,
            hass,
            dt_util.utc_from_timestamp(0),
            None,
            {statistic_id},
            "day",
            None,
            {"mean"},
        )
        return {
            f"{datetime.fromtimestamp(row['start'], PARIS):%d/%m}": row["mean"] or 0
            for row in found.get(statistic_id, [])
        }

    return call


@RECORDED
async def test_curve_follows_every_change(act: Act, curve: Curve) -> None:
    """Saisie ancienne, correction, suppression, « Annuler » : la courbe suit."""
    assert await curve("biberon") == {}
    ids = [
        (
            await act(
                "enregistrer_apres_coup",
                type="bottle",
                value=value,
                started_at=f"2026-01-{day} 23:50",
            )
        )["entry_id"]
        for day, value in ((10, 60), (12, 90))
    ]
    assert await curve("biberon") == {"10/01": 60, "12/01": 90}

    await act("modifier", entry_id=ids[1], value=45)
    assert await curve("biberon") == {"10/01": 60, "12/01": 45}
    await act("supprimer", entry_id=ids[0])
    assert await curve("biberon") == {"12/01": 45}
    await act("annuler")
    assert await curve("biberon") == {"10/01": 60, "12/01": 45}
    assert await curve("sein_gauche") == {}


@RECORDED
async def test_restart_repairs_the_curves(
    hass: HomeAssistant, gouzi: MockConfigEntry, act: Act, curve: Curve
) -> None:
    """Au démarrage, Gouzi compare avec HA et ne corrige que les écarts."""
    await act("enregistrer", type="weight", value=3.4)
    assert await curve("poids") == {"15/01": 3.4}
    with patch(SEND) as send:
        await hass.config_entries.async_reload(gouzi.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    send.assert_not_called()

    get_instance(hass).async_clear_statistics(["gouzi:poids"])
    assert await curve("poids") == {}
    await hass.config_entries.async_reload(gouzi.entry_id)
    assert await curve("poids") == {"15/01": 3.4}


@RECORDED
async def test_failure_never_blocks_an_entry(
    live: GouziStore, act: Act, curve: Curve, caplog: pytest.LogCaptureFixture
) -> None:
    """Si HA refuse les courbes, la saisie est gardée. L'envoi suivant rattrape."""
    with patch(SEND, side_effect=RuntimeError):
        entry_id = (await act("enregistrer", type="temperature", value=37.2))[
            "entry_id"
        ]
        assert await curve("temperature") == {}
    assert live.get(entry_id).value == 37.2
    assert "Les graphiques n'ont pas pu être mis à jour" in caplog.text
    caplog.clear()
    await act("enregistrer", type="vitamin_d")
    assert await curve("temperature") == {"15/01": 37.2}


@RECORDED
async def test_names_and_units(hass: HomeAssistant, act: Act, curve: Curve) -> None:
    """Chaque courbe a un nom lisible et une unité, sans le nom du bébé."""
    await act("enregistrer", type="weight", value=3.4)
    await curve("poids")
    found = await get_instance(hass).async_add_executor_job(list_statistic_ids, hass)
    [weight] = [row for row in found if row["statistic_id"] == "gouzi:poids"]
    assert weight["name"] == "Gouzi : weight"
    assert weight["statistics_unit_of_measurement"] == UnitOfMass.KILOGRAMS


async def test_works_without_the_recorder(hass: HomeAssistant, act: Act) -> None:
    """Sans l'historique de HA, il n'y a pas de graphique, et tout le reste marche."""
    with patch(SEND) as send:
        await act("enregistrer", type="weight", value=3.4)
        await hass.async_block_till_done(wait_background_tasks=True)
    send.assert_not_called()


def test_values_of_a_curve() -> None:
    """Un poids dure jusqu'au suivant. Un compte ne commence pas par des zéros."""
    first = date(2026, 1, 1)
    days = {
        first + timedelta(days=number): Day(
            figures=DayFigures(bottle_ml=volume),
            noted=noted,
            night=None,
            measures={"weight": weight} if weight else {},
        )
        for number, volume, noted, weight in (
            (0, 0, True, 3.2),
            (2, 60, True, None),
            (3, 0, True, 3.5),
            (4, 0, False, None),
            (5, 90, True, None),
        )
    }
    bottle = daily_values(TRENDS["biberon"], days)
    assert {day.day: value for day, value in bottle.items()} == {3: 60, 4: 0, 6: 90}
    weight = daily_values(TRENDS["poids"], days)
    assert [weight[day] for day in sorted(weight)] == [3.2, 3.2, 3.2, 3.5, 3.5, 3.5]


def test_every_graph_has_its_curve() -> None:
    """Chaque graphique du dashboard lit une courbe qui existe, et a un nom."""
    text = DASHBOARD.read_text("utf-8")
    used = {
        series["statistic_id"].removeprefix("gouzi:")
        for card in _cards(yaml.safe_load(text))
        if card.get("type") == "custom:statistics-graph-chart-card"
        for series in card["entities"]
    }
    assert used == TRENDS.keys()
    for language in ("fr", "en"):
        texts = json.loads(
            (INTEGRATION / "translations" / f"{language}.json").read_text("utf-8")
        )
        assert texts["selector"]["trends"]["options"].keys() == TRENDS.keys()


def _cards(node: Any) -> list[dict[str, Any]]:
    """Lister tout ce qui ressemble à une carte."""
    children = node.values() if isinstance(node, dict) else node
    found = [node] if isinstance(node, dict) else []
    if isinstance(node, dict | list):
        for child in children:
            found += _cards(child)
    return found
