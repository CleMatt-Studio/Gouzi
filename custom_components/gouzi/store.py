"""Lecture et écriture de la base de données.

Ces fonctions attendent le disque. Depuis Home Assistant, les appeler toujours par
`hass.async_add_executor_job`.
"""

import json
import sqlite3
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Lock
from typing import Any, Literal

from homeassistant.util.ulid import ulid_now

from .catalog import InvalidEntryError, validate
from .migrations import DatabaseDamagedError, check_version, migrate
from .models import Baby, Entry, Segment, Side, Source

TRASH_DAYS = 10

_COLUMNS = (
    "id",
    "baby_id",
    "type",
    "subtype",
    "started_at",
    "ended_at",
    "left_seconds",
    "right_seconds",
    "value",
    "unit",
    "details",
    "note",
    "starred",
    "author_id",
    "source",
    "created_at",
    "updated_at",
    "deleted_at",
)
_WRITE = (
    f"INSERT INTO entries ({', '.join(_COLUMNS)}) "
    f"VALUES ({', '.join(f':{name}' for name in _COLUMNS)})"
)
_REWRITE = (
    f"UPDATE entries SET {', '.join(f'{name} = :{name}' for name in _COLUMNS[1:])} "
    "WHERE id = :id"
)
# Ce qui identifie une saisie ne se corrige pas.
_FIXED = frozenset(
    {
        "id",
        "baby_id",
        "type",
        "author_id",
        "source",
        "created_at",
        "updated_at",
        "deleted_at",
    }
)


class EntryNotFoundError(LookupError):
    """La saisie n'existe pas, ou n'est pas là où on la cherche."""


class TimerRunningError(Exception):
    """Un chrono de ce type tourne déjà."""


class NothingToUndoError(Exception):
    """Aucun appui récent de cette personne à annuler."""


class ChangedSinceError(Exception):
    """La saisie a encore changé après l'appui à annuler."""


