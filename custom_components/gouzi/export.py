"""Export complet, lisible sans Gouzi."""

import csv
import io
import json
import os
from collections.abc import Callable, Mapping
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from homeassistant.util import dt as dt_util

from .display import Display
from .models import Baby, Entry
from .store import GouziStore

FOLDER = "gouzi_exports"


def export(store: GouziStore, baby: Baby, display: Display, folder: Path) -> list[str]:
    """Écrire toutes les saisies en JSON et en CSV. Renvoie les noms des fichiers."""
    entries = store.everything(baby.id)
    now = dt_util.now()
    folder.mkdir(exist_ok=True)
    name = f"gouzi-{now:%Y-%m-%d-%H%M%S}"
    document = {
        "exported_at": now,
        "baby": asdict(baby),
        "settings": store.settings(),
        # Les saisies de la corbeille ont une date dans `deleted_at`.
        "entries": [
            asdict(entry) | {"author": display.author(entry)} for entry in entries
        ],
    }
    _write(
        folder / f"{name}.json",
        json.dumps(document, ensure_ascii=False, indent=2, default=_to_text),
    )
    # Le BOM et le point-virgule sont ce qu'attend un tableur français.
    _write(folder / f"{name}.csv", "\ufeff" + _to_csv(entries, display))
    return [f"{FOLDER}/{name}.json", f"{FOLDER}/{name}.csv"]


def _to_text(value: Any) -> str:
    """Écrire une date en heure locale, avec son décalage."""
    if isinstance(value, datetime):
        return dt_util.as_local(value).isoformat()
    raise TypeError(type(value).__name__)


def _to_csv(entries: list[Entry], display: Display) -> str:
    """Écrire une ligne par saisie, sans la corbeille."""
    columns: Mapping[str, Callable[[Entry], Any]] = {
        "started_at": lambda entry: _local(entry.started_at),
        "ended_at": lambda entry: _local(entry.ended_at),
        "title": display.kind,
        "left_minutes": lambda entry: _minutes(entry.left_seconds),
        "right_minutes": lambda entry: _minutes(entry.right_seconds),
        "value": lambda entry: "" if entry.value is None else f"{entry.value:g}",
        "unit": lambda entry: entry.unit,
        "details": lambda entry: _safe(display.details(entry, entry.details)),
        "starred": lambda entry: "⭐" if entry.starred else "",
        "note": lambda entry: _safe(entry.note),
        "author": lambda entry: _safe(display.author(entry)),
        "entry_id": lambda entry: entry.id,
    }
    text = io.StringIO()
    writer = csv.writer(text, delimiter=";")
    writer.writerow([display.column(name) for name in columns])
    for entry in entries:
        if entry.deleted_at is None:
            writer.writerow([value(entry) for value in columns.values()])
    return text.getvalue()


def _local(moment: datetime | None) -> str:
    """Écrire une heure locale lisible par un tableur."""
    return f"{dt_util.as_local(moment):%Y-%m-%d %H:%M:%S}" if moment else ""


def _minutes(seconds: int | None) -> int | None:
    """Arrondir à la minute."""
    return None if seconds is None else round(seconds / 60)


def _safe(text: str | None) -> str:
    """Empêcher un tableur de prendre un texte pour une formule."""
    return f"'{text}" if text and text[0] in "=+-@\t\r" else text or ""


def _write(path: Path, text: str) -> None:
    """Écrire un fichier entier, ou rien."""
    partial = path.with_name(f"{path.name}.partial")
    partial.write_text(text, encoding="utf-8", newline="")
    os.replace(partial, path)
