"""Capteurs oui/non : dodo, vitamine D, cordon, tummy time, annulation."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, override

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import GouziEntity
from .runtime import Gouzi, GouziConfigEntry


@dataclass(frozen=True, kw_only=True)
class GouziBinarySensorDescription(BinarySensorEntityDescription):
    """Comment calculer un capteur oui/non."""

    object_id: str
    value: Callable[[Gouzi], bool]
    attributes: Callable[[Gouzi], dict[str, Any]]


def _sleep_attributes(gouzi: Gouzi) -> dict[str, Any]:
    """Dire depuis quand bébé dort, ou depuis quand il est réveillé."""
    sleep = gouzi.data.sleep
    since = (sleep.ended_at or sleep.started_at).isoformat() if sleep else None
    return gouzi.row(sleep) | {"since": since}


SENSORS = (
    GouziBinarySensorDescription(
        key="asleep",
        translation_key="asleep",
        object_id="dort",
        value=lambda gouzi: bool(gouzi.data.sleep and gouzi.data.sleep.is_running),
        attributes=_sleep_attributes,
    ),
    GouziBinarySensorDescription(
        key="vitamin_d",
        translation_key="vitamin_d",
        object_id="vitamine_d",
        value=lambda gouzi: gouzi.data.vitamin_today,
        attributes=lambda gouzi: gouzi.row(gouzi.data.last_vitamin),
    ),
    GouziBinarySensorDescription(
        key="cord",
        translation_key="cord",
        object_id="cordon",
        # Éteint quand le cordon est tombé, avec la saisie qui le dit.
        value=lambda gouzi: gouzi.data.cord_fallen is None,
        attributes=lambda gouzi: gouzi.row(
            gouzi.data.cord_fallen or gouzi.data.last_cord
        ),
    ),
    GouziBinarySensorDescription(
        key="tummy_time",
        translation_key="tummy_time",
        object_id="tummy_time",
        value=lambda gouzi: bool(gouzi.data.tummy and gouzi.data.tummy.is_running),
        attributes=lambda gouzi: (
            gouzi.row(gouzi.data.tummy)
            | {"today": round(gouzi.data.today.tummy_seconds / 60)}
        ),
    ),
    GouziBinarySensorDescription(
        key="can_undo",
        translation_key="can_undo",
        object_id="annulation_possible",
        value=lambda gouzi: bool(gouzi.undoable),
        # Bubble Card connaît la personne par le nom de son compte.
        attributes=lambda gouzi: {
            "taps": {
                gouzi.display.users.get(user_id, user_id): {
                    "tap_id": undoable.tap_id,
                    "entry_id": undoable.entry_id,
                    "label": undoable.label,
                }
                for user_id, undoable in gouzi.undoable.items()
            }
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GouziConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajouter les capteurs oui/non."""
    async_add_entities(
        GouziBinarySensor(entry.runtime_data, description) for description in SENSORS
    )


class GouziBinarySensor(GouziEntity, BinarySensorEntity):
    """Un capteur oui/non de Gouzi."""

    entity_description: GouziBinarySensorDescription
    # Prénoms et textes : visibles sur le dashboard, absents de l'historique.
    _unrecorded_attributes = frozenset({"author", "summary", "title", "taps"})

    def __init__(self, gouzi: Gouzi, description: GouziBinarySensorDescription) -> None:
        """Préparer le capteur."""
        super().__init__(gouzi, "binary_sensor", description, description.object_id)

    @property
    @override
    def is_on(self) -> bool:
        """Donner la valeur."""
        return self.entity_description.value(self.coordinator)

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Donner les détails."""
        return self.entity_description.attributes(self.coordinator)
