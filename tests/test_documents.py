"""Tests des PDF : ce qu'ils disent, ce qu'ils taisent, et qui peut les lire."""

import json
import re
import zlib
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import CLIENT_ID, MockConfigEntry

from custom_components.gouzi.display import Display
from custom_components.gouzi.documents.album import draw_album
from custom_components.gouzi.documents.style import (
    Words,
    month_start,
    months_between,
)
from custom_components.gouzi.documents.visit import draw_visit
from custom_components.gouzi.documents.writer import Pdf, load_fonts, trace
from custom_components.gouzi.models import Baby, Entry
from custom_components.gouzi.settings import Settings

from .conftest import NOW, Act, make_entry
from .test_package import INTEGRATION

PARIS = ZoneInfo("Europe/Paris")
BABY = Baby(id="baby", name="Lou", birth_date="2025-11-12")
BORN = date(2025, 11, 12)
DAY = timedelta(days=1)


def _texts(language: str) -> dict[str, Any]:
    path = INTEGRATION / "translations" / f"{language}.json"
    texts: dict[str, Any] = json.loads(path.read_text("utf-8"))
    return texts


def _words(language: str = "fr") -> Words:
    texts = _texts(language)["selector"]["pdf"]["options"]
    return Words(texts=texts, language=language)


def _flat(node: Any, path: str) -> dict[str, str]:
    """Aplatir les traductions comme le fait HA."""
    if isinstance(node, str):
        return {path: node}
    return {
        key: text
        for name, child in node.items()
        for key, text in _flat(child, f"{path}.{name}").items()
    }


def _display() -> Display:
    return Display(
        texts=_flat(_texts("fr")["entity"], "component.gouzi.entity"),
        settings=Settings(),
        language="fr",
        users={"dad": "Papa test"},
        parents=[],
        people=[],
    )


def pages(pdf: bytes) -> list[str]:
    """Relire le texte de chaque page, une ligne par texte écrit."""
    assert pdf.startswith(b"%PDF-1.7") and pdf.endswith(b"%%EOF")
    letters = {
        name: {glyph: chr(code) for code, glyph in font.glyphs.items()}
        for name, font in load_fonts().items()
    }
    found = []
    for data in re.findall(rb"stream\n(.*?)\nendstream", pdf, re.DOTALL):
        content = zlib.decompress(data)
        if b" cm" not in content[:80]:
            continue
        lines = []
        for font, codes in re.findall(
            r"/(\w+) \S+ Tf .*? Tm <(\w*)> Tj", content.decode()
        ):
            glyphs = [int(codes[i : i + 4], 16) for i in range(0, len(codes), 4)]
            lines.append("".join(letters[font][glyph] for glyph in glyphs))
        found.append("\n".join(lines).replace("\u00a0", " "))
    return found


def _visit(entries: list[Entry], visit: Entry | None = None, **more: Any) -> str:
    """Lire le résumé d'une visite."""
    values: dict[str, Any] = {
        "baby": BABY,
        "entries": entries,
        "visit": visit,
        "settings": Settings(),
        "words": _words(),
        "now": NOW,
        "time_zone": PARIS,
    } | more
    return "\n".join(pages(draw_visit(**values)))


def _album(entries: list[Entry], **more: Any) -> list[str]:
    """Lire un album."""
    values: dict[str, Any] = {
        "baby": BABY,
        "born": BORN,
        "entries": entries,
        "settings": Settings(),
        "display": _display(),
        "words": _words(),
        "now": NOW,
        "time_zone": PARIS,
        "first_year": False,
    } | more
    return pages(draw_album(**values))


def _life(days: int = 60) -> list[Entry]:
    """Inventer des journées simples."""
    entries = []
    for number in range(days):
        noon = datetime(2025, 11, 12, 12, tzinfo=UTC) + number * DAY
        if noon > NOW:
            break
        hours = timedelta(hours=1)
        entries += [
            make_entry("sleep", started_at=noon + hours, ended_at=noon + 3 * hours),
            make_entry(
                "breastfeeding",
                started_at=noon,
                ended_at=noon + hours / 2,
                left_seconds=900,
                right_seconds=900,
            ),
            make_entry("bottle", started_at=noon + 4 * hours, value=100),
            make_entry("diaper", started_at=noon + 5 * hours, subtype="mixed"),
        ]
    return entries


