"""Puts the page together: its scripts in one closure, its styles in one sheet, and the version of both.

`web/page/` is the page of an existing dashboard, exported as it is; `web/seams/` holds what the kit decides for it.
They share one scope, so a seam can use or replace any name of the page without changing it.
"""

from __future__ import annotations

import gzip
import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent.parent / "web"
# The first one comes before the page.
SEAMS = (
    "tables",
    "cards",
    "menus",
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
OWN_FONTS = "00-fonts.css"  # the page carries its fonts in itself: here they are files (`web/fonts.css`)
HTML, SCRIPT, STYLE = ("text/html", "text/javascript", "text/css")
VERSION_CHARS = 12
VERSION_MARK = "{{VERSION}}"
OPENING = """(() => {
let briefs = [];
let dayIndex = 0;
let themeIndex = 0;
const PUBLIE = false;
const FOLDER = '';
"""
CLOSING = "})();\n"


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


def _exported(kind: str) -> list[Path]:
    """The files of the exported page in their order: its core, then its blocks."""
    parts = [WEB / "page" / kind / part for part in ("core", "blocks")]
    return [path for part in parts for path in sorted(part.glob(f"*.{kind}")) if path.name != OWN_FONTS]


def page_script() -> str:
    """The scripts of the page and the seams of the kit, in the scope they share."""
    seams = [WEB / "seams" / f"{name}.js" for name in SEAMS]
    return f"{OPENING}{_text([seams[0], *_exported('js'), *seams[1:]])}\n{CLOSING}"


def page_style() -> str:
    """The styles of the page, then those of the kit's own screens."""
    return _text([WEB / "fonts.css", *_exported("css"), WEB / "kit.css"])


def assets() -> dict[str, Asset]:
    """The files made from others, by address."""
    script, style = page_script(), page_style()
    others = _text(sorted([*WEB.glob("js/*.js"), WEB / "index.html", WEB / "boot.js", WEB / "page" / "ghost.js"]))
    version = hashlib.sha256(f"{script}{style}{others}".encode()).hexdigest()[:VERSION_CHARS]
    index = (WEB / "index.html").read_text(encoding="utf-8").replace(VERSION_MARK, version)
    page = Asset.of(index, HTML, lasting=False)
    return {
        "/": page,
        "/index.html": page,
        "/page.js": Asset.of(script, SCRIPT),
        "/page.css": Asset.of(style, STYLE),
    }


def version_of(files: dict[str, Asset]) -> str:
    """The version the page compares with its own to know that it must be loaded again."""
    marker = b'name="gabarit" content="'
    return files["/"].body.partition(marker)[2][:VERSION_CHARS].decode()
