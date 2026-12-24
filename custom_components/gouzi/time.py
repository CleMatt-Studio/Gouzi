"""Début et fin de la nuit."""

from datetime import time
from typing import cast, override

from homeassistant.components.time import TimeEntity, TimeEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import GouziSetting
from .runtime import Gouzi, GouziConfigEntry

# Réglage, puis fin de l'identifiant de l'entité.
TIMES = {"night_start": "nuit_debut", "night_end": "nuit_fin"}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GouziConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajouter les deux heures."""
    async_add_entities(
        GouziTime(entry.runtime_data, key, object_id)
        for key, object_id in TIMES.items()
    )


class GouziTime(GouziSetting, TimeEntity):
    """Une limite de la nuit."""

    def __init__(self, gouzi: Gouzi, key: str, object_id: str) -> None:
        """Préparer l'heure."""
        description = TimeEntityDescription(key=key, translation_key=key)
        super().__init__(gouzi, "time", description, object_id)

    @property
    @override
    def native_value(self) -> time:
        """Lire l'heure."""
        return cast(time, self.setting)

    @override
    async def async_set_value(self, value: time) -> None:
        """Changer l'heure."""
        await self.async_change(value)
