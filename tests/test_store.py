"""Tests de la base de données."""

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from custom_components.gouzi.catalog import InvalidEntryError
from custom_components.gouzi.models import Baby, Entry, Segment, Side, Source
from custom_components.gouzi.store import (
    EntryNotFoundError,
    GouziStore,
    TimerRunningError,
)

from .conftest import NOW, add, delete, make_entry, restore, update

PARIS = ZoneInfo("Europe/Paris")


def test_everything_is_kept(store: GouziStore, path: Path) -> None:
    """Une saisie complète est relue à l'identique, même après réouverture."""
    entry = make_entry(
        "breastfeeding",
        ended_at=NOW + timedelta(minutes=20),
        left_seconds=720,
        right_seconds=300,
        note="Une note",
        starred=True,
        author_id="parent_a",
        source=Source.BUTTON,
        segments=(
            Segment(
                started_at=NOW,
                ended_at=NOW + timedelta(minutes=12),
                side=Side.LEFT,
            ),
            Segment(
                started_at=NOW + timedelta(minutes=15),
                ended_at=NOW + timedelta(minutes=20),
                side=Side.RIGHT,
            ),
        ),
    )
    assert add(store, entry) == entry
    store.close()

    reopened = GouziStore(path)
    assert reopened.get(entry.id) == entry
    reopened.close()


def test_notes_and_names_stay_out_of_logs() -> None:
    """Une note ou un prénom n'apparaît pas dans le texte technique."""
    assert "secret" not in repr(make_entry(note="secret"))
    assert "secret" not in repr(Baby(id="baby", name="secret"))


def test_update(store: GouziStore) -> None:
    """Une correction garde l'auteur et la date de création."""
    entry = add(store, make_entry(author_id="parent_a"))
    later = NOW + timedelta(hours=1)
    changed = update(
        store, entry.id, later, subtype="poop", details={"color": "yellow"}, note="Note"
    )
    assert (changed.subtype, changed.details) == ("poop", {"color": "yellow"})
    assert (changed.author_id, changed.created_at) == ("parent_a", NOW)
    assert changed.updated_at == later
    assert store.get(entry.id) == changed


@pytest.mark.parametrize("name", ["id", "type", "author_id", "deleted_at"])
def test_identity_cannot_change(store: GouziStore, name: str) -> None:
    """Le type ou l'auteur d'une saisie ne se corrige pas."""
    entry = add(store, make_entry())
    with pytest.raises(InvalidEntryError):
        update(store, entry.id, NOW, **{name: "other"})


def test_invalid_update_changes_nothing(store: GouziStore) -> None:
    """Une correction refusée laisse la saisie intacte."""
    entry = add(store, make_entry("bottle"))
    with pytest.raises(InvalidEntryError):
        update(store, entry.id, NOW, value=-5)
    assert store.get(entry.id) == entry


def test_trash_and_restore(store: GouziStore) -> None:
    """Une saisie supprimée se récupère telle quelle."""
    entry = add(store, make_entry(note="Note"))
    period = (NOW - timedelta(days=1), NOW + timedelta(days=1))

    deleted = delete(store, entry.id, NOW)
    assert store.between("baby", *period) == []
    assert store.trash("baby") == [deleted]
    with pytest.raises(EntryNotFoundError):
        delete(store, entry.id, NOW)
    with pytest.raises(EntryNotFoundError):
        update(store, entry.id, NOW, note="Autre")

    assert restore(store, entry.id, NOW) == entry
    assert store.between("baby", *period) == [entry]
    with pytest.raises(EntryNotFoundError):
        restore(store, entry.id, NOW)


def test_only_old_trash_is_erased(store: GouziStore) -> None:
    """La corbeille se vide après 10 jours, et rien d'autre n'est effacé."""
    ancient = add(store, make_entry(started_at=NOW - timedelta(days=3650)))
    old = add(store, make_entry())
    recent = add(store, make_entry())
    delete(store, old.id, NOW - timedelta(days=10, seconds=1))
    delete(store, recent.id, NOW - timedelta(days=9))

    assert store.purge_trash(NOW) == 1
    with pytest.raises(EntryNotFoundError):
        store.get(old.id)
    assert store.get(recent.id)
    assert store.get(ancient.id) == ancient


def test_simultaneous_starts_give_one_timer(store: GouziStore) -> None:
    """Des appuis simultanés ne créent qu'un chrono."""

    def start(_: int) -> bool:
        try:
            add(store, make_entry("breastfeeding"))
        except TimerRunningError:
            return False
        return True

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(start, range(24))) == 1
    assert len(store.running("baby")) == 1


