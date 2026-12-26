"""Catalogue des types de saisie.

Ajouter un type revient à compléter `CATALOG`, sans changer la base de données.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

from .models import Entry

TEXT_LENGTH = 100
# Repère visuel, pas un avis médical.
FEVER = 38.0


class InvalidEntryError(ValueError):
    """La saisie ne respecte pas le catalogue."""

    def __init__(self, reason: str, key: str = "invalid_entry", **values: str) -> None:
        """Retenir la clé du message traduit et ce qu'il cite."""
        super().__init__(reason)
        self.key = key
        self.values = values or {"reason": reason}


@dataclass(frozen=True, slots=True, kw_only=True)
class EntryType:
    """Description d'un type de saisie."""

    # Partie du journal : repas, couches, sommeil ou suivi.
    group: Literal["meals", "diapers", "sleep", "care"] = "care"
    timed: bool = False
    sided: bool = False
    subtypes: frozenset[str] = frozenset()
    unit: str | None = None
    # Valeurs plausibles, pour repérer une faute de frappe ou d'unité.
    limits: tuple[float, float] | None = None
    # Au-delà, le chrono a sans doute été oublié.
    usual_limit: timedelta | None = None
    # Détails facultatifs : les choix possibles, ou None pour oui/non.
    # « checked » confirme une durée inhabituelle.
    details: Mapping[str, frozenset[str] | None] = field(default_factory=dict)
    # Détails écrits librement, comme le nom d'un médicament.
    texts: frozenset[str] = frozenset()
    # Texte sans lequel la saisie ne veut rien dire : un de `texts`, ou « note ».
    required: str | None = None
    # Se note aussi à l'avance, comme un rendez-vous.
    planned: bool = False


CATALOG: Mapping[str, EntryType] = {
    "breastfeeding": EntryType(
        group="meals",
        timed=True,
        sided=True,
        usual_limit=timedelta(minutes=90),
        details={"checked": None},
    ),
    "bottle": EntryType(group="meals", unit="mL"),
    "solid": EntryType(
        group="meals",
        details={"first_taste": None, "reaction": None},
        texts=frozenset({"food"}),
    ),
    "diaper": EntryType(
        group="diapers",
        subtypes=frozenset({"pee", "poop", "mixed", "change"}),
        details={
            "color": frozenset({"yellow", "green", "brown", "pale"}),
            "consistency": frozenset({"liquid", "soft", "hard"}),
            "pee_amount": frozenset({"little", "normal", "lot"}),
            "irritation": None,
        },
    ),
    "sleep": EntryType(
        group="sleep",
        timed=True,
        subtypes=frozenset({"night", "nap"}),
        usual_limit=timedelta(hours=14),
        details={"checked": None},
    ),
    "vitamin_d": EntryType(),
    "medicine": EntryType(texts=frozenset({"name", "dose"}), required="name"),
    "vaccine": EntryType(texts=frozenset({"name"})),
    "bath": EntryType(),
    "cord": EntryType(subtypes=frozenset({"cord_care", "cord_fallen"})),
    "tummy_time": EntryType(
        timed=True, usual_limit=timedelta(hours=1), details={"checked": None}
    ),
    "temperature": EntryType(unit="°C", limits=(30, 45)),
    "weight": EntryType(unit="kg", limits=(0.3, 30)),
    "height": EntryType(unit="cm", limits=(20, 130)),
    "head": EntryType(unit="cm", limits=(15, 70)),
    # Une question attend la prochaine visite chez le médecin.
    "note": EntryType(details={"question": None}, required="note"),
    "visit": EntryType(
        texts=frozenset({"function", "name"}), required="function", planned=True
    ),
}


def validate(entry: Entry) -> None:
    """Refuser une saisie incohérente avant qu'elle n'entre dans la base."""
    if (kind := CATALOG.get(entry.type)) is None:
        raise InvalidEntryError(f"unknown type: {entry.type}")
    if (entry.subtype not in kind.subtypes) if kind.subtypes else entry.subtype:
        raise InvalidEntryError(f"invalid subtype for {entry.type}")

    _validate_times(entry, kind)
    _validate_value(entry, kind)

    needed = {**entry.details, "note": entry.note}
    if kind.required and not needed.get(kind.required):
        raise InvalidEntryError(f"{kind.required} missing", f"{kind.required}_required")

    for name, value in entry.details.items():
        if name in kind.texts:
            if not (isinstance(value, str) and 0 < len(value.strip()) <= TEXT_LENGTH):
                raise InvalidEntryError(f"invalid text for {entry.type}: {name}")
            continue
        if name not in kind.details:
            raise InvalidEntryError(f"unknown detail for {entry.type}: {name}")
        choices = kind.details[name]
        valid = (
            isinstance(value, bool)
            if choices is None
            else isinstance(value, str) and value in choices
        )
        if not valid:
            raise InvalidEntryError(f"invalid detail for {entry.type}: {name}")


def needs_check(entry: Entry, now: datetime) -> bool:
    """Repérer un chrono sans doute oublié, que personne n'a encore confirmé."""
    limit = CATALOG[entry.type].usual_limit
    if limit is None or entry.details.get("checked"):
        return False
    return (entry.ended_at or now) - entry.started_at > limit


def _validate_times(entry: Entry, kind: EntryType) -> None:
    """Contrôler les heures, les durées et les tranches du chrono."""
    if entry.ended_at is None:
        if not kind.timed:
            raise InvalidEntryError(f"{entry.type} has no timer")
    elif entry.ended_at < entry.started_at:
        raise InvalidEntryError("end is before start")
    elif not kind.timed and entry.ended_at != entry.started_at:
        raise InvalidEntryError(f"{entry.type} has no duration")

    durations = (entry.left_seconds, entry.right_seconds)
    if not kind.sided and durations != (None, None):
        raise InvalidEntryError(f"{entry.type} has no side")
    if any(seconds is not None and seconds < 0 for seconds in durations):
        raise InvalidEntryError("negative duration")

    if entry.segments and not kind.timed:
        raise InvalidEntryError(f"{entry.type} has no timer")
    for segment in entry.segments:
        if (segment.side is not None) != kind.sided:
            raise InvalidEntryError(f"invalid side for {entry.type}")
        if segment.ended_at is None:
            if not entry.is_running:
                raise InvalidEntryError("a finished timer has an open segment")
        elif segment.ended_at < segment.started_at:
            raise InvalidEntryError("end is before start")


def _validate_value(entry: Entry, kind: EntryType) -> None:
    """Contrôler la quantité et son unité."""
    if entry.unit != kind.unit:
        raise InvalidEntryError(f"invalid unit for {entry.type}")
    if kind.unit is None:
        if entry.value is not None:
            raise InvalidEntryError(f"{entry.type} has no value")
    elif entry.value is None or not 0 < entry.value < float("inf"):
        raise InvalidEntryError(f"invalid value for {entry.type}")
    elif kind.limits and not kind.limits[0] <= entry.value <= kind.limits[1]:
        low, high = kind.limits
        raise InvalidEntryError(
            f"value out of range for {entry.type}",
            "out_of_range",
            low=f"{low:g}",
            high=f"{high:g}",
            unit=kind.unit,
        )
