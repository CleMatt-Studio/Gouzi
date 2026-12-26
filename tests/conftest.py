"""Outils communs aux tests."""

from collections.abc import Awaitable, Callable, Iterator
from datetime import UTC, datetime, timedelta
from itertools import count
from pathlib import Path
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory

from homeassistant.core import Context, Event, HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant.common import MockConfigEntry, MockUser, async_capture_events

from custom_components.gouzi.const import (
    CONF_BABY_NAME,
    CONF_DAD_USER,
    CONF_MUM_USER,
    DOMAIN,
    EVENT_CHANGE,
)
from custom_components.gouzi.models import Baby, Entry, Source
from custom_components.gouzi.store import GouziStore

NOW = datetime(2026, 1, 15, 12, tzinfo=UTC)
_ids = count()


def make_entry(kind: str = "diaper", **changes: Any) -> Entry:
    """Créer une saisie fictive, valable par défaut."""
    defaults: dict[str, dict[str, Any]] = {
        "diaper": {"subtype": "pee"},
        "bottle": {"value": 90, "unit": "mL"},
        "sleep": {"subtype": "nap", "ended_at": None},
        "breastfeeding": {"ended_at": None},
        "medicine": {"details": {"name": "Sirop test"}},
        "cord": {"subtype": "cord_care"},
        "tummy_time": {"ended_at": None},
        "temperature": {"value": 37.2, "unit": "°C"},
        "weight": {"value": 3.4, "unit": "kg"},
        "height": {"value": 50, "unit": "cm"},
        "head": {"value": 35, "unit": "cm"},
        "note": {"note": "Une note"},
        "visit": {"details": {"function": "Pédiatre"}},
    }
    number = next(_ids)
    start = changes.get("started_at", NOW)
    values = {
        "id": f"entry-{number}",
        "baby_id": "baby",
        "type": kind,
        "started_at": start,
        "ended_at": start,
        "source": Source.DASHBOARD,
        "created_at": NOW,
        "updated_at": NOW,
    }
    return Entry(**(values | defaults.get(kind, {}) | changes))


def add(store: GouziStore, entry: Entry) -> Entry:
    """Enregistrer une saisie en un appui."""
    with store.tap(entry.author_id, NOW) as tap:
        return tap.add(entry)


def update(store: GouziStore, entry_id: str, now: datetime, **changes: Any) -> Entry:
    """Corriger une saisie en un appui."""
    with store.tap(None, now) as tap:
        return tap.update(entry_id, **changes)


def delete(store: GouziStore, entry_id: str, now: datetime) -> Entry:
    """Mettre une saisie à la corbeille en un appui."""
    with store.tap(None, now) as tap:
        return tap.delete(entry_id)


def restore(store: GouziStore, entry_id: str, now: datetime) -> Entry:
    """Sortir une saisie de la corbeille en un appui."""
    with store.tap(None, now) as tap:
        return tap.restore(entry_id)


async def install(hass: HomeAssistant, **answers: Any) -> MockConfigEntry:
    """Installer Gouzi."""
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_BABY_NAME: "Bébé test", **answers}
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    return entry


@pytest.fixture
def path(tmp_path: Path) -> Path:
    """Emplacement d'une base jetable."""
    return tmp_path / "gouzi.db"


@pytest.fixture
def store(path: Path) -> Iterator[GouziStore]:
    """Base vide avec un bébé fictif."""
    opened = GouziStore(path)
    opened.save_baby(Baby(id="baby", name="Bébé test"))
    yield opened
    opened.close()


type Act = Callable[..., Awaitable[dict[str, Any]]]


@pytest.fixture
async def gouzi(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> MockConfigEntry:
    """Gouzi installé, avec deux parents et une tierce personne."""
    freezer.move_to(NOW)
    await hass.config.async_set_time_zone("Europe/Paris")
    for user_id in ("dad", "mum", "nanny"):
        user = MockUser(id=user_id)
        # Un compte ordinaire de HA voit et commande toutes les entités.
        user.mock_policy({"entities": True})
        user.add_to_hass(hass)
    MockUser(id="admin", is_owner=True).add_to_hass(hass)
    return await install(hass, **{CONF_DAD_USER: "dad", CONF_MUM_USER: "mum"})


@pytest.fixture
def live(gouzi: MockConfigEntry) -> GouziStore:
    """Base de Gouzi installé."""
    store: GouziStore = gouzi.runtime_data.store
    return store


@pytest.fixture
def act(hass: HomeAssistant, gouzi: MockConfigEntry) -> Act:
    """Appeler une action au nom d'une personne."""

    async def call(name: str, user: str | None = "dad", **data: Any) -> dict[str, Any]:
        response = await hass.services.async_call(
            DOMAIN,
            name,
            data,
            blocking=True,
            context=Context(user_id=user),
            return_response=True,
        )
        assert response is not None
        return dict(response)

    return call


@pytest.fixture
def events(hass: HomeAssistant) -> list[Event]:
    """Événements annoncés par Gouzi."""
    return async_capture_events(hass, EVENT_CHANGE)


def everything(store: GouziStore) -> list[Entry]:
    """Lire toutes les saisies présentes."""
    return store.between("baby", NOW - timedelta(days=900), NOW + timedelta(days=900))


async def refused(key: str, call: Awaitable[Any]) -> None:
    """Vérifier qu'une action est refusée avec le bon message."""
    with pytest.raises(ServiceValidationError) as error:
        await call
    assert error.value.translation_key == key


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str) -> str:
    """Donner à chaque test son propre dossier de configuration."""
    return hass_tmp_config_dir
