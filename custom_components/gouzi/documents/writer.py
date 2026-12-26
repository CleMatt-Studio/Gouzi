"""Petit moteur PDF, avec la bibliothèque standard seulement.

Les longueurs sont en millimètres depuis le coin en haut à gauche, et les tailles
de texte en points.
"""

import math
import re
import struct
import unicodedata
import zlib
from collections.abc import Callable, Iterable, Mapping, Sequence
from functools import cache
from pathlib import Path
from typing import Literal

type Point = tuple[float, float]
type Box = tuple[float, float, float, float]
type Align = Literal["left", "center", "right"]
type _Add = Callable[[bytes], int]

# Points par millimètre.
_SCALE = 72 / 25.4
# Distance des poignées qui fait d'une courbe de Bézier un quart de cercle.
_ROUND = 0.5523
_FONTS = Path(__file__).parent / "fonts"
_FILES = {
    "regular": "atkinson-400",
    "bold": "atkinson-700",
    "heavy": "atkinson-800",
    "title": "bagel-fat-one-400",
}


class Font:
    """Une police TrueType : ses largeurs et ses caractères."""

    def __init__(self, data: bytes) -> None:
        """Lire les tables utiles de la police."""
        self.data = data
        (count,) = struct.unpack_from(">H", data, 4)
        tables: dict[bytes, int] = {}
        for index in range(count):
            tag, _, offset, _ = struct.unpack_from(">4sIII", data, 12 + 16 * index)
            tables[tag] = offset
        (units,) = struct.unpack_from(">H", data, tables[b"head"] + 18)
        self._scale = 1000 / units
        box = struct.unpack_from(">4h", data, tables[b"head"] + 36)
        self.box = [value * self._scale for value in box]
        ascent, descent = struct.unpack_from(">2h", data, tables[b"hhea"] + 4)
        self.ascent, self.descent = ascent * self._scale, descent * self._scale
        (measured,) = struct.unpack_from(">H", data, tables[b"hhea"] + 34)
        (glyphs,) = struct.unpack_from(">H", data, tables[b"maxp"] + 4)
        widths = [
            struct.unpack_from(">H", data, tables[b"hmtx"] + 4 * index)[0] * self._scale
            for index in range(measured)
        ]
        self.widths = widths + [widths[-1]] * (glyphs - measured)
        self.glyphs = _read_characters(data, tables[b"cmap"])

    def clean(self, text: str) -> str:
        """Retirer ce que la police ne sait pas dessiner, comme un emoji."""
        text = unicodedata.normalize("NFC", text).replace("\u202f", "\u00a0")
        kept = "".join(
            character if ord(character) in self.glyphs else _nearest(character)
            for character in text
        )
        kept = "".join(character for character in kept if ord(character) in self.glyphs)
        return re.sub(r" {2,}", " ", kept).strip(" ")

    def width(self, text: str, size: float) -> float:
        """Mesurer un texte déjà nettoyé, en millimètres."""
        total = sum(self.widths[self.glyphs[ord(character)]] for character in text)
        return total * size / _SCALE / 1000


def _nearest(character: str) -> str:
    """Remplacer un caractère absent par sa lettre sans accent, ou un espace."""
    if character.isspace():
        return " "
    return unicodedata.normalize("NFKD", character)


def _read_characters(data: bytes, table: int) -> dict[int, int]:
    """Lire quel dessin correspond à chaque caractère."""
    found: dict[int, int] = {}
    (count,) = struct.unpack_from(">H", data, table + 2)
    for index in range(count):
        (offset,) = struct.unpack_from(">I", data, table + 8 + 8 * index)
        start = table + offset
        kind, _, _, doubled = struct.unpack_from(">4H", data, start)
        if kind != 4:
            continue
        size = doubled // 2
        lasts = struct.unpack_from(f">{size}H", data, start + 14)
        firsts = struct.unpack_from(f">{size}H", data, start + 16 + doubled)
        deltas = struct.unpack_from(f">{size}h", data, start + 16 + 2 * doubled)
        ranges = start + 16 + 3 * doubled
        offsets = struct.unpack_from(f">{size}H", data, ranges)
        for part in range(size):
            for code in range(firsts[part], min(lasts[part], 0xFFFE) + 1):
                glyph = code
                if offsets[part]:
                    place = (
                        ranges + 2 * part + offsets[part] + 2 * (code - firsts[part])
                    )
                    (glyph,) = struct.unpack_from(">H", data, place)
                    if not glyph:
                        continue
                if glyph := (glyph + deltas[part]) & 0xFFFF:
                    found[code] = glyph
    return found


