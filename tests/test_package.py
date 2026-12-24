"""Contrôles des fichiers livrés avec l'intégration."""

import json
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).parent.parent
INTEGRATION = ROOT / "custom_components" / "gouzi"


def _keys(value: Any, path: str = "") -> set[str]:
    """Lister toutes les clés d'un fichier de textes."""
    if not isinstance(value, dict):
        assert value.strip(), f"Texte vide : {path}"
        return {path}
    return {
        key for name, item in value.items() for key in _keys(item, f"{path}/{name}")
    }


def test_same_texts_in_both_languages() -> None:
    """Chaque texte existe en français et en anglais."""
    french, english = (
        json.loads((INTEGRATION / "translations" / f"{lang}.json").read_text("utf-8"))
        for lang in ("fr", "en")
    )
    assert _keys(french) == _keys(english)


def test_no_dependency_and_same_version() -> None:
    """Aucune dépendance externe, et un seul numéro de version."""
    manifest = json.loads((INTEGRATION / "manifest.json").read_text("utf-8"))
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    assert manifest["requirements"] == []
    assert manifest["version"] == project["project"]["version"]


def test_logo_is_shipped() -> None:
    """Le logo est livré en clair et en sombre."""
    names = {path.name for path in (INTEGRATION / "brand").iterdir()}
    assert {"icon.png", "logo.png", "dark_icon.png", "dark_logo.png"} <= names
