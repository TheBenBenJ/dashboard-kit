"""Every script and style of the page, those of the added modules (`addons/<name>/{js,css}`) included.

A rule about the whole page reads its files here, so that a module obeys it as the program does.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ADMIN = ROOT / "addons" / "admin"


def page_files(kind: str) -> list[Path]:
    """The files of one kind, `js` or `css`: the program's, then the modules'."""
    program = sorted((ROOT / "src" / kind).rglob(f"*.{kind}"))
    return program + sorted(ROOT.glob(f"addons/*/{kind}/*.{kind}"))
