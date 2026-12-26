"""Réglages de Gouzi, gardés dans la base."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, fields
from datetime import time
from typing import Any, Self

from homeassistant.auth.models import User


@dataclass(frozen=True, slots=True, kw_only=True)
class Settings:
    """Les réglages, avec leurs valeurs par défaut."""

    dad_user: str | None = None
    mum_user: str | None = None
    night_start: time = time(19)
    night_end: time = time(7)
    feeding_ends_sleep: bool = True
    tummy_ends_sleep: bool = True
    bottle_1: float = 60
    bottle_2: float = 90
    bottle_3: float = 120
    bottle_4: float = 150
    # Médicaments proposés en un appui : nom et dose.
    medicines: Sequence[Mapping[str, str]] = ()
    # Médecins proposés pour une visite : fonction et nom.
    doctors: Sequence[Mapping[str, str]] = ()
    # Masquer retire les boutons et les chiffres, jamais les saisies.
    show_breastfeeding: bool = True
    show_bottle: bool = True
    show_diaper: bool = True
    show_sleep: bool = True
    show_vitamin_d: bool = True
    show_bath: bool = True
    show_tummy_time: bool = True
    show_medicine: bool = True
    show_measure: bool = True
    show_note: bool = True
    show_visit: bool = True
    show_care: bool = True
    show_journal: bool = True
    show_summary: bool = True
    show_relay: bool = True
    show_night: bool = True
    # La diversification ne concerne pas un nouveau-né : elle s'active plus tard.
    show_solid: bool = False

    @classmethod
    def load(cls, saved: Mapping[str, Any]) -> Self:
        """Relire les réglages enregistrés."""
        known = {field.name for field in fields(cls)} & saved.keys()
        values = {name: saved[name] for name in known}
        for name in ("night_start", "night_end"):
            if name in values:
                values[name] = time.fromisoformat(values[name])
        return cls(**values)

    @staticmethod
    def dump(changes: Mapping[str, Any]) -> dict[str, Any]:
        """Préparer des réglages pour la base."""
        return {
            name: value.isoformat() if isinstance(value, time) else value
            for name, value in changes.items()
        }


def is_parent(user: User, settings: Settings) -> bool:
    """Donner tous les droits aux parents et aux administrateurs de HA."""
    return user.is_admin or user.id in (settings.dad_user, settings.mum_user)
