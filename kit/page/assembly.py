"""Puts the page together: its scripts in one closure, its styles in one sheet, and the version of both.

Its styles and components are those of the program in `engine/`, read where they are: a correction made there is made
here. `web/seams/` holds what the kit decides for them. They share one scope: a seam replaces a name by declaring it.
"""

from __future__ import annotations

import functools
import gzip
import hashlib
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
WEB = ROOT / "web"
SHARED = ROOT / "engine" / "src"
GHOST = SHARED / "js" / "boot" / "ghost.js"  # the grey shapes shown while the page loads
FONTS = SHARED.parent / "assets" / "fonts"
TEMPLATE = SHARED.parent / "templates" / "brief-template.html"
FILTERS = re.compile(r'<svg class="rk-filtres".*?</svg>', re.DOTALL)  # the relief of the charts, in the template
FILTERS_MARK = "{{FILTERS}}"
# The first one comes before the page.
SEAMS = (
    "tables",
    "cards",
    "menus",
    "money",
    "music",
    "health",
    "treatment",
    "medical",
    "files",
    "notes",
    "wealth",
    "car",
    "groceries",
    "bridge",
)
# The blocks of the program that the kit sends; the others need sources it does not have.
BLOCKS = {
    "agenda",
    "analyse",
    "anneau",
    "barres",
    "budget_mois",
    "deux",
    "drive_carrefour",
    "enveloppes",
    "items",
    "kpis",
    "liens",
    "ligne",
    "lignes",
    "liste",
    "mouvements_banque",
    "notes",
    "pacing_traitements",
    "papiers",
    "repartition",
    "semaines_budget",
    "table",
}
HTML, SCRIPT, STYLE = ("text/html", "text/javascript", "text/css")
VERSION_CHARS = 12
VERSION_MARK = "{{VERSION}}"
OPENING = """(() => {
let briefs = [];
let dayIndex = 0;
let themeIndex = 0;
const PUBLIE = false;
"""
CLOSING = "})();\n"

STATEMENT = re.compile(r"^[^\s)\]}]", re.MULTILINE)  # what is inside a statement is indented, its end is a bracket
COMMENT = re.compile(r"^/\*.*?\*/", re.MULTILINE | re.DOTALL)
DECLARATION = re.compile(r"(?:async )?(?:function|const|let) (\w+)")
WORD = re.compile(r"\w+")
RENDERER = re.compile(r"^  (\w+): render\w+,\n", re.MULTILINE)
# What the program does as it loads, and the kit when its data is there (`kitStart`), or never.
LAUNCH = ("BLOCK_RENDERERS.", "briefs.", "document.", "setInterval(", "syncCheckedStates(")
# The program carries its fonts and some pictures in its page. Here the fonts are files, and no such picture is shown.
FONT_MARK = re.compile(r"data:font/woff2;base64,__([A-Z_]+)_BASE64__")
PICTURE_MARK = re.compile(r"__[A-Z_]+_BASE64__")


@dataclass(frozen=True, slots=True)
class Asset:
    """One file made at start. A `lasting` one is asked with its version: a browser may keep it."""

    body: bytes
    packed: bytes
    kind: str
    lasting: bool

    @classmethod
    def of(cls, text: str, kind: str, *, lasting: bool = True) -> Asset:
        """The file and its compressed form, made once for all the requests."""
        body = text.encode()
        return cls(body, gzip.compress(body, mtime=0), kind, lasting)


def _text(paths: Iterable[Path]) -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in paths)


def shared_files(kind: str) -> list[Path]:
    """The styles or scripts of the program in their order: its core, then its blocks."""
    parts = [SHARED / kind / part for part in ("core", "blocks")]
    return [path for part in parts for path in sorted(part.glob(f"*.{kind}"))]


