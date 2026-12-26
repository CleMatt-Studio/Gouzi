"""Évolutions du format de la base.

Une version déjà livrée ne se modifie plus : on ajoute une ligne à `MIGRATIONS`.
La version d'une base est le nombre d'évolutions qu'elle a reçues.
"""

import sqlite3
from collections.abc import Sequence
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

type Migration = Sequence[str]

_V1: Migration = (
    """
    CREATE TABLE babies (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        birth_date TEXT
    ) STRICT
    """,
    """
    CREATE TABLE entries (
        id TEXT PRIMARY KEY,
        baby_id TEXT NOT NULL REFERENCES babies (id),
        type TEXT NOT NULL,
        subtype TEXT,
        started_at TEXT NOT NULL,
        ended_at TEXT CHECK (ended_at >= started_at),
        left_seconds INTEGER CHECK (left_seconds >= 0),
        right_seconds INTEGER CHECK (right_seconds >= 0),
        value REAL,
        unit TEXT,
        details TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(details)),
        note TEXT,
        starred INTEGER NOT NULL DEFAULT 0 CHECK (starred IN (0, 1)),
        author_id TEXT,
        source TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        deleted_at TEXT
    ) STRICT
    """,
    "CREATE INDEX entries_by_start ON entries (baby_id, started_at)",
    # Garantit un seul chrono en cours par type, même si deux appuis se croisent.
    """
    CREATE UNIQUE INDEX one_running_timer ON entries (baby_id, type)
    WHERE ended_at IS NULL AND deleted_at IS NULL
    """,
    """
    CREATE TABLE segments (
        entry_id TEXT NOT NULL REFERENCES entries (id) ON DELETE CASCADE,
        position INTEGER NOT NULL,
        side TEXT CHECK (side IN ('left', 'right')),
        started_at TEXT NOT NULL,
        ended_at TEXT CHECK (ended_at >= started_at),
        PRIMARY KEY (entry_id, position)
    ) STRICT
    """,
    # Un appui, et ce qu'il a changé : c'est ce que défait « Annuler ».
    """
    CREATE TABLE taps (
        id TEXT PRIMARY KEY,
        user_id TEXT,
        at TEXT NOT NULL
    ) STRICT
    """,
    """
    CREATE TABLE tap_changes (
        tap_id TEXT NOT NULL REFERENCES taps (id) ON DELETE CASCADE,
        entry_id TEXT NOT NULL REFERENCES entries (id) ON DELETE CASCADE,
        before TEXT CHECK (json_valid(before)),
        PRIMARY KEY (tap_id, entry_id)
    ) STRICT
    """,
    """
    CREATE TABLE settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL CHECK (json_valid(value))
    ) STRICT
    """,
)

# Pour le relais, qui cherche ce qui a été noté depuis une heure donnée. Cette
# évolution empêche aussi un Gouzi 1.0 d'ouvrir une base qui contient des soins.
_V2: Migration = ("CREATE INDEX entries_by_creation ON entries (baby_id, created_at)",)

# Trouve d'un coup la dernière saisie d'un type, même après des années. Cette
# évolution empêche aussi un Gouzi 1.1 d'ouvrir une base avec des repas solides.
_V3: Migration = (
    "CREATE INDEX entries_by_type ON entries (baby_id, type, started_at)",
)

# Fille ou garçon, facultatif, pour les courbes de référence. Cette évolution empêche
# aussi un Gouzi 1.2 d'ouvrir une base qui contient des visites.
_V4: Migration = (
    "ALTER TABLE babies ADD COLUMN sex TEXT CHECK (sex IN ('girl', 'boy'))",
)

MIGRATIONS: tuple[Migration, ...] = (_V1, _V2, _V3, _V4)

# Ce qu'une évolution n'a jamais le droit de perdre, et de quoi le reconnaître.
_KEPT = {
    "babies": "id",
    "entries": "id, type, started_at, deleted_at",
    "segments": "entry_id, position",
    "settings": "key",
}


class DatabaseError(Exception):
    """La base ne peut pas être ouverte."""


class DatabaseTooNewError(DatabaseError):
    """La base vient d'une version plus récente de Gouzi."""


class DatabaseDamagedError(DatabaseError):
    """Le fichier est abîmé, ou n'est pas une base de Gouzi."""


class MigrationError(DatabaseError):
    """L'évolution du format a échoué ; l'ancienne base est intacte."""


class LostEntriesError(MigrationError):
    """L'évolution du format aurait perdu des saisies ; elle est refusée."""


def check_version(path: Path) -> int:
    """Contrôler la base et lire sa version, sans rien y écrire."""
    if not path.exists():
        return 0
    try:
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as db:
            version = int(db.execute("PRAGMA user_version").fetchone()[0])
            tables = db.execute("SELECT count(*) FROM sqlite_schema").fetchone()[0]
            damage = db.execute("PRAGMA quick_check(1)").fetchone()[0]
    except sqlite3.OperationalError:
        # Base verrouillée ou disque indisponible : ce n'est pas un fichier abîmé.
        raise
    except sqlite3.DatabaseError as err:
        raise DatabaseDamagedError(str(err)) from err
    if damage != "ok":
        raise DatabaseDamagedError(damage)
    if version > len(MIGRATIONS):
        raise DatabaseTooNewError(f"{version} > {len(MIGRATIONS)}")
    if version == 0 and tables:
        raise DatabaseDamagedError("not a Gouzi database")
    return version


def migrate(db: sqlite3.Connection, path: Path, version: int) -> None:
    """Amener la base au format actuel, en une seule fois ou pas du tout."""
    if version == len(MIGRATIONS):
        return
    try:
        if version:
            _backup(db, path, version)
        db.execute("BEGIN IMMEDIATE")
        try:
            before = _contents(db) if version else {}
            for statements in MIGRATIONS[version:]:
                for statement in statements:
                    db.execute(statement)
            _check_nothing_lost(before, _contents(db))
            if db.execute("PRAGMA foreign_key_check").fetchone():
                raise MigrationError("broken links between tables")
            db.execute(f"PRAGMA user_version = {len(MIGRATIONS)}")
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
    except (sqlite3.Error, OSError) as err:
        raise MigrationError(str(err)) from err


def _contents(db: sqlite3.Connection) -> dict[str, set[tuple[object, ...]]]:
    """Relever ce que contient la base, corbeille comprise."""
    return {
        table: {tuple(row) for row in db.execute(f"SELECT {columns} FROM {table}")}
        for table, columns in _KEPT.items()
    }


def _check_nothing_lost(
    before: dict[str, set[tuple[object, ...]]],
    after: dict[str, set[tuple[object, ...]]],
) -> None:
    """Refuser une évolution qui perd des saisies, au lieu de la valider."""
    for table, rows in before.items():
        if missing := len(rows - after[table]):
            raise LostEntriesError(f"{missing} rows missing from {table}")


def _backup(db: sqlite3.Connection, path: Path, version: int) -> None:
    """Copier la base avant de la faire évoluer."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
    target = path.with_name(f"{path.name}.bak-{version}-{stamp}")
    with closing(sqlite3.connect(target)) as copy:
        db.backup(copy)