@cache
def load_fonts() -> Mapping[str, Font]:
    """Lire les polices une seule fois. À appeler hors de la boucle de HA."""
    return {
        name: Font((_FONTS / f"{file}.ttf").read_bytes())
        for name, file in _FILES.items()
    }


def numbers(*values: float) -> str:
    """Écrire des nombres comme le veut un PDF."""
    return " ".join(f"{value:.3f}".rstrip("0").rstrip(".") for value in values)


class Pdf:
    """Un document, page après page."""

    def __init__(self, title: str, language: str) -> None:
        """Préparer un document vide."""
        self.fonts = load_fonts()
        self.width = self.height = 0.0
        self._title = title
        self._language = language
        self._pages: list[tuple[float, float, list[str]]] = []
        self._used: dict[str, dict[int, str]] = {name: {} for name in self.fonts}
        self._out: list[str] = []

    @property
    def count(self) -> int:
        """Compter les pages."""
        return len(self._pages)

    def page(self, width: float, height: float, color: str | None = None) -> None:
        """Commencer une page."""
        self.width, self.height = width, height
        self._out = [f"{numbers(_SCALE, 0, 0, -_SCALE, 0, height * _SCALE)} cm"]
        self._pages.append((width, height, self._out))
        if color:
            self.rects([(0, 0, width, height)], color)

    # Formes

    def paint(
        self,
        path: str,
        fill: str | None = None,
        stroke: str | None = None,
        width: float = 0.3,
        *,
        rounded: bool = False,
    ) -> None:
        """Remplir ou tracer un chemin."""
        parts = []
        if fill:
            parts.append(f"{_color(fill)} rg")
        if stroke:
            cap = int(rounded)
            parts.append(f"{_color(stroke)} RG {numbers(width)} w {cap} J {cap} j")
        parts += [path, "B" if fill and stroke else "f" if fill else "S"]
        self._out.append(" ".join(parts))

    def rects(self, boxes: Iterable[Box], color: str) -> None:
        """Remplir des rectangles : gauche, haut, largeur, hauteur."""
        if path := " ".join(f"{numbers(*box)} re" for box in boxes):
            self.paint(path, color)

    def panel(self, box: Box, radius: float, color: str) -> None:
        """Remplir un rectangle aux coins ronds."""
        x, y, width, height = box
        right, end = x + width, y + height
        r = min(radius, width / 2, height / 2)
        k = r * (1 - _ROUND)
        self.paint(
            f"{numbers(x + r, y)} m {numbers(right - r, y)} l "
            f"{numbers(right - k, y, right, y + k, right, y + r)} c "
            f"{numbers(right, end - r)} l "
            f"{numbers(right, end - k, right - k, end, right - r, end)} c "
            f"{numbers(x + r, end)} l {numbers(x + k, end, x, end - k, x, end - r)} c "
            f"{numbers(x, y + r)} l {numbers(x, y + k, x + k, y, x + r, y)} c h",
            color,
        )

    def dots(self, centers: Iterable[Point], radius: float, color: str) -> None:
        """Remplir des ronds de même taille."""
        if path := " ".join(ellipse(x, y, radius, radius) for x, y in centers):
            self.paint(path, color)

    def line(
        self,
        points: Sequence[Point],
        color: str,
        width: float = 0.3,
    ) -> None:
        """Tracer une ligne brisée."""
        first, *others = points
        path = " ".join(f"{numbers(*point)} l" for point in others)
        self.paint(
            f"{numbers(*first)} m {path}", stroke=color, width=width, rounded=True
        )

    def push(self, *matrix: float) -> None:
        """Déplacer, tourner ou agrandir ce qui suit, jusqu'à `pop`."""
        self._out.append("q " + " ".join(f"{value:.5f}" for value in matrix) + " cm")

    def pop(self) -> None:
        """Revenir au repère d'avant `push`."""
        self._out.append("Q")

    # Textes

    def measure(self, text: str, font: str, size: float) -> float:
        """Mesurer un texte, en millimètres."""
        face = self.fonts[font]
        return face.width(face.clean(text), size)

    def text(
        self,
        x: float,
        y: float,
        text: str,
        font: str,
        size: float,
        color: str,
        align: Align = "left",
    ) -> float:
        """Écrire une ligne dont `y` est la base. Renvoie sa largeur."""
        face = self.fonts[font]
        text = face.clean(text)
        width = face.width(text, size)
        x -= {"left": 0.0, "center": width / 2, "right": width}[align]
        used = self._used[font]
        codes = []
        for character in text:
            glyph = face.glyphs[ord(character)]
            used.setdefault(glyph, character)
            codes.append(f"{glyph:04x}")
        self._out.append(
            f"BT {_color(color)} rg /{font} {numbers(size / _SCALE)} Tf "
            f"1 0 0 -1 {numbers(x, y)} Tm <{''.join(codes)}> Tj ET"
        )
        return width

    def wrap(self, text: str, font: str, size: float, width: float) -> list[str]:
        """Couper un texte en lignes. Un mot trop long est coupé lui aussi."""
        face = self.fonts[font]
        lines = []
        for paragraph in text.splitlines():
            line = ""
            for word in face.clean(paragraph).split(" "):
                longer = f"{line} {word}" if line else word
                if face.width(longer, size) <= width:
                    line = longer
                    continue
                if line:
                    lines.append(line)
                line = word
                while face.width(line, size) > width and len(line) > 1:
                    cut = next(
                        (
                            end
                            for end in range(len(line) - 1, 1, -1)
                            if face.width(line[:end], size) <= width
                        ),
                        1,
                    )
                    lines.append(line[:cut])
                    line = line[cut:]
            if line:
                lines.append(line)
        return lines

    # Fichier

    def render(self) -> bytes:
        """Assembler le fichier."""
        objects: list[bytes] = []

        def add(body: bytes) -> int:
            objects.append(body)
            return len(objects)

        language = _hex(self._language)
        add(f"<</Type/Catalog/Pages 2 0 R/Lang {language}>>".encode())
        # La liste des pages, connue seulement à la fin.
        add(b"")
        fonts = " ".join(
            f"/{name} {_add_font(add, name, self.fonts[name], used)} 0 R"
            for name, used in self._used.items()
            if used
        )
        pages = []
        for width, height, out in self._pages:
            content = add(_stream("\n".join(out).encode()))
            size = numbers(width * _SCALE, height * _SCALE)
            pages.append(
                add(
                    f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 {size}]"
                    f"/Contents {content} 0 R/Resources<</Font<<{fonts}>>>>>>".encode()
                )
            )
        kids = " ".join(f"{page} 0 R" for page in pages)
        objects[1] = f"<</Type/Pages/Count {len(pages)}/Kids[{kids}]>>".encode()
        info = add(f"<</Title {_hex(self._title)}/Producer(Gouzi)>>".encode())

        file = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
        places = []
        for number, body in enumerate(objects, 1):
            places.append(len(file))
            file += b"%d 0 obj\n%b\nendobj\n" % (number, body)
        index = len(file)
        file += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
        file += b"".join(b"%010d 00000 n \n" % place for place in places)
        file += (
            f"trailer<</Size {len(objects) + 1}/Root 1 0 R/Info {info} 0 R>>\n"
            f"startxref\n{index}\n%%EOF"
        ).encode()
        return bytes(file)


