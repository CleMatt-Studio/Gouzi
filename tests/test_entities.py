"""Tests des entités, des chiffres du jour et du calendrier."""

import re
import sqlite3
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from freezegun.api import FrozenDateTimeFactory

from homeassistant.components.homeassistant.exposed_entities import async_should_expose
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.gouzi.const import CONF_BIRTH_DATE, DOMAIN
from custom_components.gouzi.figures import day_figures, day_limits
from custom_components.gouzi.models import Entry
from custom_components.gouzi.sleep_guide import SLEEP_GUIDES
from custom_components.gouzi.store import GouziStore

from .conftest import NOW, Act, install, make_entry

PARIS = ZoneInfo("Europe/Paris")
DOCUMENT = Path(__file__).parent.parent / "docs" / "ENTITIES.md"


def _state(hass: HomeAssistant, entity_id: str) -> State:
    """Lire une entité, qui doit exister."""
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return state


def _sleep(start: datetime, end: datetime | None, kind: str = "night") -> Entry:
    """Créer un sommeil."""
    return make_entry(
        "sleep",
        subtype=kind,
        started_at=start.astimezone(UTC),
        ended_at=end.astimezone(UTC) if end else None,
    )


def _figures(day: date, *entries: Entry, now: datetime = NOW) -> Any:
    """Calculer les chiffres d'un jour à Paris."""
    return day_figures(entries, *day_limits(day, PARIS), now)


def test_sleep_across_midnight() -> None:
    """Une nuit est répartie entre les deux jours."""
    night = _sleep(
        datetime(2026, 1, 14, 22, tzinfo=PARIS), datetime(2026, 1, 15, 6, tzinfo=PARIS)
    )
    assert _figures(date(2026, 1, 14), night).sleep_seconds == 2 * 3600
    assert _figures(date(2026, 1, 15), night).sleep_seconds == 6 * 3600


@pytest.mark.parametrize(
    ("day", "hours"), [(date(2026, 3, 29), 23), (date(2026, 10, 25), 25)]
)
def test_days_with_clock_change(day: date, hours: int) -> None:
    """Au changement d'heure, un jour dure 23 ou 25 heures, et la nuit suit."""
    start, end = day_limits(day, PARIS)
    assert end - start == timedelta(hours=hours)
    night = _sleep(
        datetime.combine(day, datetime.min.time(), PARIS),
        datetime(day.year, day.month, day.day, 6, tzinfo=PARIS),
    )
    assert _figures(day, night, now=end).sleep_seconds == (hours - 24 + 6) * 3600


def test_feeding_counts_on_its_first_day() -> None:
    """Une tétée à cheval sur minuit compte pour le jour où elle commence."""
    feeding = make_entry(
        "breastfeeding",
        started_at=datetime(2026, 1, 14, 23, 50, tzinfo=PARIS),
        ended_at=datetime(2026, 1, 15, 0, 10, tzinfo=PARIS),
        left_seconds=1200,
    )
    first, second = (
        _figures(date(2026, 1, 14), feeding),
        _figures(date(2026, 1, 15), feeding),
    )
    assert (first.meals, first.breast_seconds) == (1, 1200)
    assert (second.meals, second.breast_seconds) == (0, 0)


def test_counting_rules() -> None:
    """Mixte, Change et biberon de complément suivent les règles."""
    diapers = [make_entry(subtype=kind) for kind in ("pee", "poop", "mixed", "change")]
    feeding = make_entry("breastfeeding", ended_at=NOW, left_seconds=0)
    day = _figures(NOW.date(), *diapers, feeding, make_entry("bottle"))
    assert (day.diapers, day.pees, day.poops) == (4, 2, 2)
    assert (day.meals, day.bottle_ml) == (2, 90)


def test_forgotten_timers_do_not_distort_durations() -> None:
    """Un chrono oublié est compté, mais sa durée est laissée de côté."""
    start = NOW - timedelta(hours=9)
    feeding = make_entry(
        "breastfeeding", started_at=start, ended_at=NOW, left_seconds=32400
    )
    sleep = _sleep(NOW - timedelta(hours=20), None)
    day = _figures(NOW.date(), feeding, sleep)
    assert (day.meals, day.breast_seconds, day.sleep_seconds) == (1, 0, 0)
    assert day.to_check == 1


async def test_everything_is_documented(hass: HomeAssistant) -> None:
    """Les entités livrées sont exactement celles de la documentation."""
    assert await async_setup_component(hass, "homeassistant", {})
    await install(hass)
    created = {
        entry.entity_id
        for entry in er.async_get(hass).entities.values()
        if entry.platform == DOMAIN
    }
    documented = set(re.findall(r"`((?:\w+)\.gouzi_\w+)`", DOCUMENT.read_text("utf-8")))
    assert created == documented
    assert all(
        not async_should_expose(hass, assistant, entity_id)
        for assistant in ("cloud.alexa", "cloud.google_assistant", "conversation")
        for entity_id in created
    )


