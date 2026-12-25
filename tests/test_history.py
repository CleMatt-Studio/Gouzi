"""Tests des jours passés : relectures, minuit, heure d'été, semaine et mois."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

from homeassistant.core import HomeAssistant

from custom_components.gouzi.figures import Day, sum_days
from custom_components.gouzi.history import History
from custom_components.gouzi.models import Entry
from custom_components.gouzi.settings import Settings
from custom_components.gouzi.store import GouziStore

from .conftest import NOW, Act, add, delete, make_entry, update

PARIS = ZoneInfo("Europe/Paris")
SETTINGS = Settings()
TODAY = date(2026, 1, 15)

type Read = Callable[..., dict[date, Day]]


def _paris(day: int, hour: int, minute: int = 0, month: int = 1) -> datetime:
    """Donner un moment de 2026 à Paris."""
    return datetime(2026, month, day, hour, minute, tzinfo=PARIS).astimezone(UTC)


def _feeding(start: datetime, left: int, right: int = 0) -> Entry:
    """Créer une tétée terminée."""
    return make_entry(
        "breastfeeding",
        started_at=start,
        ended_at=start + timedelta(seconds=left + right),
        left_seconds=left,
        right_seconds=right,
    )


def _night(start: datetime, end: datetime) -> Entry:
    """Créer un sommeil de nuit."""
    return make_entry("sleep", subtype="night", started_at=start, ended_at=end)


@pytest.fixture
def read(store: GouziStore) -> Read:
    """Lire les jours, et vérifier que la mémoire dit comme une lecture complète."""
    history = History(store, "baby")

    def call(
        *changed: Entry, now: datetime = NOW, settings: Settings = SETTINGS
    ) -> dict[date, Day]:
        days = history.read(changed, now, PARIS, settings)
        assert days == History(store, "baby").read((), now, PARIS, settings)
        return days

    return call


def test_late_entry_changes_its_day(store: GouziStore, read: Read) -> None:
    """Une saisie ajoutée, déplacée ou supprimée des semaines après est comptée."""
    assert read() == {}
    old = add(store, make_entry(started_at=_paris(2, 10)))
    assert read(old)[date(2026, 1, 2)].figures.diapers == 1

    moved = update(store, old.id, NOW, started_at=_paris(5, 10), ended_at=_paris(5, 10))
    days = read(old, moved)
    assert date(2026, 1, 2) not in days
    assert days[date(2026, 1, 5)].figures.diapers == 1

    delete(store, old.id, NOW)
    assert read(moved) == {}


def test_only_changed_days_are_read(store: GouziStore, read: Read) -> None:
    """Un appui ne fait pas relire toute la base."""
    history = History(store, "baby")
    history.read((), NOW, PARIS, SETTINGS)
    entry = add(store, make_entry())
    with patch.object(store, "everything", side_effect=AssertionError):
        assert history.read((entry,), NOW, PARIS, SETTINGS)[TODAY].figures.diapers == 1


def test_running_sleep_goes_past_midnight(store: GouziStore, read: Read) -> None:
    """Un dodo en cours avance seul, puis passe au jour suivant."""
    start = _paris(15, 22)
    sleep = add(store, replace(_night(start, start), ended_at=None))
    days = read(sleep, now=_paris(15, 23))
    assert days[TODAY].figures.night_seconds == 3600
    days = read(now=_paris(16, 3))
    assert days[TODAY].figures.night_seconds == 2 * 3600
    assert days[date(2026, 1, 16)].figures.night_seconds == 3 * 3600


@pytest.mark.parametrize(
    ("month", "day", "hours"), [(3, 29, 9), (10, 25, 11), (1, 10, 10)]
)
def test_clock_change(
    store: GouziStore, read: Read, month: int, day: int, hours: int
) -> None:
    """La nuit du changement d'heure dure une heure de moins, ou de plus."""
    end = _paris(day, 7, month=month)
    add(store, _night(_paris(day - 1, 21, month=month), end))
    days = read(now=end + timedelta(hours=3))
    night = days[date(2026, month, day)].night
    assert night is not None
    assert night.sleep_seconds == hours * 3600
    slept = sum(found.figures.night_seconds for found in days.values())
    assert slept == hours * 3600


