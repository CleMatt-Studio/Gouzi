"""Album souvenir : les souvenirs à gauche, les graphiques du mois à droite.

Au format A5. Seules les notes cochées « Souvenir » y entrent.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from functools import partial

from ..catalog import needs_check
from ..display import Display
from ..figures import Day, DayFigures, Period, sum_days
from ..history import by_day, read_day
from ..models import Baby, Entry
from ..settings import Settings
from .style import (
    DIAPER,
    DIAPER_INK,
    DIAPER_PALE,
    HOLLOW,
    INK,
    MEAL,
    MEAL_DARK,
    MEAL_INK,
    MEAL_LIGHT,
    MEAL_PALE,
    NBSP,
    NIGHT,
    NIGHT_LIGHT,
    ON_NIGHT,
    ON_PLUM,
    PAPER,
    PLUM,
    SLEEP,
    SLEEP_INK,
    SLEEP_PALE,
    SOFT,
    WHITE,
    Words,
    draw_icon,
    draw_logo,
    month_start,
    months_between,
)
from .writer import Align, Box, Pdf, Point

_WIDTH, _HEIGHT, _MARGIN = 148, 210, 14
_INNER = _WIDTH - 2 * _MARGIN
_RIGHT = _WIDTH - _MARGIN
_POINT = 25.4 / 72
# Une mesure faite dans les premiers jours vaut pour la naissance.
_AT_BIRTH = timedelta(days=14)
_MOMENTS = 14
_NIGHT_ROWS = 365
type _Sleep = tuple[datetime, datetime]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Souvenir:
    """Un souvenir, ou la suite d'un souvenir trop long pour une page."""

    day: date
    author: str
    text: str


@dataclass(frozen=True, slots=True, kw_only=True)
class _Story:
    """Tout ce que raconte l'album, prêt à dessiner."""

    name: str
    born: date
    # Premier jour qui n'est plus dans l'album, et nombre de mois commencés.
    end: date
    months: int
    souvenirs: Sequence[_Souvenir]
    sleeps: Sequence[_Sleep]
    meals: Sequence[datetime]
    days: dict[date, Day]
    measures: dict[str, list[tuple[date, float]]]
    time_zone: tzinfo

    def month(self, number: int) -> tuple[date, date]:
        """Donner le début et la fin d'un mois, le premier étant 1."""
        start = month_start(self.born, number - 1)
        return start, min(month_start(self.born, number), self.end)

    def period(self, start: date, end: date) -> Period:
        """Additionner des jours."""
        return sum_days(self.days, end, (end - start).days)

    def longest(self, start: date, end: date) -> _Sleep | None:
        """Trouver le plus long dodo commencé pendant une période."""
        chosen = [
            sleep
            for sleep in self.sleeps
            if start <= sleep[0].astimezone(self.time_zone).date() < end
        ]
        return max(chosen, key=lambda sleep: sleep[1] - sleep[0], default=None)


def draw_album(
    *,
    baby: Baby,
    born: date,
    entries: Sequence[Entry],
    settings: Settings,
    display: Display,
    words: Words,
    now: datetime,
    time_zone: tzinfo,
    first_year: bool,
) -> bytes:
    """Dessiner l'album, depuis la naissance."""
    story = _prepare(baby, born, entries, settings, display, now, time_zone, first_year)
    title = _title(story, words)
    pdf = Pdf(f"{baby.name}, {title[0].lower()}{title[1:]}", words.language)
    book = _Book(pdf, words, story)
    book.cover(title)
    book.birth()
    spreads = {3: book.growing, 6: book.eating, 9: book.sleeping}
    for number in range(1, story.months + 1):
        book.month(number)
        if number in spreads:
            spreads[number]()
    book.ending()
    return pdf.render()


