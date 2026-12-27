"""Actions de Gouzi, appelables par le dashboard et les automatisations."""

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import probatio

from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .catalog import TEXT_LENGTH
from .const import (
    CONF_BABY_NAME,
    CONF_BIRTH_DATE,
    CONF_DAD_USER,
    CONF_MUM_USER,
    CONF_SEX,
    DOMAIN,
)
from .install import async_reset_dashboard
from .journal import Journal
from .models import Entry, Side, Source
from .runtime import find_gouzi

# Nombre de médicaments et de médecins favoris.
MEDICINES = 6
DOCTORS = 6

_MINUTES = probatio.All(probatio.Coerce(float), probatio.Range(min=0, max=1440))
_DETAILS = probatio.Schema({cv.string: probatio.Any(bool, str)})

_SOURCE = {probatio.Optional("source"): probatio.Coerce(Source)}
_SIDE = {probatio.Optional("side"): probatio.Coerce(Side)}
_FEEDING = {probatio.Optional("type", default="breastfeeding"): cv.string}
_PRESET = {
    probatio.Optional("preset"): probatio.All(
        probatio.Coerce(int), probatio.Range(min=1, max=MEDICINES)
    )
}
_TEXT = probatio.All(cv.string, str.strip, probatio.Length(min=1, max=TEXT_LENGTH))
_MEDICINES = {
    probatio.Required("favorites"): probatio.All(
        [{probatio.Required("name"): _TEXT, probatio.Optional("dose"): _TEXT}],
        probatio.Length(max=MEDICINES),
    )
}
_DOCTORS = {
    probatio.Required("favorites"): probatio.All(
        [{probatio.Required("function"): _TEXT, probatio.Optional("name"): _TEXT}],
        probatio.Length(max=DOCTORS),
    )
}
_ENTRY_ID = {probatio.Required("entry_id"): cv.string}
_VALUES = {
    probatio.Optional("subtype"): cv.string,
    probatio.Optional("value"): probatio.Coerce(float),
    probatio.Optional("details"): _DETAILS,
    probatio.Optional("note"): probatio.Any(None, cv.string),
    probatio.Optional("starred"): cv.boolean,
}
_TIMES = {
    probatio.Exclusive("ended_at", "end"): cv.datetime,
    probatio.Exclusive("duration", "end"): _MINUTES,
    probatio.Optional("left_minutes"): _MINUTES,
    probatio.Optional("right_minutes"): _MINUTES,
}
_IDENTITY = {
    probatio.Optional(CONF_BABY_NAME): probatio.All(
        cv.string, str.strip, probatio.Length(min=1)
    ),
    probatio.Optional(CONF_BIRTH_DATE): probatio.Any(None, cv.date),
    probatio.Optional(CONF_SEX): probatio.Any(None, "girl", "boy"),
    probatio.Optional(CONF_DAD_USER): probatio.Any(None, cv.string),
    probatio.Optional(CONF_MUM_USER): probatio.Any(None, cv.string),
}


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Déclarer les actions."""

    def register(
        name: str,
        schema: dict[Any, Any],
        action: Callable[[Journal, dict[str, Any]], Entry | None],
    ) -> None:
        """Déclarer une action qui change le journal."""

        async def handle(call: ServiceCall) -> ServiceResponse:
            data = dict(call.data)
            source = data.pop("source", None)
            entry, tap_id = await find_gouzi(hass).async_tap(
                call.context, lambda journal: action(journal, data), source
            )
            if not call.return_response:
                return None
            return {"entry_id": entry.id if entry else None, "tap_id": tap_id}

        hass.services.async_register(
            DOMAIN,
            name,
            handle,
            schema=probatio.Schema(schema),
            supports_response=SupportsResponse.OPTIONAL,
        )

    kind = {probatio.Required("type"): cv.string}
    start = {probatio.Required("started_at"): cv.datetime}
    register(
        "enregistrer",
        kind | _PRESET | _VALUES | _SOURCE,
        lambda journal, data: journal.log(data.pop("type"), **data),
    )
    register(
        "enregistrer_apres_coup",
        kind | start | _TIMES | _VALUES | _SOURCE,
        lambda journal, data: journal.log_past(data.pop("type"), **_times(data)),
    )
    register(
        "demarrer",
        kind | _SIDE | _SOURCE,
        lambda journal, data: journal.start(data["type"], data.get("side")),
    )
    register(
        "ajuster",
        {
            probatio.Required("amount"): probatio.All(
                probatio.Coerce(float), probatio.Range(min=-500, max=500)
            ),
            probatio.Optional("entry_id"): cv.string,
        },
        lambda journal, data: journal.adjust(data["amount"], data.get("entry_id")),
    )
    register(
        "avancer_debut",
        kind
        | {
            probatio.Optional("minutes", default=5): probatio.All(
                probatio.Coerce(float), probatio.Range(min=1, max=120)
            )
        },
        lambda journal, data: journal.start_earlier(data["type"], data["minutes"]),
    )
    register("pause", _FEEDING, lambda journal, data: journal.pause(data["type"]))
    register("reprendre", _FEEDING, lambda journal, data: journal.resume(data["type"]))
    register(
        "changer_cote",
        _FEEDING | _SIDE,
        lambda journal, data: journal.switch_side(data["type"], data.get("side")),
    )
    register(
        "terminer",
        kind | {probatio.Optional("ended_at"): cv.datetime},
        lambda journal, data: journal.finish(
            data["type"], _times(data).get("ended_at")
        ),
    )
    register("abandonner", kind, lambda journal, data: journal.abandon(data["type"]))
    register(
        "modifier",
        _ENTRY_ID | {probatio.Optional("started_at"): cv.datetime} | _TIMES | _VALUES,
        _edit,
    )
    register(
        "supprimer",
        _ENTRY_ID,
        lambda journal, data: journal.delete(data["entry_id"]),
    )
    register(
        "restaurer",
        _ENTRY_ID,
        lambda journal, data: journal.restore(data["entry_id"]),
    )

    async def change_identity(call: ServiceCall) -> None:
        """Changer le nom du bébé, sa date de naissance ou les parents."""
        await find_gouzi(hass).async_change_identity(call.context, **call.data)

    hass.services.async_register(
        DOMAIN, "identite", change_identity, schema=probatio.Schema(_IDENTITY)
    )

    def register_favorites(name: str, setting: str, schema: dict[Any, Any]) -> None:
        """Déclarer une action qui remplace une liste de favoris."""

        async def change(call: ServiceCall) -> None:
            await find_gouzi(hass).async_change_settings(
                call.context, **{setting: call.data["favorites"]}
            )

        hass.services.async_register(
            DOMAIN, name, change, schema=probatio.Schema(schema)
        )

    register_favorites("medicaments_favoris", "medicines", _MEDICINES)
    register_favorites("medecins_favoris", "doctors", _DOCTORS)

    async def export(call: ServiceCall) -> ServiceResponse:
        """Exporter toutes les saisies."""
        files = await find_gouzi(hass).async_export(call.context)
        return {"files": [*files]} if call.return_response else None

    hass.services.async_register(
        DOMAIN,
        "exporter",
        export,
        schema=probatio.Schema({}),
        supports_response=SupportsResponse.OPTIONAL,
    )

    async def reset_dashboard(call: ServiceCall) -> ServiceResponse:
        """Remettre le dashboard livré avec Gouzi."""
        gouzi = find_gouzi(hass)
        await gouzi.async_check_parent(call.context)
        copy = await async_reset_dashboard(hass, gouzi.config_entry)
        return {"copy": copy} if call.return_response else None

    hass.services.async_register(
        DOMAIN,
        "retablir_dashboard",
        reset_dashboard,
        schema=probatio.Schema({}),
        supports_response=SupportsResponse.OPTIONAL,
    )
    register("annuler", {probatio.Optional("tap_id"): cv.string}, _undo)


def _edit(journal: Journal, data: dict[str, Any]) -> Entry:
    """Corriger une saisie."""
    entry_id = data.pop("entry_id")
    if "duration" in data and "started_at" not in data:
        data["started_at"] = journal.tap.get(entry_id).started_at
    return journal.edit(entry_id, **_times(data))


def _undo(journal: Journal, data: dict[str, Any]) -> None:
    """Annuler un appui."""
    journal.undo(data.get("tap_id"))


def _times(data: dict[str, Any]) -> dict[str, Any]:
    """Traduire les minutes et les heures locales du formulaire."""
    for name in ("started_at", "ended_at"):
        if name in data:
            data[name] = dt_util.as_utc(data[name])
    if (duration := data.pop("duration", None)) is not None:
        data["ended_at"] = data["started_at"] + timedelta(minutes=duration)
    for side in ("left", "right"):
        if (minutes := data.pop(f"{side}_minutes", None)) is not None:
            data[f"{side}_seconds"] = round(minutes * 60)
    return data
