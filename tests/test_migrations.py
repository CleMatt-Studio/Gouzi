"""Tests des évolutions du format de la base."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from custom_components.gouzi import migrations
from custom_components.gouzi.migrations import (
    MIGRATIONS,
    DatabaseDamagedError,
    DatabaseTooNewError,
    MigrationError,
)
from custom_components.gouzi.models import Entry
from custom_components.gouzi.store import GouziStore

from .conftest import add, make_entry


def _version(path: Path) -> int:
    with closing(sqlite3.connect(path)) as db:
        return int(db.execute("PRAGMA user_version").fetchone()[0])


def _backups(path: Path) -> list[Path]:
    return list(path.parent.glob("gouzi.db.bak-*"))


@pytest.fixture
def filled(store: GouziStore) -> Entry:
    """Remplir la base, puis la fermer."""
    entry = add(store, make_entry("sleep", note="Note"))
    store.close()
    return entry


def test_new_database(store: GouziStore, path: Path) -> None:
    """Une base neuve est au format actuel, sans copie inutile."""
    assert _version(path) == len(MIGRATIONS)
    assert _backups(path) == []


def test_upgrade_keeps_everything(
    filled: Entry, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Une base remplie change de format sans perte, après une copie."""
    step = ("ALTER TABLE entries ADD COLUMN extra TEXT",)
    monkeypatch.setattr(migrations, "MIGRATIONS", (*MIGRATIONS, step))
    version = migrations.check_version(path)
    with closing(sqlite3.connect(path, autocommit=True)) as db:
        migrations.migrate(db, path, version)
        assert db.execute("SELECT id, note, extra FROM entries").fetchall() == [
            (filled.id, "Note", None)
        ]
    assert _version(path) == len(MIGRATIONS) + 1

    [backup] = _backups(path)
    monkeypatch.undo()
    old = GouziStore(backup)
    assert old.get(filled.id) == filled
    old.close()


def test_database_of_first_release(filled: Entry, path: Path) -> None:
    """Une base de Gouzi 1.0 s'ouvre avec toutes ses saisies, après une copie."""
    with closing(sqlite3.connect(path)) as db:
        db.execute("DROP INDEX entries_by_creation")
        db.execute("PRAGMA user_version = 1")
    reopened = GouziStore(path)
    assert reopened.get(filled.id) == filled
    reopened.close()
    assert _version(path) == len(MIGRATIONS)
    assert len(_backups(path)) == 1


def test_failed_upgrade_changes_nothing(
    filled: Entry, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Si l'évolution échoue en route, l'ancienne base est intacte."""
    step = ("DELETE FROM entries", "INSERT INTO missing VALUES (1)")
    monkeypatch.setattr(migrations, "MIGRATIONS", (*MIGRATIONS, step))
    with pytest.raises(MigrationError):
        GouziStore(path)
    monkeypatch.undo()

    assert _version(path) == len(MIGRATIONS)
    reopened = GouziStore(path)
    assert reopened.get(filled.id) == filled
    reopened.close()


def test_broken_links_stop_the_upgrade(
    filled: Entry, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Une évolution qui casserait les liens entre tables est refusée."""
    monkeypatch.setattr(
        migrations, "MIGRATIONS", (*MIGRATIONS, ("DELETE FROM babies",))
    )
    with pytest.raises(MigrationError):
        GouziStore(path)
    assert _version(path) == len(MIGRATIONS)


def test_newer_database_is_left_alone(filled: Entry, path: Path) -> None:
    """Une base plus récente que Gouzi est refusée, sans y toucher."""
    with closing(sqlite3.connect(path)) as db:
        db.execute(f"PRAGMA user_version = {len(MIGRATIONS) + 1}")
    before = path.read_bytes()
    with pytest.raises(DatabaseTooNewError):
        GouziStore(path)
    assert path.read_bytes() == before


def test_damaged_file_is_left_alone(path: Path) -> None:
    """Un fichier abîmé n'est jamais remplacé par une base vide."""
    path.write_bytes(b"not a database" * 100)
    before = path.read_bytes()
    with pytest.raises(DatabaseDamagedError):
        GouziStore(path)
    assert path.read_bytes() == before


def test_partly_damaged_file_is_detected(filled: Entry, path: Path) -> None:
    """Un dégât au milieu du fichier est repéré dès l'ouverture."""
    content = bytearray(path.read_bytes())
    content[4096 : len(content)] = b"\xff" * (len(content) - 4096)
    path.write_bytes(content)
    with pytest.raises(DatabaseDamagedError):
        GouziStore(path)
    assert path.read_bytes() == content


def test_foreign_database_is_left_alone(path: Path) -> None:
    """La base d'un autre logiciel est refusée."""
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE other (id)")
    with pytest.raises(DatabaseDamagedError):
        GouziStore(path)