def _prepare(
    baby: Baby,
    born: date,
    entries: Sequence[Entry],
    settings: Settings,
    display: Display,
    now: datetime,
    time_zone: tzinfo,
    first_year: bool,
) -> _Story:
    """Lire dans les saisies ce que raconte l'album."""
    today = now.astimezone(time_zone).date()
    end = today + timedelta(days=1)
    if first_year:
        end = min(end, month_start(born, 12))

    def local(entry: Entry) -> date:
        return entry.started_at.astimezone(time_zone).date()

    kept = [
        entry
        for entry in entries
        if entry.deleted_at is None and born <= local(entry) < end
    ]
    # Un sommeil commencé avant minuit compte aussi dans le jour suivant.
    days: dict[date, Day] = {}
    for day, found in by_day(kept, now, time_zone).items():
        if day < end and (read := read_day(day, found, now, time_zone, settings)):
            days[day] = read
    measures: dict[str, list[tuple[date, float]]] = {
        kind: [
            (local(entry), entry.value)
            for entry in kept
            if entry.type == kind and entry.value is not None
        ]
        for kind in ("weight", "height", "head")
    }
    return _Story(
        name=baby.name,
        born=born,
        end=end,
        months=max(months_between(born, end - timedelta(days=1)) + 1, 1),
        souvenirs=[
            _Souvenir(
                day=local(entry), author=display.author(entry), text=entry.note or ""
            )
            for entry in kept
            if entry.type == "note" and entry.starred
        ],
        sleeps=[
            (entry.started_at, entry.ended_at)
            for entry in kept
            if entry.type == "sleep" and entry.ended_at and not needs_check(entry, now)
        ],
        meals=[
            entry.started_at
            for entry in kept
            if entry.type in ("breastfeeding", "bottle", "solid")
        ],
        days=days,
        measures=measures,
        time_zone=time_zone,
    )


def _title(story: _Story, words: Words) -> str:
    """Nommer l'album selon l'âge de bébé."""
    if story.months == 12:
        return words("first_year")
    return words.count("first_months", story.months)


