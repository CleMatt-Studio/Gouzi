"""Chiffres calculés depuis la base, jamais depuis l'historique de HA."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo

from .catalog import needs_check
from .journal import proposed_side
from .models import Entry, Side
from .store import GouziStore

JOURNAL_LENGTH = 20


@dataclass(frozen=True, slots=True, kw_only=True)
class DayFigures:
    """Chiffres d'une journée. Les durées sont en secondes."""

    breastfeedings: int = 0
    bottles: int = 0
    breast_seconds: int = 0
    bottle_ml: float = 0
    diapers: int = 0
    pees: int = 0
    poops: int = 0
    night_seconds: int = 0
    nap_seconds: int = 0
    # Chronos trop longs : comptés, mais leur durée est laissée de côté.
    to_check: int = 0

    @property
    def meals(self) -> int:
        """Compter les repas."""
        return self.breastfeedings + self.bottles

    @property
    def sleep_seconds(self) -> int:
        """Additionner nuit et siestes."""
        return self.night_seconds + self.nap_seconds


@dataclass(frozen=True, slots=True, kw_only=True)
class Snapshot:
    """Tout ce que montrent les entités, à un instant donné."""

    day: date
    today: DayFigures
    yesterday: DayFigures
    feeding: Entry | None
    sleep: Entry | None
    last_meal: Entry | None
    last_diaper: Entry | None
    last_vitamin: Entry | None
    vitamin_today: bool
    next_side: Side
    journal: tuple[Entry, ...]


def day_limits(day: date, time_zone: tzinfo) -> tuple[datetime, datetime]:
    """Donner le début et la fin d'un jour, qui dure parfois 23 ou 25 heures."""
    start, end = (
        datetime.combine(moment, time(), time_zone).astimezone(UTC)
        for moment in (day, day + timedelta(days=1))
    )
    return start, end


def day_figures(
    entries: Iterable[Entry], start: datetime, end: datetime, now: datetime
) -> DayFigures:
    """Calculer les chiffres d'une journée."""
    counts = dict.fromkeys(DayFigures.__slots__, 0.0)
    for entry in entries:
        starts_here = start <= entry.started_at < end
        doubtful = needs_check(entry, now)
        counts["to_check"] += starts_here and doubtful
        if entry.type == "sleep" and not doubtful:
            # À cheval sur minuit, le sommeil est réparti entre les deux jours.
            until = min(entry.ended_at or now, end)
            slept = (until - max(entry.started_at, start)).total_seconds()
            counts[f"{entry.subtype}_seconds"] += max(slept, 0)
        if not starts_here:
            continue
        match entry.type:
            case "breastfeeding":
                counts["breastfeedings"] += 1
                if not doubtful:
                    counts["breast_seconds"] += (entry.left_seconds or 0) + (
                        entry.right_seconds or 0
                    )
            case "bottle":
                counts["bottles"] += 1
                counts["bottle_ml"] += entry.value or 0
            case "diaper":
                counts["diapers"] += 1
                counts["pees"] += entry.subtype in ("pee", "mixed")
                counts["poops"] += entry.subtype in ("poop", "mixed")
    volume = counts.pop("bottle_ml")
    return DayFigures(
        bottle_ml=volume, **{name: round(count) for name, count in counts.items()}
    )


def take_snapshot(
    store: GouziStore, baby_id: str, now: datetime, time_zone: tzinfo
) -> Snapshot:
    """Lire la base et calculer tout ce que montrent les entités."""
    day = now.astimezone(time_zone).date()
    start, end = day_limits(day, time_zone)
    before, _ = day_limits(day - timedelta(days=1), time_zone)
    entries = store.between(baby_id, before, end)
    running = {entry.type: entry for entry in store.running(baby_id)}
    feeding = store.latest(baby_id, "breastfeeding")
    meals = [meal for meal in (feeding, store.latest(baby_id, "bottle")) if meal]
    vitamin = store.latest(baby_id, "vitamin_d")
    return Snapshot(
        day=day,
        today=day_figures(entries, start, end, now),
        yesterday=day_figures(entries, before, start, now),
        feeding=running.get("breastfeeding"),
        sleep=running.get("sleep") or store.latest(baby_id, "sleep"),
        last_meal=max(meals, key=lambda meal: meal.started_at, default=None),
        last_diaper=store.latest(baby_id, "diaper"),
        last_vitamin=vitamin,
        vitamin_today=vitamin is not None and vitamin.started_at >= start,
        next_side=proposed_side(feeding),
        journal=tuple(store.newest(baby_id, JOURNAL_LENGTH)),
    )
