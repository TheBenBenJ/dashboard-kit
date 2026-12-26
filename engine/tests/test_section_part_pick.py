#!/usr/bin/env python3
"""Opening a section on a block that sits in several parts shows a real part.

The match block has `partie` "accueil foot" (`assign_sport_parts`), the vignette passed it whole to `section.rkPartie`,
and choosing "accueil foot" hid every block and pressed no button. `rkPickSectionPart` keeps the part on screen when it
is in the list, else picks the first known one. Runs in node. Offline: reads the sources only.

python3 -I tests/test_section_part_pick.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RANKETTA_JS = ROOT / "src" / "js" / "core" / "04-ranketta.js"
SPORT_PARTS = [{"id": "accueil"}, {"id": "foot"}, {"id": "f1"}, {"id": "omnisports"}]


def _js_function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _pick(wanted: str | None, active: str) -> str | None:
    """`rkPickSectionPart` over the Sport parts."""
    source = RANKETTA_JS.read_text(encoding="utf-8")
    code = (
        _js_function(source, "rkPickSectionPart")
        + f"console.log(JSON.stringify(rkPickSectionPart({json.dumps(SPORT_PARTS)}, "
        + f"{json.dumps(wanted)}, {json.dumps(active)})));\n"
    )
    result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
    return json.loads(result.stdout)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class SectionPartPickTest(unittest.TestCase):
    """A list of parts resolves to one known part; an unknown one changes nothing."""

    def test_a_list_opens_its_first_part(self) -> None:
        self.assertEqual(_pick("accueil foot", "f1"), "accueil")

    def test_the_part_on_screen_stays_when_listed(self) -> None:
        self.assertEqual(_pick("accueil foot", "foot"), "foot")

    def test_a_single_part_is_chosen(self) -> None:
        self.assertEqual(_pick("omnisports", "accueil"), "omnisports")

    def test_unknown_or_empty_changes_nothing(self) -> None:
        self.assertIsNone(_pick("x y", "f1"))
        self.assertIsNone(_pick(None, "f1"))
        self.assertIsNone(_pick("all", "f1"))


class SectionPartWiringTest(unittest.TestCase):
    """The section's part switcher goes through the resolver."""

    def test_rk_partie_resolves_before_choosing(self) -> None:
        sections = _js_function(RANKETTA_JS.read_text(encoding="utf-8"), "rkBuildSections")
        self.assertIn("rkPickSectionPart(theme.parties, wanted, active)", sections)
        self.assertNotIn("section.rkPartie = choose;", sections)


if __name__ == "__main__":
    unittest.main()
