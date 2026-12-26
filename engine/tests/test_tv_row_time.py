#!/usr/bin/env python3
"""The time of a TV programme stands on its own at the right edge, level with the names of the teams.

The row builder keeps the time out of the trailing chips (`time.tv-h`, appended to the row); on a phone the row grid
puts it in a third column on the title's line, the chips and the star under the text. Offline: reads the sources only.

python3 -I tests/test_tv_row_time.py
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TV_JS = ROOT / "src" / "js" / "blocks" / "01b-tv-papers.js"
SPORTS_CSS = ROOT / "src" / "css" / "blocks" / "02-sports.css"


def _js_function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


class TvRowTimeTest(unittest.TestCase):
    """Out of the chips in the builder, on the title's line at the right edge on a phone."""

    builder = _js_function(TV_JS.read_text(encoding="utf-8"), "tvBuildRow")
    css = SPORTS_CSS.read_text(encoding="utf-8")

    def test_the_time_is_not_a_trailing_chip(self) -> None:
        trailing = re.search(r"trailing: \[([^\]]*)\]", self.builder)
        self.assertIsNotNone(trailing)
        self.assertNotIn("timeEl", trailing.group(1))
        self.assertIn("row.appendChild(timeEl);", self.builder)

    def test_the_grid_puts_it_on_the_title_line(self) -> None:
        # one grid at every width: match | time, competition | channel and star
        rule = re.search(r"body\.rk \.tv-li > time\.tv-h \{([^}]*)\}", self.css)
        self.assertIsNotNone(rule)
        for declaration in ("grid-column: 3;", "grid-row: 1;"):
            with self.subTest(declaration=declaration):
                self.assertIn(declaration, rule.group(1))
        self.assertRegex(self.css, r"body\.rk \.tv-li > \.rk-li-tx > small \{\s*grid-column: 2;\s*grid-row: 2;")
        self.assertRegex(self.css, r"body\.rk \.tv-li > \.rk-li-dr \{\s*grid-column: 3;\s*grid-row: 2;")

    def test_on_air_is_a_dot_not_a_chip(self) -> None:
        self.assertIn("el('time', 'tv-h' + (live ? ' direct' : ''))", self.builder)
        self.assertNotIn("el('i', 'live', 'direct')", self.builder)

    def test_sport_heads_its_group_and_non_football_skips_club_crest_fallback(self) -> None:
        tv_src = TV_JS.read_text(encoding="utf-8")
        header_fn = _js_function(tv_src, "tvBuildSportHeader")
        vis_fn = _js_function(tv_src, "tvBuildVisual")
        # the sport is said once, above its programmes
        self.assertIn("el('span', null, group.sport)", header_fn)
        self.assertIn("tvBuildSportHeader(group)", _js_function(tv_src, "tvBuildSport"))
        self.assertIn("const isFootball = /^football$/i.test(item.sport || '')", vis_fn)
        self.assertIn(".tv-groupe {", self.css)
        dr_rule = re.search(r"body\.rk \.tv-li > \.rk-li-dr \{([^}]*)\}", self.css)
        self.assertIsNotNone(dr_rule)
        self.assertIn("flex-wrap: nowrap;", dr_rule.group(1))
        ch_rule = re.search(r"body\.rk \.tv-li \.rk-li-dr > \.chaine \{([^}]*)\}", self.css)
        self.assertIsNotNone(ch_rule)
        self.assertIn("text-overflow: ellipsis;", ch_rule.group(1))


if __name__ == "__main__":
    unittest.main()
