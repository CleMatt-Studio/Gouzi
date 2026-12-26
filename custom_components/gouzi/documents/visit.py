"""« Résumé pour la visite médicale » : ce que les parents ont noté, sans avis.

Rien de ce qui est déjà dans le carnet de santé, comme le poids ou les vaccins.
"""

from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo

from ..catalog import FEVER, needs_check
from ..figures import Day, DayFigures, day_limits
from ..history import by_day, read_day
from ..models import Baby, Entry
from ..settings import Settings
from .style import (
    DIAPER_PALE,
    INK,
    MEAL,
    MEAL_DARK,
    PLUM,
    RULE,
    SLEEP_LIGHT,
    SOFT,
    WHITE,
    Words,
    draw_logo,
)
from .writer import Align, Pdf

STRIP_DAYS = 15
_WIDTH, _HEIGHT, _MARGIN = 210, 297, 14
_INNER = _WIDTH - 2 * _MARGIN
_RIGHT = _WIDTH - _MARGIN
# Bas de la zone écrite, au-dessus de la mention en pied de page.
_BOTTOM = 276
_STRIP_LEFT, _STRIP_WIDTH = _MARGIN + 19, 88
_LINE = 5.6
_MEALS = (("breastfeeding", MEAL), ("bottle", INK), ("solid", MEAL_DARK))


@dataclass(frozen=True, slots=True, kw_only=True)
class VisitPeriod:
    """La période résumée : depuis la visite précédente, jusqu'à celle-ci."""

    # Début exact, pour ne pas reposer une question déjà posée.
    since: datetime | None
    until: datetime
    first: date
    last: date

    def questions(self, entries: Sequence[Entry]) -> list[Entry]:
        """Trouver les questions à poser."""
        return [
            entry
            for entry in self.within(entries)
            if entry.type == "note" and entry.details.get("question")
        ]

    def within(self, entries: Sequence[Entry]) -> list[Entry]:
        """Garder les saisies de la période, sans la corbeille."""
        return [
            entry
            for entry in entries
            if entry.deleted_at is None
            and (self.since is None or entry.started_at >= self.since)
            and entry.started_at <= self.until
        ]


def visit_period(
    entries: Sequence[Entry],
    visit: Entry | None,
    born: date | None,
    now: datetime,
    time_zone: tzinfo,
) -> VisitPeriod:
    """Calculer la période d'une visite, ou de maintenant s'il n'y en a pas."""
    until = now
    limit = now
    if visit is not None:
        limit = visit.started_at
        day = visit.started_at.astimezone(time_zone).date()
        until = min(now, day_limits(day, time_zone)[1])
    kept = [entry for entry in entries if entry.deleted_at is None]
    before = [
        entry.started_at
        for entry in kept
        if entry.type == "visit" and entry.started_at < min(limit, until)
    ]
    since = max(before, default=None)
    last = until.astimezone(time_zone).date()
    if since is not None:
        first = since.astimezone(time_zone).date()
    else:
        noted = [
            entry.started_at.astimezone(time_zone).date()
            for entry in kept
            if entry.type != "visit"
        ]
        first = min([last, *noted, *([born] if born else [])])
    return VisitPeriod(since=since, until=until, first=first, last=last)


@dataclass(slots=True)
class _Sheet:
    """Une feuille en cours d'écriture, avec la hauteur déjà prise."""

    pdf: Pdf
    words: Words
    y: float = 0

    def new_page(self) -> None:
        """Commencer une feuille, avec la mention en bas."""
        self.pdf.page(_WIDTH, _HEIGHT, WHITE)
        line = _HEIGHT - 17
        self.pdf.line([(_MARGIN, line), (_RIGHT, line)], RULE, 0.25)
        self.text(_MARGIN, _HEIGHT - 12.5, self.words("footer"), 8.5, SOFT)
        self.y = 20

    def text(
        self,
        x: float,
        y: float,
        text: str,
        size: float = 10,
        color: str = INK,
        *,
        font: str = "regular",
        align: Align = "left",
    ) -> float:
        """Écrire une ligne."""
        return self.pdf.text(x, y, text, font, size, color, align)

    def heading(self, title: str, hint: str) -> None:
        """Écrire un titre de partie et sa précision."""
        width = self.text(_MARGIN, self.y, title, 13, PLUM, font="heavy")
        self.text(_MARGIN + width + 3, self.y, hint, 9.5, SOFT)


