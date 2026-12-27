"""Règles de saisie : ce que fait chaque action.

Tout se passe dans un appui (`Tap`), donc entièrement ou pas du tout.
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime, time, timedelta, tzinfo
from typing import Any

from homeassistant.util.ulid import ulid_now

from .catalog import CATALOG, EntryType
from .models import Entry, Segment, Side, Source
from .settings import Settings
from .store import Tap

DOUBLE_TAP = timedelta(seconds=3)
BOTTLES = 4
UNDO_LIMIT = timedelta(minutes=10)
# Au-delà, une visite a sans doute une faute de frappe dans son année.
PLANNED_LIMIT = timedelta(days=730)


class ActionError(Exception):
    """Une action refusée, avec la clé de son message traduit."""

    def __init__(self, key: str) -> None:
        """Retenir la clé du message."""
        super().__init__(key)
        self.key = key


@dataclass(frozen=True, slots=True, kw_only=True)
class Actor:
    """Qui agit, et d'où."""

    user_id: str | None
    source: Source
    # Papa, Maman, un administrateur de HA ou une automatisation.
    is_parent: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Journal:
    """Les règles, appliquées à un appui."""

    tap: Tap
    actor: Actor
    baby_id: str
    settings: Settings
    time_zone: tzinfo

    def log(self, kind: str, preset: int | None = None, **values: Any) -> Entry | None:
        """Enregistrer maintenant. Un double appui involontaire est ignoré.

        `preset` désigne une quantité de biberon ou un médicament des réglages.
        """
        now = self.tap.now
        if _type(kind).timed:
            raise ActionError("use_timer")
        if preset is not None:
            values |= self._preset(kind, preset)
        entry = self._new(kind, now, now, **values)
        return None if self._is_repeated(entry) else self.tap.add(entry)

    def log_past(
        self,
        kind: str,
        started_at: datetime,
        ended_at: datetime | None = None,
        **values: Any,
    ) -> Entry | None:
        """Enregistrer après coup. Un double envoi du formulaire est ignoré."""
        rules = _type(kind)
        if rules.sided:
            left, right = values.get("left_seconds"), values.get("right_seconds")
            if not (left or right):
                raise ActionError("duration_required")
            ended_at = started_at + timedelta(seconds=(left or 0) + (right or 0))
        elif rules.timed:
            if ended_at is None:
                raise ActionError("duration_required")
        elif ended_at is not None:
            raise ActionError("no_duration")
        else:
            ended_at = started_at

        self._check_times(started_at, ended_at, rules)
        if kind == "sleep" and values.get("subtype") is None:
            values["subtype"] = self.sleep_kind(started_at, ended_at)
        entry = self._new(kind, started_at, ended_at, **values)
        if self._is_repeated(entry):
            return None
        self._check_overlap(entry)
        return self.tap.add(entry)

    def _preset(self, kind: str, position: int) -> dict[str, Any]:
        """Lire ce qu'enregistre un bouton des réglages."""
        if kind == "bottle" and position <= BOTTLES:
            return {"value": getattr(self.settings, f"bottle_{position}")}
        if kind == "medicine" and position <= len(self.settings.medicines):
            return {"details": dict(self.settings.medicines[position - 1])}
        raise ActionError("unknown_preset")

    def adjust(self, amount: float, entry_id: str | None = None) -> Entry:
        """Corriger la quantité bue, au dernier biberon par défaut.

        L'écart est relatif : deux appuis rapides comptent tous les deux.
        """
        last = self.tap.latest(self.baby_id, "bottle")
        entry = self._mine(entry_id or (last.id if last else ""))
        if entry.type != "bottle" or entry.value is None:
            raise ActionError("not_a_bottle")
        if (value := entry.value + amount) <= 0:
            raise ActionError("nothing_drunk")
        return self.tap.update(entry.id, value=value)

    # Chronos. Tout le monde peut faire avancer un chrono lancé par quelqu'un d'autre.

    def start(self, kind: str, side: Side | None = None) -> Entry | None:
        """Démarrer un chrono, ou retrouver celui qui tourne déjà."""
        now = self.tap.now
        rules = _type(kind)
        if not rules.timed:
            raise ActionError("no_timer")
        if side is not None and not rules.sided:
            raise ActionError("no_side")
        if running := self.tap.running(self.baby_id, kind):
            return running
        last = self.tap.latest(self.baby_id, kind)
        if self._just_finished(last):
            return None

        # Bébé qui s'endort ne fait plus rien d'autre.
        ends = {
            "breastfeeding": ["sleep"] if self.settings.feeding_ends_sleep else [],
            "tummy_time": ["sleep"] if self.settings.tummy_ends_sleep else [],
            "sleep": [name for name, other in CATALOG.items() if other.timed],
        }
        for other in ends.get(kind, []):
            if timer := self.tap.running(self.baby_id, other):
                self._finish(timer, self._stopped_at(timer))

        values: dict[str, Any] = {}
        if rules.sided:
            segment = Segment(
                started_at=now, ended_at=None, side=side or proposed_side(last)
            )
            values["segments"] = (segment,)
        if kind == "sleep":
            values["subtype"] = self.sleep_kind(now, None)
        return self.tap.add(self._new(kind, now, None, **values))

    def start_earlier(self, kind: str, minutes: float) -> Entry:
        """Reculer le début d'un chrono lancé en retard.

        L'écart est relatif : deux appuis rapides comptent tous les deux.
        """
        entry = self._timer(kind)
        start = entry.started_at - timedelta(minutes=minutes)
        # Ce que ce chrono a terminé en démarrant s'est arrêté plus tôt aussi.
        for name, rules in CATALOG.items():
            last = self.tap.latest(self.baby_id, name) if rules.timed else None
            if last and name != kind and last.ended_at == entry.started_at:
                self._finish(last, max(last.started_at, start))
        return self._correct(entry, {"started_at": start})

    def pause(self, kind: str) -> Entry:
        """Mettre un chrono en pause."""
        entry = self._sided_timer(kind)
        if entry.is_paused:
            return entry
        return self.tap.update(entry.id, segments=self._closed(entry))

    def resume(self, kind: str) -> Entry:
        """Reprendre après une pause, du même côté."""
        entry = self._sided_timer(kind)
        if not entry.is_paused:
            return entry
        return self._continue(entry, entry.segments[-1].side)

    def switch_side(self, kind: str, side: Side | None = None) -> Entry:
        """Changer de côté. En pause, cela reprend le chrono."""
        entry = self._sided_timer(kind)
        current = entry.segments[-1]
        target = side or _other(current.side)
        if not entry.is_paused and (
            target == current.side
            # Second appui d'un double appui, sinon on reviendrait au départ.
            or (
                len(entry.segments) > 1
                and self.tap.now - current.started_at < DOUBLE_TAP
            )
        ):
            return entry
        return self._continue(entry, target)

    def finish(self, kind: str, ended_at: datetime | None = None) -> Entry | None:
        """Terminer un chrono, maintenant ou à l'heure réelle si on a oublié."""
        now = self.tap.now
        entry = self.tap.running(self.baby_id, kind)
        if entry is None:
            if self._just_finished(self.tap.latest(self.baby_id, kind)):
                return None
            raise ActionError("no_timer_running")
        if ended_at is None:
            if now - entry.created_at < DOUBLE_TAP:
                return entry
            ended_at = self._stopped_at(entry)
        self._check_times(entry.started_at, ended_at, _type(kind))
        return self._finish(entry, ended_at)

    def abandon(self, kind: str) -> Entry:
        """Mettre à la corbeille un chrono lancé par erreur."""
        return self.delete(self._timer(kind).id)

    def _timer(self, kind: str) -> Entry:
        """Trouver le chrono en cours."""
        if (entry := self.tap.running(self.baby_id, kind)) is None:
            raise ActionError("no_timer_running")
        return entry

    def _sided_timer(self, kind: str) -> Entry:
        """Trouver le chrono en cours d'un type qui a deux côtés."""
        if not _type(kind).sided:
            raise ActionError("no_side")
        return self._timer(kind)

    def _just_finished(self, entry: Entry | None) -> bool:
        """Reconnaître le second appui d'un double appui sur « Fin »."""
        return (
            entry is not None
            and entry.ended_at is not None
            and self.tap.now - entry.updated_at < DOUBLE_TAP
            and self.tap.now - entry.ended_at < DOUBLE_TAP
        )

    def _closed(self, entry: Entry) -> tuple[Segment, ...]:
        """Fermer la tranche en cours."""
        if entry.is_paused:
            return entry.segments
        return (
            *entry.segments[:-1],
            replace(entry.segments[-1], ended_at=self.tap.now),
        )

    def _continue(self, entry: Entry, side: Side | None) -> Entry:
        """Ouvrir une nouvelle tranche."""
        segment = Segment(started_at=self.tap.now, ended_at=None, side=side)
        return self.tap.update(entry.id, segments=(*self._closed(entry), segment))

    def _stopped_at(self, entry: Entry) -> datetime:
        """Une tétée finie pendant une pause s'arrête au début de la pause."""
        paused_at = entry.segments[-1].ended_at if entry.is_paused else None
        return paused_at or self.tap.now

    def _finish(self, entry: Entry, end: datetime) -> Entry:
        """Arrêter un chrono et calculer ce qu'il a mesuré."""
        changes: dict[str, Any] = {"ended_at": end}
        if _type(entry.type).sided:
            segments = tuple(
                replace(segment, ended_at=min(segment.ended_at or end, end))
                for segment in entry.segments
                if segment.started_at <= end
            )
            changes["segments"] = segments
            for side in Side:
                changes[f"{side.value}_seconds"] = round(
                    sum(
                        (segment.ended_at - segment.started_at).total_seconds()
                        for segment in segments
                        if segment.side == side and segment.ended_at
                    )
                )
        if entry.type == "sleep":
            changes |= self._new_sleep_kind(
                entry, {"started_at": entry.started_at, "ended_at": end}
            )
        return self.tap.update(entry.id, **changes)

    # Corrections

    def edit(self, entry_id: str, **changes: Any) -> Entry:
        """Corriger une saisie."""
        return self._correct(self._mine(entry_id), changes)

    def _correct(self, entry: Entry, changes: dict[str, Any]) -> Entry:
        """Corriger une saisie, sans redemander à qui elle est."""
        times = {"started_at", "ended_at", "left_seconds", "right_seconds"}
        if times & changes.keys():
            changes |= self._new_times(
                entry, {name: changes.pop(name) for name in times & changes.keys()}
            )
            self._check_overlap(replace(entry, **changes))
            if entry.type == "sleep" and "subtype" not in changes:
                changes |= self._new_sleep_kind(entry, changes)
        return self.tap.update(entry.id, **changes)

    def delete(self, entry_id: str) -> Entry:
        """Mettre une saisie à la corbeille."""
        self._mine(entry_id)
        return self.tap.delete(entry_id)

    def restore(self, entry_id: str) -> Entry:
        """Sortir une saisie de la corbeille."""
        if not self.actor.is_parent:
            raise ActionError("parents_only")
        self._check_overlap(self.tap.get(entry_id))
        return self.tap.restore(entry_id)

    def undo(self, tap_id: str | None = None) -> None:
        """Annuler un appui de moins de 10 minutes."""
        self.tap.undo(self.tap.now - UNDO_LIMIT, tap_id)

    def sleep_kind(self, start: datetime, end: datetime | None) -> str:
        """Choisir entre nuit et sieste, selon où tombe la plus grande partie.

        Un sommeil en cours est classé selon son heure de début.
        """
        if end is None or start == end:
            end = start + timedelta(seconds=1)
        night = night_time(
            start,
            end,
            self.settings.night_start,
            self.settings.night_end,
            self.time_zone,
        )
        return "night" if night * 2 > end - start else "nap"

    def _new(
        self, kind: str, started_at: datetime, ended_at: datetime | None, **values: Any
    ) -> Entry:
        """Préparer une saisie signée."""
        return Entry(
            id=ulid_now(),
            baby_id=self.baby_id,
            type=kind,
            started_at=started_at,
            ended_at=ended_at,
            unit=_type(kind).unit,
            author_id=self.actor.user_id,
            source=self.actor.source,
            created_at=self.tap.now,
            updated_at=self.tap.now,
            **values,
        )

    def _is_repeated(self, entry: Entry) -> bool:
        """Reconnaître la même saisie, par la même personne, à moins de 3 secondes."""
        since = self.tap.now - DOUBLE_TAP
        return any(
            other.created_at > since
            and abs(other.started_at - entry.started_at) < DOUBLE_TAP
            and all(
                getattr(other, name) == getattr(entry, name)
                for name in ("type", "subtype", "value")
            )
            # Deux médicaments ou deux notes de suite sont deux saisies.
            and (entry.type != "note" or other.note == entry.note)
            and other.details.get("name") == entry.details.get("name")
            for other in self.tap.recent(entry.author_id, since)
        )

    def _mine(self, entry_id: str) -> Entry:
        """Trouver une saisie que cette personne a le droit de changer."""
        entry = self.tap.get(entry_id)
        own = entry.author_id is not None and entry.author_id == self.actor.user_id
        if not (own or self.actor.is_parent):
            raise ActionError("not_yours")
        return entry

    def _new_times(self, entry: Entry, new: dict[str, Any]) -> dict[str, Any]:
        """Calculer les nouvelles heures d'une saisie corrigée."""
        rules = _type(entry.type)
        # Les tranches du chrono ne valent plus si les durées sont corrigées.
        segments: tuple[Segment, ...] = ()
        start = new.get("started_at", entry.started_at)
        if entry.ended_at is None:
            if new.keys() != {"started_at"}:
                raise ActionError("timer_running")
            self._check_times(start, self.tap.now, rules)
            segments = entry.segments
            if segments:
                first = replace(segments[0], started_at=start)
                if first.ended_at is not None and first.ended_at < start:
                    raise ActionError("end_before_start")
                segments = (first, *segments[1:])
            return {"started_at": start, "segments": segments}

        if rules.sided:
            if "ended_at" in new:
                raise ActionError("sides_required")
            if new.keys() == {"started_at"}:
                shift = start - entry.started_at
                end = entry.ended_at + shift
                segments = tuple(
                    replace(
                        segment,
                        started_at=segment.started_at + shift,
                        ended_at=segment.ended_at and segment.ended_at + shift,
                    )
                    for segment in entry.segments
                )
            else:
                new = {
                    "left_seconds": entry.left_seconds,
                    "right_seconds": entry.right_seconds,
                } | new
                total = (new["left_seconds"] or 0) + (new["right_seconds"] or 0)
                end = start + timedelta(seconds=total)
        elif rules.timed:
            end = new.get("ended_at", entry.ended_at)
        elif "ended_at" in new:
            raise ActionError("no_duration")
        else:
            end = start
        self._check_times(start, end, rules)
        return new | {"started_at": start, "ended_at": end, "segments": segments}

    def _new_sleep_kind(self, entry: Entry, changes: dict[str, Any]) -> dict[str, str]:
        """Reclasser un sommeil corrigé, sauf si quelqu'un l'a classé à la main."""
        if entry.subtype != self.sleep_kind(entry.started_at, entry.ended_at):
            return {}
        end = changes.get("ended_at")
        return {"subtype": self.sleep_kind(changes["started_at"], end)}

    def _check_times(self, start: datetime, end: datetime, rules: EntryType) -> None:
        """Refuser les durées négatives, et le futur sauf pour un rendez-vous."""
        limit = PLANNED_LIMIT if rules.planned else timedelta()
        if max(start, end) > self.tap.now + limit:
            raise ActionError("in_future")
        if end < start:
            raise ActionError("end_before_start")

    def _check_overlap(self, entry: Entry) -> None:
        """Refuser deux tétées ou deux sommeils en même temps."""
        if not _type(entry.type).timed:
            return
        end = entry.ended_at or self.tap.now
        for other in self.tap.between(self.baby_id, entry.started_at, end):
            if other.type == entry.type and other.id != entry.id:
                raise ActionError("overlap")


