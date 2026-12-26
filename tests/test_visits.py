"""Tests des visites, des questions, des médecins favoris et des courbes privées."""

import json
from pathlib import Path
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory

from homeassistant.core import Event, HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.gouzi.curves import FILES, read_curves
from custom_components.gouzi.store import GouziStore

from .conftest import Act, everything, refused
from .test_card import Read, read

__all__ = ["read"]

VISIT = {"type": "visit", "details": {"function": "Pédiatre", "name": "Dr Test"}}


def _state(hass: HomeAssistant, entity_id: str) -> Any:
    state = hass.states.get(entity_id)
    assert state is not None
    return state


async def test_only_visits_are_planned(act: Act, live: GouziStore) -> None:
    """Une visite se note à l'avance, le reste non."""
    tomorrow = "2026-01-16 10:30"
    past = "enregistrer_apres_coup"
    entry_id = (await act(past, **VISIT, started_at=tomorrow))["entry_id"]
    await act("modifier", entry_id=entry_id, started_at="2026-01-20 09:00")
    await refused("in_future", act(past, type="bath", started_at=tomorrow))
    # Une faute de frappe dans l'année.
    await refused("in_future", act(past, **VISIT, started_at="2062-01-16 10:30"))
    await refused(
        "function_required",
        act(past, type="visit", details={"name": "Dr Test"}, started_at=tomorrow),
    )
    assert len(everything(live)) == 1


async def test_next_visit(
    hass: HomeAssistant,
    act: Act,
    freezer: FrozenDateTimeFactory,
    events: list[Event],
) -> None:
    """La prochaine visite a son capteur, et ne passe pas pour la dernière saisie."""
    await act("enregistrer", type="bath")
    for moment in ("2026-01-20 10:00", "2026-01-16 10:30", "2026-01-10 08:00"):
        await act("enregistrer_apres_coup", **VISIT, started_at=moment)
    entity_id = "sensor.gouzi_prochaine_visite"
    assert _state(hass, entity_id).state == "2026-01-16T09:30:00+00:00"
    assert "Dr Test" in _state(hass, entity_id).attributes["summary"]
    assert _state(hass, "sensor.gouzi_journal").state == "bath"
    assert len(_state(hass, "sensor.gouzi_journal").attributes["entries"]) == 2
    # Ni la fonction ni le nom ne vont dans l'historique de HA.
    assert all(event.data["details"] == {} for event in events)

    # Le soir même, elle est encore là. Le lendemain, on passe à la suivante.
    freezer.move_to("2026-01-16 20:00:00+00:00")
    await act("enregistrer", type="bath")
    assert _state(hass, entity_id).state == "2026-01-16T09:30:00+00:00"
    freezer.move_to("2026-01-17 08:00:00+00:00")
    await act("enregistrer", type="bath")
    assert _state(hass, entity_id).state == "2026-01-20T09:00:00+00:00"


async def test_a_visit_alone_is_not_a_noted_day(hass: HomeAssistant, act: Act) -> None:
    """Un jour où l'on n'a noté qu'une visite ne fausse pas les moyennes."""
    await act(
        "enregistrer_apres_coup",
        type="diaper",
        subtype="pee",
        started_at="2026-01-12 10:00",
    )
    await act("enregistrer_apres_coup", **VISIT, started_at="2026-01-13 10:00")
    assert _state(hass, "sensor.gouzi_couches_jour").attributes["week_days"] == 1


async def test_favorite_doctors(act: Act, hass: HomeAssistant, read: Read) -> None:
    """Six médecins au plus, choisis par les parents."""
    doctors = [{"function": "Pédiatre", "name": "Dr Test"}, {"function": "Sage-femme"}]
    call = hass.services.async_call
    await call("gouzi", "medecins_favoris", {"favorites": doctors}, blocking=True)
    assert (await read("visits", "nanny"))["result"]["doctors"] == doctors
    with pytest.raises(Exception, match="length of value"):
        await call(
            "gouzi",
            "medecins_favoris",
            {"favorites": [{"function": "Un"}] * 7},
            blocking=True,
        )


async def test_what_the_summary_will_say(act: Act, read: Read) -> None:
    """La carte compte les questions depuis la visite d'avant."""
    past = "enregistrer_apres_coup"
    question = {"type": "note", "note": "Une question ?", "details": {"question": True}}
    await act(past, **question, started_at="2026-01-02 10:00")
    await act(past, **VISIT, started_at="2026-01-05 10:00")
    await act(past, **question, started_at="2026-01-08 10:00")
    await act(past, type="note", note="Rien", started_at="2026-01-08 11:00")
    coming = (await act(past, **VISIT, started_at="2026-01-20 10:00"))["entry_id"]

    answer = (await read("visits", entry_id=coming))["result"]
    assert [row["entry_id"] for row in answer["coming"]] == [coming]
    assert answer["previous"] == "2026-01-05T09:00:00+00:00"
    assert (answer["questions"], answer["can_prepare"]) == (1, True)
    assert (await read("visits"))["result"]["questions"] == 1
    assert not (await read("visits", "nanny"))["result"]["can_prepare"]