def draw_visit(
    *,
    baby: Baby,
    entries: Sequence[Entry],
    visit: Entry | None,
    settings: Settings,
    words: Words,
    now: datetime,
    time_zone: tzinfo,
) -> bytes:
    """Dessiner le résumé."""
    born = date.fromisoformat(baby.birth_date) if baby.birth_date else None
    period = visit_period(entries, visit, born, now, time_zone)
    within = period.within(entries)
    found = by_day(entries, now, time_zone)
    start = min(period.first, period.last - timedelta(days=STRIP_DAYS - 1))
    days: dict[date, Day] = {}
    for number in range((period.last - start).days + 1):
        day = start + timedelta(days=number)
        if read := read_day(day, found.get(day, []), now, time_zone, settings):
            days[day] = read

    sheet = _Sheet(Pdf(f"{baby.name}, {words('title')}", words.language), words)
    sheet.new_page()
    _draw_header(sheet, baby, born, period)
    questions = period.questions(entries)
    _draw_questions(sheet, [entry.note or "" for entry in questions])
    _draw_strip(sheet, period, days, found, now, time_zone, born)
    _draw_more(
        sheet, period, _more(within, days, period, settings, words, now, time_zone)
    )
    return sheet.pdf.render()


def _draw_header(
    sheet: _Sheet, baby: Baby, born: date | None, period: VisitPeriod
) -> None:
    """Écrire le nom, l'âge et la visite précédente."""
    pdf, words = sheet.pdf, sheet.words
    draw_logo(pdf, _RIGHT - 15, 11, 17)
    size = 34.0
    while pdf.measure(baby.name, "title", size) > 70 and size > 14:
        size -= 1
    left = _MARGIN + pdf.text(_MARGIN - 0.4, 23, baby.name, "title", size, PLUM) + 6
    sheet.text(left, 17.5, words("title"), 13, font="bold")
    parts = []
    if born and born <= period.last:
        parts.append(words("age", age=words.age(born, period.last)))
    if period.since is not None:
        ago = (period.last - period.first).days
        parts.append(
            words(
                "last_visit",
                date=words.day(period.first),
                days=words.count("days", ago),
            )
            if ago
            else words("last_visit_today")
        )
    sheet.text(left, 23.4, " ".join(parts), 10.5, SOFT)
    sheet.y = 33


def _draw_questions(sheet: _Sheet, questions: list[str]) -> None:
    """Écrire les questions des parents, sur une autre page s'il le faut."""
    pdf = sheet.pdf
    if not questions:
        sheet.y += 9
        return
    # Plus il y en a, plus elles sont petites, pour rester sur la première page.
    for size in (10.5, 9.5, 8.5):
        wrapped = [pdf.wrap(text, "regular", size, _INNER - 16) for text in questions]
        step = _LINE * size / 10.5
        if sum(map(len, wrapped)) * step <= 62:
            break
    lines = [
        (position == 0, line) for text in wrapped for position, line in enumerate(text)
    ]
    while lines:
        # Garder la place du tableau sur la première page seulement.
        limit = 62 if pdf.count == 1 else _BOTTOM - sheet.y - 14
        fitting = max(int(limit / step), 1)
        now, lines = lines[:fitting], lines[fitting:]
        height = 11 + len(now) * step
        pdf.panel((_MARGIN, sheet.y, _INNER, height + 2), 3, DIAPER_PALE)
        sheet.text(
            _MARGIN + 5, sheet.y + 7.5, sheet.words("questions"), 13, font="heavy"
        )
        y = sheet.y + 14
        for first, line in now:
            if first:
                pdf.dots([(_MARGIN + 6.3, y - 1.1)], 0.8, PLUM)
            sheet.text(_MARGIN + 9.5, y, line, size)
            y += step
        sheet.y += height + 15
        if lines:
            sheet.new_page()


type _Column = tuple[float, str, Callable[[DayFigures], float], bool]


