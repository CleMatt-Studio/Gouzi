"""Courbes de croissance de référence, lues dans un fichier privé.

Les courbes françaises du carnet de santé ne sont pas libres : elles ne sont donc ni
dans Gouzi, ni sur GitHub. Chaque famille pose son fichier, `gouzi-courbes-filles.json`
ou `gouzi-courbes-garcons.json`, à côté de la base. Sans fichier, pas de repère.
"""

import json
import logging
from pathlib import Path
from typing import Any

import probatio

_LOGGER = logging.getLogger(__name__)

FILES = {"girl": "gouzi-courbes-filles.json", "boy": "gouzi-courbes-garcons.json"}
# Mesure, puis son nom dans le fichier et ses lignes, de la plus basse à la plus haute.
_LINES = {
    "weight": ("poids_kg", ("3", "50", "97")),
    "height": ("taille_cm", ("-2", "M", "+2")),
    "head": ("perimetre_cranien_cm", ("-2", "M", "+2")),
}
_NUMBERS = probatio.All([probatio.Any(int, float)], probatio.Length(min=2))
_FORMAT = probatio.Schema(
    {
        probatio.Required("ages_mois"): _NUMBERS,
        **{
            probatio.Optional(name): {probatio.Required(key): _NUMBERS for key in keys}
            for name, keys in _LINES.values()
        },
    },
    extra=probatio.REMOVE_EXTRA,
)


def read_curves(folder: Path, sex: str | None, kind: str) -> dict[str, Any] | None:
    """Lire les courbes d'une mesure, ou rien si le fichier manque ou est abîmé."""
    if sex not in FILES:
        return None
    path = folder / FILES[sex]
    try:
        content = _FORMAT(json.loads(path.read_text("utf-8")))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, probatio.Invalid) as err:
        _LOGGER.warning("Fichier %s illisible : %s", path.name, err)
        return None
    name, keys = _LINES[kind]
    ages, lines = content["ages_mois"], content.get(name)
    if lines is None:
        return None
    if any(len(lines[key]) != len(ages) for key in keys):
        _LOGGER.warning("Fichier %s : %s n'a pas une valeur par âge", path.name, name)
        return None
    return {"ages": ages, "lines": [{"key": key, "values": lines[key]} for key in keys]}
