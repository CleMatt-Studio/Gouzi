"""Journal complet dans un calendrier en lecture seule.

HA ne dit pas à une intégration qui modifie un événement : les corrections
passent donc par les actions de Gouzi, qui contrôlent les droits.
"""

from dataclasses import replace
from datetime import datetime, timedelta
from typing import override

from homeassistant.components.calendar import (
    CalendarEntity,
    CalendarEntityDescription,
    CalendarEvent,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .catalog import CATALOG
from .entity import GouziEntity
from .models import Entry
from .runtime import Gouzi, GouziConfigEntry

# Une couche n'a pas de durée, mais un événement doit en avoir une.
_SHORTEST = timedelta(minutes=1)
# HA donne une couleur par calendrier : il en faut un par partie du journal.
GROUPS = {
    "repas": "meals",
    "couches": "diapers",
    "sommeil": "sleep",
    "suivi": "care",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GouziConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajouter le calendrier."""
    gouzi = entry.runtime_data
    async_add_entities(
        [
            GouziCalendar(gouzi, "journal"),
            *(GouziCalendar(gouzi, *names) for names in GROUPS.items()),
        ]
    )


class GouziCalendar(GouziEntity, CalendarEntity):
    """Toutes les saisies, sans limite de temps."""

    def __init__(self, gouzi: Gouzi, object_id: str, group: str | None = None) -> None:
        """Préparer le calendrier, complet ou limité à une partie du journal."""
        description = CalendarEntityDescription(
            key=f"calendar_{group}" if group else "calendar",
            translation_key=group or "journal",
            # Ils ne servent qu'aux couleurs du dashboard.
            entity_registry_visible_default=group is None,
        )
        super().__init__(gouzi, "calendar", description, object_id)
        self._group = group

    def _holds(self, entry: Entry) -> bool:
        """Dire si une saisie a sa place dans ce calendrier."""
        return self._group in (None, CATALOG[entry.type].group)

    @property
    @override
    def event(self) -> CalendarEvent | None:
        """Donner le chrono en cours, sans note : cet état va dans l'historique."""
        data = self.coordinator.data
        timers = (data.feeding, data.sleep, data.tummy)
        running = next(
            (
                entry
                for entry in timers
                if entry and entry.is_running and self._holds(entry)
            ),
            None,
        )
        if running is None:
            return None
        now = dt_util.utcnow()
        return CalendarEvent(
            start=running.started_at,
            end=now + timedelta(hours=1),
            summary=self.coordinator.display.title(running),
        )

    @override
    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Lire une période de la base."""
        gouzi = self.coordinator
        entries = await hass.async_add_executor_job(
            gouzi.store.between, gouzi.baby.id, start_date, end_date
        )
        return [self._event(entry) for entry in entries if self._holds(entry)]

    def _event(self, entry: Entry) -> CalendarEvent:
        """Transformer une saisie en événement."""
        now = dt_util.utcnow()
        display = self.coordinator.display
        # Le texte de la note suit, inutile de l'annoncer.
        summary = display.summary(replace(entry, note=None), now)
        details = (summary, display.author(entry), entry.note)
        return CalendarEvent(
            start=dt_util.as_local(entry.started_at),
            end=dt_util.as_local(
                max(entry.ended_at or now, entry.started_at + _SHORTEST)
            ),
            summary=display.title(entry),
            description="\n".join(text for text in details if text),
            uid=entry.id,
        )
