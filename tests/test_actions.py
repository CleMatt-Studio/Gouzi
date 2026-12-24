"""Tests des actions : saisir, corriger, supprimer, annuler, et les droits."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import yaml
from freezegun.api import FrozenDateTimeFactory

from homeassistant.core import Event, HomeAssistant
from pytest_homeassistant.common import (
    MockConfigEntry,
)

from custom_components.gouzi.catalog import CATALOG
from custom_components.gouzi.const import (
    DOMAIN,
)
from custom_components.gouzi.models import Source
from custom_components.gouzi.store import GouziStore

from .conftest import NOW, Act, add, everything, make_entry, refused
from .test_package import INTEGRATION


async def test_one_tap_one_entry(
    act: Act, live: GouziStore, events: list[Event]
) -> None:
    """Un appui enregistre l'heure, l'auteur et l'origine, puis l'annonce."""
    result = await act("enregistrer", type="bottle", value=90, note="secret")
    entry = live.get(result["entry_id"])
    assert (entry.started_at, entry.value, entry.unit) == (NOW, 90, "mL")
    assert (entry.author_id, entry.source) == ("dad", Source.DASHBOARD)
    assert entry.note == "secret"

    [event] = events
    assert event.data["action"] == "created"
    assert event.data["entry_id"] == entry.id
    assert event.data["tap_id"] == result["tap_id"]
    assert "secret" not in str(event.data)


async def test_automation_and_button(act: Act, live: GouziStore) -> None:
    """Sans personne identifiée, la saisie garde quand même son origine."""
    first = await act("enregistrer", None, type="vitamin_d")
    second = await act(
        "enregistrer", None, type="diaper", subtype="pee", source="button"
    )
    assert live.get(first["entry_id"]).source is Source.AUTOMATION
    button = live.get(second["entry_id"])
    assert (button.source, button.author_id) == (Source.BUTTON, None)
    await refused("not_yours", act("supprimer", "nanny", entry_id=button.id))
    await act("supprimer", "mum", entry_id=button.id)


async def test_double_tap(
    act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Un double appui compte une fois ; deux vraies saisies comptent deux fois."""
    pee = {"type": "diaper", "subtype": "pee"}
    results = await asyncio.gather(*(act("enregistrer", **pee) for _ in range(5)))
    assert len([result for result in results if result["entry_id"]]) == 1

    await act("enregistrer", "mum", **pee)
    await act("enregistrer", type="diaper", subtype="poop")
    freezer.tick(3)
    await act("enregistrer", **pee)
    assert len(everything(live)) == 4


async def test_form_sent_twice(act: Act, live: GouziStore) -> None:
    """Un formulaire envoyé deux fois ne crée qu'une saisie."""
    nap = {"type": "sleep", "started_at": "2026-01-15 10:00", "duration": 30}
    await act("enregistrer_apres_coup", **nap)
    await act("enregistrer_apres_coup", **nap)
    assert len(everything(live)) == 1


async def test_past_entry_then_same_tap(act: Act, live: GouziStore) -> None:
    """Une saisie d'il y a longtemps n'est pas un double appui."""
    await act("enregistrer_apres_coup", type="vitamin_d", started_at="2026-01-14 09:00")
    await act("enregistrer", type="vitamin_d")
    assert len(everything(live)) == 2


@pytest.mark.parametrize(
    ("data", "key"),
    [
        ({"type": "unknown"}, "unknown_type"),
        ({"type": "sleep"}, "use_timer"),
        ({"type": "breastfeeding"}, "use_timer"),
        ({"type": "bottle"}, "invalid_entry"),
        ({"type": "diaper", "subtype": "nap"}, "invalid_entry"),
    ],
)
async def test_invalid_entry(
    act: Act, live: GouziStore, data: dict[str, Any], key: str
) -> None:
    """Une saisie incohérente est refusée avec un message clair."""
    await refused(key, act("enregistrer", **data))
    assert everything(live) == []


async def test_past_feeding(act: Act, live: GouziStore) -> None:
    """Une tétée après coup se donne en minutes par côté, à l'heure locale."""
    result = await act(
        "enregistrer_apres_coup",
        type="breastfeeding",
        started_at="2026-01-15 09:00",
        left_minutes=12,
        right_minutes=5.5,
    )
    entry = live.get(result["entry_id"])
    assert entry.started_at == datetime(2026, 1, 15, 8, tzinfo=UTC)
    assert entry.ended_at == entry.started_at + timedelta(minutes=17, seconds=30)
    assert (entry.left_seconds, entry.right_seconds) == (720, 330)


