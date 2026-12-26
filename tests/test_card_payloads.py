"""Rejoue contre la vraie intégration ce que la carte des formulaires envoie.

`tests/carte/envois.json` est partagé. Dans un navigateur, `carte.spec.js` vérifie
que la carte envoie exactement cela. Ici, on vérifie que Gouzi l'accepte, et que
les saisies données à la carte ont bien cette forme.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from custom_components.gouzi.store import GouziStore

from .conftest import Act, everything
from .test_card import Read, read

__all__ = ["read"]

FOLDER = Path(__file__).parent / "carte"
PAYLOADS = json.loads((FOLDER / "envois.json").read_text("utf-8"))
ENTRIES = json.loads((FOLDER / "saisies.json").read_text("utf-8"))


@pytest.mark.parametrize("name", PAYLOADS["apres_coup"])
async def test_late_entries_are_accepted(live: GouziStore, act: Act, name: str) -> None:
    """Chaque saisie après coup est enregistrée telle quelle."""
    sent = PAYLOADS["apres_coup"][name]
    await act("enregistrer_apres_coup", **sent)
    [entry] = everything(live)
    for field in sent.keys() & {"type", "subtype", "value", "details", "note"}:
        assert getattr(entry, field) == sent[field]


@pytest.mark.parametrize("name", PAYLOADS["visites"])
async def test_visits_are_accepted(live: GouziStore, act: Act, name: str) -> None:
    """Une visite se note à l'avance, telle que la carte l'envoie."""
    sent = PAYLOADS["visites"][name]
    await act("enregistrer_apres_coup", **sent)
    [visit] = everything(live)
    assert (visit.details, visit.note) == (sent["details"], sent.get("note"))


@pytest.mark.parametrize("name", PAYLOADS["corrections"])
async def test_corrections_are_accepted(
    live: GouziStore, act: Act, read: Read, name: str
) -> None:
    """La carte part d'une vraie saisie, et sa correction est acceptée."""
    scenario = PAYLOADS["corrections"][name]
    first = scenario["saisie"]
    entry_id = (await act(first["action"], **first["data"]))["entry_id"]
    shown: dict[str, Any] = (await read("entry", entry_id=entry_id))["result"]
    assert shown | {"entry_id": name} == ENTRIES[name]

    for sent in scenario["envois"]:
        target = {} if sent["action"] == "terminer" else {"entry_id": entry_id}
        await act(sent["action"], **target, **sent["data"])
    if name == "suppression":
        assert everything(live) == []
        return
    entry = live.get(entry_id)
    wanted = scenario["envois"][0]["data"]
    for field in wanted.keys() & {"subtype", "value", "details", "note"}:
        assert getattr(entry, field) == wanted[field]
    assert entry.ended_at is not None