def test_night_belongs_to_its_morning(store: GouziStore, read: Read) -> None:
    """La tétée de 23 h compte dans son jour, et dans la nuit du lendemain."""
    add(store, _feeding(_paris(12, 23), 600))
    days = read()
    assert days[date(2026, 1, 12)].figures.left_seconds == 600
    assert not days[date(2026, 1, 13)].noted
    night = days[date(2026, 1, 13)].night
    assert night is not None
    assert night.noted.left_seconds == 600

    # Avec une nuit qui commence à minuit, cette tétée n'en fait plus partie.
    days = read(settings=replace(SETTINGS, night_start=time(0, 30)))
    assert date(2026, 1, 13) not in days


def test_measures_of_the_day(store: GouziStore, read: Read) -> None:
    """Le jour garde la température la plus haute et le dernier poids."""
    for hour, heat, weight in ((8, 38.4, 3.4), (18, 37.1, 3.38)):
        start = _paris(14, hour)
        for kind, value in (("temperature", heat), ("weight", weight)):
            add(store, make_entry(kind, value=value, started_at=start, ended_at=start))
    measures = read()[date(2026, 1, 14)].measures
    assert measures == {"temperature": 38.4, "weight": 3.38}


def test_averages_skip_today_and_empty_days(store: GouziStore, read: Read) -> None:
    """Aujourd'hui n'est pas fini, et un jour sans saisie n'est pas un zéro."""
    for day, count in ((15, 9), (14, 4), (12, 7), (7, 50)):
        for minute in range(count):
            add(store, make_entry(started_at=_paris(day, 10, minute)))
    days = read()
    week, month = sum_days(days, TODAY, 7), sum_days(days, TODAY, 30)
    assert (week.days, week.total.diapers) == (2, 11)
    assert week.average(lambda day: day.diapers) == 5.5
    assert (month.days, month.total.diapers) == (3, 61)
    empty = sum_days({}, TODAY, 7)
    assert empty.average(lambda day: day.diapers) is None
    assert empty.night_average(lambda night: night.wakings) is None


async def test_entities_show_week_and_month(
    hass: HomeAssistant, gouzi: Any, act: Act
) -> None:
    """Les entités donnent moyennes et répartitions, puis suivent « Annuler »."""
    for day, left, right in (("2026-01-14", 10, 20), ("2026-01-04", 30, 0)):
        await act(
            "enregistrer_apres_coup",
            type="breastfeeding",
            started_at=f"{day} 10:00",
            ended_at=f"{day} 10:30",
            left_minutes=left,
            right_minutes=right,
        )

    def breast() -> dict[str, Any]:
        state = hass.states.get("sensor.gouzi_sein_jour")
        assert state is not None
        return dict(state.attributes)

    shown = breast()
    assert (shown["week_days"], shown["week_total"], shown["week_average"]) == (
        (1, 30, 30)
    )
    assert (shown["week_left"], shown["week_right"]) == (10, 20)
    assert (shown["month_days"], shown["month_left"]) == (2, 20)
    await act("annuler")
    assert breast()["month_days"] == 1


async def test_timeline(hass: HomeAssistant, live: GouziStore, act: Act) -> None:
    """La frise montre les dernières 24 heures, chrono en cours compris."""
    await act("enregistrer", type="diaper", subtype="pee")
    await act("demarrer", type="sleep")
    await act(
        "enregistrer_apres_coup",
        type="bottle",
        value=60,
        started_at="2026-01-14 12:59",
    )
    await act("enregistrer", type="bath")
    state = hass.states.get("sensor.gouzi_journal")
    assert state is not None
    now = int(NOW.timestamp())
    assert state.attributes["timeline"] == {
        "meals": [],
        "sleep": [[now, None]],
        "diapers": [[now, now]],
    }
