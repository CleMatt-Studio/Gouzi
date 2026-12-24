"""Tests des réglages et de leurs droits."""

from typing import Any

import pytest

from homeassistant.core import Context, HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.gouzi.store import GouziStore

from .conftest import Act, refused


async def _set(
    hass: HomeAssistant, user: str | None, action: str, entity_id: str, **data: Any
) -> None:
    """Changer un réglage au nom d'une personne."""
    domain = entity_id.split(".")[0]
    await hass.services.async_call(
        domain,
        action,
        {"entity_id": entity_id, **data},
        blocking=True,
        context=Context(user_id=user),
    )


def _value(hass: HomeAssistant, entity_id: str) -> str:
    """Lire l'état d'une entité."""
    state = hass.states.get(entity_id)
    assert state is not None
    return state.state


async def test_defaults(hass: HomeAssistant, gouzi: MockConfigEntry) -> None:
    """Gouzi démarre avec les valeurs de la spécification."""
    amounts = [_value(hass, f"number.gouzi_biberon_{i}") for i in range(1, 5)]
    assert amounts == ["60.0", "90.0", "120.0", "150.0"]
    assert _value(hass, "time.gouzi_nuit_debut") == "19:00:00"
    assert _value(hass, "time.gouzi_nuit_fin") == "07:00:00"
    assert _value(hass, "switch.gouzi_tetee_termine_dodo") == "on"


async def test_changes_survive_restart(
    hass: HomeAssistant, act: Act, gouzi: MockConfigEntry
) -> None:
    """Un parent change un réglage, qui s'applique et survit au redémarrage."""
    await _set(hass, "mum", "set_value", "number.gouzi_biberon_2", value=105)
    await _set(hass, "dad", "set_value", "time.gouzi_nuit_debut", time="12:30:00")
    await _set(hass, "dad", "turn_off", "switch.gouzi_tetee_termine_dodo")
    await _set(hass, "dad", "turn_off", "switch.gouzi_afficher_biberon")
    await _set(hass, "dad", "turn_on", "switch.gouzi_afficher_biberon")

    await hass.config_entries.async_reload(gouzi.entry_id)
    await hass.async_block_till_done()
    assert _value(hass, "number.gouzi_biberon_2") == "105.0"
    assert _value(hass, "time.gouzi_nuit_debut") == "12:30:00"
    assert _value(hass, "switch.gouzi_afficher_biberon") == "on"

    store: GouziStore = gouzi.runtime_data.store
    bottle = await act("enregistrer", "nanny", type="bottle", preset=2)
    assert store.get(bottle["entry_id"]).value == 105
    sleep = await act("demarrer", type="sleep")
    assert store.get(sleep["entry_id"]).subtype == "night"
    await act("demarrer", type="breastfeeding")
    assert len(store.running("baby")) == 2


async def test_nanny_cannot_change_settings(
    hass: HomeAssistant, act: Act, gouzi: MockConfigEntry
) -> None:
    """La tierce personne ne change aucun réglage, même sans passer par la vue."""
    number = "number.gouzi_biberon_1"
    await refused("parents_only", _set(hass, "nanny", "set_value", number, value=200))
    switch = "switch.gouzi_afficher_journal"
    await refused("parents_only", _set(hass, "nanny", "turn_off", switch))
    call = hass.services.async_call(
        "gouzi",
        "identite",
        {"mum_user": "nanny"},
        blocking=True,
        context=Context(user_id="nanny"),
    )
    await refused("parents_only", call)
    assert _value(hass, number) == "60.0"
    # Une automatisation, écrite par un administrateur, le peut.
    await _set(hass, None, "set_value", number, value=70)
    await _set(hass, "admin", "set_value", number, value=75)
    assert _value(hass, number) == "75.0"


async def _identity(hass: HomeAssistant, **data: Any) -> None:
    """Changer le bébé ou les parents."""
    await hass.services.async_call(
        "gouzi", "identite", data, blocking=True, context=Context(user_id="dad")
    )


async def test_identity(hass: HomeAssistant, gouzi: MockConfigEntry) -> None:
    """Le nom, la naissance et les parents changent, et les droits suivent."""
    await _identity(hass, baby_name=" Surnom test ", birth_date="2026-01-13")
    age = hass.states.get("sensor.gouzi_age")
    assert age is not None
    assert (age.state, age.attributes["baby_name"]) == ("2", "Surnom test")

    await _identity(hass, mum_user="nanny", birth_date=None)
    await _set(hass, "nanny", "turn_off", "switch.gouzi_afficher_journal")
    switch = "switch.gouzi_afficher_journal"
    await refused("parents_only", _set(hass, "mum", "turn_on", switch))

    await hass.config_entries.async_reload(gouzi.entry_id)
    await hass.async_block_till_done()
    assert gouzi.runtime_data.baby.name == "Surnom test"
    assert gouzi.runtime_data.baby.birth_date is None
    assert gouzi.runtime_data.settings.mum_user == "nanny"


@pytest.mark.parametrize(
    ("data", "key"),
    [
        ({"mum_user": "nobody"}, "unknown_user"),
        ({"mum_user": "dad"}, "same_person"),
        ({"birth_date": "2026-02-01"}, "in_future"),
    ],
)
async def test_invalid_identity(
    hass: HomeAssistant, gouzi: MockConfigEntry, data: dict[str, str], key: str
) -> None:
    """Une identité impossible est refusée sans rien changer."""
    before = (gouzi.runtime_data.baby, gouzi.runtime_data.settings)
    await refused(key, _identity(hass, baby_name="Autre", **data))
    assert (gouzi.runtime_data.baby, gouzi.runtime_data.settings) == before
