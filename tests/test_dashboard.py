"""Tests du dashboard livré : à jour, et relié à ce qui existe vraiment."""

import importlib.util
import re
from collections.abc import Iterator
from typing import Any

import probatio
import yaml

from homeassistant.core import HomeAssistant
from homeassistant.helpers.template import Template

from .test_package import ROOT

DASHBOARD = ROOT / "custom_components" / "gouzi" / "dashboard" / "bebe.yaml"


def _walk(node: Any) -> Iterator[Any]:
    """Parcourir tout le dashboard."""
    yield node
    children = node.values() if isinstance(node, dict) else node
    if isinstance(node, dict | list):
        for child in children:
            yield from _walk(child)


def _nodes() -> list[Any]:
    """Lire le dashboard."""
    return list(_walk(yaml.safe_load(DASHBOARD.read_text("utf-8"))))


def test_dashboard_is_up_to_date() -> None:
    """`bebe.yaml` correspond à son générateur."""
    spec = importlib.util.spec_from_file_location(
        "generer", ROOT / "dashboard" / "generer.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.build() == DASHBOARD.read_text("utf-8")


def test_every_page_goes_back_to_saisir() -> None:
    """La flèche et le geste « retour » mènent à Saisir, d'où qu'on vienne."""
    views = yaml.safe_load(DASHBOARD.read_text("utf-8"))["views"]
    pages = {view["path"]: view for view in views if view.get("subview")}
    assert {"soins", "journal", "synthese", "reglages"} <= pages.keys()
    for path, page in pages.items():
        assert page["back_path"] == "/bebe-gouzi/saisir", path
        moves = [
            node
            for node in _walk(page)
            if isinstance(node, dict)
            and "navigation_path" in node
            and not node["navigation_path"].startswith("#")
        ]
        assert moves, path
        assert all(move.get("navigation_replace") for move in moves), path


def test_every_figure_opens_a_window_that_exists() -> None:
    """Toucher un chiffre ouvre toujours une fenêtre de la même page."""
    for view in yaml.safe_load(DASHBOARD.read_text("utf-8"))["views"]:
        nodes = [node for node in _walk(view) if isinstance(node, dict)]
        windows = {node["hash"] for node in nodes if "hash" in node}
        opened = {
            str(node["navigation_path"])
            for node in nodes
            if str(node.get("navigation_path")).startswith("#")
        }
        ours = {name for name in opened if not name.startswith("#gouzi-")}
        assert ours <= windows, view["path"]


async def test_entities_exist(hass: HomeAssistant, gouzi: Any) -> None:
    """Chaque entité citée est livrée par Gouzi."""
    text = DASHBOARD.read_text("utf-8")
    domains = "sensor|binary_sensor|switch|number|time|calendar"
    used = set(re.findall(rf"\b(?:{domains})\.gouzi_\w+", text))
    assert used - set(hass.states.async_entity_ids()) == set()


async def test_actions_are_accepted(hass: HomeAssistant, gouzi: Any) -> None:
    """Chaque bouton appelle une action qui existe, avec des champs valables."""
    services = hass.services.async_services()["gouzi"]
    calls = [
        node for node in _nodes() if isinstance(node, dict) and "perform_action" in node
    ]
    assert len(calls) > 20
    for call in calls:
        name = call["perform_action"].removeprefix("gouzi.")
        schema = services[name].schema
        assert isinstance(schema, probatio.Schema)
        schema(call.get("data", {}))


async def test_templates_work(hass: HomeAssistant, act: Any) -> None:
    """Les textes s'affichent sans erreur, base vide ou remplie."""
    templates = {node for node in _nodes() if isinstance(node, str) and "{" in node}
    templates = {text for text in templates if "{{" in text or "{%" in text}

    def render() -> str:
        return "\n".join(
            str(Template(text, hass).async_render({"user": "Papa"}, strict=True))
            for text in templates
        )

    # Sans date de naissance, le tableau des repères reste là.
    text = render()
    assert "Repères de sommeil par âge" in text
    assert "15 h à 18 h 30" in text
    assert "par 24 h" not in text
    await hass.services.async_call(
        "gouzi", "identite", {"birth_date": "2025-12-15"}, blocking=True
    )
    await hass.async_block_till_done()
    text = render()
    assert "Repère indicatif à cet âge" in text
    assert "15 h à 18 h 30 par 24 h" in text
    assert "dont 7 h à 8 h de sieste" in text

    await act("demarrer", type="breastfeeding")
    await act("enregistrer", type="vitamin_d")
    await act("enregistrer", type="diaper", subtype="mixed")
    assert "sein gauche" in render()

    # Une nuit, un favori déjà donné, de la fièvre et un biberon à corriger.
    await act("abandonner", type="breastfeeding")
    await act("demarrer", type="sleep")
    await act("enregistrer", type="bottle", value=60)
    await act("enregistrer", type="temperature", value=38.4)
    await act("enregistrer", "mum", type="bath")
    favorites = [{"name": "Sirop test", "dose": "1 dose"}]
    await hass.services.async_call(
        "gouzi", "medicaments_favoris", {"favorites": favorites}, blocking=True
    )
    await act("enregistrer", type="medicine", preset=1)
    text = render()
    assert "60 ml bus à 13:00" in text
    assert "Les moyennes arrivent demain" in text
    assert "1 dose, dernière prise : 13:00" in text
    assert "38.4 °C" in text