def test_timers_of_different_types(store: GouziStore) -> None:
    """Un dodo et une tétée peuvent tourner ensemble, puis redémarrer."""
    sleep = add(store, make_entry("sleep"))
    add(store, make_entry("breastfeeding"))
    assert len(store.running("baby")) == 2

    update(store, sleep.id, NOW, ended_at=NOW + timedelta(hours=1))
    second = add(store, make_entry("sleep"))
    with pytest.raises(TimerRunningError):
        update(store, sleep.id, NOW, ended_at=None)

    delete(store, second.id, NOW)
    assert update(store, sleep.id, NOW, ended_at=None).is_running
    with pytest.raises(TimerRunningError):
        restore(store, second.id, NOW)


def test_failure_leaves_nothing_behind(store: GouziStore) -> None:
    """Si une tranche ne s'enregistre pas, la saisie non plus."""
    naive = Segment(started_at=datetime(2026, 1, 15), side=Side.LEFT)
    entry = make_entry("breastfeeding", segments=(naive,))
    with pytest.raises(InvalidEntryError):
        add(store, entry)
    with pytest.raises(EntryNotFoundError):
        store.get(entry.id)
    add(store, make_entry("breastfeeding"))


def test_crash_during_write(store: GouziStore, path: Path) -> None:
    """Un arrêt brutal garde les saisies confirmées, sans moitié de saisie."""
    script = """
import os, sys
from pathlib import Path
from custom_components.gouzi.store import GouziStore, _WRITE, _to_row
from tests.conftest import add, make_entry
store = GouziStore(Path(sys.argv[1]))
add(store, make_entry(id="confirmed"))
store._db.execute("BEGIN IMMEDIATE")
store._db.execute(_WRITE, _to_row(make_entry(id="half")))
os._exit(9)
"""
    store.close()
    crashed = subprocess.run([sys.executable, "-c", script, path], check=False)
    assert crashed.returncode == 9

    reopened = GouziStore(path)
    assert reopened.get("confirmed")
    with pytest.raises(EntryNotFoundError):
        reopened.get("half")
    reopened.close()


def _night(store: GouziStore, start: datetime, end: datetime) -> Entry:
    """Enregistrer un dodo."""
    return add(
        store, make_entry("sleep", subtype="night", started_at=start, ended_at=end)
    )


def test_clock_changes(store: GouziStore) -> None:
    """Les durées restent justes aux changements d'heure."""
    spring = _night(
        store,
        datetime(2026, 3, 28, 22, tzinfo=PARIS),
        datetime(2026, 3, 29, 6, tzinfo=PARIS),
    )
    autumn = _night(
        store,
        datetime(2026, 10, 24, 22, tzinfo=PARIS),
        datetime(2026, 10, 25, 6, tzinfo=PARIS),
    )
    assert spring.ended_at and autumn.ended_at
    assert spring.ended_at - spring.started_at == timedelta(hours=7)
    assert autumn.ended_at - autumn.started_at == timedelta(hours=9)

    # 2 h 30 existe deux fois cette nuit-là.
    second = add(
        store,
        make_entry(started_at=datetime(2026, 10, 25, 2, 30, tzinfo=PARIS, fold=1)),
    )
    first = add(
        store, make_entry(started_at=datetime(2026, 10, 25, 2, 30, tzinfo=PARIS))
    )
    day = (datetime(2026, 10, 25, tzinfo=PARIS), datetime(2026, 10, 26, tzinfo=PARIS))
    assert [entry.id for entry in store.between("baby", *day)] == [
        autumn.id,
        first.id,
        second.id,
    ]


def test_time_zone_is_required(store: GouziStore) -> None:
    """Une heure sans fuseau est refusée."""
    with pytest.raises(InvalidEntryError):
        add(store, make_entry(started_at=datetime(2026, 1, 15)))


def test_period_limits(store: GouziStore) -> None:
    """Une période prend ce qui la chevauche, mais pas ce qui la touche à peine."""
    start, end = NOW, NOW + timedelta(hours=1)
    hour = timedelta(hours=1)
    add(store, make_entry("sleep", started_at=start - hour, ended_at=start))
    add(store, make_entry(started_at=end))
    across = add(store, make_entry("sleep", started_at=start - hour, ended_at=end))
    at_start = add(store, make_entry(started_at=start))
    running = add(store, make_entry("breastfeeding", started_at=start - 2 * hour))
    assert store.between("baby", start, end) == [running, across, at_start]


def test_settings(store: GouziStore) -> None:
    """Un réglage se modifie sans toucher aux autres."""
    store.save_settings({"night_start": "19:00", "bottles": [60, 90]})
    store.save_settings({"night_start": "20:00"})
    assert store.settings() == {"night_start": "20:00", "bottles": [60, 90]}


def test_utc_is_returned(store: GouziStore) -> None:
    """Les heures relues sont en temps universel."""
    entry = add(store, make_entry(started_at=datetime(2026, 7, 1, 12, tzinfo=PARIS)))
    assert entry.started_at == datetime(2026, 7, 1, 10, tzinfo=UTC)
    assert entry.started_at.utcoffset() == timedelta(0)
