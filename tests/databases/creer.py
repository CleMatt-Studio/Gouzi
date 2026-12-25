"""Crée une vraie base avec le code d'une version déjà livrée de Gouzi.

À lancer une seule fois par version, depuis une copie de cette version :

    git worktree add /tmp/gouzi-1.1.0 1.1.0
    PYTHONPATH=/tmp/gouzi-1.1.0 python tests/databases/creer.py 1.1.0

Toutes les saisies sont inventées. Une base livrée ici ne se régénère jamais :
c'est elle qui prouve qu'une mise à jour ne perd rien.
"""

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from custom_components.gouzi.catalog import CATALOG
from custom_components.gouzi.journal import Actor, Journal
from custom_components.gouzi.models import Baby, Side, Source
from custom_components.gouzi.settings import Settings
from custom_components.gouzi.store import GouziStore

START = datetime(2026, 1, 5, 5, tzinfo=UTC)
DAYS = 8


def create(path: Path) -> None:
    """Remplir huit jours, comme le feraient deux parents."""
    store = GouziStore(path)
    store.save_baby(Baby(id="baby", name="Bébé test", birth_date="2026-01-04"))
    store.save_settings(
        {"dad_user": "dad", "mum_user": "mum", "bottle_1": 70, "night_start": "20:00"}
    )
    settings = Settings.load(store.settings())

    def do(moment: datetime, action: str, *args: object, **values: object) -> object:
        author = ("dad", "mum", "nanny")[moment.hour % 3]
        with store.tap(author, moment) as tap:
            journal = Journal(
                tap=tap,
                actor=Actor(user_id=author, source=Source.DASHBOARD, is_parent=True),
                baby_id="baby",
                settings=settings,
                time_zone=ZoneInfo("Europe/Paris"),
            )
            return getattr(journal, action)(*args, **values)

    for number in range(DAYS * 8):
        now = START + timedelta(hours=3 * number)
        do(now, "start", "breastfeeding")
        do(now + timedelta(minutes=9), "switch_side", "breastfeeding")
        do(now + timedelta(minutes=12), "pause", "breastfeeding")
        do(now + timedelta(minutes=13), "resume", "breastfeeding")
        do(now + timedelta(minutes=20), "finish", "breastfeeding")
        kind = ("pee", "poop", "mixed", "change")[number % 4]
        details = {"color": "yellow", "irritation": True} if kind == "poop" else {}
        do(
            now + timedelta(minutes=25),
            "log",
            "diaper",
            subtype=kind,
            details=details,
            note="Note d'essai, avec des accents : é è ç ⭐"
            if number % 10 == 0
            else None,
        )
        do(now + timedelta(minutes=30), "start", "sleep")
        do(now + timedelta(minutes=150), "finish", "sleep")
        if number % 8 == 3:
            do(now + timedelta(minutes=155), "log", "bottle", preset=number % 3 + 1)
            do(now + timedelta(minutes=156), "log", "vitamin_d")
        if number % 8 == 5 and "bath" in CATALOG:
            later = now + timedelta(minutes=160)
            do(later, "log", "bath")
            do(later, "log", "cord", subtype="cord_care")
            do(later, "log", "medicine", details={"name": "Sirop test", "dose": "1"})
            do(later, "log", "temperature", value=36.8)
            do(later, "log", "weight", value=round(3.2 + number / 500, 2))
            do(later, "log", "note", note="Premier sourire", starred=True)
            do(later, "start", "tummy_time")
            do(later + timedelta(minutes=4), "finish", "tummy_time")

    end = START + timedelta(days=DAYS)
    deleted = do(end, "log", "bottle", value=33.5)
    do(end + timedelta(minutes=1), "delete", deleted.id)  # type: ignore[attr-defined]
    do(end + timedelta(minutes=2), "start", "breastfeeding", Side.RIGHT)
    store.close()


if __name__ == "__main__":
    target = Path(__file__).with_name(f"gouzi-{sys.argv[1]}.db")
    if target.exists():
        sys.exit(f"{target.name} existe déjà")
    create(target)
