"""Les PDF de Gouzi, dessinés sur place, sans dépendance ni réseau.

Ces fonctions lisent la base et calculent : les appeler hors de la boucle de HA.
"""

from datetime import date, datetime, tzinfo

from ..display import Display
from ..models import Baby
from ..settings import Settings
from ..store import EntryNotFoundError, GouziStore
from .album import draw_album
from .style import Words
from .visit import draw_visit


def visit_pdf(
    store: GouziStore,
    baby: Baby,
    entry_id: str | None,
    settings: Settings,
    words: Words,
    now: datetime,
    time_zone: tzinfo,
) -> bytes:
    """Préparer le résumé d'une visite, ou de maintenant si aucune n'est choisie."""
    visit = store.get(entry_id) if entry_id else None
    if visit is not None and visit.type != "visit":
        raise EntryNotFoundError(visit.id)
    return draw_visit(
        baby=baby,
        entries=store.everything(baby.id),
        visit=visit,
        settings=settings,
        words=words,
        now=now,
        time_zone=time_zone,
    )


def album_pdf(
    store: GouziStore,
    baby: Baby,
    born: date,
    display: Display,
    words: Words,
    now: datetime,
    time_zone: tzinfo,
    *,
    first_year: bool,
) -> bytes:
    """Préparer l'album souvenir."""
    return draw_album(
        baby=baby,
        born=born,
        entries=store.everything(baby.id),
        settings=display.settings,
        display=display,
        words=words,
        now=now,
        time_zone=time_zone,
        first_year=first_year,
    )