class GouziStore:
    """La base `gouzi.db`."""

    def __init__(self, path: Path) -> None:
        """Ouvrir la base, en la créant ou en la faisant évoluer si besoin."""
        version = check_version(path)
        self._lock = Lock()
        self._db = sqlite3.connect(path, autocommit=True, check_same_thread=False)
        try:
            self._db.row_factory = sqlite3.Row
            self._db.execute("PRAGMA journal_mode = WAL")
            # Une saisie confirmée survit à une coupure de courant.
            self._db.execute("PRAGMA synchronous = FULL")
            migrate(self._db, path, version)
            self._db.execute("PRAGMA foreign_keys = ON")
        except sqlite3.OperationalError:
            self._db.close()
            raise
        except sqlite3.DatabaseError as err:
            self._db.close()
            raise DatabaseDamagedError(str(err)) from err
        except BaseException:
            self._db.close()
            raise

    def close(self) -> None:
        """Fermer la base."""
        with self._lock:
            self._db.close()

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """Tout écrire, ou rien."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
                self._db.execute("COMMIT")
            except BaseException:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise

    # Bébé et réglages

    def save_baby(self, baby: Baby) -> None:
        """Créer ou modifier un bébé."""
        with self._transaction() as db:
            db.execute(
                """
                INSERT INTO babies (id, name, birth_date, sex) VALUES (?, ?, ?, ?)
                ON CONFLICT (id) DO UPDATE
                SET name = excluded.name, birth_date = excluded.birth_date,
                    sex = excluded.sex
                """,
                (baby.id, baby.name, baby.birth_date, baby.sex),
            )

    def babies(self) -> list[Baby]:
        """Lister les bébés."""
        with self._lock:
            rows = self._db.execute("SELECT * FROM babies ORDER BY id").fetchall()
        return [Baby(**dict(row)) for row in rows]

    def save_settings(self, settings: Mapping[str, Any]) -> None:
        """Enregistrer des réglages, sans toucher aux autres."""
        with self._transaction() as db:
            db.executemany(
                """
                INSERT INTO settings (key, value) VALUES (?, ?)
                ON CONFLICT (key) DO UPDATE SET value = excluded.value
                """,
                [(key, json.dumps(value)) for key, value in settings.items()],
            )

    def settings(self) -> dict[str, Any]:
        """Lire tous les réglages."""
        with self._lock:
            rows = self._db.execute("SELECT key, value FROM settings").fetchall()
        return {row["key"]: json.loads(row["value"]) for row in rows}

    # Saisies

    @contextmanager
    def tap(self, user_id: str | None, now: datetime) -> Iterator[Tap]:
        """Regrouper tout ce que change un appui, pour pouvoir l'annuler d'un coup.

        La base est réservée pendant l'appui : deux appuis simultanés passent
        l'un après l'autre.
        """
        with self._transaction() as db:
            tap = Tap(db, user_id, _round(now))
            yield tap
            tap.save()

    def get(self, entry_id: str) -> Entry:
        """Lire une saisie, même dans la corbeille."""
        with self._lock:
            return _read(self._db, entry_id)

    def purge_trash(self, now: datetime) -> int:
        """Effacer ce qui est à la corbeille depuis plus de 10 jours."""
        with self._transaction() as db:
            # Un appui ne s'annule que pendant 10 minutes.
            db.execute(
                "DELETE FROM taps WHERE at < ?", (_to_text(now - timedelta(days=1)),)
            )
            return db.execute(
                "DELETE FROM entries WHERE deleted_at < ?",
                (_to_text(now - timedelta(days=TRASH_DAYS)),),
            ).rowcount

    def running(self, baby_id: str) -> list[Entry]:
        """Lister les chronos en cours."""
        with self._lock:
            return _running(self._db, baby_id)

    def between(self, baby_id: str, start: datetime, end: datetime) -> list[Entry]:
        """Lister les saisies qui touchent une période, fin exclue."""
        with self._lock:
            return _between(self._db, baby_id, start, end)

    def latest(
        self, baby_id: str, kind: str, subtype: str | None = None
    ) -> Entry | None:
        """Trouver la dernière saisie d'un type, ou d'un sous-type."""
        with self._lock:
            return _latest(self._db, baby_id, kind, subtype)

    def created_since(self, baby_id: str, since: datetime) -> list[Entry]:
        """Lister ce qui a été noté depuis une heure, même après coup."""
        with self._lock:
            return _select(
                self._db,
                "baby_id = ? AND created_at > ? AND deleted_at IS NULL",
                (baby_id, _to_text(since)),
            )

    def newest(
        self, baby_id: str, until: datetime, limit: int, kind: str | None = None
    ) -> list[Entry]:
        """Lister les dernières saisies, la plus récente d'abord, sans les futures."""
        with self._lock:
            return _select(
                self._db,
                "baby_id = ? AND started_at <= ? AND type = coalesce(?, type) "
                "AND deleted_at IS NULL",
                (baby_id, _to_text(until), kind),
                f"started_at DESC, rowid DESC LIMIT {limit:d}",
            )

    def all_of(self, baby_id: str, kind: str) -> list[Entry]:
        """Lister toutes les saisies d'un type, dans l'ordre, à venir comprises."""
        with self._lock:
            return _select(
                self._db,
                "baby_id = ? AND type = ? AND deleted_at IS NULL",
                (baby_id, kind),
            )

    def everything(self, baby_id: str) -> list[Entry]:
        """Lire toutes les saisies, corbeille comprise."""
        with self._lock:
            return _select(self._db, "baby_id = ?", (baby_id,))

    def trash(self, baby_id: str) -> list[Entry]:
        """Lister la corbeille."""
        with self._lock:
            return _select(
                self._db, "baby_id = ? AND deleted_at IS NOT NULL", (baby_id,)
            )


type Action = Literal["created", "updated", "deleted", "restored"]


