"""Textes courts montrés par le dashboard : titre, résumé, auteur."""

from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.translation import async_get_translations

from .catalog import CATALOG, FEVER, needs_check
from .const import DOMAIN
from .models import Entry, Side, Source
from .settings import Settings, is_parent
from .store import Change

_JOURNAL = f"component.{DOMAIN}.entity.sensor.journal"
_ICONS = {
    "breastfeeding": "mdi:mother-nurse",
    "bottle": "mdi:baby-bottle-outline",
    "solid": "mdi:silverware-fork-knife",
    "pee": "mdi:water",
    "poop": "mdi:emoticon-poop",
    "mixed": "mdi:water-plus",
    "change": "mdi:human-baby-changing-table",
    "night": "mdi:weather-night",
    "nap": "mdi:sleep",
    "vitamin_d": "mdi:pill",
    "medicine": "mdi:medication-outline",
    "vaccine": "mdi:needle",
    "bath": "mdi:bathtub-outline",
    "cord_care": "mdi:bandage",
    "cord_fallen": "mdi:party-popper",
    "tummy_time": "mdi:baby",
    "temperature": "mdi:thermometer",
    "weight": "mdi:scale-bathroom",
    "height": "mdi:human-male-height",
    "head": "mdi:tape-measure",
    "note": "mdi:note-text-outline",
    "visit": "mdi:stethoscope",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Display:
    """Met les saisies en mots, dans la langue de Home Assistant."""

    texts: Mapping[str, str]
    settings: Settings
    language: str
    # Contient des prénoms : ne va ni dans les journaux ni dans l'historique.
    users: Mapping[str, str] = field(repr=False)
    parents: Sequence[str] = field(repr=False)
    # Comptes des personnes, sans ceux de HA lui-même.
    people: Sequence[str] = field(repr=False)

    def kind(self, entry: Entry) -> str:
        """Nommer un type : « Pipi », « Tétée », « Médicament »."""
        return self.texts[f"{_JOURNAL}.state.{entry.subtype or entry.type}"]

    def title(self, entry: Entry) -> str:
        """Nommer une saisie, par son nom pour un médicament."""
        named = entry.type == "medicine"
        title = str(entry.details["name"]) if named else self.kind(entry)
        return f"⭐ {title}" if entry.starred else title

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
            parts.append(self.value(entry))
        if is_fever(entry):
            parts.append(self._word("fever"))
        # Le nom d'un médicament est déjà dans le titre.
        shown: Collection[str]
        shown = {"dose"} if entry.type == "medicine" else entry.details.keys()
        if details := self.details(entry, shown):
            parts.append(details)
        if entry.note and entry.type != "note":
            parts.append(self._word("note"))
        if needs_check(entry, now):
            parts.append(self._word("needs_check"))
        return ", ".join(parts)

    def number(self, value: float) -> str:
        """Écrire un nombre, avec une virgule en français."""
        text = f"{value:g}"
        return text.replace(".", ",") if self.language == "fr" else text

    def value(self, entry: Entry) -> str:
        """Écrire une valeur et son unité : « 38,4 °C »."""
        unit = "ml" if entry.unit == "mL" else entry.unit
        return f"{self.number(entry.value or 0)} {unit}"

    def details(self, entry: Entry, shown: Collection[str]) -> str:
        """Nommer les détails : « jaune, liquide »."""
        texts = CATALOG[entry.type].texts
        return ", ".join(
            str(value)
            if name in texts
            else self._word(name if value is True else str(value))
            for name, value in entry.details.items()
            if name in shown and name != "checked" and value
        )

    def relay(self, entries: Sequence[Entry]) -> str:
        """Résumer ce que les autres ont noté : « Pipi × 2, Tétée »."""
        titles = Counter(self.title(entry) for entry in entries)
        return ", ".join(
            title if count == 1 else f"{title} × {count}"
            for title, count in titles.items()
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
            "value": entry.value,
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
        language=hass.config.language,
        users={user.id: user.name for user in users if user.name},
        parents=sorted(
            user.name
            for user in users
            if user.name and not user.system_generated and is_parent(user, settings)
        ),
        people=[
            user.id
            for user in users
            if user.name and user.is_active and not user.system_generated
        ],
    )


def is_fever(entry: Entry) -> bool:
    """Repérer une température d'au moins 38 °C."""
    return entry.type == "temperature" and (entry.value or 0) >= FEVER


def duration(seconds: float) -> str:
    """Écrire une durée : « 45 min », « 2 h 05 »."""
    minutes = round(seconds / 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d}" if hours else f"{minutes} min"
