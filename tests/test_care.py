"""Tests du suivi : soins, médicaments, mesures, notes, relais et nuit."""

import json
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from freezegun.api import FrozenDateTimeFactory

from homeassistant.core import Context, Event, HomeAssistant, State
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.gouzi.figures import last_night, night_figures
from custom_components.gouzi.store import GouziStore

from .conftest import NOW, Act, everything, make_entry, refused

PARIS = ZoneInfo("Europe/Paris")


def _state(hass: HomeAssistant, entity_id: str) -> State:
    """Lire une entité, qui doit exister."""
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return state


async def _favorites(hass: HomeAssistant, user: str, *names: str) -> None:
    """Choisir les médicaments favoris."""
    await hass.services.async_call(
        "gouzi",
        "medicaments_favoris",
        {"favorites": [{"name": name, "dose": "1 dose"} for name in names]},
        blocking=True,
        context=Context(user_id=user),
    )


async def test_drunk_amount(act: Act, live: GouziStore) -> None:
    """On prépare 60 ml, elle en boit 40 : deux appuis, et seule la fin compte."""
    entry_id = (await act("enregistrer", type="bottle", preset=1))["entry_id"]
    await act("ajuster", amount=-10)
    await act("ajuster", amount=-10)
    assert live.get(entry_id).value == 40
    await act("annuler")
    assert live.get(entry_id).value == 50
    await act("ajuster", amount=5, entry_id=entry_id)
    assert live.get(entry_id).value == 55

    await refused("nothing_drunk", act("ajuster", amount=-55))
    await refused("not_yours", act("ajuster", "nanny", amount=-10))
    pee = await act("enregistrer", type="diaper", subtype="pee")
    call = act("ajuster", amount=5, entry_id=pee["entry_id"])
    await refused("not_a_bottle", call)


async def test_undo_order_ignores_ids(act: Act, live: GouziStore) -> None:
    """Deux appuis au même instant s'annulent dans l'ordre, quel que soit leur id."""
    entry_id = (await act("enregistrer", type="bottle", preset=1))["entry_id"]
    ids = ("7ZZZZZZZZZZZZZZZZZZZZZZZZZ", "00000000000000000000000000")
    with patch("custom_components.gouzi.store.ulid_now", side_effect=ids):
        await act("ajuster", amount=-10)
        await act("ajuster", amount=-10)
    await act("annuler")
    assert live.get(entry_id).value == 50


async def test_no_bottle_to_adjust(act: Act) -> None:
    """Sans biberon, rien à corriger."""
    await refused("entry_not_found", act("ajuster", amount=10))


async def test_favorite_medicines(
    hass: HomeAssistant,
    act: Act,
    live: GouziStore,
    gouzi: MockConfigEntry,
    events: list[Event],
) -> None:
    """Un favori s'enregistre en un appui et montre sa dernière prise."""
    await refused("parents_only", _favorites(hass, "nanny", "Sirop"))
    await _favorites(hass, "mum", "Sirop", "Gouttes")
    await hass.config_entries.async_reload(gouzi.entry_id)
    await hass.async_block_till_done()

    # Deux médicaments coup sur coup ne sont pas un double appui.
    first = await act("enregistrer", "nanny", type="medicine", preset=1)
    await act("enregistrer", "nanny", type="medicine", preset=2)
    repeated = await act("enregistrer", "nanny", type="medicine", preset=2)
    assert repeated["entry_id"] is None
    store: GouziStore = gouzi.runtime_data.store
    assert store.get(first["entry_id"]).details == {"name": "Sirop", "dose": "1 dose"}
    state = _state(hass, "sensor.gouzi_medicaments")
    syrup, drops = state.attributes["favorites"]
    assert (syrup["last"]["title"], syrup["last"]["summary"]) == ("Sirop", "1 dose")
    assert drops["last"]["started_at"] == NOW.isoformat()

    # L'historique de HA garde les événements : pas de nom de médicament dedans.
    assert "Sirop" not in str([event.data for event in events])
    await refused("unknown_preset", act("enregistrer", type="medicine", preset=3))
    await refused("unknown_preset", act("enregistrer", type="bottle", preset=5))
    await refused("name_required", act("enregistrer", type="medicine"))


