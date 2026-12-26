#!/usr/bin/env python3
"""Layout of Actu (`src/js/blocks/02d-news-overview.js`): subject, time and first story. Offline.

python3 -I tests/test_news_overview.py
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from build.formatters import MONTH_ABBREVIATIONS  # noqa: E402
from write_brief_parts.news_constants import FRANCE_SECTIONS, WORLD_SECTIONS  # noqa: E402

OVERVIEW_JS = ROOT / "src/js/blocks/02d-news-overview.js"
DATES_JS = ROOT / "src/js/core/01a-dates.js"
# sections whose name says nothing to a reader: their stories only show the time
UNLABELLED = {"france", "les-decodeurs"}


def _run(expression: str) -> Any:
    """The value of a JavaScript expression that sees the real layout functions."""
    stubs = DATES_JS.read_text(encoding="utf-8") + "\nconst safeUrl = (url) => /^https?:/.test(url || '');\n"
    code = stubs + OVERVIEW_JS.read_text(encoding="utf-8") + f"\nconsole.log(JSON.stringify({expression}));"
    done = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, check=True, timeout=20)
    return json.loads(done.stdout)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class NewsOverviewTest(unittest.TestCase):
    """The pure parts of the layout."""

    def test_every_collected_section_has_a_label(self) -> None:
        self.assertEqual(set(_run("Object.keys(NEWS_SUBJECTS)")), (FRANCE_SECTIONS | WORLD_SECTIONS) - UNLABELLED)

    def test_the_subject_is_read_from_the_address(self) -> None:
        links = ["https://news.test/planete/a.html", "https://news.test/constructor/a.html", "https://news.test/a", ""]
        found = _run(f"{json.dumps(links)}.map((lien) => newsSubject({{ lien }})).map((s) => s && s.label)")
        self.assertEqual(found, ["Planète", None, None, None])

    def test_today_only_shows_the_time_whatever_the_month(self) -> None:
        for number, month in enumerate(MONTH_ABBREVIATIONS, start=1):
            for time in ("7 h 12", "7\u00a0h\u00a012", "8\u00a0h"):
                found = _run(f"newsMoment('5 {month} {time}', '2026-{number:02d}-05')")
                self.assertEqual(found, time, month)

    def test_another_day_keeps_its_date_and_an_unknown_form_is_left_alone(self) -> None:
        dates = ["22 déc. 21 h 05", "hier", None]
        found = _run(f"{json.dumps(dates)}.map((date) => newsMoment(date, '2026-12-23'))")
        self.assertEqual(found, ["22 déc. 21 h 05", "hier", ""])

    def test_the_first_story_with_a_picture_opens_the_page(self) -> None:
        picture = "https://news.test/p.jpg"
        blocks = [{"items": [{"titre": "a"}]}, {"items": [{"titre": "b"}, {"titre": "c", "image": picture}]}]
        self.assertEqual(_run(f"newsLead({json.dumps(blocks)}).titre"), "c")
        self.assertIsNone(_run(f"newsLead({json.dumps(blocks[:1])})"))

    def test_every_halo_exists(self) -> None:
        halos = (ROOT / "src/js/core/02b-card.js").read_text(encoding="utf-8")
        for name in _run("[...Object.values(NEWS_HALOS), NEWS_READING_HALO]"):
            self.assertRegex(halos, rf"\n  {re.escape(name)}: \{{ main:")


if __name__ == "__main__":
    unittest.main()