def proposed_side(last: Entry | None) -> Side:
    """Proposer le côté opposé à celui où la dernière tétée s'est finie."""
    if last is None:
        return Side.LEFT
    if last.segments:
        return _other(last.segments[-1].side)
    # Tétée saisie à la main : on suppose que le côté le plus court est le dernier.
    left, right = last.left_seconds or 0, last.right_seconds or 0
    ended_left = left > 0 and (right == 0 or left < right)
    return Side.RIGHT if ended_left else Side.LEFT


def night_time(
    start: datetime,
    end: datetime,
    night_start: time,
    night_end: time,
    time_zone: tzinfo,
) -> timedelta:
    """Mesurer ce qui tombe dans la plage de nuit, changements d'heure compris."""
    # En UTC, sinon Python ignorerait l'heure ajoutée ou retirée.
    start, end = start.astimezone(UTC), end.astimezone(UTC)
    total = timedelta()
    day = start.astimezone(time_zone).date() - timedelta(days=1)
    last = end.astimezone(time_zone).date()
    while day <= last:
        next_day = day + timedelta(days=night_end <= night_start)
        first = datetime.combine(day, night_start, time_zone).astimezone(UTC)
        until = datetime.combine(next_day, night_end, time_zone).astimezone(UTC)
        total += max(min(end, until) - max(start, first), timedelta())
        day += timedelta(days=1)
    return total


def _type(kind: str) -> EntryType:
    """Trouver un type dans le catalogue."""
    if (rules := CATALOG.get(kind)) is None:
        raise ActionError("unknown_type")
    return rules


def _other(side: Side | None) -> Side:
    """Donner l'autre côté."""
    return Side.RIGHT if side is Side.LEFT else Side.LEFT