def _draw_strip(
    sheet: _Sheet,
    period: VisitPeriod,
    days: dict[date, Day],
    found: dict[date, list[Entry]],
    now: datetime,
    time_zone: tzinfo,
    born: date | None,
) -> None:
    """Dessiner une ligne par jour, puis les moyennes."""
    pdf, words = sheet.pdf, sheet.words
    earliest = min([*days, period.last])
    if born:
        earliest = max(min(born, period.last), earliest)
    shown = min((period.last - earliest).days + 1, STRIP_DAYS)
    height = 7.0
    if sheet.y + 12 + shown * height + 20 > _BOTTOM:
        sheet.new_page()
    sheet.heading(words.count("last_days", shown), words("one_line_per_day"))
    edge = _STRIP_LEFT + _STRIP_WIDTH
    columns: tuple[_Column, ...] = (
        (edge + 12, "meals", lambda day: day.meals, False),
        (edge + 27, "bottle", lambda day: day.bottle_ml, False),
        (edge + 39, "pees", lambda day: day.pees, False),
        (edge + 51, "poops", lambda day: day.poops, False),
        (_RIGHT, "sleep", lambda day: day.sleep_seconds, True),
    )

    def write(value: float, name: str, average: bool) -> str:
        if name == "sleep":
            return words.hours(value)
        if name == "bottle":
            return f"{words.number(value)} ml" if value else "–"
        return words.number(value, int(average))

    top = sheet.y + 12
    aligns: tuple[Align, ...] = ("left", "center", "center", "center", "right")
    for index, align in enumerate(aligns):
        x = _STRIP_LEFT + _STRIP_WIDTH * index / 4
        sheet.text(x, top - 2.5, f"{index * 6} h", 8.5, SOFT, align=align)
    for right, name, _, _ in columns:
        sheet.text(right, top - 2.5, words(name), 9, font="bold", align="right")

    bottom = top + shown * height
    listed = [period.last - timedelta(days=back) for back in range(shown - 1, -1, -1)]
    kinds = set()
    for index, day in enumerate(listed):
        y = top + index * height
        if index % 2 == 0:
            pdf.rects([(_MARGIN, y, _INNER, height)], "#f6f7fa")
        middle = y + height / 2
        name = f"{words(f'weekday_{day.weekday()}')} "
        name += words("first_day") if day.day == 1 else str(day.day)
        sheet.text(_MARGIN + 1, middle + 1.25, name)
        read = days.get(day)
        for right, column, value, _ in columns:
            text = write(value(read.figures), column, False) if read else "–"
            sheet.text(right, middle + 1.25, text, align="right")
        kinds |= _draw_day(pdf, found.get(day, []), day, middle, height, now, time_zone)
    for index in (1, 2, 3):
        x = _STRIP_LEFT + _STRIP_WIDTH * index / 4
        pdf.line([(x, top), (x, bottom)], RULE, 0.2)
    pdf.line([(_MARGIN, bottom), (_RIGHT, bottom)], INK, 0.35)

    # Aujourd'hui n'est pas fini, et un jour sans saisie fausserait la moyenne.
    today = now.astimezone(time_zone).date()
    finished = [day for day, read in days.items() if read.noted and day < today]
    averages = [("average", [day for day in finished if day in listed])]
    since = [day for day in finished if day >= period.first]
    if since and since != averages[0][1]:
        whole = "since_visit" if period.since else "since_start"
        averages.append((whole, since))
    y = bottom + 5
    for number, (title, chosen) in enumerate(averages):
        font = "regular" if number else "bold"
        sheet.text(_MARGIN + 1, y, words(title), 9.5, font=font)
        for right, column, value, _ in columns:
            total = sum(value(days[day].figures) for day in chosen)
            text = write(total / len(chosen), column, True) if chosen else "–"
            sheet.text(right, y, text, 9.5, font=font, align="right")
        y += 5.2
    _draw_legend(sheet, kinds, bottom + 5)
    sheet.text(_MARGIN + 1, y + 0.4, words("averages_hint"), 8.5, SOFT)
    sheet.y = y + 13


def _draw_day(
    pdf: Pdf,
    entries: list[Entry],
    day: date,
    middle: float,
    height: float,
    now: datetime,
    time_zone: tzinfo,
) -> set[str]:
    """Dessiner les sommeils et les repas d'un jour. Renvoie ce qui est dessiné."""
    start, end = day_limits(day, time_zone)
    length = (end - start).total_seconds()

    def place(moment: datetime) -> float:
        share = (moment - start).total_seconds() / length
        return _STRIP_LEFT + _STRIP_WIDTH * min(max(share, 0), 1)

    thick = height - 3
    sleeps = [
        (place(entry.started_at), place(entry.ended_at or now))
        for entry in entries
        if entry.type == "sleep" and not needs_check(entry, now)
    ]
    bars = [(left, right) for left, right in sleeps if right > left]
    pdf.rects(
        [(left, middle - thick / 2, right - left, thick) for left, right in bars],
        SLEEP_LIGHT,
    )
    drawn = {"sleep"} if bars else set()
    for kind, color in _MEALS:
        dots = [
            (place(entry.started_at), middle)
            for entry in entries
            if entry.type == kind and start <= entry.started_at < end
        ]
        pdf.dots(dots, 0.95, color)
        if dots:
            drawn.add(kind)
    return drawn


