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

from .entity import GouziEntity
from .models import Entry
from .runtime import Gouzi, GouziConfigEntry

# Une couche n'a pas de durée, mais un événement doit en avoir une.
_SHORTEST = timedelta(minutes=1)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GouziConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajouter le calendrier."""
    async_add_entities([GouziCalendar(entry.runtime_data)])


class GouziCalendar(GouziEntity, CalendarEntity):
    """Toutes les saisies, sans limite de temps."""

    def __init__(self, gouzi: Gouzi) -> None:
        """Préparer le calendrier."""
        description = CalendarEntityDescription(
            key="calendar", translation_key="journal"
        )
        super().__init__(gouzi, "calendar", description, "journal")

    @property
    @override
    def event(self) -> CalendarEvent | None:
        """Donner le chrono en cours, sans note : cet état va dans l'historique."""
        data = self.coordinator.data
        running = data.feeding or data.sleep
        if running is None or not running.is_running:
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
        return [self._event(entry) for entry in entries]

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