async def test_names_do_not_depend_on_language(hass: HomeAssistant) -> None:
    """Les identifiants sont les mêmes en français, et les textes traduits."""
    hass.config.language = "fr"
    await install(hass, **{CONF_BIRTH_DATE: "2026-01-01"})
    assert _state(hass, "sensor.gouzi_dernier_repas").name == "Gouzi Dernier repas"


async def test_age(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """L'âge change à minuit, sans redémarrer."""
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to("2026-01-15 22:59:00+00:00")
    await install(hass, **{CONF_BIRTH_DATE: "2026-01-10"})
    age = _state(hass, "sensor.gouzi_age")
    assert (age.state, age.attributes["baby_name"]) == ("5", "Bébé test")
    freezer.move_to("2026-01-15 23:00:00.500+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _state(hass, "sensor.gouzi_age").state == "6"


@pytest.mark.parametrize(
    ("birth_date", "index"),
    [
        (None, None),
        ("2026-01-16", None),
        ("2026-01-15", 0),
        ("2025-11-16", 0),
        ("2025-11-15", 1),
        ("2025-09-15", 2),
        ("2025-01-15", 4),
        ("2023-01-15", 6),
        ("2020-01-16", 7),
        ("2020-01-15", None),
    ],
)
async def test_sleep_guide_follows_age(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    birth_date: str | None,
    index: int | None,
) -> None:
    """Le repère de sommeil suit l'âge. Aucun sans naissance, ni après 6 ans."""
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to("2026-01-15 12:00:00+00:00")
    await install(hass, **({CONF_BIRTH_DATE: birth_date} if birth_date else {}))
    attributes = _state(hass, "sensor.gouzi_age").attributes
    assert attributes["sleep_guide_index"] == index
    assert len(attributes["sleep_guide"]) == 8


def test_sleep_guides_cover_every_age() -> None:
    """Les tranches d'âge se suivent, et chaque minimum est sous son maximum."""
    assert SLEEP_GUIDES[0].start == 0
    for guide, following in pairwise(SLEEP_GUIDES):
        assert guide.end == following.start
    for guide in SLEEP_GUIDES:
        assert guide.total[0] < guide.total[1]
        assert guide.nap is None or guide.nap[0] < guide.nap[1] < guide.total[0]


async def test_feeding_on_dashboard(
    hass: HomeAssistant, act: Act, freezer: FrozenDateTimeFactory
) -> None:
    """Le chrono, le côté proposé et les chiffres suivent la tétée."""
    assert _state(hass, "sensor.gouzi_chrono").state == "none"
    assert _state(hass, "sensor.gouzi_dernier_repas").state == "unknown"
    await act("demarrer", type="breastfeeding", side="left")
    freezer.tick(600)
    await act("changer_cote")
    timer = _state(hass, "sensor.gouzi_chrono")
    assert timer.state == "right"
    assert timer.attributes["elapsed_seconds"] == 600
    assert timer.attributes["running_since"] == "2026-01-15T12:10:00+00:00"

    freezer.tick(300)
    await act("pause")
    timer = _state(hass, "sensor.gouzi_chrono")
    assert timer.state == "paused"
    assert (timer.attributes["side"], timer.attributes["running_since"]) == (
        "right",
        None,
    )
    await act("terminer", type="breastfeeding")

    assert _state(hass, "sensor.gouzi_chrono").state == "none"
    assert _state(hass, "sensor.gouzi_cote_propose").state == "left"
    meal = _state(hass, "sensor.gouzi_dernier_repas")
    assert meal.state == "2026-01-15T12:00:00+00:00"
    assert meal.attributes["summary"] == "L 10 min, R 5 min"
    assert _state(hass, "sensor.gouzi_repas_jour").state == "1"
    assert _state(hass, "sensor.gouzi_sein_jour").state == "15"


async def test_sleep_on_dashboard(
    hass: HomeAssistant, act: Act, freezer: FrozenDateTimeFactory
) -> None:
    """Le sommeil du jour avance pendant le dodo."""
    await act("demarrer", type="sleep")
    asleep = _state(hass, "binary_sensor.gouzi_dort")
    assert (asleep.state, asleep.attributes["since"]) == ("on", NOW.isoformat())
    assert _state(hass, "calendar.gouzi_journal").state == "on"

    freezer.tick(3600)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _state(hass, "sensor.gouzi_sommeil_jour").state == "60"
    await act("terminer", type="sleep")
    asleep = _state(hass, "binary_sensor.gouzi_dort")
    assert asleep.state == "off"
    assert asleep.attributes["since"] == "2026-01-15T13:00:00+00:00"
    assert _state(hass, "calendar.gouzi_journal").state == "off"


async def test_vitamin_d(hass: HomeAssistant, act: Act) -> None:
    """La vitamine D d'hier ne compte pas pour aujourd'hui."""
    await act("enregistrer_apres_coup", type="vitamin_d", started_at="2026-01-14 09:00")
    vitamin = _state(hass, "binary_sensor.gouzi_vitamine_d")
    assert (vitamin.state, vitamin.attributes["author"]) == ("off", "Dad")
    await act("enregistrer", type="vitamin_d")
    assert _state(hass, "binary_sensor.gouzi_vitamine_d").state == "on"


async def test_journal(hass: HomeAssistant, act: Act) -> None:
    """Le journal montre titre, résumé et auteur, jamais le texte des notes."""
    details = {"color": "yellow", "consistency": "liquid", "irritation": True}
    await act(
        "enregistrer",
        type="diaper",
        subtype="poop",
        details=details,
        note="secret",
    )
    await act("enregistrer", None, type="bottle", value=90, source="button")
    await act("enregistrer", "nanny", type="diaper", subtype="pee")
    journal = _state(hass, "sensor.gouzi_journal")
    rows = {
        (row["title"], row["summary"], row["author"])
        for row in journal.attributes["entries"]
    }
    assert rows == {
        ("Poop", "yellow, liquid, irritation, note", "Dad"),
        ("Bottle", "90 ml", "Button"),
        ("Pee", "", "Mock User"),
    }
    states = [state.as_dict() for state in hass.states.async_all()]
    assert "secret" not in str(states)


def _recorded(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Lister ce que HA garde dans son historique."""
    kept = []
    for state in hass.states.async_all():
        assert state.state_info is not None
        hidden = state.state_info["unrecorded_attributes"]
        kept.append(
            {
                name: value
                for name, value in state.attributes.items()
                if name not in hidden
            }
        )
    return kept


async def test_names_stay_out_of_history(hass: HomeAssistant, act: Act) -> None:
    """Ni le prénom ni les auteurs n'entrent dans l'historique de HA."""
    await act("enregistrer", type="vitamin_d")
    recorded = str(_recorded(hass))
    assert "Bébé test" not in recorded
    assert "Dad" not in recorded
    assert "Bébé test" in str(_state(hass, "sensor.gouzi_age").attributes)


async def test_undo_banner(
    hass: HomeAssistant, act: Act, freezer: FrozenDateTimeFactory
) -> None:
    """« Annuler » s'affiche 10 secondes, avec l'appui de chacun."""
    entity_id = "binary_sensor.gouzi_annulation_possible"
    hass.config.language = "fr"
    first = await act("enregistrer", type="diaper", subtype="pee")
    second = await act("demarrer", "nanny", type="sleep")
    taps = _state(hass, entity_id).attributes["taps"]
    assert {tap["tap_id"]: tap["label"] for tap in taps.values()}[
        second["tap_id"]
    ] == "Sieste : chrono démarré"

    await act("annuler", "nanny")
    state = _state(hass, entity_id)
    assert [tap["tap_id"] for tap in state.attributes["taps"].values()] == [
        first["tap_id"]
    ]
    freezer.tick(11)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _state(hass, entity_id).state == "off"
    await act("annuler")


async def test_banner_follows_timer(
    hass: HomeAssistant, act: Act, freezer: FrozenDateTimeFactory
) -> None:
    """Le bandeau dit ce que l'appui a fait au chrono."""
    labels = []
    for name, data in (
        ("demarrer", {"type": "breastfeeding"}),
        ("changer_cote", {}),
        ("terminer", {"type": "breastfeeding"}),
    ):
        await act(name, **data)
        state = _state(hass, "binary_sensor.gouzi_annulation_possible")
        labels += [tap["label"] for tap in state.attributes["taps"].values()]
        freezer.tick(60)
    assert labels == [
        "Feeding : timer started",
        "Feeding : timer changed",
        "Feeding : timer finished",
    ]


async def test_calendar(
    hass: HomeAssistant, act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Le calendrier retrouve les vieilles saisies avec leur note."""
    await act(
        "enregistrer_apres_coup",
        type="diaper",
        subtype="pee",
        started_at="2025-01-15 09:00",
        note="Une note",
    )
    await act("demarrer", type="sleep")
    freezer.tick(600)
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": "calendar.gouzi_journal",
            "start_date_time": datetime(2025, 1, 1, tzinfo=UTC),
            "end_date_time": datetime(2026, 2, 1, tzinfo=UTC),
        },
        blocking=True,
        return_response=True,
    )
    assert response is not None
    pee, nap = response["calendar.gouzi_journal"]["events"]  # type: ignore[index,call-overload]
    assert (pee["summary"], pee["description"]) == ("Pee", "Dad\nUne note")
    assert pee["start"] == "2025-01-15T09:00:00+01:00"
    assert (nap["summary"], nap["end"]) == ("Nap", "2026-01-15T13:10:00+01:00")


async def test_broken_database_shows_unavailable(
    hass: HomeAssistant, gouzi: MockConfigEntry
) -> None:
    """Si la base ne répond plus, les entités le montrent au lieu de mentir."""
    with patch(
        "custom_components.gouzi.runtime.take_snapshot",
        side_effect=sqlite3.OperationalError,
    ):
        await gouzi.runtime_data.async_refresh()
        await hass.async_block_till_done()
    assert _state(hass, "sensor.gouzi_repas_jour").state == "unavailable"
