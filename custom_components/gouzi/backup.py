"""Sauvegardes de Home Assistant : ajouter une copie propre de la base."""

import logging
import sqlite3
from pathlib import Path

from homeassistant.core import HomeAssistant

from .const import DATABASE, DOMAIN
from .safety import make_copy, remove_copy

_LOGGER = logging.getLogger(__name__)


async def async_pre_backup(hass: HomeAssistant) -> None:
    """Préparer la copie juste avant la sauvegarde."""
    if not hass.config_entries.async_loaded_entries(DOMAIN):
        return
    database = Path(hass.config.path(DATABASE))
    try:
        await hass.async_add_executor_job(make_copy, database)
    except (sqlite3.Error, OSError) as err:
        # Une erreur ici ferait échouer toute la sauvegarde de la maison.
        _LOGGER.error(
            "Copie propre impossible, la sauvegarde contient la base telle quelle : %s",
            err,
        )
        await hass.async_add_executor_job(remove_copy, database)


async def async_post_backup(hass: HomeAssistant) -> None:
    """Retirer la copie."""
    await hass.async_add_executor_job(remove_copy, Path(hass.config.path(DATABASE)))
