"""Base commune des entités de Gouzi."""

from typing import Any, override

from homeassistant.const import EntityCategory
from homeassistant.core import Context
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .runtime import Gouzi

_ASSISTANTS = ("cloud.alexa", "cloud.google_assistant", "conversation")


class GouziEntity(CoordinatorEntity[Gouzi]):
    """Une entité de l'appareil « Gouzi »."""

    _attr_has_entity_name = True

    def __init__(
        self, gouzi: Gouzi, domain: str, description: EntityDescription, object_id: str
    ) -> None:
        """Donner à l'entité son identifiant définitif, quelle que soit la langue."""
        super().__init__(gouzi)
        self.entity_description = description
        self.entity_id = f"{domain}.gouzi_{object_id}"
        self._attr_unique_id = f"{gouzi.baby.id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, gouzi.baby.id)},
            name="Gouzi",
            entry_type=DeviceEntryType.SERVICE,
        )

    @override
    def get_initial_entity_options(self) -> dict[str, dict[str, Any]] | None:
        """Ne pas exposer l'entité aux assistants, sauf si quelqu'un le demande."""
        return dict.fromkeys(_ASSISTANTS, {"should_expose": False})


class GouziSetting(GouziEntity):
    """Un réglage. Gouzi vérifie que la personne a le droit de le changer."""

    def __init__(
        self, gouzi: Gouzi, domain: str, description: EntityDescription, object_id: str
    ) -> None:
        """Ranger l'entité avec les réglages."""
        super().__init__(gouzi, domain, description, object_id)
        self._attr_entity_category = EntityCategory.CONFIG

    @property
    def setting(self) -> Any:
        """Lire le réglage, qui porte le nom de la clé de l'entité."""
        return getattr(self.coordinator.settings, self.entity_description.key)

    async def async_change(self, value: Any) -> None:
        """Changer le réglage au nom de la personne qui a appuyé."""
        await self.coordinator.async_change_settings(
            self._context or Context(), **{self.entity_description.key: value}
        )
