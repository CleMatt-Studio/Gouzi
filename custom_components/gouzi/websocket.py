"""Lectures de la carte des formulaires. Elle écrit par les actions."""

from collections.abc import Callable, Coroutine, Iterable
from datetime import date
from pathlib import Path
from typing import Any

import probatio

from homeassistant.components import websocket_api
from homeassistant.components.websocket_api import ActiveConnection
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .catalog import needs_check
from .const import DOMAIN
from .curves import read_curves
from .documents.style import months_between
from .documents.visit import visit_period
from .figures import day_limits
from .models import Entry
from .runtime import Gouzi, describe, find_gouzi, refusal
from .settings import is_parent
from .store import EntryNotFoundError

type Message = dict[str, Any]
type Reader = Callable[
    [HomeAssistant, Gouzi, ActiveConnection, Message], Coroutine[Any, Any, Any]
]


@callback
def async_setup_websocket(hass: HomeAssistant) -> None:
    """Déclarer les lectures."""
    for name, schema, reader in (
        ("entry", {probatio.Required("entry_id"): str}, _entry),
        ("day", {probatio.Required("day"): cv.date}, _day),
        ("checks", {}, _checks),
        ("trash", {}, _trash),
        ("identity", {}, _identity),
        ("relay", {}, _relay),
        ("visits", {probatio.Optional("entry_id"): str}, _visits),
        ("album", {}, _album),
        (
            "curve",
            {probatio.Required("kind"): probatio.In(("weight", "height", "head"))},
            _curve,
        ),
    ):
        command = f"{DOMAIN}/{name}"
        websocket_api.async_register_command(
            hass,
            command,
            _handler(reader),
            websocket_api.BASE_COMMAND_MESSAGE_SCHEMA.extend(
                {probatio.Required("type"): command, **schema}
            ),
        )


def _handler(reader: Reader) -> websocket_api.const.WebSocketCommandHandler:
    """Répondre à une lecture, ou dire pourquoi c'est impossible."""

    @websocket_api.async_response
    async def handle(
        hass: HomeAssistant, connection: ActiveConnection, msg: Message
    ) -> None:
        try:
            result = await reader(hass, find_gouzi(hass), connection, msg)
        except EntryNotFoundError:
            connection.send_error(
                msg["id"],
                websocket_api.ERR_NOT_FOUND,
                "Entry not found",
                translation_domain=DOMAIN,
                translation_key="entry_not_found",
            )
        else:
            connection.send_result(msg["id"], result)

    return handle


async def _entry(
    hass: HomeAssistant, gouzi: Gouzi, connection: ActiveConnection, msg: Message
) -> dict[str, Any]:
    """Lire une saisie entière, avec sa note."""
    entry = await hass.async_add_executor_job(gouzi.store.get, msg["entry_id"])
    return {
        **describe(entry),
        "note": entry.note,
        "title": gouzi.display.title(entry),
        "author": gouzi.display.author(entry),
        "needs_check": gouzi.row(entry)["needs_check"],
        "can_edit": _can_edit(gouzi, entry, connection),
    }


async def _day(
    hass: HomeAssistant, gouzi: Gouzi, connection: ActiveConnection, msg: Message
) -> list[dict[str, Any]]:
    """Lire les saisies d'un jour, la plus récente d'abord."""
    start, end = day_limits(msg["day"], dt_util.get_default_time_zone())
    entries = await hass.async_add_executor_job(
        gouzi.store.between, gouzi.baby.id, start, end
    )
    return _rows(gouzi, reversed(entries), connection)


async def _checks(
    hass: HomeAssistant, gouzi: Gouzi, connection: ActiveConnection, msg: Message
) -> list[dict[str, Any]]:
    """Lire les durées à vérifier, même anciennes, la plus récente d'abord."""
    now = dt_util.utcnow()
    entries = await hass.async_add_executor_job(gouzi.store.everything, gouzi.baby.id)
    doubtful = [
        entry
        for entry in entries
        if entry.deleted_at is None and needs_check(entry, now)
    ]
    doubtful.sort(key=lambda entry: entry.started_at, reverse=True)
    return _rows(gouzi, doubtful, connection)


async def _trash(
    hass: HomeAssistant, gouzi: Gouzi, connection: ActiveConnection, msg: Message
) -> list[dict[str, Any]]:
    """Lire la corbeille, la dernière suppression d'abord."""
    _require_parent(gouzi, connection)
    entries = await hass.async_add_executor_job(gouzi.store.trash, gouzi.baby.id)
    entries.sort(key=lambda entry: entry.updated_at, reverse=True)
    return _rows(gouzi, entries, connection)


