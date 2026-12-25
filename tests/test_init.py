"""Tests du démarrage et de l'arrêt."""

import sqlite3
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.gouzi.const import (
    CONF_BABY_NAME,
    CONF_BIRTH_DATE,
    CONF_DAD_USER,
    CONF_MUM_USER,
    DATABASE,
)
from custom_components.gouzi.migrations import (
    DatabaseDamagedError,
    DatabaseTooNewError,
    LostEntriesError,
    MigrationError,
)
from custom_components.gouzi.store import EntryNotFoundError, GouziStore

from .conftest import add, delete, install, make_entry


async def test_restart_keeps_entries(hass: HomeAssistant) -> None:
    """Un redémarrage garde les saisies et le chrono en cours."""
    entry = await install(hass)
    assert entry.state is ConfigEntryState.LOADED
    timer = await hass.async_add_executor_job(
        add, entry.runtime_data.store, make_entry("sleep")
    )

    assert await hass.config_entries.async_reload(entry.entry_id)
    store: GouziStore = entry.runtime_data.store
    assert await hass.async_add_executor_job(store.running, "baby") == [timer]

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_reinstall_keeps_data(hass: HomeAssistant) -> None:
    """Désinstaller garde la base ; réinstaller ne change que les réponses données."""
    first = await install(
        hass,
        **{
            CONF_BIRTH_DATE: "2026-01-01",
            CONF_DAD_USER: "parent_a",
            CONF_MUM_USER: "parent_b",
        },
    )
    saved = await hass.async_add_executor_job(
        add, first.runtime_data.store, make_entry()
    )
    await hass.config_entries.async_remove(first.entry_id)
    database = Path(hass.config.path(DATABASE))
    assert await hass.async_add_executor_job(database.exists)

    second = await install(
        hass, **{CONF_BABY_NAME: "Autre nom", CONF_DAD_USER: "parent_c"}
    )
    store: GouziStore = second.runtime_data.store

    def check() -> None:
        assert store.get(saved.id) == saved
        [baby] = store.babies()
        assert (baby.name, baby.birth_date) == ("Autre nom", "2026-01-01")
        settings = store.settings()
        assert settings[CONF_DAD_USER] == "parent_c"
        assert settings[CONF_MUM_USER] == "parent_b"

    await hass.async_add_executor_job(check)


async def test_restart_keeps_later_changes(hass: HomeAssistant) -> None:
    """Un redémarrage ne remet pas les réponses de l'installation."""
    entry = await install(hass, **{CONF_DAD_USER: "parent_a"})
    await hass.async_add_executor_job(
        entry.runtime_data.store.save_settings, {CONF_DAD_USER: "parent_c"}
    )
    await hass.config_entries.async_reload(entry.entry_id)
    settings = await hass.async_add_executor_job(entry.runtime_data.store.settings)
    assert settings[CONF_DAD_USER] == "parent_c"


async def test_trash_is_emptied_every_day(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """La corbeille se vide sans redémarrer Home Assistant."""
    entry = await install(hass)
    store: GouziStore = entry.runtime_data.store
    old = await hass.async_add_executor_job(add, store, make_entry())
    await hass.async_add_executor_job(delete, store, old.id, dt_util.utcnow())

    freezer.tick(timedelta(days=9))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert await hass.async_add_executor_job(store.get, old.id)

    freezer.tick(timedelta(days=2))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    with pytest.raises(EntryNotFoundError):
        await hass.async_add_executor_job(store.get, old.id)


@pytest.mark.parametrize(
    ("error", "state", "key"),
    [
        (DatabaseTooNewError(), ConfigEntryState.SETUP_ERROR, "database_too_new"),
        (DatabaseDamagedError(), ConfigEntryState.SETUP_ERROR, "database_damaged"),
        (LostEntriesError(), ConfigEntryState.SETUP_ERROR, "entries_missing"),
        (MigrationError(), ConfigEntryState.SETUP_ERROR, "migration_failed"),
        (
            sqlite3.OperationalError(),
            ConfigEntryState.SETUP_RETRY,
            "database_unavailable",
        ),
    ],
)
async def test_clear_message_when_database_fails(
    hass: HomeAssistant, error: Exception, state: ConfigEntryState, key: str
) -> None:
    """Chaque problème de base affiche son propre message."""
    with patch("custom_components.gouzi.GouziStore", side_effect=error):
        entry = await install(hass)
    assert entry.state is state
    assert entry.error_reason_translation_key == key


async def test_store_is_closed_when_start_fails(hass: HomeAssistant) -> None:
    """Un démarrage raté ne laisse pas la base ouverte."""
    with (
        patch.object(GouziStore, "purge_trash", side_effect=sqlite3.OperationalError),
        patch.object(GouziStore, "close", autospec=True) as close,
    ):
        entry = await install(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    close.assert_called_once()
