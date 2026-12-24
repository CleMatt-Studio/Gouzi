"""Tests des chronos de tétée et de sommeil."""

import asyncio
from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory

from homeassistant.core import Event, HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.gouzi.catalog import needs_check
from custom_components.gouzi.journal import proposed_side
from custom_components.gouzi.models import Segment, Side
from custom_components.gouzi.store import GouziStore

from .conftest import NOW, Act, everything, make_entry, refused

FEEDING = {"type": "breastfeeding"}
SLEEP = {"type": "sleep"}
MINUTE = timedelta(minutes=1)


async def test_whole_feeding(
    act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Deux côtés et une pause : chaque durée est juste, sans la pause."""
    result = await act("demarrer", **FEEDING, side="left")
    freezer.tick(10 * MINUTE)
    await act("pause")
    await act("pause")
    freezer.tick(5 * MINUTE)
    await act("reprendre")
    await act("reprendre")
    freezer.tick(2 * MINUTE)
    # L'autre parent peut continuer.
    await act("changer_cote", "mum")
    freezer.tick(3 * MINUTE)
    await act("terminer", "mum", **FEEDING)

    entry = live.get(result["entry_id"])
    assert (entry.left_seconds, entry.right_seconds) == (12 * 60, 3 * 60)
    assert entry.ended_at == NOW + 20 * MINUTE
    assert [segment.side for segment in entry.segments] == ["left", "left", "right"]
    assert entry.author_id == "dad"


async def test_side_is_proposed(
    act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """La tétée suivante démarre du côté opposé à la fin de la précédente."""
    sides = []
    for _ in range(3):
        result = await act("demarrer", **FEEDING)
        sides.append(live.get(result["entry_id"]).segments[0].side)
        freezer.tick(5 * MINUTE)
        await act("terminer", **FEEDING)
        freezer.tick(60 * MINUTE)
    assert sides == ["left", "right", "left"]


@pytest.mark.parametrize(
    ("left", "right", "side"),
    [(600, 0, "right"), (0, 600, "left"), (600, 300, "left"), (None, 300, "left")],
)
def test_side_after_manual_entry(left: int | None, right: int, side: str) -> None:
    """Après une saisie à la main, le côté le plus court compte comme dernier."""
    last = make_entry("breastfeeding", left_seconds=left, right_seconds=right)
    assert proposed_side(last) == side


async def test_simultaneous_starts(act: Act, live: GouziStore) -> None:
    """Les deux parents démarrent en même temps : un seul chrono."""
    results = await asyncio.gather(
        act("demarrer", "dad", **FEEDING), act("demarrer", "mum", **FEEDING)
    )
    assert results[0]["entry_id"] == results[1]["entry_id"]
    assert len(everything(live)) == 1


async def test_double_taps(
    act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Un second appui trop rapide ne défait pas le premier."""
    entry_id = (await act("demarrer", **SLEEP))["entry_id"]
    freezer.tick(1)
    await act("terminer", **SLEEP)
    assert live.get(entry_id).is_running
    freezer.tick(60)
    await act("terminer", **SLEEP)
    freezer.tick(1)
    assert (await act("terminer", **SLEEP))["entry_id"] is None
    assert (await act("demarrer", **SLEEP))["entry_id"] is None
    assert len(everything(live)) == 1

    entry_id = (await act("demarrer", **FEEDING, side="left"))["entry_id"]
    freezer.tick(1)
    # Le mauvais côté se corrige tout de suite.
    await act("changer_cote")
    freezer.tick(1)
    await act("changer_cote")
    assert live.get(entry_id).segments[-1].side == "right"
    freezer.tick(3)
    await act("changer_cote", side="right")
    assert len(live.get(entry_id).segments) == 2
    await act("changer_cote")
    assert live.get(entry_id).segments[-1].side == "left"


async def test_switch_and_finish_while_paused(
    act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Changer de côté reprend le chrono ; finir en pause s'arrête à la pause."""
    entry_id = (await act("demarrer", **FEEDING, side="left"))["entry_id"]
    freezer.tick(MINUTE)
    await act("pause")
    freezer.tick(MINUTE)
    await act("changer_cote")
    assert not live.get(entry_id).is_paused
    freezer.tick(MINUTE)
    await act("pause")
    freezer.tick(30 * MINUTE)
    await act("terminer", **FEEDING)
    entry = live.get(entry_id)
    assert entry.ended_at == NOW + 3 * MINUTE
    assert (entry.left_seconds, entry.right_seconds) == (60, 60)


async def test_finish_at_real_time(
    act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Un chrono oublié se termine à l'heure réelle."""
    entry_id = (await act("demarrer", **FEEDING, side="left"))["entry_id"]
    freezer.tick(10 * MINUTE)
    await act("changer_cote")
    freezer.tick(120 * MINUTE)
    await refused("in_future", act("terminer", **FEEDING, ended_at="2026-01-15 23:00"))
    await refused(
        "end_before_start", act("terminer", **FEEDING, ended_at="2026-01-15 12:00")
    )
    await act("terminer", **FEEDING, ended_at="2026-01-15 13:08")
    entry = live.get(entry_id)
    assert (entry.left_seconds, entry.right_seconds) == (8 * 60, 0)
    assert entry.ended_at == NOW + 8 * MINUTE


async def test_feeding_during_sleep(
    act: Act, live: GouziStore, events: list[Event], freezer: FrozenDateTimeFactory
) -> None:
    """Une tétée termine le dodo ; « Annuler » rétablit les deux."""
    sleep_id = (await act("demarrer", **SLEEP))["entry_id"]
    freezer.tick(60 * MINUTE)
    started = await act("demarrer", "mum", **FEEDING)
    assert live.get(sleep_id).ended_at == NOW + 60 * MINUTE
    assert [event.data["action"] for event in events] == [
        "created",
        "updated",
        "created",
    ]
    freezer.tick(5)
    await act("annuler", "mum", tap_id=started["tap_id"])
    assert [entry.id for entry in everything(live)] == [sleep_id]
    assert live.get(sleep_id).is_running


async def test_feeding_can_leave_sleep(
    act: Act, live: GouziStore, gouzi: MockConfigEntry
) -> None:
    """Le réglage permet de garder le dodo pendant une tétée."""
    runtime = gouzi.runtime_data
    runtime.settings = runtime.settings.load({"feeding_ends_sleep": False})
    await act("demarrer", **SLEEP)
    await act("demarrer", **FEEDING)
    assert len(live.running("baby")) == 2


async def test_undo_finish(
    act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Annuler une fin relance le chrono comme s'il ne s'était pas arrêté."""
    entry_id = (await act("demarrer", **FEEDING, side="left"))["entry_id"]
    before = live.get(entry_id)
    freezer.tick(5 * MINUTE)
    await act("terminer", **FEEDING)
    freezer.tick(MINUTE)
    await act("annuler")
    assert live.get(entry_id) == before
    freezer.tick(4 * MINUTE)
    await act("terminer", **FEEDING)
    assert live.get(entry_id).left_seconds == 600


async def test_abandon(
    act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Un chrono abandonné va à la corbeille ; un nouveau peut démarrer."""
    entry_id = (await act("demarrer", **FEEDING))["entry_id"]
    await refused("not_yours", act("abandonner", "nanny", **FEEDING))
    await act("abandonner", "mum", **FEEDING)
    assert live.get(entry_id).deleted_at == NOW
    await act("demarrer", **FEEDING)
    await act("terminer", "nanny", **FEEDING, ended_at="2026-01-15 13:00")


async def test_restart_during_feeding(
    hass: HomeAssistant,
    act: Act,
    gouzi: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Un redémarrage au milieu d'une tétée ne perd pas une seconde."""
    entry_id = (await act("demarrer", **FEEDING, side="left"))["entry_id"]
    freezer.tick(5 * MINUTE)
    await hass.config_entries.async_reload(gouzi.entry_id)
    freezer.tick(5 * MINUTE)
    await act("terminer", **FEEDING)
    entry = gouzi.runtime_data.store.get(entry_id)
    assert entry.left_seconds == 600


async def test_sleep_kind_is_final_when_waking(
    act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Un dodo est classé au départ, puis pour de bon au réveil."""
    freezer.move_to("2026-01-15 17:00:00+00:00")
    first = (await act("demarrer", **SLEEP))["entry_id"]
    assert live.get(first).subtype == "nap"
    freezer.tick(timedelta(hours=9))
    await act("terminer", **SLEEP)
    assert live.get(first).subtype == "night"

    freezer.tick(60)
    second = (await act("demarrer", **SLEEP))["entry_id"]
    assert live.get(second).subtype == "night"
    await act("modifier", entry_id=second, subtype="nap")
    freezer.tick(timedelta(hours=1))
    await act("terminer", **SLEEP)
    assert live.get(second).subtype == "nap"


async def test_moving_a_feeding_keeps_its_sides(
    act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Corriger l'heure de début garde le détail des côtés."""
    entry_id = (await act("demarrer", **FEEDING, side="left"))["entry_id"]
    freezer.tick(10 * MINUTE)
    await act("terminer", **FEEDING)
    await act("modifier", entry_id=entry_id, started_at="2026-01-15 12:50")
    entry = live.get(entry_id)
    start = NOW - 10 * MINUTE
    assert entry.segments == (Segment(started_at=start, ended_at=NOW, side=Side.LEFT),)
    assert (entry.started_at, entry.ended_at) == (start, NOW)


async def test_move_the_start_of_a_running_feeding(
    act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Une tétée démarrée en retard se corrige pendant qu'elle dure."""
    entry_id = (await act("demarrer", **FEEDING, side="left"))["entry_id"]
    freezer.tick(5 * MINUTE)
    await act("modifier", entry_id=entry_id, started_at="2026-01-15 12:50")
    await act("changer_cote")
    freezer.tick(2 * MINUTE)
    await refused(
        "end_before_start",
        act("modifier", entry_id=entry_id, started_at="2026-01-15 13:05:01"),
    )
    freezer.tick(3 * MINUTE)
    await act("terminer", **FEEDING)
    assert live.get(entry_id).left_seconds == 15 * 60


@pytest.mark.parametrize(
    ("name", "data", "key"),
    [
        ("demarrer", {"type": "bottle"}, "no_timer"),
        ("demarrer", {"type": "sleep", "side": "left"}, "no_side"),
        ("pause", {"type": "sleep"}, "no_side"),
        ("pause", {}, "no_timer_running"),
        ("terminer", {"type": "sleep"}, "no_timer_running"),
        ("abandonner", {"type": "sleep"}, "no_timer_running"),
    ],
)
async def test_impossible_actions(
    act: Act, name: str, data: dict[str, str], key: str
) -> None:
    """Chaque action impossible a son message."""
    await refused(key, act(name, **data))


def test_forgotten_timers() -> None:
    """Un chrono trop long est à vérifier, sauf s'il est confirmé."""
    limit = NOW + 90 * MINUTE
    assert not needs_check(make_entry("breastfeeding"), limit)
    assert needs_check(make_entry("breastfeeding"), limit + MINUTE)
    checked = make_entry("breastfeeding", details={"checked": True})
    assert not needs_check(checked, limit + MINUTE)
    sleep = make_entry("sleep", ended_at=NOW + timedelta(hours=14, minutes=1))
    assert needs_check(sleep, sleep.ended_at or NOW)
    assert not needs_check(make_entry("bottle"), limit)
