#!/usr/bin/env python3
"""Every component the design-system docs name must exist in the code under that name.

A charter that cites former names (`rkLigne`, `rkBandeau`, `blocParis`…) sends its reader looking for components that
are not there. Offline: reads
the docs and the sources only.

Checked: the identifier that opens each code span of design-system/DESIGN_SYSTEM.md, of CLAUDE.md and of AGENTS.md,
when it is camelCase (a JS function or constant) or UPPER_CASE (a JS or Python constant). snake_case names (wire keys,
Python functions), CSS classes, custom properties and paths are out of scope.

python3 -I tests/test_design_system_names.py
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402
from parts import HAS_ADMIN  # noqa: E402

DOCS = ("design-system/DESIGN_SYSTEM.md", "CLAUDE.md", "AGENTS.md")
PYTHON_DIRS = ("build", "core", "collectors", "api", "panels")
IDENTIFIER = r"[A-Za-z_$][A-Za-z0-9_$]*"
CAMEL = re.compile(r"[a-z][a-z0-9]*[A-Z][A-Za-z0-9]*")
UPPER = re.compile(r"[A-Z][A-Z0-9]*_[A-Z0-9_]+")
# browser and language names the docs quote, and components the docs mention as removed on purpose
NOT_PROJECT_NAMES = {
    "currentColor",
    "toLocaleDateString",
    "moveBefore",
    "colSpan",
    "localStorage",
    "getComputedStyle",
    "createElement",
    "createElementNS",
    "documentElement",
}
REMOVED_ON_PURPOSE = {"rkMiniDot", "rkPoint", "rkPcPoint"}
# components the charter describes and the module of the admin screens brings: the program alone lacks them
OF_THE_ADMIN_MODULE = {"openBeszelSheet", "rkToggleFullscreen", "sysFormatShare", "sysRenderGauge"}
# a callback parameter the docs describe: `onChange(plein)` of rkToggleFullscreen and rkMiniSegments
PARAMETERS = {"onChange"}
ENVIRONMENT_READ = re.compile(r"environ(?:\.get\(|\[)\s*[\"']([A-Z][A-Z0-9_]+)[\"']")


def quoted_names(text: str) -> set[str]:
    """The identifier that opens each code span (`name`, `name(…)`, `object.name`)."""
    names = set()
    for span in re.findall(r"`([^`\n]+)`", text):
        span = span.strip()
        if span.startswith((".", "--", "#", "@", "<", "/", ":", "!", "'", '"')):
            continue
        head = re.match(rf"({IDENTIFIER})(?:\.({IDENTIFIER}))?", span)
        if not head:
            continue
        names.add(head.group(2) or head.group(1))
    return {name for name in names if CAMEL.fullmatch(name) or UPPER.fullmatch(name)}


def defined_names() -> set[str]:
    """Names declared in src/js (functions, constants, variables, classes, assigned members) and Python constants."""
    names: set[str] = set()
    for path in page_files("js"):
        text = path.read_text(encoding="utf-8")
        names.update(re.findall(rf"\b(?:function|const|let|var|class)\s+({IDENTIFIER})", text))
        names.update(re.findall(rf"\.({IDENTIFIER})\s*=(?!=)", text))
    for folder in PYTHON_DIRS:
        for path in (ROOT / folder).rglob("*.py"):
            names.update(re.findall(r"^([A-Z][A-Z0-9_]+)\s*[:=]", path.read_text(encoding="utf-8"), re.M))
    for path in ROOT.glob("*.py"):
        names.update(re.findall(r"^([A-Z][A-Z0-9_]+)\s*[:=]", path.read_text(encoding="utf-8"), re.M))
    for folder in (*PYTHON_DIRS, "tools"):
        for path in (ROOT / folder).rglob("*.py"):
            names.update(ENVIRONMENT_READ.findall(path.read_text(encoding="utf-8")))  # `DASHBOARD_DATA`, `AUDIT_URL`
    return names


class DesignSystemNamesTests(unittest.TestCase):
    def test_every_quoted_component_exists(self) -> None:
        defined = defined_names() | NOT_PROJECT_NAMES | REMOVED_ON_PURPOSE | PARAMETERS
        if not HAS_ADMIN:
            defined |= OF_THE_ADMIN_MODULE
        for relative in DOCS:
            path = ROOT / relative
            if not path.exists():
                continue
            missing = sorted(quoted_names(path.read_text(encoding="utf-8")) - defined)
            self.assertEqual(missing, [], f"{relative} names code that does not exist: {missing}")

    def test_the_extraction_reads_calls_members_and_constants(self) -> None:
        names = quoted_names("`rkListRow(pic, titre)`, `sw.poser(on)`, `RK_BRANDS`, `.rk-li`, `date_fr`, `poser`")
        self.assertEqual(names, {"rkListRow", "RK_BRANDS"})


if __name__ == "__main__":
    unittest.main()
