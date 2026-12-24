"""Tests de la carte des formulaires : ses lectures, ses droits et ses textes."""

import json
import re
from collections.abc import Awaitable, Callable
from typing import Any

import pytest

from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import CLIENT_ID, MockConfigEntry
from pytest_homeassistant.typing import WebSocketGenerator

from .conftest import Act
from .test_package import INTEGRATION

type Read = Callable[..., Awaitable[dict[str, Any]]]


@pytest.fixture
def read(
    hass: HomeAssistant, gouzi: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> Read:
    """Lire comme le fait la carte, au nom d'une personne."""

    async def call(command: str, user: str = "dad", **data: Any) -> dict[str, Any]:
        account = await hass.auth.async_get_user(user)
        assert account is not None
        token = await hass.auth.async_create_refresh_token(account, CLIENT_ID)
        client = await hass_ws_client(hass, hass.auth.async_create_access_token(token))
        await client.send_json_auto_id({"type": f"gouzi/{command}", **data})
        response: dict[str, Any] = await client.receive_json()
        return response

    return call


async def test_card_is_served(
    hass: HomeAssistant, gouzi: MockConfigEntry, hass_client_no_auth: Any
) -> None:
    """La carte est livrée avec l'intégration, sans rien à installer."""
    client = await hass_client_no_auth()
    response = await client.get("/gouzi/gouzi.js")
    assert response.status == 200
    assert "gouzi-card" in await response.text()


async def test_read_entry(act: Act, read: Read) -> None:
    """La carte lit la note, et sait qui peut corriger."""
    entry_id = (await act("enregistrer", type="vitamin_d", note="Une note"))["entry_id"]
    entry = (await read("entry", entry_id=entry_id))["result"]
    assert (entry["title"], entry["note"]) == ("Vitamin D", "Une note")
    assert (entry["author"], entry["can_edit"]) == ("Dad", True)
    assert (await read("entry", "mum", entry_id=entry_id))["result"]["can_edit"]
    assert not (await read("entry", "nanny", entry_id=entry_id))["result"]["can_edit"]

    error = (await read("entry", entry_id="unknown"))["error"]
    assert error["translation_key"] == "entry_not_found"


async def test_read_day(act: Act, read: Read) -> None:
    """La carte retrouve un jour ancien, dans l'ordre inverse."""
    for hour in ("08:00", "23:30"):
        await act(
            "enregistrer_apres_coup",
            "nanny",
            type="diaper",
            subtype="pee",
            started_at=f"2025-06-10 {hour}",
        )
    rows = (await read("day", "nanny", day="2025-06-10"))["result"]
    assert [row["started_at"] for row in rows] == [
        "2025-06-10T21:30:00+00:00",
        "2025-06-10T06:00:00+00:00",
    ]
    assert all(row["can_edit"] for row in rows)
    assert (await read("day", day="2025-06-11"))["result"] == []


async def test_read_trash(act: Act, read: Read) -> None:
    """Seuls les parents voient la corbeille."""
    entry_id = (await act("enregistrer", type="vitamin_d"))["entry_id"]
    await act("supprimer", entry_id=entry_id)
    [row] = (await read("trash"))["result"]
    assert row["entry_id"] == entry_id
    error = (await read("trash", "nanny"))["error"]
    assert error["translation_key"] == "parents_only"


async def test_read_identity(read: Read) -> None:
    """Les parents choisissent parmi les comptes de Home Assistant."""
    identity = (await read("identity", "mum"))["result"]
    assert (identity["baby_name"], identity["dad_user"]) == ("Bébé test", "dad")
    assert {"dad", "mum", "nanny"} <= {user["id"] for user in identity["accounts"]}
    error = (await read("identity", "nanny"))["error"]
    assert error["translation_key"] == "parents_only"


async def test_stopped(hass: HomeAssistant, gouzi: MockConfigEntry, read: Read) -> None:
    """Quand Gouzi est arrêté, la carte le dit."""
    await hass.config_entries.async_unload(gouzi.entry_id)
    error = (await read("day", day="2025-06-11"))["error"]
    assert error["translation_key"] == "not_loaded"


def test_every_text_exists() -> None:
    """Chaque texte de la carte existe, et aucun ne sert à rien."""
    script = (INTEGRATION / "frontend" / "gouzi.js").read_text("utf-8")
    text = (INTEGRATION / "translations" / "fr.json").read_text("utf-8")
    texts = json.loads(text)["selector"]["form"]["options"]
    used = set(re.findall(r'"([a-z_]+)"', script)) | set(
        re.findall(r"^  ([a-z_]+): \[", script, re.MULTILINE)
    )
    buttons = script.split("const BUTTONS = {")[1].split("};")[0]
    opened = {f"open_{name}" for name in re.findall(r"^  (\w+): \[", buttons, re.M)}
    assert texts.keys() - used - opened == set()
    direct = set(re.findall(r'this\._t\("([a-z_]+)"\)', script))
    assert direct | opened <= texts.keys()


async def test_read_relay(act: Act, read: Read) -> None:
    """Chacun lit ce que les autres ont noté depuis sa dernière saisie."""
    await act("enregistrer", "mum", type="note", note="Avant", starred=True)
    assert (await read("relay", "mum"))["result"] == []
    [row] = (await read("relay", "dad"))["result"]
    assert (row["title"], row["note"], row["can_edit"]) == ("⭐ Note", "Avant", True)
    [row] = (await read("relay", "nanny"))["result"]
    assert not row["can_edit"]