@dataclass(frozen=True, slots=True)
class Change:
    """Un changement à annoncer au reste de Home Assistant."""

    action: Action
    entry: Entry
    # État avant l'appui, pour savoir ce qu'il a fait.
    before: Entry | None = None


class Tap:
    """Un appui en cours d'écriture. S'obtient par `GouziStore.tap`."""

    def __init__(
        self, db: sqlite3.Connection, user_id: str | None, now: datetime
    ) -> None:
        """Préparer un appui vide."""
        self.id = ulid_now()
        self.now = now
        self.changes: list[Change] = []
        self._db = db
        self._user_id = user_id
        self._before: dict[str, Entry | None] = {}

    @property
    def undoable(self) -> bool:
        """Dire si cet appui pourra être annulé."""
        return bool(self._before)

    # Lecture

    def get(self, entry_id: str) -> Entry:
        """Lire une saisie, même dans la corbeille."""
        return _read(self._db, entry_id)

    def running(self, baby_id: str, kind: str) -> Entry | None:
        """Trouver le chrono en cours d'un type."""
        timers = _running(self._db, baby_id)
        return next((entry for entry in timers if entry.type == kind), None)

    def between(self, baby_id: str, start: datetime, end: datetime) -> list[Entry]:
        """Lister les saisies qui touchent une période, fin exclue."""
        return _between(self._db, baby_id, start, end)

    def latest(self, baby_id: str, kind: str) -> Entry | None:
        """Trouver la dernière saisie d'un type."""
        return _latest(self._db, baby_id, kind)

    def recent(self, author_id: str | None, since: datetime) -> list[Entry]:
        """Lister ce qu'une personne vient de créer ou de modifier."""
        return _select(
            self._db,
            "author_id IS ? AND updated_at > ? AND deleted_at IS NULL",
            (author_id, _to_text(since)),
        )

    # Écriture

    def add(self, entry: Entry) -> Entry:
        """Enregistrer une nouvelle saisie."""
        validate(entry)
        _execute(self._db, _WRITE, entry)
        _write_segments(self._db, entry)
        self._before.setdefault(entry.id, None)
        return self._changed("created", entry.id)

    def update(self, entry_id: str, **changes: Any) -> Entry:
        """Corriger une saisie."""
        if fixed := _FIXED & changes.keys():
            raise InvalidEntryError(f"cannot change {', '.join(sorted(fixed))}")
        before = _read(self._db, entry_id)
        if before.deleted_at is not None:
            raise EntryNotFoundError(entry_id)
        entry = replace(before, **changes, updated_at=self.now)
        validate(entry)
        self._rewrite(before, entry)
        return self._changed("updated", entry_id)

    def delete(self, entry_id: str) -> Entry:
        """Mettre une saisie à la corbeille."""
        return self._move(entry_id, to_trash=True)

    def restore(self, entry_id: str) -> Entry:
        """Sortir une saisie de la corbeille."""
        return self._move(entry_id, to_trash=False)

    def undo(self, since: datetime, tap_id: str | None = None) -> None:
        """Défaire un appui récent de la même personne, le dernier par défaut."""
        # À heure égale, `rowid` garde l'ordre des appuis. Les identifiants non :
        # leur fin est tirée au hasard.
        row = self._db.execute(
            "SELECT id, at FROM taps WHERE user_id IS ? AND at >= ? "
            "AND id = coalesce(?, id) ORDER BY at DESC, rowid DESC LIMIT 1",
            (self._user_id, _to_text(since), tap_id),
        ).fetchone()
        if row is None:
            raise NothingToUndoError
        changes = self._db.execute(
            "SELECT entry_id, before FROM tap_changes WHERE tap_id = ?", (row["id"],)
        ).fetchall()
        for change in changes:
            current = _read(self._db, change["entry_id"])
            if _to_text(current.updated_at) != row["at"]:
                raise ChangedSinceError(current.id)
            if change["before"] is None:
                _rewrite(
                    self._db, replace(current, deleted_at=self.now, updated_at=self.now)
                )
                self._announce("deleted", current.id, current)
            else:
                # Tel quel, date de modification comprise : l'appui d'avant reste
                # annulable à son tour.
                before = _from_json(change["before"])
                _rewrite(self._db, before)
                back = current.deleted_at is not None and before.deleted_at is None
                action: Action = "restored" if back else "updated"
                self._announce(action, current.id, current)
        self._db.execute("DELETE FROM taps WHERE id = ?", (row["id"],))

    def save(self) -> None:
        """Garder l'état d'avant l'appui, s'il a changé quelque chose."""
        if not self._before:
            return
        self._db.execute(
            "INSERT INTO taps VALUES (?, ?, ?)",
            (self.id, self._user_id, _to_text(self.now)),
        )
        self._db.executemany(
            "INSERT INTO tap_changes VALUES (?, ?, ?)",
            [
                (self.id, entry_id, _to_json(entry) if entry else None)
                for entry_id, entry in self._before.items()
            ],
        )

    def _move(self, entry_id: str, *, to_trash: bool) -> Entry:
        """Déplacer une saisie vers la corbeille, ou hors de celle-ci."""
        before = _read(self._db, entry_id)
        if (before.deleted_at is not None) == to_trash:
            raise EntryNotFoundError(entry_id)
        deleted_at = self.now if to_trash else None
        self._rewrite(
            before, replace(before, deleted_at=deleted_at, updated_at=self.now)
        )
        return self._changed("deleted" if to_trash else "restored", entry_id)

    def _rewrite(self, before: Entry, entry: Entry) -> None:
        """Remplacer une saisie, en retenant son état de départ."""
        _rewrite(self._db, entry)
        self._before.setdefault(entry.id, before)

    def _changed(self, action: Action, entry_id: str) -> Entry:
        """Relire la saisie écrite et préparer son annonce."""
        self._announce(action, entry_id, self._before.get(entry_id))
        return self.changes[-1].entry

    def _announce(self, action: Action, entry_id: str, before: Entry | None) -> None:
        """Préparer l'annonce d'un changement."""
        self.changes.append(Change(action, _read(self._db, entry_id), before))