CURVES = {
    # Valeurs inventées : les vraies courbes ne vont jamais dans ce dépôt.
    "ages_mois": [1, 2, 3],
    "poids_kg": {"3": [1, 2, 3], "50": [2, 3, 4], "97": [3, 4, 5]},
    "taille_cm": {"-2": [1, 2, 3], "M": [2, 3, 4], "+2": [3, 4]},
}


def test_private_curves(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """Sans fichier, sans sexe ou avec un fichier abîmé, aucun repère."""
    assert read_curves(tmp_path, "girl", "weight") is None
    path = tmp_path / FILES["girl"]
    path.write_text(json.dumps(CURVES), "utf-8")
    found = read_curves(tmp_path, "girl", "weight")
    assert found is not None
    assert found["ages"] == [1, 2, 3]
    assert [line["key"] for line in found["lines"]] == ["3", "50", "97"]
    assert read_curves(tmp_path, None, "weight") is None
    assert read_curves(tmp_path, "boy", "weight") is None
    # Une valeur manque, et une mesure entière.
    assert read_curves(tmp_path, "girl", "height") is None
    assert "taille_cm" in caplog.text
    assert read_curves(tmp_path, "girl", "head") is None
    path.write_text("{", "utf-8")
    assert read_curves(tmp_path, "girl", "weight") is None


async def test_curve(
    hass: HomeAssistant, gouzi: MockConfigEntry, act: Act, read: Read
) -> None:
    """La carte lit les pesées, et les repères du bon sexe."""
    identity = {"birth_date": "2026-01-01", "sex": "girl"}
    await hass.services.async_call("gouzi", "identite", identity, blocking=True)
    assert (await read("identity"))["result"]["sex"] == "girl"
    path = Path(hass.config.path(FILES["girl"]))
    await hass.async_add_executor_job(path.write_text, json.dumps(CURVES), "utf-8")
    await act("enregistrer", type="weight", value=3.4)
    curve = (await read("curve", kind="weight"))["result"]
    assert curve["points"] == [{"day": "2026-01-15", "value": 3.4}]
    assert len(curve["reference"]["lines"]) == 3
    # Changer le nom n'efface pas le reste.
    name = {"baby_name": "Autre nom"}
    await hass.services.async_call("gouzi", "identite", name, blocking=True)
    assert (await read("identity"))["result"]["sex"] == "girl"
    assert gouzi.runtime_data.store.babies()[0].sex == "girl"


async def test_durations_to_check(
    hass: HomeAssistant, act: Act, live: GouziStore, read: Read
) -> None:
    """Une durée douteuse reste signalée les jours suivants, jusqu'à sa correction."""

    def count() -> int:
        found: int = _state(hass, "sensor.gouzi_journal").attributes["to_check"]
        return found

    past = "enregistrer_apres_coup"
    assert (count(), (await read("checks"))["result"]) == (0, [])
    nap = {"type": "sleep"}
    old = {"started_at": "2026-01-03 08:00", "ended_at": "2026-01-03 23:00"}
    new = {"started_at": "2026-01-14 08:00", "ended_at": "2026-01-14 22:30"}
    fine = {"started_at": "2026-01-14 23:00", "ended_at": "2026-01-14 23:20"}
    first = (await act(past, **nap, **old))["entry_id"]
    second = (await act(past, **nap, **new))["entry_id"]
    await act(past, **nap, **fine)
    rows = (await read("checks", "nanny"))["result"]
    assert [row["entry_id"] for row in rows] == [second, first]
    assert not rows[0]["can_edit"]
    assert count() == 2

    await act("modifier", entry_id=first, ended_at="2026-01-03 08:20")
    await act("modifier", entry_id=second, details={"checked": True})
    assert (count(), (await read("checks"))["result"]) == (0, [])
    # Dans la corbeille, il n'y a plus rien à vérifier.
    other = {"started_at": "2026-01-06 08:00", "ended_at": "2026-01-06 23:00"}
    third = (await act(past, **nap, **other))["entry_id"]
    assert count() == 1
    await act("supprimer", entry_id=third)
    assert (count(), (await read("checks"))["result"]) == (0, [])