def _add_font(add: _Add, name: str, font: Font, used: Mapping[int, str]) -> int:
    """Joindre une police au fichier, avec de quoi copier et chercher le texte."""
    file = add(_stream(font.data, f"/Length1 {len(font.data)}"))
    descriptor = add(
        f"<</Type/FontDescriptor/FontName/{name}/Flags 4"
        f"/FontBBox[{numbers(*font.box)}]/ItalicAngle 0/Ascent {numbers(font.ascent)}"
        f"/Descent {numbers(font.descent)}/CapHeight 700/StemV 80"
        f"/FontFile2 {file} 0 R>>".encode()
    )
    widths = "".join(
        f"{glyph}[{numbers(font.widths[glyph])}]" for glyph in sorted(used)
    )
    characters = add(
        f"<</Type/Font/Subtype/CIDFontType2/BaseFont/{name}"
        "/CIDSystemInfo<</Registry(Adobe)/Ordering(Identity)/Supplement 0>>"
        f"/FontDescriptor {descriptor} 0 R/W[{widths}]/CIDToGIDMap/Identity>>".encode()
    )
    meanings = [
        f"<{glyph:04x}> <{character.encode('utf-16-be').hex()}>"
        for glyph, character in sorted(used.items())
    ]
    # Au plus 100 lignes par bloc, selon la norme.
    blocks = "\n".join(
        f"{len(block)} beginbfchar\n{'\n'.join(block)}\nendbfchar"
        for start in range(0, len(meanings), 100)
        if (block := meanings[start : start + 100])
    )
    mapping = add(
        _stream(
            (
                "/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
                "/CMapName /Gouzi def /CMapType 2 def\n"
                "1 begincodespacerange\n<0000> <ffff>\nendcodespacerange\n"
                f"{blocks}\nendcmap end end"
            ).encode()
        )
    )
    return add(
        f"<</Type/Font/Subtype/Type0/BaseFont/{name}/Encoding/Identity-H"
        f"/DescendantFonts[{characters} 0 R]/ToUnicode {mapping} 0 R>>".encode()
    )


