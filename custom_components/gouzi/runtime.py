"""Gouzi en fonctionnement : le lien entre Home Assistant et la base."""

import asyncio
import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path
from typing import Any, cast, override

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .catalog import CATALOG, InvalidEntryError
from .const import (
    CONF_BABY_NAME,
    CONF_BIRTH_DATE,
    CONF_DAD_USER,
    CONF_MUM_USER,
    CONF_SEX,
    DOMAIN,
    EVENT_CHANGE,
)
from .display import Display, async_load_display
from .export import FOLDER, export
from .figures import Day, Snapshot, take_snapshot
from .history import History
from .journal import ActionError, Actor, Journal
from .models import Baby, Entry, Source
from .settings import Settings, is_parent
from .store import (
    Change,
    ChangedSinceError,
    EntryNotFoundError,
    GouziStore,
    NothingToUndoError,
    TimerRunningError,
)
from .trends import Trends

type GouziConfigEntry = ConfigEntry[Gouzi]

_LOGGER = logging.getLogger(__name__)
UNDO_BANNER = timedelta(seconds=10)

_ERRORS: dict[type[Exception], str] = {
    EntryNotFoundError: "entry_not_found",
    TimerRunningError: "timer_running",
    NothingToUndoError: "nothing_to_undo",
    ChangedSinceError: "changed_since",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Undoable:
    """Un appui que le bandeau propose d'annuler."""

    tap_id: str
    entry_id: str
    label: str
    cancel: CALLBACK_TYPE


class Gouzi(DataUpdateCoordinator[Snapshot]):
    """Applique les actions, annonce ce qui a changé et met à jour les entités."""

    config_entry: GouziConfigEntry
    display: Display

    def __init__(
        self,
        hass: HomeAssistant,
        entry: GouziConfigEntry,
        store: GouziStore,
        baby: Baby,
        settings: Settings,
    ) -> None:
        """Relier Gouzi à sa base."""
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN, always_update=False
        )
        self.store = store
        self.baby = baby
        self.settings = settings
        # Pour chaque personne, le dernier appui que le bandeau propose d'annuler.
        self.undoable: dict[str, Undoable] = {}
        self.trends = Trends(hass)
        self._history = History(store, baby.id)
        # Saisies à relire : ce qu'elles étaient, et ce qu'elles sont devenues.
        self._changed: list[Entry] = []
        self._reading = asyncio.Lock()

    async def _async_update_data(self) -> Snapshot:
        """Relire la base. Une lecture à la fois, pour finir sur la plus récente."""
        async with self._reading:
            self.display = await async_load_display(self.hass, self.settings)
            changed, self._changed = self._changed, []
            time_zone = dt_util.get_default_time_zone()
            try:
                snapshot, days = await self.hass.async_add_executor_job(
                    self._read, changed, time_zone, self.settings
                )
            except sqlite3.Error as err:
                self._history.forget()
                raise UpdateFailed(
                    translation_domain=DOMAIN, translation_key="database_unavailable"
                ) from err

            # À part : les graphiques ne font jamais attendre une saisie.
            self.config_entry.async_create_background_task(
                self.hass, self.trends.async_publish(days, time_zone), "gouzi trends"
            )
            return snapshot

    def _read(
        self, changed: list[Entry], time_zone: tzinfo, settings: Settings
    ) -> tuple[Snapshot, dict[date, Day]]:
        """Relire les jours qui ont changé, puis tout ce que montrent les entités."""
        now = dt_util.utcnow()
        days = self._history.read(changed, now, time_zone, settings)
        snapshot = take_snapshot(
            self.store, self.baby.id, now, time_zone, settings, days
        )
        return snapshot, days

    def row(self, entry: Entry | None) -> dict[str, Any]:
        """Décrire une saisie comme dans le journal."""
        return self.display.row(entry, dt_util.utcnow()) if entry else {}

    async def async_tap[T](
        self,
        context: Context,
        action: Callable[[Journal], T],
        source: Source | None = None,
    ) -> tuple[T, str | None]:
        """Appliquer une action. Renvoie son résultat et l'identifiant de l'appui."""
        actor = await self._async_actor(context, source)

        def write() -> tuple[T, str | None, list[Change]]:
            with self.store.tap(actor.user_id, dt_util.utcnow()) as tap:
                journal = Journal(
                    tap=tap,
                    actor=actor,
                    baby_id=self.baby.id,
                    settings=self.settings,
                    time_zone=dt_util.get_default_time_zone(),
                )
                result = action(journal)
                return result, tap.id if tap.undoable else None, tap.changes

        try:
            result, tap_id, changes = await self.hass.async_add_executor_job(write)
        except ActionError as err:
            raise refusal(err.key) from err
        except InvalidEntryError as err:
            raise refusal(err.key, **err.values) from err
        except tuple(_ERRORS) as err:
            raise refusal(_ERRORS[type(err)]) from err

        for change in changes:
            self.hass.bus.async_fire(
                EVENT_CHANGE,
                {"action": change.action, "tap_id": tap_id, **announce(change.entry)},
                context=context,
            )
        if changes:
            for change in changes:
                self._changed += [
                    entry for entry in (change.before, change.entry) if entry
                ]
            self._offer_undo(context.user_id, tap_id, changes)
            await self.async_refresh()
        return result, tap_id

    async def async_change_settings(self, context: Context, **changes: Any) -> None:
        """Changer des réglages. Ils valent pour tout le monde."""
        await self._async_require_parent(context)
        self.settings = await self.hass.async_add_executor_job(
            self._save_settings, changes
        )
        await self.async_refresh()
        # Un réglage peut changer sans que les chiffres bougent.
        self.async_update_listeners()

    async def async_change_identity(self, context: Context, **changes: Any) -> None:
        """Changer le bébé et les parents, sans passer par une entité.

        L'état d'une entité va dans l'historique de HA, où un prénom n'a rien à faire.
        """
        await self._async_require_parent(context)
        parents = {
            name: changes[name]
            for name in (CONF_DAD_USER, CONF_MUM_USER)
            if name in changes
        }
        for user_id in parents.values():
            if user_id and await self.hass.auth.async_get_user(user_id) is None:
                raise refusal("unknown_user")
        settings = replace(self.settings, **parents)
        if settings.dad_user and settings.dad_user == settings.mum_user:
            raise refusal("same_person")

        baby = self.baby
        if CONF_BABY_NAME in changes:
            baby = replace(baby, name=changes[CONF_BABY_NAME])
        if CONF_BIRTH_DATE in changes:
            born = changes[CONF_BIRTH_DATE]
            if born and born > dt_util.now().date():
                raise refusal("in_future")
            baby = replace(baby, birth_date=born.isoformat() if born else None)
        if CONF_SEX in changes:
            baby = replace(baby, sex=changes[CONF_SEX])
        if baby != self.baby:
            await self.hass.async_add_executor_job(self.store.save_baby, baby)
            self.baby = baby
        await self.async_change_settings(context, **parents)

    async def async_check_parent(self, context: Context) -> None:
        """Refuser une action réservée aux parents."""
        await self._async_require_parent(context)

    async def async_export(self, context: Context) -> list[str]:
        """Exporter toutes les saisies. Renvoie les noms des fichiers."""
        await self._async_require_parent(context)
        folder = Path(self.hass.config.path(FOLDER))
        try:
            return await self.hass.async_add_executor_job(
                export, self.store, self.baby, self.display, folder
            )
        except OSError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="export_failed"
            ) from err

    def _save_settings(self, changes: dict[str, Any]) -> Settings:
        """Écrire des réglages et relire l'ensemble."""
        self.store.save_settings(Settings.dump(changes))
        return Settings.load(self.store.settings())

    async def _async_require_parent(self, context: Context) -> None:
        """Refuser la tierce personne."""
        if not (await self._async_actor(context, None)).is_parent:
            raise refusal("parents_only")

    @callback
    def _offer_undo(
        self, user_id: str | None, tap_id: str | None, changes: list[Change]
    ) -> None:
        """Montrer « Annuler » pendant 10 secondes, chez cette personne seulement."""
        if user_id is None:
            return
        if previous := self.undoable.pop(user_id, None):
            previous.cancel()
        if tap_id is not None:

            @callback
            def expire(now: datetime) -> None:
                """Retirer le bandeau."""
                del self.undoable[user_id]
                self.async_update_listeners()

            self.undoable[user_id] = Undoable(
                tap_id=tap_id,
                entry_id=changes[-1].entry.id,
                label=self.display.change(changes[-1]),
                cancel=async_call_later(self.hass, UNDO_BANNER, expire),
            )
        self.async_update_listeners()

    @override
    async def async_shutdown(self) -> None:
        """Arrêter les minuteries."""
        await super().async_shutdown()
        for undoable in self.undoable.values():
            undoable.cancel()
        self.undoable.clear()

    async def _async_actor(self, context: Context, source: Source | None) -> Actor:
        """Reconnaître la personne qui agit et ses droits."""
        if context.user_id is None:
            # Une automatisation est écrite par un administrateur de la maison.
            return Actor(
                user_id=None, source=source or Source.AUTOMATION, is_parent=True
            )
        user = await self.hass.auth.async_get_user(context.user_id)
        return Actor(
            user_id=context.user_id,
            source=source or Source.DASHBOARD,
            is_parent=user is not None and is_parent(user, self.settings),
        )