def _note(back: int, text: str, **more: Any) -> Entry:
    return make_entry("note", started_at=NOW - back * DAY, note=text, **more)


QUESTION = {"details": {"question": True}}


def test_visit_since_the_last_one() -> None:
    """Le résumé va d'une visite à l'autre, et ne répète pas une vieille question."""
    before = make_entry("visit", started_at=NOW - 20 * DAY)
    coming = make_entry("visit", started_at=NOW + 2 * DAY)
    pale = {"color": "pale"}
    text = _visit(
        [
            *_life(),
            before,
            coming,
            _note(25, "Déjà posée ?", **QUESTION),
            _note(3, "Et le bain ? 🤔", **QUESTION),
            _note(2, "Pas une question", starred=True),
            make_entry("temperature", started_at=NOW - 30 * DAY, value=39.9),
            make_entry("temperature", started_at=NOW - 5 * DAY, value=38.2),
            make_entry("temperature", started_at=NOW - 4 * DAY, value=38),
            make_entry("weight", started_at=NOW - 4 * DAY, value=4.56),
            make_entry("diaper", started_at=NOW - 4 * DAY, details=pale),
            make_entry("medicine", started_at=NOW - 5 * DAY),
            make_entry("medicine", started_at=NOW - 4 * DAY),
        ],
        coming,
    )
    assert "Résumé pour la visite médicale" in text
    assert "Âge : 2 mois et 3 jours. Dernière visite le 26 décembre" in text
    assert "il y a 20 jours" in text
    assert "Et le bain ?" in text and "Déjà posée" not in text
    assert "Pas une question" not in text
    assert "Les 15 derniers jours" in text
    assert "38,2 °C au plus haut" in text and "39,9" not in text
    assert "2 mesures à partir de 38 °C" in text
    assert "1 blanche ou grise" in text
    assert "Sirop test, 2 fois" in text
    assert re.search(r"2\d min par jour en moyenne", text)
    # Déjà dans le carnet de santé.
    assert "4,56" not in text and "poids" not in text.lower()


def test_visit_without_anything() -> None:
    """Une base vide donne une page lisible, même sans date de naissance."""
    text = _visit([], baby=Baby(id="baby", name="Un très très long surnom de bébé"))
    assert "Aujourd'hui" in text
    assert "Nos questions" not in text


def test_past_visit_stops_at_its_day() -> None:
    """Le résumé d'une ancienne visite ne contient pas la suite."""
    visit = make_entry("visit", started_at=NOW - 10 * DAY)
    entries = [
        visit,
        _note(12, "Avant ?", **QUESTION),
        _note(8, "Après ?", **QUESTION),
        make_entry("temperature", started_at=NOW - 2 * DAY, value=39.5),
    ]
    text = _visit(entries, visit)
    assert "Avant ?" in text
    assert "Après ?" not in text and "39,5" not in text


def test_no_question_is_lost() -> None:
    """Même très nombreuses, les questions sont toutes écrites."""
    notes = [
        _note(1, f"Question numéro {n} ? " + "Avec beaucoup de détails. " * 12)
        for n in range(20)
    ]
    entries = [
        make_entry("note", note=note.note, started_at=note.started_at, **QUESTION)
        for note in notes
    ]
    entries += [
        make_entry("medicine", started_at=NOW - DAY, details={"name": f"Sirop {n}"})
        for n in range(60)
    ]
    text = _visit(entries)
    assert all(f"Question numéro {n} ?" in text for n in range(20))
    assert all(f"Sirop {n}, 1 fois" in text for n in range(60))


