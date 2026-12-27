"""Chiffres calculés depuis la base, jamais depuis l'historique de HA."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta, tzinfo

from .catalog import CATALOG, needs_check
from .journal import proposed_side
from .models import Entry, Side
from .settings import Settings
from .store import GouziStore

JOURNAL_LENGTH = 20
# Prises relues pour retrouver la dernière de chaque médicament favori.
MEDICINE_HISTORY = 200
MEASURES = ("temperature", "weight", "height", "head")
RELAY = timedelta(hours=24)
NOON = time(12)
TIMELINE = timedelta(hours=24)
WEEK, MONTH = 7, 30


@dataclass(frozen=True, slots=True, kw_only=True)
class DayFigures:
    """Chiffres d'une journée. Les durées sont en secondes."""

    breastfeedings: int = 0
    bottles: int = 0
    solids: int = 0
    left_seconds: int = 0
    right_seconds: int = 0
    bottle_ml: float = 0
    diapers: int = 0
    pees: int = 0
    poops: int = 0
    night_seconds: int = 0
    nap_seconds: int = 0
    tummy_seconds: int = 0
    # Chronos trop longs : comptés, mais leur durée est laissée de côté.
    to_check: int = 0

    @property
    def meals(self) -> int:
        """Compter les repas."""
        return self.breastfeedings + self.bottles + self.solids

    @property
    def breast_seconds(self) -> int:
        """Additionner les deux côtés."""
        return self.left_seconds + self.right_seconds

    @property
    def sleep_seconds(self) -> int:
        """Additionner nuit et siestes."""
        return self.night_seconds + self.nap_seconds


@dataclass(frozen=True, slots=True, kw_only=True)
class NightFigures:
    """Résumé de la dernière nuit finie."""

    start: datetime
    end: datetime
    # Repas et couches notés pendant la plage de nuit.
    noted: DayFigures
    # Sommeils classés « nuit », comptés en entier même s'ils dépassent la plage.
    sleep_seconds: int = 0
    longest_seconds: int = 0
    wakings: int = 0

    @property
    def is_empty(self) -> bool:
        """Dire si rien n'a été noté."""
        return not (self.noted.meals or self.noted.diapers or self.sleep_seconds)


@dataclass(frozen=True, slots=True, kw_only=True)
class Day:
    """Ce qu'on garde d'un jour, pour les moyennes et les graphiques."""

    figures: DayFigures
    # Dire si quelque chose a été noté ce jour-là.
    noted: bool
    # La nuit qui se termine ce jour-là, si elle est finie et notée.
    night: NightFigures | None
    # La température la plus haute, et la dernière valeur des autres mesures.
    measures: Mapping[str, float]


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
    # Durées à vérifier, tous jours confondus.
    to_check: int
    last_bath: Entry | None
    last_cord: Entry | None
    cord_fallen: Entry | None
    tummy: Entry | None
    # Dernière prise de chaque médicament, la plus récente d'abord.
    medicines: tuple[Entry, ...]
    # La visite d'aujourd'hui ou la prochaine.
    next_visit: Entry | None
    measures: Mapping[str, Entry]
    night: NightFigures
    morning: bool
    # Noté depuis 24 heures, et dernière saisie de chacun sur cette période.
    recent: tuple[Entry, ...]
    last_by: Mapping[str, datetime]
    # Repas, sommeils et couches des dernières 24 heures, pour la frise.
    timeline: tuple[Entry, ...]
    # Jours et nuits déjà finis.
    week: Period
    month: Period

    def unseen(self, user_id: str) -> list[Entry]:
        """Lister ce que les autres ont noté depuis la dernière saisie de quelqu'un."""
        since = self.last_by.get(user_id)
        return [
            entry
            for entry in self.recent
            if entry.author_id != user_id
            and (since is None or entry.created_at > since)
        ]


@dataclass(frozen=True, slots=True, kw_only=True)
class Period:
    """Total de plusieurs jours, sans aujourd'hui, qui n'est pas fini."""

    # Jours où quelque chose a été noté. Les autres fausseraient les moyennes.
    days: int = 0
    total: DayFigures = field(default_factory=DayFigures)
    nights: tuple[NightFigures, ...] = ()

    def average(self, value: Callable[[DayFigures], float]) -> float | None:
        """Donner la moyenne par jour."""
        return value(self.total) / self.days if self.days else None

    def night_average(self, value: Callable[[NightFigures], float]) -> float | None:
        """Donner la moyenne par nuit."""
        nights = self.nights
        return sum(map(value, nights)) / len(nights) if nights else None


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
        if entry.type == "tummy_time" and not doubtful:
            spent = (entry.ended_at or now) - entry.started_at
            counts["tummy_seconds"] += spent.total_seconds()
        match entry.type:
            case "breastfeeding":
                counts["breastfeedings"] += 1
                if not doubtful:
                    counts["left_seconds"] += entry.left_seconds or 0
                    counts["right_seconds"] += entry.right_seconds or 0
            case "bottle":
                counts["bottles"] += 1
                counts["bottle_ml"] += entry.value or 0
            case "solid":
                counts["solids"] += 1
            case "diaper":
                counts["diapers"] += 1
                counts["pees"] += entry.subtype in ("pee", "mixed")
                counts["poops"] += entry.subtype in ("poop", "mixed")
    volume = counts.pop("bottle_ml")
    return DayFigures(
        bottle_ml=volume, **{name: round(count) for name, count in counts.items()}
    )


