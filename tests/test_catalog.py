"""Tests du catalogue des types de saisie."""

from datetime import timedelta
from typing import Any

import pytest

from custom_components.gouzi.catalog import CATALOG, InvalidEntryError, validate
from custom_components.gouzi.models import Segment, Side

from .conftest import NOW, make_entry


@pytest.mark.parametrize("kind", CATALOG)
def test_each_type_works(kind: str) -> None:
    """Chaque type du catalogue accepte une saisie simple."""
    validate(make_entry(kind))


def test_details() -> None:
    """Les détails prévus sont acceptés."""
    validate(make_entry(details={"color": "yellow", "irritation": True}))


HOUR = timedelta(hours=1)


@pytest.mark.parametrize(
    ("kind", "changes"),
    [
        ("unknown", {}),
        ("diaper", {"subtype": None}),
        ("diaper", {"subtype": "nap"}),
        ("bottle", {"subtype": "pee"}),
        ("diaper", {"ended_at": None}),
        ("diaper", {"ended_at": NOW + HOUR}),
        ("sleep", {"ended_at": NOW - HOUR}),
        ("sleep", {"left_seconds": 5}),
        ("breastfeeding", {"left_seconds": -1}),
        ("bottle", {"value": None}),
        ("bottle", {"value": 0}),
        ("bottle", {"value": float("nan")}),
        ("bottle", {"unit": "kg"}),
        ("diaper", {"value": 3}),
        ("diaper", {"details": {"smell": "strong"}}),
        ("diaper", {"details": {"color": "blue"}}),
        ("diaper", {"details": {"color": True}}),
        ("diaper", {"details": {"irritation": "yes"}}),
        ("medicine", {"details": {}}),
        ("medicine", {"details": {"name": " "}}),
        ("medicine", {"details": {"name": True}}),
        ("vaccine", {"details": {"name": "x" * 101}}),
        ("note", {"note": None}),
        ("temperature", {"value": 384}),
        ("weight", {"value": 3400}),
        ("diaper", {"segments": (Segment(started_at=NOW),)}),
        ("breastfeeding", {"segments": (Segment(started_at=NOW),)}),
        ("sleep", {"segments": (Segment(started_at=NOW, side=Side.LEFT),)}),
        ("sleep", {"ended_at": NOW, "segments": (Segment(started_at=NOW),)}),
        ("sleep", {"segments": (Segment(started_at=NOW, ended_at=NOW - HOUR),)}),
    ],
)
def test_nonsense_is_refused(kind: str, changes: dict[str, Any]) -> None:
    """Une saisie incohérente est refusée."""
    with pytest.raises(InvalidEntryError):
        validate(make_entry(kind, **changes))