@pytest.mark.parametrize("language", ["fr", "en"])
def test_album(language: str) -> None:
    """L'album raconte les souvenirs cochés, et rien d'autre."""
    entries = [
        *_life(),
        make_entry("weight", started_at=NOW - 60 * DAY, value=3.3),
        make_entry("weight", started_at=NOW - DAY, value=4.6),
        make_entry("head", started_at=NOW - 60 * DAY, value=34),
        _note(64, "Lou est là.", starred=True, author_id="dad"),
        _note(30, "Premier sourire ⭐", starred=True, author_id="dad"),
        _note(3, "Un bouton sous la langue ?", **QUESTION),
    ]
    book = _album(entries, words=_words(language), display=_display())
    text = "\n".join(book)
    assert "Lou est là." in book[1]
    assert "34 cm" in book[2]
    assert "Premier sourire" in text and "Papa test" in text
    assert "Un bouton" not in text
    assert "3,3 kg" in text if language == "fr" else "3.3 kg" in text
    # Chaque mois tient sur deux pages, la première à gauche.
    assert len(book) % 2 == 0


def test_long_album() -> None:
    """Un an et demi, des mois vides et trop de souvenirs : rien ne se perd."""
    born = date(2024, 7, 31)
    entries = [
        *_life(),
        make_entry(
            "sleep",
            started_at=NOW - 500 * DAY,
            ended_at=NOW - 500 * DAY + timedelta(hours=9),
        ),
        *(
            _note(40, f"Souvenir {n}. " + "Il était une fois. " * 20, starred=True)
            for n in range(12)
        ),
        _note(20, "Mot " * 900, starred=True),
        *(
            make_entry(kind, started_at=NOW - back * DAY, value=value)
            for kind, back, value in (
                ("height", 500, 52),
                ("height", 40, 78),
                ("weight", 400, 9.0),
                ("weight", 40, 8.9),
            )
        ),
    ]
    book = _album(entries, born=born)
    text = "\n".join(book)
    assert all(f"Souvenir {n}." in text for n in range(12))
    assert len(re.findall(r"\bMot\b", text)) >= 900
    assert "Ses 18 premiers mois" in book[0]
    assert "Sa première année" in _album(entries, born=born, first_year=True)[0]


def test_first_day_album() -> None:
    """Un album du premier jour, sans aucune saisie, reste un album."""
    book = _album([], born=NOW.date())
    assert "Bonjour, Lou." in book[1]
    assert "Son premier mois" in book[0]


def test_dates() -> None:
    """Les mois de bébé suivent sa date de naissance, même un 31."""
    assert month_start(date(2025, 1, 31), 1) == date(2025, 3, 1)
    assert month_start(date(2025, 12, 15), 1) == date(2026, 1, 15)
    assert month_start(date(2025, 10, 31), 1) == date(2025, 12, 1)
    assert months_between(date(2025, 1, 31), date(2025, 2, 28)) == 0
    assert months_between(date(2025, 1, 31), date(2025, 3, 1)) == 1
    words = _words()
    assert words.age(date(2026, 1, 1), date(2026, 1, 2)) == "1 jour"
    assert words.day(date(2026, 4, 1), year=True) == "1er\u00a0avril 2026"
    assert words.number(2369) == "2\u00a0369"
    assert _words("en").number(2369.5, 1) == "2,369.5"


def test_every_text_is_used() -> None:
    """Chaque texte des PDF sert, dans une phrase ou construit à partir d'un type."""
    code = "\n".join(
        path.read_text("utf-8")
        for path in [*(INTEGRATION / "documents").glob("*.py"), INTEGRATION / "http.py"]
    )
    built = re.compile(
        r"(month|month_short|weekday|weekday_long|color|legend|ordinal|file)_\w+"
        r"|(meals|diapers|sleeps)_per_day|(weight|height)_(at_birth|curve)"
    )
    for key in _texts("fr")["selector"]["pdf"]["options"]:
        name = key.removesuffix("_one")
        assert re.search(rf"[\"']{name}[\"']", code) or built.fullmatch(name), key


def test_unknown_characters() -> None:
    """Un caractère que la police n'a pas disparaît, sans jamais bloquer."""
    pdf = Pdf("Essai", "fr")
    pdf.page(100, 100)
    pdf.text(0, 10, "Ça 🎉 va\u202f? ﬁn 你", "regular", 10, "#000000")
    [text] = pages(pdf.render())
    assert text == "Ça va ? fin"
    long = "x" * 300
    assert "".join(pdf.wrap(long, "regular", 10, 50)) == long
    assert pdf.wrap("un\n\ndeux", "regular", 10, 50) == ["un", "deux"]


