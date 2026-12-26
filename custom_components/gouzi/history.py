"""Les jours passés, gardés en mémoire pour les moyennes et les graphiques.

Tout vient de `gouzi.db`. Une saisie corrigée, même ancienne, fait relire son jour.
"""

from collections import defaultdict
from collections.abc import Iterable, Iterator
from datetime import date, datetime, timedelta, tzinfo

from .figures import (
    MEASURES,
    Day,
    day_figures,
    day_limits,
    night_figures,
    night_limits,
)
from .models import Entry
from .settings import Settings
from .store import GouziStore


class History:
    """Les chiffres de chaque jour, depuis la première saisie."""

    def __init__(self, store: GouziStore, baby_id: str) -> None:
        """Préparer une mémoire vide, remplie à la première lecture."""
        self._store = store
        self._baby_id = baby_id
        self._days: dict[date, Day] = {}
        self._rules: tuple[object, ...] | None = None
        self._read_on = date.min

    def read(
        self,
        changed: Iterable[Entry],
        now: datetime,
        time_zone: tzinfo,
        settings: Settings,
    ) -> dict[date, Day]:
        """Relire ce qui a pu bouger. La première fois, tout relire."""
        rules = (time_zone, settings.night_start, settings.night_end)
        today = now.astimezone(time_zone).date()
        found: dict[date, list[Entry]] = {}
        if rules != self._rules:
            days: dict[date, Day] = {}
            found = by_day(self._store.everything(self._baby_id), now, time_zone)
        else:
            days = self._days.copy()
            # Hier et aujourd'hui bougent sans qu'on touche à rien : dodo, minuit.
            first = min(self._read_on, today) - timedelta(days=1)
            stale = {first + timedelta(days=n) for n in range((today - first).days + 1)}
            for entry in changed:
                stale.update(_days_of(entry, now, time_zone))
            for day in stale:
                start, _ = day_limits(day - timedelta(days=1), time_zone)
                _, end = day_limits(day, time_zone)
                found[day] = self._store.between(self._baby_id, start, end)

        for day, entries in found.items():
            if day <= today and (
                read := read_day(day, entries, now, time_zone, settings)
            ):
                days[day] = read
            else:
                days.pop(day, None)
        # À la fin seulement : après une erreur, la prochaine lecture recommence.
        self._days, self._rules, self._read_on = days, rules, today
        return days

    def forget(self) -> None:
        """Tout relire la prochaine fois."""
        self._rules = None


def by_day(
    entries: Iterable[Entry], now: datetime, time_zone: tzinfo
) -> dict[date, list[Entry]]:
    """Ranger les saisies par jour, sans la corbeille."""
    found: dict[date, list[Entry]] = defaultdict(list)
    for entry in entries:
        if entry.deleted_at is None:
            for day in _days_of(entry, now, time_zone):
                found[day].append(entry)
    return found


def _days_of(entry: Entry, now: datetime, time_zone: tzinfo) -> Iterator[date]:
    """Lister les jours qu'une saisie touche, et le suivant à cause de la nuit."""
    day = entry.started_at.astimezone(time_zone).date()
    last = max(entry.ended_at or now, entry.started_at).astimezone(time_zone).date()
    while day <= last + timedelta(days=1):
        yield day
        day += timedelta(days=1)


def read_day(
    day: date,
    entries: list[Entry],
    now: datetime,
    time_zone: tzinfo,
    settings: Settings,
) -> Day | None:
    """Calculer un jour et la nuit qui le précède, ou rien si rien n'est noté."""
    start, end = day_limits(day, time_zone)
    dusk, dawn = night_limits(day, settings.night_start, settings.night_end, time_zone)
    night = night_figures(
        [entry for entry in entries if _touches(entry, dusk, dawn)], dusk, dawn, now
    )
    # Une visite seule ne dit pas que la journée a été suivie.
    here = [
        entry
        for entry in entries
        if entry.type != "visit" and _touches(entry, start, end)
    ]
    if not here and night.is_empty:
        return None
    measures: dict[str, float] = {}
    for entry in here:
        if entry.type in MEASURES and entry.value is not None:
            known = measures.get(entry.type, entry.value)
            hottest = entry.type == "temperature"
            measures[entry.type] = max(known, entry.value) if hottest else entry.value
    return Day(
        figures=day_figures(here, start, end, now),
        noted=bool(here),
        night=None if night.is_empty or dawn > now else night,
        measures=measures,
    )


def _touches(entry: Entry, start: datetime, end: datetime) -> bool:
    """Dire si une saisie touche une période, fin exclue."""
    return entry.started_at < end and (
        entry.ended_at is None or entry.ended_at > start or entry.started_at >= start
    )
