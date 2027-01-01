"""Repères de sommeil selon l'âge, à titre indicatif.

Le total est la moyenne entre « Le Grand guide du sommeil de mon bébé » et les
repères du ministère de la Santé. Les siestes sont la moyenne entre ce livre et
des études, car le ministère n'en donne pas la durée.
Gouzi n'en tire ni alerte ni jugement : les besoins varient d'un bébé à l'autre.
"""

from dataclasses import dataclass
from datetime import date

type Minutes = tuple[int, int]


@dataclass(frozen=True)
class SleepGuide:
    """Repères d'une tranche d'âge, en minutes par 24 heures."""

    # Âge en mois : le début est compris, la fin ne l'est pas.
    start: int
    end: int
    total: Minutes
    nap: Minutes | None


SLEEP_GUIDES = (
    SleepGuide(0, 2, (900, 1110), (420, 480)),
    SleepGuide(2, 4, (840, 1050), (240, 330)),
    SleepGuide(4, 8, (780, 990), (150, 300)),
    SleepGuide(8, 12, (750, 960), (120, 240)),
    SleepGuide(12, 15, (720, 930), (120, 240)),
    SleepGuide(15, 36, (720, 900), (90, 210)),
    SleepGuide(36, 60, (660, 870), (90, 150)),
    SleepGuide(60, 72, (630, 810), None),
)


def months_old(born: date, day: date) -> int:
    """Compter les mois révolus."""
    months = (day.year - born.year) * 12 + day.month - born.month
    return months - (day.day < born.day)


def current_guide(born: date | None, day: date) -> int | None:
    """Trouver la tranche d'âge du bébé. Aucune avant la naissance ni après 6 ans."""
    if born is None or day < born:
        return None
    months = months_old(born, day)
    return next(
        (
            index
            for index, guide in enumerate(SLEEP_GUIDES)
            if guide.start <= months < guide.end
        ),
        None,
    )