@pytest.mark.parametrize(
    ("start", "end", "kind"),
    [
        ("2026-01-14 21:00", "2026-01-15 06:00", "night"),
        ("2026-01-14 13:00", "2026-01-14 15:00", "nap"),
        ("2026-01-14 17:00", "2026-01-14 20:00", "nap"),
        ("2026-01-14 18:00", "2026-01-14 21:30", "night"),
        # Changement d'heure de mars : 6 h réelles, dont 3 h de nuit et pas plus.
        ("2025-03-30 03:00", "2025-03-30 10:59", "night"),
        ("2025-03-30 01:30", "2025-03-30 11:31", "nap"),
    ],
)
async def test_night_or_nap(
    act: Act, live: GouziStore, start: str, end: str, kind: str
) -> None:
    """Un sommeil est classé selon où tombe sa plus grande partie."""
    result = await act(
        "enregistrer_apres_coup", type="sleep", started_at=start, ended_at=end
    )
    assert live.get(result["entry_id"]).subtype == kind


@pytest.mark.parametrize(
    ("data", "key"),
    [
        ({"type": "sleep"}, "duration_required"),
        ({"type": "breastfeeding"}, "duration_required"),
        ({"type": "vitamin_d", "duration": 5}, "no_duration"),
        ({"type": "sleep", "duration": 300}, "in_future"),
        ({"type": "sleep", "ended_at": "2026-01-15 08:00"}, "end_before_start"),
        ({"type": "sleep", "duration": 61}, "overlap"),
    ],
)
async def test_invalid_past_entry(
    act: Act, live: GouziStore, data: dict[str, Any], key: str
) -> None:
    """Le futur, les fins impossibles et les chevauchements sont refusés."""
    nap = {"type": "sleep", "started_at": "2026-01-15 10:00", "duration": 30}
    await act("enregistrer_apres_coup", **nap)
    data = {"started_at": "2026-01-15 09:00"} | data
    await refused(key, act("enregistrer_apres_coup", **data))
    assert len(everything(live)) == 1


async def test_edit(act: Act, live: GouziStore, events: list[Event]) -> None:
    """Une correction ne change que ce qui est donné."""
    entry_id = (await act("enregistrer", type="diaper", subtype="pee"))["entry_id"]
    await act("modifier", "mum", entry_id=entry_id, details={"color": "yellow"})
    await act("modifier", entry_id=entry_id, started_at="2026-01-15 12:30")
    entry = live.get(entry_id)
    assert (entry.subtype, entry.details) == ("pee", {"color": "yellow"})
    assert entry.started_at == entry.ended_at == NOW - timedelta(minutes=30)
    assert entry.author_id == "dad"
    assert [event.data["action"] for event in events] == [
        "created",
        "updated",
        "updated",
    ]


async def test_edit_times(act: Act, live: GouziStore) -> None:
    """Déplacer une tétée garde sa durée ; changer un côté change sa fin."""
    result = await act(
        "enregistrer_apres_coup",
        type="breastfeeding",
        started_at="2026-01-15 09:00",
        left_minutes=10,
        right_minutes=5,
    )
    entry_id = result["entry_id"]
    await act("modifier", entry_id=entry_id, started_at="2026-01-15 09:30")
    entry = live.get(entry_id)
    assert entry.ended_at == entry.started_at + timedelta(minutes=15)

    await act("modifier", entry_id=entry_id, right_minutes=0)
    entry = live.get(entry_id)
    assert entry.ended_at == entry.started_at + timedelta(minutes=10)
    await refused("sides_required", act("modifier", entry_id=entry_id, duration=20))


async def test_edit_sleep_kind(act: Act, live: GouziStore) -> None:
    """Un sommeil corrigé est reclassé, sauf si quelqu'un l'a classé à la main."""
    result = await act(
        "enregistrer_apres_coup",
        type="sleep",
        started_at="2026-01-14 17:00",
        duration=60,
    )
    entry_id = result["entry_id"]
    await act("modifier", entry_id=entry_id, duration=600)
    assert live.get(entry_id).subtype == "night"
    await act("modifier", entry_id=entry_id, subtype="nap")
    await act("modifier", entry_id=entry_id, duration=540)
    assert live.get(entry_id).subtype == "nap"


async def test_edit_running_timer(
    hass: HomeAssistant, act: Act, live: GouziStore
) -> None:
    """Un chrono en cours : seule son heure de début se corrige."""
    timer = await hass.async_add_executor_job(add, live, make_entry("sleep"))
    await refused(
        "timer_running",
        act("modifier", entry_id=timer.id, ended_at="2026-01-15 12:59"),
    )
    await act("modifier", entry_id=timer.id, started_at="2026-01-15 04:00")
    entry = live.get(timer.id)
    assert entry.is_running
    assert entry.subtype == "night"


