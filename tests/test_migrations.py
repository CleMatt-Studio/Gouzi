"""Tests des évolutions du format de la base."""

import sqlite3
from contextlib import closing
from pathlib import Path
from shutil import copyfile

import pytest

from custom_components.gouzi import migrations
from custom_components.gouzi.migrations import (
    MIGRATIONS,
    DatabaseDamagedError,
    DatabaseTooNewError,
    LostEntriesError,
    MigrationError,
)
from custom_components.gouzi.models import Entry
from custom_components.gouzi.store import GouziStore

from .conftest import add, make_entry

RELEASED = sorted((Path(__file__).parent / "databases").glob("gouzi-*.db"))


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


def _rows(path: Path) -> dict[str, list[tuple[object, ...]]]:
    """Lire toutes les tables, ligne par ligne."""
    with closing(sqlite3.connect(path)) as db:
        tables = db.execute(
            "SELECT name FROM sqlite_schema"
            " WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        return {
            name: db.execute(f'SELECT * FROM "{name}" ORDER BY rowid').fetchall()
            for (name,) in tables
        }


@pytest.fixture(params=RELEASED, ids=lambda released: released.stem)
def released(request: pytest.FixtureRequest, path: Path) -> Path:
    """Une vraie base, remplie par une version déjà livrée de Gouzi."""
    copyfile(request.param, path)
    return path


def test_every_format_has_a_real_database() -> None:
    """Chaque ancien format est essayé sur une vraie base."""
    assert {_version(path) for path in RELEASED} == set(range(1, len(MIGRATIONS)))


def test_real_database_loses_nothing(released: Path) -> None:
    """Une vraie base ancienne s'ouvre, et chaque ligne est identique."""
    before = _rows(released)
    assert len(before["entries"]) > 200
    store = GouziStore(released)
    entries = store.everything("baby")
    store.close()

    # Une seule nouveauté : « fille ou garçon », vide.
    babies = [(*baby, None) for baby in before["babies"]]
    assert _rows(released) == before | {"babies": babies}
    assert _version(released) == len(MIGRATIONS)
    assert len(entries) == len(before["entries"])
    assert sum(entry.deleted_at is not None for entry in entries) == 1
    [backup] = _backups(released)
    assert _rows(backup) == before


@pytest.mark.parametrize(
    "loss",
    [
        "DELETE FROM entries WHERE type = 'bottle'",
        "DELETE FROM entries WHERE deleted_at IS NOT NULL",
        "DELETE FROM segments WHERE position = 1",
        "DELETE FROM settings",
        "UPDATE entries SET started_at = '2020-01-01T00:00:00+00:00'",
    ],
)
def test_upgrade_that_loses_entries_is_refused(
    released: Path, monkeypatch: pytest.MonkeyPatch, loss: str
) -> None:
    """S'il manque la moindre saisie, l'ancienne base reste en place."""
    before, version = _rows(released), _version(released)
    monkeypatch.setattr(migrations, "MIGRATIONS", (*MIGRATIONS, (loss,)))
    with pytest.raises(LostEntriesError):
        GouziStore(released)
    assert _rows(released) == before
    assert _version(released) == version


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
