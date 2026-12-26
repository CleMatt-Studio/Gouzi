"""Couleurs, icônes et mots communs aux PDF."""

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date

from ..display import duration
from .writer import Pdf, ellipse, trace

WHITE = "#ffffff"
PAPER = "#eceef3"
HOLLOW = "#e1e4ec"
INK = "#2a1b33"
SOFT = "#5f5369"
RULE = "#d5d8e2"
PLUM, ON_PLUM = "#5b2e73", "#e9dcf0"
MEAL, MEAL_PALE, MEAL_INK = "#c92c63", "#fbe4ec", "#a81e4f"
MEAL_LIGHT, MEAL_DARK = "#ee9ab2", "#7d1338"
DIAPER, DIAPER_PALE, DIAPER_INK = "#f4b92f", "#fcf0cf", "#7a5200"
SLEEP, SLEEP_PALE, SLEEP_INK = "#3f4fa8", "#e4e8f9", "#36459a"
SLEEP_LIGHT = "#b9c0e6"
NIGHT, NIGHT_LIGHT, ON_NIGHT = "#232744", "#abb3e8", "#cdd3f2"

NBSP = "\u00a0"

# Tracés de Material Design Icons (licence Apache 2.0), dans un carré de 24.
_ICONS = {
    "star": (
        "M12,17.27L18.18,21L16.54,13.97L22,9.24L14.81,8.62L12,2L9.19,8.62L2,9.24"
        "L7.45,13.97L5.82,21L12,17.27Z"
    ),
    "meal": (
        "M12,2A3,3 0 0,1 15,5A3,3 0 0,1 12,8A3,3 0 0,1 9,5A3,3 0 0,1 12,2M20,18"
        "L18,12.56C17.65,11.57 17.34,10.71 16,10C14.62,9.3 13.62,9 12,9C10.37,9 "
        "9.38,9.3 8,10C6.66,10.71 6.35,11.57 6,12.56L4,18C3.68,19.35 6.36,20.44 "
        "8.11,21.19V19C8.11,18.05 8.97,17.38 10.69,16.97C10.85,16.93 11,16.91 "
        "11.12,16.89C10.58,16.07 10.36,15.34 10.34,15.28L12.11,14.68C12.12,14.7 "
        "12.63,16.27 13.84,17.06C14.05,17.13 14.26,17.21 14.46,17.3C15.23,17.64 "
        "15.69,18.08 15.84,18.61C14.5,19.14 13.22,19.41 12,19.41L11,19.31V21.94"
        "L12,22C13.37,22 14.67,21.72 15.89,21.19C17.64,20.44 20.25,19.13 20,18"
        "M15.5,17A1.5,1.5 0 0,1 14,15.5A1.5,1.5 0 0,1 15.5,14A1.5,1.5 0 0,1 "
        "17,15.5A1.5,1.5 0 0,1 15.5,17Z"
    ),
    "diaper": (
        "M12,20A6,6 0 0,1 6,14C6,10 12,3.25 12,3.25C12,3.25 18,10 18,14A6,6 0 0,1 "
        "12,20Z"
    ),
    "sleep": (
        "M23,12H17V10L20.39,6H17V4H23V6L19.62,10H23V12M15,16H9V14L12.39,10H9V8H15"
        "V10L11.62,14H15V16M7,20H1V18L4.39,14H1V12H7V14L3.62,18H7V20Z"
    ),
}
_TOES = ((118, 31, 24), (165, 37, 20.5), (204, 57, 18.5), (233, 87, 16.5))
_FOOT = (
    "M26 142C26 108 72 76 130 76C190 76 225 108 225 150C225 178 207 190 203 213"
    "C198 240 172 254 141 254C108 254 85 239 79 211C73 183 26 180 26 142Z"
)
_EYES = "M69 143.45Q90 109.85 111 143.45M147 143.45Q168 109.85 189 143.45"
_MOUTH = "M92 166Q130 176.56 168 166C168 202 150.9 214 130 214S92 202 92 166Z"


def draw_icon(pdf: Pdf, name: str, x: float, y: float, size: float, color: str) -> None:
    """Dessiner une icône."""
    pdf.push(size / 24, 0, 0, size / 24, x, y)
    pdf.paint(trace(_ICONS[name]), color)
    pdf.pop()


def draw_logo(pdf: Pdf, x: float, y: float, height: float) -> None:
    """Dessiner le pied qui rit."""
    scale = height / 248
    pdf.push(scale, 0, 0, scale, x - 19 * scale, y - 6 * scale)
    turn = math.radians(-14)
    pdf.push(math.cos(turn), math.sin(turn), -math.sin(turn), math.cos(turn), 56, 49)
    pdf.paint(ellipse(0, 0, 35, 38), DIAPER)
    pdf.pop()
    for toe_x, toe_y, radius in _TOES:
        pdf.dots([(toe_x, toe_y)], radius, PLUM)
    pdf.paint(trace(_FOOT), PLUM)
    smile = "#fff6e3"
    pdf.paint(trace(_EYES), stroke=smile, width=14, rounded=True)
    pdf.paint(trace(_MOUTH), smile, smile, 8, rounded=True)
    pdf.pop()


@dataclass(frozen=True, slots=True, kw_only=True)
class Words:
    """Écrit les textes, les nombres et les dates dans la langue de Home Assistant."""

    texts: Mapping[str, str] = field(repr=False)
    language: str

    def __call__(self, key: str, **values: str | int) -> str:
        """Traduire un texte et y placer des valeurs."""
        text = self.texts[key]
        for name, value in values.items():
            text = text.replace(f"{{{name}}}", str(value))
        return text

    def count(self, key: str, number: int, **values: str | int) -> str:
        """Écrire un nombre et son nom, au singulier ou au pluriel."""
        single = number == 1 or (number == 0 and self.language == "fr")
        return self(
            f"{key}_one" if single else key, count=self.number(number), **values
        )

    def number(self, value: float, decimals: int = 0, *, trim: bool = False) -> str:
        """Écrire un nombre : « 2 369 », « 6,7 »."""
        text = f"{value:,.{decimals}f}"
        if trim and decimals:
            text = text.rstrip("0").rstrip(".")
        if self.language == "fr":
            text = text.replace(",", NBSP).replace(".", ",")
        return text

    def day(self, day: date, *, year: bool = False) -> str:
        """Écrire une date : « 1er avril », « 3 mars 2026 »."""
        first = self("first_day") if day.day == 1 else day.day
        text = f"{first}{NBSP}{self(f'month_{day.month}')}"
        return f"{text} {day.year}" if year else text

    def age(self, born: date, day: date) -> str:
        """Écrire un âge : « 12 jours », « 2 mois et 3 jours »."""
        months = months_between(born, day)
        days = (day - month_start(born, months)).days
        if not months:
            return self.count("days", days)
        text = self.count("months", months)
        return (
            self("and", first=text, second=self.count("days", days)) if days else text
        )

    def hours(self, seconds: float) -> str:
        """Écrire une durée sans la couper en fin de ligne."""
        return duration(seconds).replace(" ", NBSP)


def month_start(born: date, months: int) -> date:
    """Donner le jour où bébé a tant de mois. Né un 31, il les a parfois le 1er."""
    total = born.month - 1 + months
    year, month = born.year + total // 12, total % 12 + 1
    try:
        return born.replace(year=year, month=month)
    except ValueError:
        return date(year + month // 12, month % 12 + 1, 1)


def months_between(born: date, day: date) -> int:
    """Compter les mois révolus."""
    months = (day.year - born.year) * 12 + day.month - born.month
    return months if month_start(born, months) <= day else months - 1