async def test_delete_and_restore(
    act: Act, live: GouziStore, events: list[Event]
) -> None:
    """Une saisie supprimée se récupère, sauf si sa place est prise."""
    nap = {"type": "sleep", "started_at": "2026-01-15 10:00", "duration": 30}
    entry_id = (await act("enregistrer_apres_coup", **nap))["entry_id"]
    await act("supprimer", entry_id=entry_id)
    assert everything(live) == []
    await refused("entry_not_found", act("supprimer", entry_id=entry_id))

    other = (await act("enregistrer_apres_coup", **nap))["entry_id"]
    await refused("overlap", act("restaurer", entry_id=entry_id))
    await act("supprimer", entry_id=other)
    await act("restaurer", entry_id=entry_id)
    assert [entry.id for entry in everything(live)] == [entry_id]
    assert events[-1].data["action"] == "restored"


async def test_rights(act: Act, live: GouziStore) -> None:
    """La tierce personne ne corrige que ses propres saisies."""
    own = (await act("enregistrer", "nanny", type="vitamin_d"))["entry_id"]
    dads = (await act("enregistrer", type="vitamin_d"))["entry_id"]

    await refused("not_yours", act("modifier", "nanny", entry_id=dads, starred=True))
    await refused("not_yours", act("supprimer", "nanny", entry_id=dads))
    await act("modifier", "nanny", entry_id=own, note="Note")
    await act("supprimer", "nanny", entry_id=own)
    await refused("parents_only", act("restaurer", "nanny", entry_id=own))

    await act("restaurer", "mum", entry_id=own)
    await act("supprimer", "admin", entry_id=own)
    assert [entry.id for entry in everything(live)] == [dads]


async def test_undo_creation(act: Act, live: GouziStore, events: list[Event]) -> None:
    """Annuler met la nouvelle saisie à la corbeille."""
    result = await act("enregistrer", type="vitamin_d")
    undone = await act("annuler", tap_id=result["tap_id"])
    assert undone == {"entry_id": None, "tap_id": None}
    assert everything(live) == []
    assert live.get(result["entry_id"]).deleted_at == NOW
    assert events[-1].data["action"] == "deleted"
    await refused("nothing_to_undo", act("annuler"))


async def test_undo_step_by_step(
    act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Annuler plusieurs fois remonte les appuis un par un."""
    entry_id = (await act("enregistrer", type="diaper", subtype="pee"))["entry_id"]
    created = live.get(entry_id)
    freezer.tick(5)
    await act("modifier", entry_id=entry_id, subtype="poop")
    freezer.tick(5)
    await act("supprimer", entry_id=entry_id)

    await act("annuler")
    assert live.get(entry_id).subtype == "poop"
    await act("annuler")
    assert live.get(entry_id) == created
    await act("annuler")
    assert everything(live) == []


async def test_undo_limits(
    act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """On annule ses propres appuis, pendant 10 minutes, s'ils sont intacts."""
    first = await act("enregistrer", type="vitamin_d")
    await refused("nothing_to_undo", act("annuler", "mum"))
    await refused("nothing_to_undo", act("annuler", "mum", tap_id=first["tap_id"]))

    freezer.tick(60)
    await act("modifier", "mum", entry_id=first["entry_id"], note="Note")
    await refused("changed_since", act("annuler"))

    freezer.tick(timedelta(minutes=9, seconds=1))
    await refused("nothing_to_undo", act("annuler"))
    await act("annuler", "mum")
    [entry] = everything(live)
    assert entry.note is None


async def test_stopped(hass: HomeAssistant, gouzi: MockConfigEntry, act: Act) -> None:
    """Quand Gouzi est arrêté, une action le dit."""
    await hass.config_entries.async_unload(gouzi.entry_id)
    await refused("not_loaded", act("annuler"))


async def test_call_without_response(hass: HomeAssistant, gouzi: Any) -> None:
    """Un bouton du dashboard n'attend pas de réponse."""
    data = {"type": "vitamin_d"}
    await hass.services.async_call(DOMAIN, "enregistrer", data, blocking=True)


async def test_actions_are_described(hass: HomeAssistant, gouzi: Any) -> None:
    """Chaque action a sa description, avec les bons champs et les bons choix."""
    text = (INTEGRATION / "services.yaml").read_text("utf-8")
    described = yaml.safe_load(text)
    registered = hass.services.async_services()[DOMAIN]
    assert described.keys() == registered.keys()
    for name, service in registered.items():
        assert service.schema is not None
        fields = (described[name] or {}).get("fields", {})
        assert fields.keys() == {str(key) for key in service.schema.schema}
        if "type" in fields:
            choices = fields["type"]["selector"]["select"]["options"]
            assert set(choices) == CATALOG.keys()