async def test_medicine_names_stay_out_of_history(
    hass: HomeAssistant, act: Act
) -> None:
    """Ni les médicaments, ni les notes, ni le relais ne vont dans l'historique."""
    await _favorites(hass, "dad", "Sirop")
    await act("enregistrer", type="medicine", preset=1)
    await act("enregistrer", type="note", note="secret")
    for state in hass.states.async_all():
        assert state.state_info is not None
        hidden = state.state_info["unrecorded_attributes"]
        kept = {k: v for k, v in state.attributes.items() if k not in hidden}
        assert "Sirop" not in f"{state.state} {kept}"
        assert "secret" not in str(state.as_dict())


async def test_measures(hass: HomeAssistant, act: Act) -> None:
    """La dernière mesure s'affiche, avec le repère « fièvre » dès 38 °C."""
    hass.config.language = "fr"
    await act("enregistrer", type="weight", value=3.45)
    await act("enregistrer", type="temperature", value=37.9)
    assert _state(hass, "sensor.gouzi_poids").attributes["text"] == "3,45 kg"
    assert not _state(hass, "sensor.gouzi_temperature").attributes["fever"]
    await act("enregistrer", type="temperature", value=38)
    state = _state(hass, "sensor.gouzi_temperature")
    # Deux mesures à la même heure : la dernière saisie l'emporte.
    assert (state.state, state.attributes["fever"]) == ("38.0", True)
    assert state.attributes["summary"] == "38 °C, fièvre"
    # Une mesure ancienne, ajoutée après coup, ne remplace pas la plus récente.
    await act(
        "enregistrer_apres_coup",
        type="weight",
        value=3.2,
        started_at="2026-01-10 09:00",
    )
    assert _state(hass, "sensor.gouzi_poids").state == "3.45"
    await refused("out_of_range", act("enregistrer", type="weight", value=3450))


async def test_cord(hass: HomeAssistant, act: Act) -> None:
    """« Cordon tombé » retire le bouton, et supprimer la saisie le ramène."""
    await act("enregistrer", type="cord", subtype="cord_care")
    assert _state(hass, "binary_sensor.gouzi_cordon").state == "on"
    fallen = await act("enregistrer", type="cord", subtype="cord_fallen")
    cord = _state(hass, "binary_sensor.gouzi_cordon")
    assert (cord.state, cord.attributes["entry_id"]) == ("off", fallen["entry_id"])
    await act("supprimer", entry_id=fallen["entry_id"])
    cord = _state(hass, "binary_sensor.gouzi_cordon")
    assert (cord.state, cord.attributes["title"]) == ("on", "Cord care")


