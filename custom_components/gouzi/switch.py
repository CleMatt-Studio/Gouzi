"""Interrupteurs : données et vues affichées, ce qui termine un dodo."""

from typing import Any, override

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import GouziSetting
from .runtime import Gouzi, GouziConfigEntry

# Réglage, puis fin de l'identifiant de l'entité.
SWITCHES = {
    "feeding_ends_sleep": "tetee_termine_dodo",
    "tummy_ends_sleep": "tummy_time_termine_dodo",
    "show_breastfeeding": "afficher_tetee",
    "show_bottle": "afficher_biberon",
    "show_diaper": "afficher_couches",
    "show_sleep": "afficher_sommeil",
    "show_vitamin_d": "afficher_vitamine_d",
    "show_bath": "afficher_bain",
    "show_tummy_time": "afficher_tummy_time",
    "show_medicine": "afficher_medicaments",
    "show_measure": "afficher_mesures",
    "show_note": "afficher_notes",
    "show_visit": "afficher_visites",
    "show_care": "afficher_soins",
    "show_journal": "afficher_journal",
    "show_summary": "afficher_synthese",
    "show_relay": "afficher_relais",
    "show_night": "afficher_resume_nuit",
    "show_solid": "diversification",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GouziConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajouter les interrupteurs."""
    async_add_entities(
        GouziSwitch(entry.runtime_data, key, object_id)
        for key, object_id in SWITCHES.items()
    )


class GouziSwitch(GouziSetting, SwitchEntity):
    """Un réglage oui/non."""

    def __init__(self, gouzi: Gouzi, key: str, object_id: str) -> None:
        """Préparer l'interrupteur."""
        description = SwitchEntityDescription(key=key, translation_key=key)
        super().__init__(gouzi, "switch", description, object_id)

    @property
    @override
    def is_on(self) -> bool:
        """Lire le réglage."""
        return bool(self.setting)

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Activer."""
        await self.async_change(True)

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Désactiver."""
        await self.async_change(False)
