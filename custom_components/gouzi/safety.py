"""Copie propre de la base pour les sauvegardes de HA, et reprise après restauration.

HA copie les fichiers pendant que Gouzi écrit : `gouzi.db` peut donc arriver
incomplet dans l'archive. Gouzi y ajoute une copie faite d'un seul coup, et c'est
elle qui sert après une restauration.

Un témoin dit qu'une sauvegarde est en cours. HA laisse les fichiers `.log` hors de
l'archive : une copie sans témoin vient donc d'une restauration, et une copie avec
témoin d'un arrêt pendant la sauvegarde.
"""

import logging
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from .migrations import DatabaseError, check_version

_LOGGER = logging.getLogger(__name__)


def copy_path(database: Path) -> Path:
    """Donner l'emplacement de la copie propre."""
    return database.with_name("gouzi-copie.db")


def _marker(database: Path) -> Path:
    """Donner l'emplacement du témoin."""
    return database.with_name("gouzi-sauvegarde-en-cours.log")


def make_copy(database: Path) -> None:
    """Copier la base d'un seul coup, sans bloquer les saisies."""
    _marker(database).touch()
    partial = database.with_name("gouzi-copie.partial")
    partial.unlink(missing_ok=True)
    with (
        closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True)) as source,
        closing(sqlite3.connect(partial, autocommit=True)) as target,
    ):
        source.backup(target)
        # Un seul fichier, sans journal à côté.
        target.execute("PRAGMA journal_mode = DELETE")
    os.replace(partial, copy_path(database))


def remove_copy(database: Path) -> None:
    """Retirer la copie, une fois la sauvegarde finie."""
    copy_path(database).unlink(missing_ok=True)
    _marker(database).unlink(missing_ok=True)


def recover(database: Path) -> None:
    """Au démarrage, choisir la bonne base s'il reste une copie."""
    copy = copy_path(database)
    if copy.exists():
        if not _is_sound(copy):
            # Abîmée, ou écrite par un Gouzi plus récent : ne toucher à rien.
            return
        interrupted = _marker(database).exists()
        if not (interrupted and database.exists() and _is_sound(database)):
            _set_aside(database)
            os.replace(copy, database)
            _LOGGER.warning("La base vient de la copie faite pour la sauvegarde")
    remove_copy(database)


def _is_sound(path: Path) -> bool:
    """Dire si une base s'ouvre et n'est pas abîmée."""
    try:
        return check_version(path) > 0
    except DatabaseError:
        return False


def _set_aside(database: Path) -> None:
    """Garder l'ancienne base à côté, avec son journal, au lieu de l'effacer."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
    database.with_name(f"{database.name}-shm").unlink(missing_ok=True)
    # Le journal d'abord : appliqué à la copie, il l'abîmerait.
    for suffix in ("-wal", ""):
        file = database.with_name(f"{database.name}{suffix}")
        if file.exists():
            os.replace(file, database.with_name(f"gouzi-ecartee-{stamp}.db{suffix}"))