def find_gouzi(hass: HomeAssistant) -> Gouzi:
    """Trouver Gouzi, s'il est démarré."""
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        return cast(GouziConfigEntry, entry).runtime_data
    raise refusal("not_loaded")


def describe(entry: Entry) -> dict[str, Any]:
    """Décrire une saisie pour Home Assistant, sans le texte de la note."""
    return {
        "entry_id": entry.id,
        "type": entry.type,
        "subtype": entry.subtype,
        "started_at": entry.started_at.isoformat(),
        "ended_at": entry.ended_at.isoformat() if entry.ended_at else None,
        "left_seconds": entry.left_seconds,
        "right_seconds": entry.right_seconds,
        "value": entry.value,
        "unit": entry.unit,
        "details": entry.details,
        "starred": entry.starred,
        "author_id": entry.author_id,
        "source": entry.source.value,
    }


def announce(entry: Entry) -> dict[str, Any]:
    """Décrire une saisie pour l'événement, que HA garde dans son historique.

    Un texte libre, comme le nom d'un médicament, n'y va pas.
    """
    texts = CATALOG[entry.type].texts
    details = {
        name: value for name, value in entry.details.items() if name not in texts
    }
    return describe(entry) | {"details": details}


def refusal(key: str, **placeholders: str) -> ServiceValidationError:
    """Expliquer un refus dans la langue de la personne."""
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders=placeholders or None,
    )