def _draw_legend(sheet: _Sheet, kinds: set[str], y: float) -> None:
    """Expliquer les couleurs qui servent vraiment."""
    x: float = _STRIP_LEFT + 18
    if "sleep" in kinds:
        sheet.pdf.rects([(x, y - 2.4, 5, 2.6)], SLEEP_LIGHT)
        x += 6.3 + sheet.text(x + 6.3, y, sheet.words("legend_sleep"), 9, SOFT) + 3
    for kind, color in _MEALS:
        if kind in kinds:
            sheet.pdf.dots([(x + 1, y - 1.1)], 0.95, color)
            x += 3 + sheet.text(x + 3, y, sheet.words(f"legend_{kind}"), 9, SOFT) + 3


def _more(
    within: list[Entry],
    days: dict[date, Day],
    period: VisitPeriod,
    settings: Settings,
    words: Words,
    now: datetime,
    time_zone: tzinfo,
) -> list[tuple[str, str]]:
    """Préparer « Et aussi » : ce qui n'a pas sa place dans le tableau."""

    def when(entry: Entry, *, hour: bool = False) -> str:
        moment = entry.started_at.astimezone(time_zone)
        text = words.day(moment.date())
        return words("at", date=text, time=f"{moment:%H:%M}") if hour else text

    items: list[tuple[str, str]] = []
    today = now.astimezone(time_zone).date()
    finished = [
        read.figures
        for day, read in days.items()
        if read.noted and period.first <= day < today
    ]
    if breast := sum(day.breast_seconds for day in finished):
        average = words.hours(breast / len(finished))
        items.append((words("at_breast"), words("per_day", value=average)))
    slept = [
        ((entry.ended_at or now) - entry.started_at).total_seconds()
        for entry in within
        if entry.type == "sleep" and not needs_check(entry, now)
    ]
    if slept:
        items.append((words("longest_sleep"), words.hours(max(slept))))
    colors = Counter(
        str(entry.details["color"])
        for entry in within
        if entry.type == "diaper" and entry.details.get("color")
    )
    if colors:
        text = ", ".join(
            words.count(f"color_{color}", number)
            for color, number in colors.most_common()
        )
        items.append((words("poops"), text))
    given = {
        entry.started_at.astimezone(time_zone).date()
        for entry in within
        if entry.type == "vitamin_d"
    }
    if given or settings.show_vitamin_d:
        # Le jour même ne compte que si la prise est déjà notée.
        total = (period.last - period.first).days + (period.last in given)
        if total := max(total, len(given)):
            text = words("days_out_of", given=len(given), total=total)
            items.append((words("vitamin_d"), text))
    fevers = [entry for entry in within if entry.type == "temperature" and entry.value]
    if fevers:
        highest = max(fevers, key=lambda entry: entry.value or 0)
        value = f"{words.number(highest.value or 0, 1)}\u00a0°C"
        text = words("highest", value=value, when=when(highest, hour=True))
        count = sum((entry.value or 0) >= FEVER for entry in fevers)
        if count > 1:
            text += f", {words('fevers', count=count, limit=f'{FEVER:g}\u00a0°C')}"
        items.append((words("temperature"), text))
    medicines: dict[str, list[Entry]] = {}
    for entry in within:
        if entry.type == "medicine":
            name = str(entry.details["name"])
            medicines.setdefault(name.casefold(), []).append(entry)
    for taken in medicines.values():
        name = str(taken[-1].details["name"])
        text = words.count("times", len(taken), name=name)
        key = "last_on" if len(taken) > 1 else "on"
        items.append((words("medicine"), words(key, text=text, date=when(taken[-1]))))
    return items


def _draw_more(
    sheet: _Sheet, period: VisitPeriod, items: list[tuple[str, str]]
) -> None:
    """Écrire « Et aussi » sur deux colonnes."""
    if not items:
        return
    pdf, words = sheet.pdf, sheet.words
    name_width, column = 32, _INNER / 2 + 2
    space = column - name_width - 4
    wrapped = [(name, pdf.wrap(text, "regular", 10, space)) for name, text in items]
    pairs = [wrapped[index : index + 2] for index in range(0, len(wrapped), 2)]
    hint = (
        words("since_the_visit", date=words.day(period.first))
        if period.since
        else words("since_the_start")
    )

    def height(pair: list[tuple[str, list[str]]]) -> float:
        return max(len(lines) for _, lines in pair) * 4.6 + 1.6

    if sheet.y + 7 + height(pairs[0]) > _BOTTOM:
        sheet.new_page()
    sheet.heading(words("more"), hint)
    sheet.y += 7
    for pair in pairs:
        if sheet.y + height(pair) > _BOTTOM:
            sheet.new_page()
        for index, (name, lines) in enumerate(pair):
            x = _MARGIN + index * column
            sheet.text(x, sheet.y, name, font="bold")
            for number, line in enumerate(lines):
                sheet.text(x + name_width, sheet.y + number * 4.6, line)
        sheet.y += height(pair)