def _stream(data: bytes, extra: str = "") -> bytes:
    """Compresser un contenu."""
    packed = zlib.compress(data, 9)
    header = f"<</Length {len(packed)}/Filter/FlateDecode{extra}>>stream\n"
    return header.encode() + packed + b"\nendstream"


def _hex(text: str) -> str:
    """Écrire un texte qui n'est pas dessiné, comme le titre du fichier."""
    return f"<feff{text.encode('utf-16-be').hex()}>"


def _color(color: str) -> str:
    """Traduire « #5b2e73 »."""
    return numbers(*(int(color[start : start + 2], 16) / 255 for start in (1, 3, 5)))


def ellipse(x: float, y: float, rx: float, ry: float) -> str:
    """Dessiner un ovale autour d'un centre."""
    a, b = rx * _ROUND, ry * _ROUND
    return (
        f"{numbers(x + rx, y)} m "
        f"{numbers(x + rx, y + b, x + a, y + ry, x, y + ry)} c "
        f"{numbers(x - a, y + ry, x - rx, y + b, x - rx, y)} c "
        f"{numbers(x - rx, y - b, x - a, y - ry, x, y - ry)} c "
        f"{numbers(x + a, y - ry, x + rx, y - b, x + rx, y)} c h"
    )


def trace(path: str) -> str:
    """Traduire un tracé SVG en majuscules : M, L, H, V, C, S, Q, A et Z."""
    tokens = re.findall(r"[A-Z]|-?(?:\d+\.?\d*|\.\d+)", path)
    out: list[str] = []
    x = y = 0.0
    handle: Point | None = None
    command = ""
    place = 0

    def take(count: int) -> list[float]:
        nonlocal place
        place += count
        return [float(token) for token in tokens[place - count : place]]

    while place < len(tokens):
        if tokens[place].isalpha():
            command = tokens[place]
            place += 1
        next_handle: Point | None = None
        match command:
            case "Z":
                out.append("h")
            case "M" | "L":
                x, y = take(2)
                out.append(f"{numbers(x, y)} {command.lower()}")
                command = "L"
            case "H" | "V":
                [value] = take(1)
                x, y = (value, y) if command == "H" else (x, value)
                out.append(f"{numbers(x, y)} l")
            case "C" | "S":
                if command == "C":
                    ax, ay = take(2)
                else:
                    ax, ay = (
                        (2 * x - handle[0], 2 * y - handle[1]) if handle else (x, y)
                    )
                bx, by, x, y = take(4)
                out.append(f"{numbers(ax, ay, bx, by, x, y)} c")
                next_handle = (bx, by)
            case "Q":
                qx, qy, to_x, to_y = take(4)
                first = (x + 2 / 3 * (qx - x), y + 2 / 3 * (qy - y))
                x, y = to_x, to_y
                second = (x + 2 / 3 * (qx - x), y + 2 / 3 * (qy - y))
                out.append(f"{numbers(*first, *second, x, y)} c")
            case "A":
                radius, _, _, large, sweep, to_x, to_y = take(7)
                out += _arc((x, y), (to_x, to_y), radius, large == 1, sweep == 1)
                x, y = to_x, to_y
        handle = next_handle
    return " ".join(out)


def _arc(
    start: Point, end: Point, radius: float, large: bool, sweep: bool
) -> list[str]:
    """Dessiner un arc de cercle d'un point à un autre."""
    half = math.dist(start, end) / 2
    radius = max(radius, half)
    away = math.sqrt(radius**2 - half**2) * (-1 if large == sweep else 1)
    # Le centre est sur la médiatrice, à la distance `away` du milieu.
    ux, uy = (start[0] - end[0]) / 2 / half, (start[1] - end[1]) / 2 / half
    cx = (start[0] + end[0]) / 2 + away * uy
    cy = (start[1] + end[1]) / 2 - away * ux
    first = math.atan2(start[1] - cy, start[0] - cx)
    turn = (math.atan2(end[1] - cy, end[0] - cx) - first) % (2 * math.pi)
    if not sweep:
        turn -= 2 * math.pi
    steps = max(1, math.ceil(abs(turn) / (math.pi / 2) - 1e-6))
    step = turn / steps
    reach = 4 / 3 * math.tan(step / 4) * radius
    out = []
    for index in range(steps):
        a, b = first + index * step, first + (index + 1) * step
        ax, ay = cx + radius * math.cos(a), cy + radius * math.sin(a)
        bx, by = cx + radius * math.cos(b), cy + radius * math.sin(b)
        curve = numbers(
            ax - reach * math.sin(a),
            ay + reach * math.cos(a),
            bx + reach * math.sin(b),
            by - reach * math.cos(b),
            bx,
            by,
        )
        out.append(f"{curve} c")
    return out