class _Book:
    """Les pages de l'album. Une page paire est à gauche."""

    def __init__(self, pdf: Pdf, words: Words, story: _Story) -> None:
        """Préparer un album vide."""
        self.pdf = pdf
        self.words = words
        self.story = story

    def _page(self, color: str, number_color: str | None = SOFT) -> None:
        """Commencer une page numérotée."""
        self.pdf.page(_WIDTH, _HEIGHT, color)
        if number_color:
            number = self.pdf.count
            left = number % 2 == 0
            self._text(
                _MARGIN if left else _RIGHT,
                _HEIGHT - 9,
                str(number),
                9.5,
                number_color,
                font="bold",
                align="left" if left else "right",
            )

    def _text(
        self,
        x: float,
        y: float,
        text: str,
        size: float,
        color: str = INK,
        *,
        font: str = "regular",
        align: Align = "left",
    ) -> float:
        """Écrire une ligne."""
        return self.pdf.text(x, y, text, font, size, color, align)

    def _block(
        self,
        y: float,
        text: str,
        size: float,
        color: str = INK,
        *,
        font: str = "regular",
        lead: float = 1.35,
    ) -> float:
        """Écrire un paragraphe. Renvoie la ligne suivante."""
        for line in self.pdf.wrap(text, font, size, _INNER):
            self._text(_MARGIN, y, line, size, color, font=font)
            y += size * _POINT * lead
        return y

    def _fit(self, text: str, font: str, size: float, width: float = _INNER) -> float:
        """Réduire un texte pour qu'il tienne sur une ligne."""
        while self.pdf.measure(text, font, size) > width and size > 8:
            size -= 1
        return size

    def _big(self, color: str, ink: str, value: str, *lines: str) -> None:
        """Remplir une page avec un seul chiffre."""
        self._page(color, ink)
        size = self._fit(value, "heavy", 74)
        self._text(_MARGIN - 1, 104, value, size, ink, font="heavy")
        y = 117.0
        for line in lines:
            y = self._block(y, line, 15, ink) + 4

    def _head(self, title: str, hint: str, color: str = INK, soft: str = SOFT) -> None:
        """Écrire le titre d'une page."""
        self._text(_MARGIN, 27, title, 22, color, font="heavy")
        self._block(35, hint, 11, soft)

    # Couverture et naissance

    def cover(self, title: str) -> None:
        """Dessiner la couverture."""
        self._page(PAPER, None)
        draw_logo(self.pdf, _WIDTH / 2 - 41, 15, 95)
        self.pdf.rects([(0, 126, _WIDTH, _HEIGHT - 126)], PLUM)
        name = self.story.name
        size = self._fit(name, "title", 104)
        self._text(_MARGIN - 1.5, 166, name, size, WHITE, font="title")
        self._text(_MARGIN, 181, title, 17, WHITE, font="bold")
        last = self.story.end - timedelta(days=1)
        self._text(_MARGIN, 188.5, self._dates(self.story.born, last), 11.5, ON_PLUM)

    def _dates(self, first: date, last: date, *, year: bool = True) -> str:
        """Écrire « 3 mars – 2 avril »."""
        write = partial(self.words.day, year=year)
        return write(first) if first == last else f"{write(first)} – {write(last)}"

    def birth(self) -> None:
        """Le jour de la naissance, et les premières mesures."""
        story, words = self.story, self.words
        self._page(WHITE)
        weekday = words(f"weekday_long_{story.born.weekday()}")
        self._text(_MARGIN, 27, weekday, 22, PLUM, font="heavy")
        born = words.day(story.born, year=True)
        self._text(_MARGIN, 36.5, born, 22, PLUM, font="heavy")
        first = next((note for note in story.souvenirs if note.day == story.born), None)
        text = first.text if first else words("hello", name=story.name)
        room = 100
        size = 30.0
        while (
            size > 11
            and len(self.pdf.wrap(text, "bold", size, _INNER)) * size * _POINT * 1.28
            > room
        ):
            size -= 1
        y = self._block(84, text, size, font="bold", lead=1.28)
        if first:
            self._text(_MARGIN, y - 1, first.author, 11, SOFT)

        early = {
            kind: values[0][1]
            for kind, values in story.measures.items()
            if values and values[0][0] <= story.born + _AT_BIRTH
        }
        self._page(DIAPER, INK)
        if head := early.get("head"):
            # Le tour, en centimètres, donne le rayon en millimètres.
            center = _WIDTH / 2
            self.pdf.dots([(center, 82)], head * 10 / 2 / 3.14159, WHITE)
            middle = partial(self._text, center, align="center")
            middle(69, words("head_1"), 15, font="bold")
            middle(76.5, words("head_2"), 15, font="bold")
            middle(95, self._measure("head", head), 38, font="heavy")
            middle(106, words("head_hint"), 9.5, SOFT)
        else:
            draw_logo(self.pdf, _WIDTH / 2 - 30, 45, 70)
        x: float = _MARGIN
        for kind in ("weight", "height"):
            if value := early.get(kind):
                self._text(x, 167, self._measure(kind, value), 30, font="heavy")
                self._text(x, 175, words(f"{kind}_at_birth"), 12)
                x = _WIDTH / 2 + 6

    def _measure(self, kind: str, value: float) -> str:
        """Écrire une mesure et son unité."""
        decimals, unit = (2, "kg") if kind == "weight" else (1, "cm")
        return f"{self.words.number(value, decimals, trim=True)}{NBSP}{unit}"

    # Un mois

    def month(self, number: int) -> None:
        """Les souvenirs du mois à gauche, ses graphiques à droite."""
        story = self.story
        start, end = story.month(number)
        period = story.period(start, end)
        souvenirs = [
            note
            for note in story.souvenirs
            if start <= note.day < end and note.day != story.born
        ]
        # Le jour de la naissance n'a montré que son premier souvenir.
        if number == 1:
            souvenirs = [n for n in story.souvenirs if n.day == story.born][
                1:
            ] + souvenirs
        if not souvenirs and not period.days:
            return
        longest = story.longest(start, end)
        pages = self._spread_out(souvenirs)
        if pages:
            self._page(WHITE)
            self._month_title(number, start, end)
            self._write(pages[0])
        elif longest:
            self._longest(number, start, end, longest)
        else:
            self._page(SLEEP_PALE)
            self._month_title(number, start, end)
        self._month_charts(number, start, end, period, longest)
        # D'autres souvenirs, toujours par deux pages pour garder le même côté.
        others = pages[1:]
        for notes in others:
            self._page(WHITE)
            self._month_title(number, start, end)
            self._write(notes)
        if len(others) % 2:
            self._page(PAPER)
            draw_icon(self.pdf, "star", _WIDTH / 2 - 15, 90, 30, DIAPER)

    def _month_title(self, number: int, start: date, end: date) -> None:
        """Écrire « 3e mois » et ses dates."""
        words = self.words
        x = _MARGIN - 0.7
        x += self._text(x, 35, str(number), 66, PLUM, font="heavy") + 1
        ordinal = words("ordinal_1" if number == 1 else "ordinal")
        if number in (2, 3) and words.language != "fr":
            ordinal = words(f"ordinal_{number}")
        x += self._text(x, 23, ordinal, 18, PLUM, font="heavy") + 3
        self._text(x, 27, words("month"), 20, PLUM, font="heavy")
        dates = self._dates(start, end - timedelta(days=1), year=False)
        self._text(x, 34.8, dates, 11.5, SOFT)

    def _longest(self, number: int, start: date, end: date, sleep: _Sleep) -> None:
        """Remplacer des souvenirs absents par le plus long dodo du mois."""
        self._page(SLEEP_PALE)
        self._month_title(number, start, end)
        value = self._hours(sleep)
        size = self._fit(value, "heavy", 58)
        self._text(_MARGIN - 1, 128, value, size, SLEEP_INK, font="heavy")
        self._text(_MARGIN, 139, self.words("longest_of_month"), 14)

    def _hours(self, sleep: _Sleep) -> str:
        """Écrire la durée d'un dodo."""
        return self.words.hours((sleep[1] - sleep[0]).total_seconds())

    _TOP, _BOTTOM = 56, _HEIGHT - 24
    _SMALLEST = 13

    def _tall(self, note: _Souvenir, size: float) -> float:
        """Mesurer la hauteur d'un souvenir."""
        lines = self.pdf.wrap(note.text, "bold", size, _INNER)
        return 6.5 + (max(len(lines), 1) - 1) * size * _POINT * 1.28 + size * _POINT

    def _spread_out(self, souvenirs: Sequence[_Souvenir]) -> list[list[_Souvenir]]:
        """Répartir les souvenirs sur autant de pages qu'il en faut."""
        room = self._BOTTOM - self._TOP
        step = self._SMALLEST * _POINT * 1.28
        longest = int((room - 14) / step)
        pieces: list[_Souvenir] = []
        for note in souvenirs:
            lines = self.pdf.wrap(note.text, "bold", self._SMALLEST, _INNER)
            if len(lines) <= longest:
                pieces.append(note)
                continue
            pieces += [
                _Souvenir(
                    day=note.day,
                    author=note.author,
                    text=" ".join(lines[index : index + longest]),
                )
                for index in range(0, len(lines), longest)
            ]
        pages: list[list[_Souvenir]] = []
        used = room + 1.0
        for note in pieces:
            tall = self._tall(note, self._SMALLEST)
            if used + 8 + tall > room:
                pages.append([])
                used = -8
            pages[-1].append(note)
            used += 8 + tall
        return pages

    def _write(self, notes: list[_Souvenir]) -> None:
        """Écrire des souvenirs, aussi grands que la page le permet."""
        room = self._BOTTOM - self._TOP
        for size in range(31, self._SMALLEST - 1, -1):
            total = sum(self._tall(note, size) for note in notes)
            if total + (len(notes) - 1) * 8 <= room:
                break
        gap = min((room - total) / max(len(notes) - 1, 1), 16)
        y: float = self._TOP
        for note in notes:
            draw_icon(self.pdf, "star", _MARGIN - 0.7, y - 4.1, 5.6, DIAPER)
            day = self.words.day(note.day)
            x = _MARGIN + 6.5
            x += self._text(x, y, day, 11, PLUM, font="bold") + 2.5
            self._text(x, y, note.author, 11, SOFT)
            self._block(
                y + 4 + size * _POINT * 0.88, note.text, size, font="bold", lead=1.28
            )
            y += self._tall(note, size) + gap

    def _month_charts(
        self,
        number: int,
        start: date,
        end: date,
        period: Period,
        longest: _Sleep | None,
    ) -> None:
        """Les moyennes du mois, ses nuits et ses mesures."""
        words, pdf = self.words, self.pdf
        self._page(PAPER)
        width = (_INNER - 6) / 3
        sleep = period.average(lambda day: day.sleep_seconds)
        tiles = (
            ("meal", self._average(period, lambda day: day.meals), MEAL_PALE, MEAL_INK),
            (
                "diaper",
                self._average(period, lambda day: day.diapers),
                DIAPER_PALE,
                DIAPER_INK,
            ),
            ("sleep", words.hours(sleep) if sleep else "–", SLEEP_PALE, SLEEP_INK),
        )
        for index, (icon, value, color, ink) in enumerate(tiles):
            x = _MARGIN + index * (width + 3)
            pdf.panel((x, 16, width, 31), 5, color)
            draw_icon(pdf, icon, x + 4, 19, 7, ink)
            size = self._fit(value, "heavy", 21, width - 6)
            self._text(x + 4, 36, value, size, ink, font="heavy")
            text = words(f"{icon}s_per_day")
            self._text(
                x + 4, 42.3, text, self._fit(text, "regular", 9.5, width - 6), INK
            )

        found = [
            (kind, values[-1])
            for kind in ("weight", "height", "head")
            if (
                values := [
                    value
                    for value in self.story.measures[kind]
                    if start <= value[0] < end
                    and (number > 1 or value[0] > self.story.born + timedelta(days=1))
                ]
            )
        ]
        height = 112 if found else 126
        pdf.panel((_MARGIN, 51, _INNER, height), 5, WHITE)
        x, inner = _MARGIN + 5, _INNER - 10
        self._text(x, 60, words("nights_and_naps"), 12.5, font="heavy")
        self._noons(x, 67.5, inner, SOFT)
        self._wall((x, 70, inner, height - 31), start, end, SLEEP, MEAL)
        y = 51 + height - 4.5
        pdf.panel((x, y - 2.4, 5, 2.2), 1, SLEEP)
        at = x + 6.5 + self._text(x + 6.5, y, words("legend_sleep"), 9.5, SOFT) + 4
        pdf.dots([(at, y - 1.2)], 0.85, MEAL)
        self._text(at + 2.5, y, words("legend_meals"), 9.5, SOFT)
        if longest:
            text = words("longest_sleep_is", value=self._hours(longest))
            self._text(x + inner, y, text, 9.5, SOFT, align="right")
        if found:
            pdf.panel((_MARGIN, 167, _INNER, 21), 5, WHITE)
            for index, (kind, (_, measured)) in enumerate(found):
                place = x + index * 30
                text = self._measure(kind, measured)
                self._text(place, 176.5, text, 15, PLUM, font="heavy")
                self._text(place, 182.5, words(kind), 9.5)
            last = max(day for _, (day, _) in found)
            text = words("on_date", date=words.day(last))
            self._text(x + inner, 182.5, text, 9.5, SOFT, align="right")

    def _average(self, period: Period, value: Callable[[DayFigures], float]) -> str:
        """Écrire une moyenne par jour."""
        average = period.average(value)
        return "–" if average is None else self.words.number(average, 1)

    def _noons(self, x: float, y: float, width: float, color: str) -> None:
        """Écrire les heures d'une frise de midi à midi."""
        words = self.words
        names = (words("noon"), "18 h", words("midnight"), "6 h", words("noon"))
        aligns: tuple[Align, ...] = ("left", "center", "center", "center", "right")
        for index, (name, align) in enumerate(zip(names, aligns, strict=True)):
            self._text(x + width * index / 4, y, name, 9.5, color, align=align)

    def _wall(
        self, box: Box, start: date, end: date, color: str, dots: str | None = None
    ) -> None:
        """Dessiner une ligne par nuit, de midi à midi."""
        x, y, width, height = box
        rows = max((end - start).days, 1)
        row = height / max(rows, 28)
        zone = self.story.time_zone
        noons = [
            datetime.combine(start + timedelta(days=day), time(12), zone).astimezone(
                UTC
            )
            for day in range(rows + 1)
        ]

        def place(moment: datetime, index: int) -> float:
            length = (noons[index + 1] - noons[index]).total_seconds()
            share = (moment - noons[index]).total_seconds() / length
            return x + width * min(max(share, 0), 1)

        def line_of(moment: datetime) -> int:
            local = moment.astimezone(zone)
            return (local.date() - start).days - (local.hour < 12)

        bars: list[Box] = []
        for begin, stop in self.story.sleeps:
            for index in range(
                max(line_of(begin), 0), min(line_of(stop), rows - 1) + 1
            ):
                left, right = place(begin, index), place(stop, index)
                if right > left:
                    # Serrées, les lignes se touchent pour ne pas laisser de rayures.
                    thick = row * (0.72 if row > 2 else 1.04)
                    bars.append((left, y + index * row, right - left, thick))
        self.pdf.rects(bars, color)
        if dots:
            points: list[Point] = [
                (place(meal, index), y + (index + 0.36) * row)
                for meal in self.story.meals
                if 0 <= (index := line_of(meal)) < rows
            ]
            self.pdf.dots(points, min(0.85, row * 0.24), dots)

    # Pages en couleur, tous les trois mois

    def growing(self) -> None:
        """Ce que bébé a pris depuis la naissance."""
        weights, heights = (self.story.measures[kind] for kind in ("weight", "height"))
        shown = [
            (kind, values)
            for kind, values in (("weight", weights), ("height", heights))
            if len(values) > 1
        ]
        if not shown:
            return
        words = self.words
        gains = {
            kind: self._measure(kind, abs(values[-1][1] - values[0][1]))
            for kind, values in shown
            if values[-1][1] > values[0][1]
        }
        if "weight" in gains:
            lines = [words("gained")]
            if "height" in gains:
                lines.append(words("grown_too", value=gains["height"]))
            self._big(PLUM, WHITE, f"+ {gains['weight']}", *lines)
        elif "height" in gains:
            self._big(PLUM, WHITE, f"+ {gains['height']}", words("grown"))
        else:
            self._page(PLUM, WHITE)
        self._page(WHITE)
        self._head(words("growing"), words("growing_hint"))
        for index, (kind, values) in enumerate(shown):
            self._curve(62 + index * 74, kind, values)

    def _curve(self, y: float, kind: str, values: list[tuple[date, float]]) -> None:
        """Dessiner une courbe simple, du premier au dernier point."""
        story, height = self.story, 39
        self.pdf.panel((_MARGIN, y - 14, _INNER, height + 26), 5, PAPER)
        self._text(
            _MARGIN + 5, y - 6, self.words(f"{kind}_curve"), 12.5, PLUM, font="heavy"
        )
        numbers = [value for _, value in values]
        low, high = min(numbers), max(numbers)
        margin = (high - low) * 0.12 or 1
        low, high = low - margin, high + margin
        length = max((story.end - story.born).days, 1)
        left, width = _MARGIN + 9, _INNER - 24
        points = [
            (
                left + width * (day - story.born).days / length,
                y + height - (value - low) / (high - low) * height,
            )
            for day, value in values
        ]
        self.pdf.line(points, PLUM, 0.9)
        self.pdf.dots(points, 1.5, PLUM)
        (first_x, first_y), (last_x, last_y) = points[0], points[-1]
        first, last = self._measure(kind, numbers[0]), self._measure(kind, numbers[-1])
        self._text(first_x + 3.5, first_y + 4.2, first, 12, font="heavy")
        self._text(last_x, last_y - 4, last, 12, font="heavy", align="center")
        step = max(3, -(-story.months // 5))
        self._text(_MARGIN + 6, y + height + 8.5, self.words("birth"), 9.5)
        for month in range(step, story.months + 1, step):
            day = month_start(story.born, month)
            x = left + width * min((day - story.born).days / length, 1)
            text = self.words.count("months", month)
            self._text(x, y + height + 8.5, text, 9.5, align="center")

    def eating(self) -> None:
        """Les repas, mois après mois."""
        story, words = self.story, self.words
        total = story.period(story.born, story.end).total
        if not total.meals:
            return
        hours = round(total.breast_seconds / 3600)
        liters = total.bottle_ml / 1000
        milk = words.number(liters, 0 if liters >= 10 else 1)
        if hours:
            lines = [words("at_breast_total")]
            if liters:
                lines.append(words("and_liters", value=milk))
            self._big(MEAL, WHITE, f"{words.number(hours)}{NBSP}h", *lines)
        elif liters:
            self._big(MEAL, WHITE, f"{milk}{NBSP}l", words("from_bottle"))
        else:
            self._big(MEAL, WHITE, words.number(total.meals), words("meals_total"))

        self._page(WHITE)
        self._head(words("eating"), words("eating_hint"))
        kinds: tuple[tuple[str, Callable[[DayFigures], float], str], ...] = (
            ("breastfeeding", lambda day: day.breastfeedings, MEAL),
            ("bottle", lambda day: day.bottles, MEAL_LIGHT),
            ("solid", lambda day: day.solids, MEAL_DARK),
        )
        x: float = _MARGIN
        for name, value, color in kinds:
            if value(total):
                self.pdf.dots([(x + 1.5, 48)], 1.5, color)
                text = words(f"legend_{name}")
                x += 9 + self._text(x + 4.5, 49.3, text, 10.5)
        periods = [
            story.period(*story.month(number)) for number in range(1, story.months + 1)
        ]
        averages = [
            [period.average(value) or 0 for *_, value, _ in kinds] for period in periods
        ]
        highest = max(map(sum, averages)) or 1
        base, tall, width = 172, 105, _INNER / len(periods)
        for index, parts in enumerate(averages):
            y: float = base
            left = _MARGIN + index * width
            for part, (_, _, color) in zip(parts, kinds, strict=True):
                height = part / highest * tall
                if height > 0.5:
                    self.pdf.rects(
                        [(left + 1, y - height + 0.35, width - 2, height - 0.35)], color
                    )
                    y -= height
            center = left + width / 2
            if sum(parts) and width > 6:
                text = words.number(sum(parts), 1)
                self._text(center, y - 2.2, text, 9.5, font="bold", align="center")
            if len(periods) <= 24 or index % 3 == 0:
                self._text(center, base + 6, str(index + 1), 9.5, SOFT, align="center")
        self._text(_MARGIN, base + 12.5, words("month"), 9.5, SOFT)

    def sleeping(self) -> None:
        """Le plus long dodo, et toutes les nuits."""
        story, words = self.story, self.words
        longest = story.longest(story.born, story.end)
        if longest is None:
            return
        night = longest[0].astimezone(story.time_zone)
        first = night.date() - timedelta(days=night.hour < 12)
        next_day = words.day(first + timedelta(days=1))
        text = words("longest_night", first=words.day(first), second=next_day)
        self._big(SLEEP, WHITE, self._hours(longest), text)

        # Au-delà d'un an, la dernière année : les lignes resteraient illisibles.
        count = min((story.end - story.born).days, _NIGHT_ROWS)
        start = story.end - timedelta(days=count)
        self._page(NIGHT, ON_NIGHT)
        title = words.count("all_nights", count)
        self._head(title, words("all_nights_hint"), WHITE, ON_NIGHT)
        left, width, top, tall = _MARGIN + 9, _INNER - 9, 48, 142
        self._noons(left, 45, width, ON_NIGHT)
        self._wall((left, top, width, tall), start, story.end, NIGHT_LIGHT)
        for index in range(10, count - 6):
            day = start + timedelta(days=index)
            if day.day == 1:
                y = top + tall * index / max(count, 28) + 1
                name = words(f"month_short_{day.month}")
                self._text(left - 2, y, name, 9, ON_NIGHT, align="right")

    # Fin

    def ending(self) -> None:
        """Les grands moments, les totaux et le dos de l'album."""
        story, words = self.story, self.words
        if moments := self._moments():
            self._page(WHITE)
            self._head(words("moments"), words("moments_hint"))
            step = min((_HEIGHT - 74) / max(len(moments) - 1, 1), 14)
            x, y = _MARGIN + 35, 50.0
            end = y + step * (len(moments) - 1)
            if len(moments) > 1:
                self.pdf.line([(x, y - 1.5), (x, end - 1.5)], HOLLOW, 1)
            for note in moments:
                draw_icon(self.pdf, "star", x - 3.6, y - 5.1, 7.2, DIAPER)
                day = words.day(note.day)
                self._text(x - 6.5, y, day, 10.5, PLUM, font="bold", align="right")
                [title, *more] = self.pdf.wrap(
                    _first_words(note.text), "regular", 12, _RIGHT - x - 8
                ) or [""]
                self._text(x + 6.5, y, f"{title}…" if more else title, 12)
                y += step
        else:
            self._page(PAPER)

        total = story.period(story.born, story.end).total
        self._page(PLUM, None)
        slept = words("hours_of_sleep", count=words.number(len(story.sleeps)))
        # Ce que la famille n'a pas suivi n'a pas de bande à zéro.
        hours = total.sleep_seconds / 3600
        rows = [
            (color, ink, words.number(value), text)
            for color, ink, value, text in (
                (MEAL, WHITE, total.meals, words("meals_total")),
                (DIAPER, INK, total.diapers, words("diapers")),
                (SLEEP, WHITE, hours, slept),
                (PLUM, WHITE, 1, words("one_baby")),
            )
            if value
        ]
        height = _HEIGHT / len(rows)
        for index, (color, ink, value, text) in enumerate(rows):
            top = index * height
            self.pdf.rects([(0, top, _WIDTH, height + 0.2)], color)
            top += (height - 53) / 2
            size = self._fit(value, "heavy", 60)
            self._text(_MARGIN - 1, top + 31, value, size, ink, font="heavy")
            self._text(_MARGIN, top + 41, text, 12.5, ink)
        self._page(PAPER, None)
        draw_logo(self.pdf, _WIDTH / 2 - 21, 80, 48)

    def _moments(self) -> list[_Souvenir]:
        """Choisir les grands moments : tous, ou les premiers de chaque mois."""
        souvenirs = list(self.story.souvenirs)
        if len(souvenirs) <= _MOMENTS:
            return souvenirs
        first: dict[int, _Souvenir] = {}
        for note in souvenirs:
            first.setdefault(months_between(self.story.born, note.day), note)
        return list(first.values())[:_MOMENTS]


def _first_words(text: str) -> str:
    """Garder le début d'un souvenir, jusqu'au premier signe de ponctuation."""
    return next(
        (part.strip() for part in re.split(r"[.,!?;:…\n]", text) if part.strip()), ""
    )