def test_drawings() -> None:
    """Un tracé SVG devient un tracé PDF."""
    assert trace("M0 0L2,1H5V6Z") == "0 0 m 2 1 l 5 1 l 5 6 l h"
    arc = trace("M0,0A5,5 0 0,1 10,0")
    assert arc.endswith("10 -0 c") and "5 -5" in arc
    assert trace("M0 0C0 1 1 2 2 2S4 3 4 4").count(" c") == 2


async def _get(
    hass: HomeAssistant, hass_client_no_auth: Any, user_id: str, path: str
) -> Any:
    """Demander une adresse au nom d'une personne."""
    user = await hass.auth.async_get_user(user_id)
    assert user is not None
    token = await hass.auth.async_create_refresh_token(user, CLIENT_ID)
    access = hass.auth.async_create_access_token(token)
    client = await hass_client_no_auth()
    return await client.get(
        f"/api/gouzi/pdf/{path}", headers={"Authorization": f"Bearer {access}"}
    )


async def test_download(
    hass: HomeAssistant, gouzi: MockConfigEntry, act: Act, hass_client_no_auth: Any
) -> None:
    """Les parents téléchargent les PDF, personne d'autre."""
    visit = await act(
        "enregistrer_apres_coup",
        type="visit",
        details={"function": "Pédiatre"},
        started_at="2026-01-16 10:00",
    )
    bath = await act("enregistrer", type="bath")

    async def get(path: str, user_id: str = "dad") -> Any:
        return await _get(hass, hass_client_no_auth, user_id, path)

    for path in ("visit", f"visit/{visit['entry_id']}"):
        response = await get(path)
        assert (response.status, response.content_type) == (200, "application/pdf")
        assert "gouzi-visit-2026-01-15.pdf" in response.headers["Content-Disposition"]
        assert "Summary for the medical visit" in pages(await response.read())[0]
    assert (await get("visit", "nanny")).status == 403
    assert (await get(f"visit/{bath['entry_id']}")).status == 404
    assert (await get("autre")).status == 404

    # L'album a besoin de la date de naissance.
    assert (await get("album")).status == 404
    born = {"birth_date": "2026-01-01"}
    await hass.services.async_call("gouzi", "identite", born, blocking=True)
    assert (await get("album")).status == 200
    assert (await get("album/year", "mum")).status == 200
    assert (await get("album/autre")).status == 404
    assert (await get("album", "nanny")).status == 403

    client = await hass_client_no_auth()
    assert (await client.get("/api/gouzi/pdf/visit")).status == 401
    await hass.config_entries.async_unload(gouzi.entry_id)
    assert (await get("visit")).status == 503


def test_fonts_are_shipped_with_their_licence() -> None:
    """Les polices des PDF sont livrées avec leur licence."""
    folder: Path = INTEGRATION / "documents" / "fonts"
    assert {path.suffix for path in folder.iterdir()} == {".ttf", ".txt"}


@pytest.mark.parametrize(
    ("kinds", "expected"),
    [
        (("bottle", "height"), "de lait au biberon"),
        (("solid",), "repas"),
        (("weight", "height"), "de plus"),
    ],
)
def test_album_with_only_some_data(kinds: tuple[str, ...], expected: str) -> None:
    """Un album de trois mois se dessine quelles que soient les données suivies."""
    values = {"bottle": (900, 1200), "height": (50, 58), "weight": (3.2, 5.9)}
    entries = [
        make_entry(kind, started_at=NOW - back * DAY, value=value)
        for kind in kinds
        for back, value in zip((95, 4), values.get(kind, (None, None)), strict=True)
    ]
    entries += [_note(n * 4 + 1, f"Moment {n}", starred=True) for n in range(20)]
    text = "\n".join(_album(entries, born=(NOW - 200 * DAY).date()))
    assert expected in text.replace("\n", " ")
    assert all(f"Moment {n}" in text for n in range(20))