def _select(
    db: sqlite3.Connection,
    where: str,
    values: tuple[str | None, ...],
    order: str = "started_at, rowid",
) -> list[Entry]:
    """Lister des saisies, dans l'ordre chronologique par défaut."""
    rows = db.execute(
        f"SELECT * FROM entries WHERE {where} ORDER BY {order}", values
    ).fetchall()
    return [_from_row(db, row) for row in rows]


def _running(db: sqlite3.Connection, baby_id: str) -> list[Entry]:
    """Lister les chronos en cours."""
    return _select(
        db, "baby_id = ? AND ended_at IS NULL AND deleted_at IS NULL", (baby_id,)
    )


def _latest(
    db: sqlite3.Connection, baby_id: str, kind: str, subtype: str | None = None
) -> Entry | None:
    """Trouver la dernière saisie d'un type."""
    found = _select(
        db,
        "baby_id = ? AND type = ? AND subtype IS coalesce(?, subtype) "
        "AND deleted_at IS NULL",
        (baby_id, kind, subtype),
        "started_at DESC, rowid DESC LIMIT 1",
    )
    return found[0] if found else None


def _between(
    db: sqlite3.Connection, baby_id: str, start: datetime, end: datetime
) -> list[Entry]:
    """Lister les saisies qui touchent une période, fin exclue."""
    first, last = _to_text(start), _to_text(end)
    return _select(
        db,
        "baby_id = ? AND deleted_at IS NULL AND started_at < ? "
        "AND (ended_at IS NULL OR ended_at > ? OR started_at >= ?)",
        (baby_id, last, first, first),
    )


