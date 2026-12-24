"""Textes courts montrés par le dashboard : titre, résumé, auteur."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.translation import async_get_translations

from .catalog import CATALOG, needs_check
from .const import DOMAIN
from .models import Entry, Side, Source
from .settings import Settings, is_parent
from .store import Change

_JOURNAL = f"component.{DOMAIN}.entity.sensor.journal"
_ICONS = {
    "breastfeeding": "mdi:mother-nurse",
    "bottle": "mdi:baby-bottle-outline",
    "pee": "mdi:water",
    "poop": "mdi:emoticon-poop",
    "mixed": "mdi:water-plus",
    "change": "mdi:human-baby-changing-table",
    "night": "mdi:weather-night",
    "nap": "mdi:sleep",
    "vitamin_d": "mdi:pill",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Display:
    """Met les saisies en mots, dans la langue de Home Assistant."""

    texts: Mapping[str, str]
    settings: Settings
    # Contient des prénoms : ne va ni dans les journaux ni dans l'historique.
    users: Mapping[str, str] = field(repr=False)
    parents: Sequence[str] = field(repr=False)

    def title(self, entry: Entry) -> str:
        """Nommer une saisie : « Pipi », « Tétée », « Sieste »."""
        return self.texts[f"{_JOURNAL}.state.{entry.subtype or entry.type}"]

    def author(self, entry: Entry) -> str:
        """Nommer l'auteur : « Papa », « Maman », un compte ou « Bouton »."""
        if entry.author_id is None:
            known = entry.source is not Source.DASHBOARD
            return self._word(entry.source.value if known else "former")
        if entry.author_id == self.settings.dad_user:
            return self._word("dad")
        if entry.author_id == self.settings.mum_user:
            return self._word("mum")
        return self.users.get(entry.author_id) or self._word("former")

    def summary(self, entry: Entry, now: datetime) -> str:
        """Résumer une saisie : « G 16 min, D 12 min »."""
        parts = []
        if entry.is_running:
            parts.append(self._word("running"))
        elif entry.type == "breastfeeding":
            parts += [
                f"{self._word(side.value)} {duration(seconds)}"
                for side, seconds in (
                    (Side.LEFT, entry.left_seconds),
                    (Side.RIGHT, entry.right_seconds),
                )
                if seconds
            ]
        elif entry.ended_at and CATALOG[entry.type].timed:
            seconds = (entry.ended_at - entry.started_at).total_seconds()
            parts.append(duration(seconds))
        if entry.value is not None:
            parts.append(f"{entry.value:g} ml")
        if details := self.details(entry):
            parts.append(details)
        if entry.note:
            parts.append(self._word("note"))
        if needs_check(entry, now):
            parts.append(self._word("needs_check"))
        return ", ".join(parts)

    def details(self, entry: Entry) -> str:
        """Nommer les détails : « jaune, liquide »."""
        return ", ".join(
            self._word(name if value is True else str(value))
            for name, value in entry.details.items()
            if name != "checked" and value
        )

    def column(self, name: str) -> str:
        """Nommer une colonne de l'export."""
        return self.texts[f"{_JOURNAL}.state_attributes.{name}.name"]

    def row(self, entry: Entry, now: datetime) -> dict[str, Any]:
        """Préparer une ligne du journal, sans le texte de la note."""
        return {
            "entry_id": entry.id,
            "type": entry.type,
            "title": self.title(entry),
            "summary": self.summary(entry, now),
            "author": self.author(entry),
            "icon": _ICONS[entry.subtype or entry.type],
            "started_at": entry.started_at.isoformat(),
            "ended_at": entry.ended_at.isoformat() if entry.ended_at else None,
            "needs_check": needs_check(entry, now),
        }

    def change(self, change: Change) -> str:
        """Dire ce qu'un appui a fait : « Pipi : saisie enregistrée »."""
        action: str = change.action
        running = change.entry.is_running
        if action == "created" and running:
            action = "started"
        elif action == "updated" and change.before and change.before.is_running:
            action = "timer_updated" if running else "finished"
        return f"{self.title(change.entry)} : {self._word(action)}"

    def _word(self, key: str) -> str:
        """Traduire un mot."""
        return self.texts[f"{_JOURNAL}.state_attributes.summary.state.{key}"]


async def async_load_display(hass: HomeAssistant, settings: Settings) -> Display:
    """Charger les textes et les noms des comptes."""
    users = await hass.auth.async_get_users()
    return Display(
        texts=await async_get_translations(
            hass, hass.config.language, "entity", [DOMAIN]
        ),
        settings=settings,
        users={user.id: user.name for user in users if user.name},
        parents=sorted(
            user.name
            for user in users
            if user.name and not user.system_generated and is_parent(user, settings)
        ),
    )


def duration(seconds: float) -> str:
    """Écrire une durée : « 45 min », « 2 h 05 »."""
    minutes = round(seconds / 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d}" if hours else f"{minutes} min"