def _statements(script: str) -> list[str]:
    """The statements of a script, without the comments between them."""
    script = COMMENT.sub("", script)
    starts = [match.start() for match in STATEMENT.finditer(script)]
    parts = (script[start:end] for start, end in zip(starts, [*starts[1:], len(script)], strict=True))
    return [part for part in parts if not part.startswith("/")]


def _declared(statement: str) -> str:
    found = DECLARATION.match(statement)
    return found[1] if found else ""


def _reached(statements: list[str], seams: str) -> list[str]:
    """The statements the seams use, directly or not: the screens the kit does not have stay out of its page.

    One that declares nothing completes what it names (a table of pictograms): it comes with it, and with what it uses.
    """
    uses = [set(WORD.findall(part)) for part in statements]
    declared = {_declared(part) for part in statements} - {""}
    concerned: dict[str, list[int]] = {}
    for index, part in enumerate(statements):
        for name in {_declared(part)} - {""} or uses[index]:
            concerned.setdefault(name, []).append(index)
    kept, known, waiting = set[int](), set[str](), WORD.findall(seams)
    while waiting:
        name = waiting.pop()
        if name in known:
            continue
        known.add(name)
        for index in concerned.get(name, []):
            if index not in kept and name in declared:
                kept.add(index)
                waiting += uses[index]
    return [part for index, part in enumerate(statements) if index in kept]


def _shared_script(seams: str) -> str:
    """The components of the program, except those a seam replaces and those nothing uses."""
    script = RENDERER.sub(lambda line: line[0] if line[1] in BLOCKS else "", _text(shared_files("js")))
    replaced = {_declared(part) for part in _statements(seams)} - {""}
    statements = [
        part for part in _statements(script) if _declared(part) not in replaced and not part.startswith(LAUNCH)
    ]
    return "".join(_reached(statements, seams))


@functools.cache
def page_script() -> str:
    """The scripts of the page and the seams of the kit, in the scope they share."""
    first, *others = [(WEB / "seams" / f"{name}.js").read_text(encoding="utf-8") for name in SEAMS]
    after = "\n".join(others)
    script = f"{OPENING}{first}\n{_shared_script(f'{first}{after}')}\n{after}\n{CLOSING}"
    return PICTURE_MARK.sub("", script)


@functools.cache
def page_style() -> str:
    """The styles of the page, then those of the kit's own screens."""
    style = _text([*shared_files("css"), WEB / "kit.css"])
    style = FONT_MARK.sub(lambda mark: f"/fonts/{mark[1].lower().replace('_', '-')}.woff2", style)
    return PICTURE_MARK.sub("", style)


def font_files() -> dict[str, Path]:
    """The fonts of the page, by address."""
    return {f"/fonts/{path.name}": path for path in FONTS.iterdir()}


def _filters() -> str:
    found = FILTERS.search(TEMPLATE.read_text(encoding="utf-8"))
    if not found:
        raise LookupError(f"no chart filters in {TEMPLATE}")
    return found[0]


def assets() -> dict[str, Asset]:
    """The files made from others, by address."""
    script, style, ghost = page_script(), page_style(), _text([GHOST])
    others = _text(sorted([*WEB.glob("js/*.js"), WEB / "index.html", WEB / "boot.js"]))
    version = hashlib.sha256(f"{script}{style}{ghost}{others}".encode()).hexdigest()[:VERSION_CHARS]
    index = (WEB / "index.html").read_text(encoding="utf-8")
    index = index.replace(VERSION_MARK, version).replace(FILTERS_MARK, _filters())
    page = Asset.of(index, HTML, lasting=False)
    return {
        "/": page,
        "/index.html": page,
        "/page.js": Asset.of(script, SCRIPT),
        "/page.css": Asset.of(style, STYLE),
        "/ghost.js": Asset.of(ghost, SCRIPT),
    }


def version_of(files: dict[str, Asset]) -> str:
    """The version the page compares with its own to know that it must be loaded again."""
    marker = b'name="gabarit" content="'
    return files["/"].body.partition(marker)[2][:VERSION_CHARS].decode()