async def _relay(
    hass: HomeAssistant, gouzi: Gouzi, connection: ActiveConnection, msg: Message
) -> list[dict[str, Any]]:
    """Lire ce que les autres ont noté depuis ma dernière saisie, notes comprises."""
    entries = gouzi.data.unseen(connection.user.id)
    entries.sort(key=lambda entry: entry.started_at, reverse=True)
    rows = _rows(gouzi, entries, connection)
    return [
        row | {"note": entry.note} for row, entry in zip(rows, entries, strict=True)
    ]


async def _identity(
    hass: HomeAssistant, gouzi: Gouzi, connection: ActiveConnection, msg: Message
) -> dict[str, Any]:
    """Lire le bébé, les parents et les comptes possibles."""
    _require_parent(gouzi, connection)
    return {
        "baby_name": gouzi.baby.name,
        "birth_date": gouzi.baby.birth_date,
        "sex": gouzi.baby.sex,
        "dad_user": gouzi.settings.dad_user,
        "mum_user": gouzi.settings.mum_user,
        "accounts": [
            {"id": user.id, "name": user.name}
            for user in await hass.auth.async_get_users()
            if user.is_active and not user.system_generated
        ],
    }


async def _visits(
    hass: HomeAssistant, gouzi: Gouzi, connection: ActiveConnection, msg: Message
) -> dict[str, Any]:
    """Lire les médecins favoris, les visites à venir et ce que dira le résumé.

    Le résumé est celui de la visite choisie, ou de maintenant.
    """
    now, time_zone = dt_util.utcnow(), dt_util.get_default_time_zone()
    entries = await hass.async_add_executor_job(gouzi.store.everything, gouzi.baby.id)
    chosen = next(
        (
            entry
            for entry in entries
            if entry.id == msg.get("entry_id") and entry.type == "visit"
        ),
        None,
    )
    today, _ = day_limits(now.astimezone(time_zone).date(), time_zone)
    period = visit_period(entries, chosen, _born(gouzi), now, time_zone)
    return {
        "doctors": [dict(doctor) for doctor in gouzi.settings.doctors],
        "coming": _rows(
            gouzi,
            (
                entry
                for entry in entries
                if entry.type == "visit"
                and entry.deleted_at is None
                and entry.started_at >= today
            ),
            connection,
        ),
        "previous": period.since.isoformat() if period.since else None,
        "questions": len(period.questions(entries)),
        "can_prepare": is_parent(connection.user, gouzi.settings),
    }


async def _album(
    hass: HomeAssistant, gouzi: Gouzi, connection: ActiveConnection, msg: Message
) -> dict[str, Any]:
    """Dire si l'album peut être préparé, et ce qu'il contiendra."""
    _require_parent(gouzi, connection)
    notes = await hass.async_add_executor_job(gouzi.store.all_of, gouzi.baby.id, "note")
    born, today = _born(gouzi), dt_util.now().date()
    return {
        "born": born is not None and born <= today,
        "souvenirs": sum(note.starred for note in notes),
        # Après un an, on choisit entre la première année et toute l'histoire.
        "year": born is not None and months_between(born, today) >= 12,
    }


async def _curve(
    hass: HomeAssistant, gouzi: Gouzi, connection: ActiveConnection, msg: Message
) -> dict[str, Any]:
    """Lire toutes les valeurs d'une mesure et ses courbes de référence."""
    baby, kind = gouzi.baby, msg["kind"]
    entries = await hass.async_add_executor_job(gouzi.store.all_of, baby.id, kind)
    folder = Path(hass.config.path())
    return {
        "birth_date": baby.birth_date,
        "sex": baby.sex,
        "points": [
            {
                "day": dt_util.as_local(entry.started_at).date().isoformat(),
                "value": entry.value,
            }
            for entry in entries
        ],
        "reference": await hass.async_add_executor_job(
            read_curves, folder, baby.sex, kind
        ),
    }


def _born(gouzi: Gouzi) -> date | None:
    """Lire la date de naissance."""
    return dt_util.parse_date(gouzi.baby.birth_date or "")


def _rows(
    gouzi: Gouzi, entries: Iterable[Entry], connection: ActiveConnection
) -> list[dict[str, Any]]:
    """Décrire des saisies comme dans le journal."""
    return [
        gouzi.row(entry) | {"can_edit": _can_edit(gouzi, entry, connection)}
        for entry in entries
    ]


def _can_edit(gouzi: Gouzi, entry: Entry, connection: ActiveConnection) -> bool:
    """Dire si la carte peut proposer de corriger. L'action vérifie de nouveau."""
    user = connection.user
    return entry.author_id == user.id or is_parent(user, gouzi.settings)


def _require_parent(gouzi: Gouzi, connection: ActiveConnection) -> None:
    """Refuser la tierce personne."""
    if not is_parent(connection.user, gouzi.settings):
        raise refusal("parents_only")