def _rewrite(db: sqlite3.Connection, entry: Entry) -> None:
    """Remplacer une saisie et ses tranches."""
    _execute(db, _REWRITE, entry)
    db.execute("DELETE FROM segments WHERE entry_id = ?", (entry.id,))
    _write_segments(db, entry)


def _execute(db: sqlite3.Connection, statement: str, entry: Entry) -> None:
    """Écrire une saisie, en traduisant le refus d'un second chrono."""
    try:
        db.execute(statement, _to_row(entry))
    except sqlite3.IntegrityError as err:
        if err.sqlite_errorname == "SQLITE_CONSTRAINT_UNIQUE":
            raise TimerRunningError(entry.type) from err
        raise


def _write_segments(db: sqlite3.Connection, entry: Entry) -> None:
    """Écrire les tranches d'un chrono."""
    db.executemany(
        "INSERT INTO segments VALUES (?, ?, ?, ?, ?)",
        [
            (entry.id, position, *segment)
            for position, segment in enumerate(_segments_to_rows(entry))
        ],
    )


def _segments_to_rows(entry: Entry) -> list[tuple[str | None, ...]]:
    """Préparer les tranches pour la base."""
    return [
        (segment.side, _to_text(segment.started_at), _to_text(segment.ended_at))
        for segment in entry.segments
    ]


def _to_json(entry: Entry) -> str:
    """Garder une saisie entière dans un texte."""
    return json.dumps(_to_row(entry) | {"segments": _segments_to_rows(entry)})


def _from_json(text: str) -> Entry:
    """Relire une saisie gardée par `_to_json`."""
    values = json.loads(text)
    return _to_entry(values, values.pop("segments"))


def _read(db: sqlite3.Connection, entry_id: str) -> Entry:
    """Lire une saisie."""
    row = db.execute("SELECT * FROM entries WHERE id = ?", (entry_id,)).fetchone()
    if row is None:
        raise EntryNotFoundError(entry_id)
    return _from_row(db, row)


def _to_row(entry: Entry) -> dict[str, Any]:
    """Préparer une saisie pour la base."""
    row: dict[str, Any] = {name: getattr(entry, name) for name in _COLUMNS}
    for name in _COLUMNS:
        if name.endswith("_at"):
            row[name] = _to_text(row[name])
    row["details"] = json.dumps(entry.details)
    row["starred"] = int(entry.starred)
    return row


def _from_row(db: sqlite3.Connection, row: sqlite3.Row) -> Entry:
    """Relire une saisie de la base."""
    segments = db.execute(
        "SELECT side, started_at, ended_at FROM segments "
        "WHERE entry_id = ? ORDER BY position",
        (row["id"],),
    )
    return _to_entry(dict(row), segments)


def _to_entry(values: dict[str, Any], segments: Iterable[Sequence[Any]]) -> Entry:
    """Reconstruire une saisie."""
    for name in _COLUMNS:
        if name.endswith("_at"):
            values[name] = _to_time(values[name])
    values["details"] = json.loads(values["details"])
    values["starred"] = bool(values["starred"])
    values["source"] = Source(values["source"])
    values["segments"] = tuple(
        Segment(
            side=Side(side) if side else None,
            started_at=datetime.fromisoformat(started_at),
            ended_at=_to_time(ended_at),
        )
        for side, started_at, ended_at in segments
    )
    return Entry(**values)


def _round(moment: datetime) -> datetime:
    """Arrondir à la milliseconde, comme dans la base."""
    return moment.replace(microsecond=moment.microsecond // 1000 * 1000)


def _to_text(moment: datetime | None) -> str | None:
    """Écrire une heure en UTC, toujours au même format pour rester triable."""
    if moment is None:
        return None
    if moment.tzinfo is None:
        raise InvalidEntryError("time without time zone")
    return moment.astimezone(UTC).isoformat(timespec="milliseconds")


def _to_time(text: str | None) -> datetime | None:
    """Relire une heure."""
    return None if text is None else datetime.fromisoformat(text)
