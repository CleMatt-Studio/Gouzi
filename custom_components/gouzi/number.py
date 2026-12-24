"""Les quatre quantités de biberon."""

from typing import override

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import GouziSetting
from .runtime import Gouzi, GouziConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GouziConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajouter les quantités."""
    async_add_entities(
        GouziBottle(entry.runtime_data, position) for position in range(1, 5)
    )


class GouziBottle(GouziSetting, NumberEntity):
    """Une quantité proposée en un appui."""

    def __init__(self, gouzi: Gouzi, position: int) -> None:
        """Préparer la quantité."""
        key = f"bottle_{position}"
        description = NumberEntityDescription(
            key=key,
            translation_key=key,
            device_class=NumberDeviceClass.VOLUME,
            native_unit_of_measurement=UnitOfVolume.MILLILITERS,
            native_min_value=5,
            native_max_value=500,
            native_step=5,
            mode=NumberMode.BOX,
        )
        super().__init__(gouzi, "number", description, f"biberon_{position}")

    @property
    @override
    def native_value(self) -> float:
        """Lire la quantité."""
        return float(self.setting)

    @override
    async def async_set_native_value(self, value: float) -> None:
        """Changer la quantité."""
        await self.async_change(value)