async def test_tummy_time(
    hass: HomeAssistant, act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Le tummy time a son chrono, et ne termine pas la tétée."""
    await act("demarrer", type="breastfeeding")
    await act("demarrer", type="tummy_time")
    assert len(live.running("baby")) == 2
    freezer.tick(300)
    await act("terminer", type="tummy_time")
    tummy = _state(hass, "binary_sensor.gouzi_tummy_time")
    assert (tummy.state, tummy.attributes["today"]) == ("off", 5)
    assert tummy.attributes["summary"] == "5 min"


async def test_tummy_time_ends_sleep(
    hass: HomeAssistant, act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Un tummy time termine le dodo. « Annuler » rétablit les deux."""
    await act("demarrer", type="sleep")
    freezer.tick(3600)
    await act("demarrer", type="tummy_time")
    [tummy] = live.running("baby")
    assert tummy.type == "tummy_time"
    slept = live.latest("baby", "sleep")
    assert slept is not None and slept.ended_at == tummy.started_at
    await act("annuler")
    [sleep] = live.running("baby")
    assert (sleep.type, sleep.id) == ("sleep", slept.id)

    await hass.services.async_call(
        "switch",
        "turn_off",
        {"entity_id": "switch.gouzi_tummy_time_termine_dodo"},
        blocking=True,
        context=Context(user_id="dad"),
    )
    freezer.tick(60)
    await act("demarrer", type="tummy_time")
    assert len(live.running("baby")) == 2


async def test_sleep_ends_other_timers(
    act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Un dodo termine tout autre chrono. « Annuler » les rétablit."""
    await act("demarrer", type="breastfeeding", side="left")
    await act("demarrer", type="tummy_time")
    freezer.tick(600)
    await act("demarrer", type="sleep")
    [sleep] = live.running("baby")
    assert sleep.type == "sleep"
    feeding, tummy = (
        live.latest("baby", kind) for kind in ("breastfeeding", "tummy_time")
    )
    assert feeding is not None and tummy is not None
    assert (feeding.ended_at, feeding.left_seconds) == (sleep.started_at, 600)
    assert tummy.ended_at == sleep.started_at
    await act("annuler")
    running = {entry.type for entry in live.running("baby")}
    assert running == {"breastfeeding", "tummy_time"}


async def test_sleep_after_a_paused_feeding(
    act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Une tétée en pause s'arrête au début de la pause, pas au dodo."""
    await act("demarrer", type="breastfeeding", side="left")
    freezer.tick(300)
    await act("pause", type="breastfeeding")
    freezer.tick(900)
    await act("demarrer", type="sleep")
    feeding = live.latest("baby", "breastfeeding")
    assert feeding is not None and feeding.ended_at is not None
    assert (feeding.ended_at - feeding.started_at).total_seconds() == 300


async def test_timer_started_late(
    act: Act, live: GouziStore, freezer: FrozenDateTimeFactory
) -> None:
    """Chaque appui recule le début de 5 minutes, et la fin du dodo avec."""
    await act("demarrer", type="sleep")
    freezer.tick(3600)
    await act("demarrer", type="breastfeeding", side="left")
    begun = NOW + timedelta(hours=1)
    freezer.tick(60)
    # Comme les autres boutons du chrono, tout le monde peut s'en servir.
    await act("avancer_debut", "nanny", type="breastfeeding")
    await act("avancer_debut", type="breastfeeding")
    feeding, slept = (live.latest("baby", kind) for kind in ("breastfeeding", "sleep"))
    assert feeding is not None and slept is not None
    assert feeding.started_at == begun - timedelta(minutes=10)
    assert slept.ended_at == feeding.started_at
    await act("annuler")
    feeding, slept = (live.latest("baby", kind) for kind in ("breastfeeding", "sleep"))
    assert feeding is not None and slept is not None
    assert feeding.started_at == slept.ended_at == begun - timedelta(minutes=5)

    freezer.tick(240)
    await act("terminer", type="breastfeeding")
    feeding = live.latest("baby", "breastfeeding")
    assert feeding is not None and feeding.left_seconds == 600
    await refused("no_timer_running", act("avancer_debut", type="breastfeeding"))
    # Pas plus tôt que la fin de la tétée d'avant.
    freezer.tick(120)
    await act("demarrer", type="breastfeeding")
    await refused("overlap", act("avancer_debut", type="breastfeeding"))


async def test_notes(hass: HomeAssistant, act: Act, live: GouziStore) -> None:
    """Deux notes de suite sont gardées, et une note vide est refusée."""
    await act("enregistrer", type="note", note="Premier sourire", starred=True)
    await act("enregistrer", type="note", note="Autre chose")
    assert len(everything(live)) == 2
    entries = _state(hass, "sensor.gouzi_journal").attributes["entries"]
    assert {row["title"] for row in entries} == {"⭐ Note", "Note"}
    await refused("note_required", act("enregistrer", type="note"))


async def test_relay(
    hass: HomeAssistant, act: Act, freezer: FrozenDateTimeFactory
) -> None:
    """Chacun voit ce que les autres ont noté depuis sa dernière saisie."""
    names = {"dad": "Papa test", "mum": "Maman test"}
    for user_id, name in names.items():
        user = await hass.auth.async_get_user(user_id)
        assert user is not None
        user.name = name

    def relay() -> dict[str, Any]:
        shown: dict[str, Any] = _state(hass, "sensor.gouzi_journal").attributes["relay"]
        return shown

    await act("enregistrer", "mum", type="vitamin_d")
    freezer.tick(60)
    await act("enregistrer", type="diaper", subtype="pee")
    freezer.tick(60)
    await act("enregistrer", type="diaper", subtype="pee")
    freezer.tick(60)
    await act("enregistrer", None, type="bath", source="button")
    assert relay()["Maman test"] == {"count": 3, "text": "Pee × 2, Bath"}
    # Il a noté après la vitamine D : il ne lui reste que le bouton à lire.
    assert relay()["Papa test"] == {"count": 1, "text": "Bath"}

    freezer.tick(60)
    await act("enregistrer", "mum", type="note", note="Vu")
    assert "Maman test" not in relay()
    freezer.tick(timedelta(hours=25))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert relay() == {}


async def test_calendars_by_part(
    hass: HomeAssistant, act: Act, gouzi: MockConfigEntry
) -> None:
    """Chaque partie du journal a son calendrier, donc sa couleur."""
    await act("enregistrer", type="bottle", value=60)
    await act("enregistrer", type="diaper", subtype="pee")
    await act("enregistrer", type="bath")
    await act("demarrer", type="sleep")
    found = {}
    for name in ("journal", "repas", "couches", "sommeil", "suivi"):
        entity_id = f"calendar.gouzi_{name}"
        response = await hass.services.async_call(
            "calendar",
            "get_events",
            {
                "entity_id": entity_id,
                "start_date_time": NOW - timedelta(days=1),
                "end_date_time": NOW + timedelta(days=1),
            },
            blocking=True,
            return_response=True,
        )
        assert response is not None
        events = response[entity_id]["events"]  # type: ignore[index,call-overload]
        found[name] = {event["summary"] for event in events}
    assert found.pop("journal") == {"Bottle", "Pee", "Bath", "Nap"}
    assert found == {
        "repas": {"Bottle"},
        "couches": {"Pee"},
        "sommeil": {"Nap"},
        "suivi": {"Bath"},
    }
    assert _state(hass, "calendar.gouzi_sommeil").state == "on"
    assert _state(hass, "calendar.gouzi_repas").state == "off"


@pytest.mark.parametrize(
    ("now", "start", "end", "hours"),
    [
        # Au milieu de la nuit, on montre encore la précédente.
        ("2026-01-15 03:00", "2026-01-13 19:00", "2026-01-14 07:00", 12),
        ("2026-01-15 07:00", "2026-01-14 19:00", "2026-01-15 07:00", 12),
        ("2026-01-15 22:00", "2026-01-14 19:00", "2026-01-15 07:00", 12),
        # Changements d'heure.
        ("2026-03-29 09:00", "2026-03-28 19:00", "2026-03-29 07:00", 11),
        ("2026-10-25 09:00", "2026-10-24 19:00", "2026-10-25 07:00", 13),
    ],
)
def test_last_night(now: str, start: str, end: str, hours: int) -> None:
    """La dernière nuit finie, changements d'heure compris."""

    def local(text: str) -> datetime:
        return datetime.fromisoformat(text).replace(tzinfo=PARIS)

    limits = last_night(local(now), time(19), time(7), PARIS)
    assert limits == (local(start), local(end))
    assert limits[1] - limits[0] == timedelta(hours=hours)


def test_night_after_midnight() -> None:
    """Une plage de nuit peut commencer après minuit."""
    start, end = last_night(NOW, time(1), time(8), PARIS)
    assert start.astimezone(PARIS).date() == date(2026, 1, 15)
    assert end - start == timedelta(hours=7)


def test_night_figures() -> None:
    """Le résumé compte les repas, les couches, les sommeils et les réveils."""
    dusk = datetime(2026, 1, 14, 18, tzinfo=UTC)
    dawn = datetime(2026, 1, 15, 6, tzinfo=UTC)

    def slept(start: float, end: float, kind: str = "night") -> Any:
        return make_entry(
            "sleep",
            subtype=kind,
            started_at=dusk + timedelta(hours=start),
            ended_at=dusk + timedelta(hours=end),
        )

    night = night_figures(
        [
            # La sieste du soir n'est pas la nuit.
            slept(-1, 0.5, "nap"),
            slept(1, 4),
            slept(4.5, 9),
            # Une grasse matinée compte en entier.
            slept(9.5, 13),
            make_entry("bottle", started_at=dusk + timedelta(hours=4)),
            make_entry("bottle", started_at=dusk - timedelta(hours=1)),
            make_entry(started_at=dusk + timedelta(hours=9)),
        ],
        dusk,
        dawn,
        NOW,
    )
    assert (night.sleep_seconds, night.longest_seconds) == (11 * 3600, 4.5 * 3600)
    assert (night.wakings, night.noted.bottles, night.noted.diapers) == (2, 1, 1)
    assert not night.is_empty
    assert night_figures([], dusk, dawn, NOW).is_empty


async def test_solid_food(
    hass: HomeAssistant, live: GouziStore, act: Act, events: list[Event]
) -> None:
    """Un repas solide compte comme repas. L'aliment reste hors des événements."""
    assert _state(hass, "switch.gouzi_diversification").state == "off"
    entry_id = (await act("enregistrer", "nanny", type="solid"))["entry_id"]
    details = {"food": "Carotte test", "first_taste": True, "reaction": True}
    await act("modifier", "nanny", entry_id=entry_id, details=details)
    assert live.get(entry_id).details == details

    meals = _state(hass, "sensor.gouzi_repas_jour")
    assert (meals.state, meals.attributes["solids"]) == ("1", 1)
    last = _state(hass, "sensor.gouzi_dernier_repas")
    assert last.attributes["entry_id"] == entry_id
    assert "Carotte test" in last.attributes["summary"]
    assert [event.data["action"] for event in events] == ["created", "updated"]
    assert "Carotte" not in str([event.data for event in events])


async def test_night_shown_until_noon(
    hass: HomeAssistant, act: Act, freezer: FrozenDateTimeFactory
) -> None:
    """Le résumé s'affiche de la fin de la nuit à midi, et suit les réglages."""
    entity_id = "sensor.gouzi_resume_nuit"
    seen = []
    for moment in ("05:59", "06:00", "10:59", "11:00"):
        freezer.move_to(f"2026-01-16 {moment}:00+00:00")
        await act("enregistrer", type="diaper", subtype="pee")
        seen.append(_state(hass, entity_id).attributes["morning"])
    assert seen == [False, True, True, False]
    assert _state(hass, entity_id).attributes["diapers"] == 1

    await hass.services.async_call(
        "time",
        "set_value",
        {"entity_id": "time.gouzi_nuit_fin", "time": "06:30:00"},
        blocking=True,
        context=Context(user_id="dad"),
    )
    assert _state(hass, entity_id).attributes["diapers"] == 0


async def test_export_of_care(hass: HomeAssistant, act: Act) -> None:
    """L'export garde le nom, la dose, l'unité et l'étoile."""
    details = {"name": "=Sirop", "dose": "1 dose"}
    await act("enregistrer", type="medicine", details=details)
    await act("enregistrer", type="weight", value=3.45)
    await act("enregistrer", type="note", note="Sourire", starred=True)
    files = (await act("exporter"))["files"]
    texts = [
        await hass.async_add_executor_job(
            Path(hass.config.path(name)).read_text, "utf-8"
        )
        for name in files
    ]
    assert json.loads(texts[0])["entries"][0]["details"] == details
    assert "'=Sirop, 1 dose" in texts[1]
    assert ";3.45;kg;" in texts[1]
    assert "⭐" in texts[1]