def last_night(
    now: datetime, night_start: time, night_end: time, time_zone: tzinfo
) -> tuple[datetime, datetime]:
    """Donner le début et la fin de la dernière nuit finie."""
    day = now.astimezone(time_zone).date()
    if datetime.combine(day, night_end, time_zone) > now:
        day -= timedelta(days=1)
    return night_limits(day, night_start, night_end, time_zone)


def night_limits(
    day: date, night_start: time, night_end: time, time_zone: tzinfo
) -> tuple[datetime, datetime]:
    """Donner le début et la fin de la nuit qui se termine ce jour-là."""
    evening = day - timedelta(days=night_end <= night_start)
    return (
        datetime.combine(evening, night_start, time_zone).astimezone(UTC),
        datetime.combine(day, night_end, time_zone).astimezone(UTC),
    )


def night_figures(
    entries: Iterable[Entry], start: datetime, end: datetime, now: datetime
) -> NightFigures:
    """Résumer une nuit."""
    entries = list(entries)
    sleeps = [
        round(((entry.ended_at or now) - entry.started_at).total_seconds())
        for entry in entries
        if entry.type == "sleep"
        and entry.subtype == "night"
        and not needs_check(entry, now)
    ]
    return NightFigures(
        start=start,
        end=end,
        noted=day_figures(entries, start, end, now),
        sleep_seconds=sum(sleeps),
        longest_seconds=max(sleeps, default=0),
        # Un réveil sépare deux sommeils : le dernier, au matin, n'en est pas un.
        wakings=max(len(sleeps) - 1, 0),
    )


def sum_days(days: Mapping[date, Day], today: date, length: int) -> Period:
    """Additionner les derniers jours finis."""
    chosen = [
        days[day]
        for back in range(length, 0, -1)
        if (day := today - timedelta(days=back)) in days
    ]
    noted = [day.figures for day in chosen if day.noted]
    total = {
        name: sum(getattr(figures, name) for figures in noted)
        for name in DayFigures.__slots__
    }
    return Period(
        days=len(noted),
        total=DayFigures(**total),
        nights=tuple(day.night for day in chosen if day.night),
    )


def _by_name(entries: Iterable[Entry]) -> tuple[Entry, ...]:
    """Garder la dernière prise de chaque médicament."""
    latest: dict[str, Entry] = {}
    for entry in entries:
        latest.setdefault(str(entry.details["name"]).casefold(), entry)
    return tuple(latest.values())


def take_snapshot(
    store: GouziStore,
    baby_id: str,
    now: datetime,
    time_zone: tzinfo,
    settings: Settings,
    days: Mapping[date, Day],
) -> Snapshot:
    """Lire la base et calculer tout ce que montrent les entités."""
    day = now.astimezone(time_zone).date()
    start, end = day_limits(day, time_zone)
    before, _ = day_limits(day - timedelta(days=1), time_zone)
    since = now - TIMELINE
    entries = store.between(baby_id, min(before, since), end)
    running = {entry.type: entry for entry in store.running(baby_id)}
    feeding = store.latest(baby_id, "breastfeeding")
    others = (store.latest(baby_id, kind) for kind in ("bottle", "solid"))
    meals = [meal for meal in (feeding, *others) if meal]
    vitamin = store.latest(baby_id, "vitamin_d")
    dusk, dawn = last_night(now, settings.night_start, settings.night_end, time_zone)
    recent = store.created_since(baby_id, now - RELAY)
    last_by: dict[str, datetime] = {}
    for entry in recent:
        if entry.author_id is not None:
            known = last_by.get(entry.author_id, entry.created_at)
            last_by[entry.author_id] = max(known, entry.created_at)
    measures = {kind: store.latest(baby_id, kind) for kind in MEASURES}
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
        journal=tuple(store.newest(baby_id, now, JOURNAL_LENGTH)),
        to_check=int(sum(known.figures.to_check for known in days.values())),
        last_bath=store.latest(baby_id, "bath"),
        last_cord=store.latest(baby_id, "cord", "cord_care"),
        cord_fallen=store.latest(baby_id, "cord", "cord_fallen"),
        tummy=running.get("tummy_time") or store.latest(baby_id, "tummy_time"),
        medicines=_by_name(store.newest(baby_id, now, MEDICINE_HISTORY, "medicine")),
        next_visit=next(
            (
                visit
                for visit in store.all_of(baby_id, "visit")
                if visit.started_at >= start
            ),
            None,
        ),
        measures={kind: entry for kind, entry in measures.items() if entry},
        night=night_figures(store.between(baby_id, dusk, dawn), dusk, dawn, now),
        morning=now.astimezone(time_zone) < datetime.combine(day, NOON, time_zone)
        and dawn >= start,
        recent=tuple(recent),
        last_by=last_by,
        timeline=tuple(
            entry
            for entry in entries
            if CATALOG[entry.type].group != "care"
            and (entry.ended_at or now) >= since
            and entry.started_at <= now
        ),
        week=sum_days(days, day, WEEK),
        month=sum_days(days, day, MONTH),
    )
