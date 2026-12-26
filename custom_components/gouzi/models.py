"""Forme des données de Gouzi."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class Side(StrEnum):
    """Côté d'une tétée."""

    LEFT = "left"
    RIGHT = "right"


class Source(StrEnum):
    """Origine d'une saisie."""

    DASHBOARD = "dashboard"
    BUTTON = "button"
    AUTOMATION = "automation"


@dataclass(frozen=True, slots=True, kw_only=True)
class Segment:
    """Tranche continue d'un chrono, sans pause ni changement de côté."""

    started_at: datetime
    ended_at: datetime | None = None
    side: Side | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    """Une saisie.

    `ended_at` vide veut dire « chrono en cours ». Une saisie instantanée, comme
    une couche, a une fin égale à son début.
    """

    id: str
    baby_id: str
    type: str
    subtype: str | None = None
    started_at: datetime
    ended_at: datetime | None
    left_seconds: int | None = None
    right_seconds: int | None = None
    value: float | None = None
    unit: str | None = None
    details: dict[str, str | bool] = field(default_factory=dict)
    # Hors du repr, pour qu'une note n'arrive jamais dans un journal technique.
    note: str | None = field(default=None, repr=False)
    starred: bool = False
    author_id: str | None = None
    source: Source
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None = None
    segments: tuple[Segment, ...] = ()

    @property
    def is_paused(self) -> bool:
        """Dire si le chrono est en pause."""
        return (
            self.is_running
            and bool(self.segments)
            and self.segments[-1].ended_at is not None
        )

    @property
    def is_running(self) -> bool:
        """Indiquer si le chrono tourne encore."""
        return self.ended_at is None


@dataclass(frozen=True, slots=True, kw_only=True)
class Baby:
    """Un bébé."""

    id: str
    name: str = field(repr=False)
    birth_date: str | None = None
    # « girl » ou « boy », seulement pour choisir les courbes de référence.
    sex: str | None = None
