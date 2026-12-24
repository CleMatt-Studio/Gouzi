"""Tests de la sauvegarde, de la restauration et de l'export."""

import csv
import io
import json
import shutil
import sqlite3
import tarfile
from contextlib import closing
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from homeassistant.components.backup.const import DATA_MANAGER
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.gouzi.safety import copy_path, make_copy, recover, remove_copy
from custom_components.gouzi.store import GouziStore

from .conftest import Act, add, make_entry, refused


def _names(folder: Path) -> set[str]:
    """Lister les fichiers d'un dossier."""
    return {file.name for file in folder.iterdir()}


async def test_real_backup_and_restore(
    hass: HomeAssistant, act: Act, live: GouziStore, tmp_path: Path
) -> None:
    """Une vraie sauvegarde de HA se restaure ailleurs, chrono compris."""
    await act("enregistrer", type="diaper", subtype="pee", note="Une note")
    await act("demarrer", type="breastfeeding", side="left")
    expected = await hass.async_add_executor_job(live.everything, "baby")

    assert await async_setup_component(hass, "backup", {})
    await hass.async_block_till_done()
    manager = hass.data[DATA_MANAGER]
    await manager.async_create_backup(
        agent_ids=["backup.local"],
        include_addons=None,
        include_all_addons=False,
        include_database=False,
        include_folders=None,
        include_homeassistant=True,
        name="Test",
        password=None,
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    def restore() -> None:
        [archive] = Path(hass.config.path("backups")).glob("*.tar")
        restored = tmp_path / "restored"
        with tarfile.open(archive) as outer:
            name = next(name for name in outer.getnames() if "homeassistant" in name)
            inner = outer.extractfile(name)
            assert inner is not None
            with tarfile.open(fileobj=inner, mode="r:gz") as files:
                files.extractall(restored, filter="data")
        database = restored / "data" / "gouzi.db"
        assert copy_path(database).exists()
        assert not list(database.parent.glob("*.log"))
        # Le pire cas : la base copiée par HA est inutilisable.
        database.write_bytes(b"x" * 5000)
        recover(database)
        store = GouziStore(database)
        assert store.everything("baby") == expected
        assert len(store.running("baby")) == 1
        store.close()
        # Rien ne reste sur l'installation d'origine.
        assert not copy_path(Path(hass.config.path("gouzi.db"))).exists()

    await hass.async_add_executor_job(restore)


def test_copy_includes_everything_confirmed(store: GouziStore, path: Path) -> None:
    """La copie contient les saisies, et on peut en ajouter pendant ce temps."""
    first = add(store, make_entry())
    make_copy(path)
    second = add(store, make_entry())
    copy = GouziStore(copy_path(path))
    assert copy.everything("baby") == [first]
    copy.close()
    assert store.everything("baby") == [first, second]
    remove_copy(path)
    store.close()
    assert _names(path.parent) == {"gouzi.db"}


def test_restored_copy_replaces_the_live_file(store: GouziStore, path: Path) -> None:
    """Après une restauration, la copie sert et l'autre base reste à côté."""
    first = add(store, make_entry())
    make_copy(path)
    add(store, make_entry())
    store.close()
    # Le témoin n'est pas dans l'archive.
    path.with_name("gouzi-sauvegarde-en-cours.log").unlink()
    recover(path)
    reopened = GouziStore(path)
    assert reopened.everything("baby") == [first]
    reopened.close()
    [aside] = path.parent.glob("gouzi-ecartee-*.db")
    other = GouziStore(aside)
    assert len(other.everything("baby")) == 2
    other.close()


def test_restore_with_leftover_journal(
    store: GouziStore, path: Path, tmp_path: Path
) -> None:
    """Un journal resté à côté de l'ancienne base n'abîme pas la copie."""
    first = add(store, make_entry())
    make_copy(path)
    add(store, make_entry())
    restored = tmp_path / "restored" / "gouzi.db"
    restored.parent.mkdir()
    for file in (path, path.with_name("gouzi.db-wal"), copy_path(path)):
        shutil.copy(file, restored.parent)
    recover(restored)
    assert not restored.with_name("gouzi.db-wal").exists()
    reopened = GouziStore(restored)
    assert reopened.everything("baby") == [first]
    reopened.close()


def test_power_cut_during_backup(store: GouziStore, path: Path) -> None:
    """Un arrêt pendant la sauvegarde ne ramène pas à la copie, plus ancienne."""
    make_copy(path)
    add(store, make_entry())
    store.close()
    recover(path)
    reopened = GouziStore(path)
    assert len(reopened.everything("baby")) == 1
    reopened.close()
    assert _names(path.parent) == {"gouzi.db"}


def test_copy_from_newer_version_is_kept(store: GouziStore, path: Path) -> None:
    """Une sauvegarde d'un Gouzi plus récent attend la mise à jour, intacte."""
    make_copy(path)
    store.close()
    path.with_name("gouzi-sauvegarde-en-cours.log").unlink()
    copy = copy_path(path)
    with closing(sqlite3.connect(copy, autocommit=True)) as db:
        db.execute("PRAGMA user_version = 99")
    before = copy.read_bytes()
    recover(path)
    assert copy.read_bytes() == before


def test_damaged_copy_is_ignored(store: GouziStore, path: Path) -> None:
    """Une copie abîmée ne remplace pas une bonne base."""
    entry = add(store, make_entry())
    store.close()
    copy_path(path).write_bytes(b"x" * 5000)
    recover(path)
    reopened = GouziStore(path)
    assert reopened.get(entry.id) == entry
    reopened.close()


async def test_failed_copy_does_not_stop_the_backup(
    hass: HomeAssistant, gouzi: MockConfigEntry, caplog: pytest.LogCaptureFixture
) -> None:
    """Un problème de Gouzi ne prive pas la maison de sa sauvegarde."""
    from custom_components.gouzi import backup

    with patch.object(backup, "make_copy", side_effect=sqlite3.OperationalError):
        await backup.async_pre_backup(hass)
    assert "Copie propre impossible" in caplog.text
    await hass.config_entries.async_unload(gouzi.entry_id)
    await backup.async_pre_backup(hass)
    copy = copy_path(Path(hass.config.path("gouzi.db")))
    assert not await hass.async_add_executor_job(copy.exists)


async def test_export(hass: HomeAssistant, act: Act) -> None:
    """L'export contient tout, et le CSV s'ouvre dans un tableur."""
    hass.config.language = "fr"
    deleted = await act("enregistrer", type="vitamin_d")
    await act("supprimer", entry_id=deleted["entry_id"])
    await act(
        "enregistrer_apres_coup",
        type="breastfeeding",
        started_at="2026-01-15 09:00",
        left_minutes=12,
        note="=1+1",
    )
    await refused("parents_only", act("exporter", "nanny"))
    files = (await act("exporter"))["files"]

    def read() -> tuple[Any, str]:
        document, table = (Path(hass.config.path(name)) for name in files)
        return json.loads(document.read_text("utf-8")), table.read_text("utf-8-sig")

    document, table = await hass.async_add_executor_job(read)
    assert document["baby"]["name"] == "Bébé test"
    assert len(document["entries"]) == 2
    feeding = document["entries"][0]
    assert feeding["started_at"] == "2026-01-15T09:00:00+01:00"
    assert (feeding["left_seconds"], feeding["note"]) == (720, "=1+1")

    [line] = csv.DictReader(io.StringIO(table), delimiter=";")
    assert line["Début"] == "2026-01-15 09:00:00"
    assert (line["Saisie"], line["Gauche (min)"]) == ("Tétée", "12")
    assert (line["Note"], line["Auteur"]) == ("'=1+1", "Papa")


async def test_export_without_disk_space(
    hass: HomeAssistant, gouzi: MockConfigEntry
) -> None:
    """Un export raté le dit clairement."""
    with (
        patch("custom_components.gouzi.runtime.export", side_effect=OSError),
        pytest.raises(HomeAssistantError) as error,
    ):
        await gouzi.runtime_data.async_export(Context(user_id="dad"))
    assert error.value.translation_key == "export_failed"


def test_ordinary_start(store: GouziStore, path: Path) -> None:
    """Sans copie, le démarrage ne touche à rien."""
    entry = add(store, make_entry())
    store.close()
    recover(path)
    reopened = GouziStore(path)
    assert reopened.get(entry.id) == entry
    reopened.close()
