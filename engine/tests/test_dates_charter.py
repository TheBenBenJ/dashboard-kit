#!/usr/bin/env python3
"""Dates and lengths of time are written one way: core/01a-dates.js in the page, core/dates_fr.py in Python.

The « Dates » section of design-system/DESIGN_SYSTEM.md fixes the format (« jeu. 26 nov., 19 h 51 », « 1 h 05 »).
These tests compare the two sides and refuse a new one.
Offline.

python3 -I tests/test_dates_charter.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

sys.path.insert(0, str(ROOT))

from core.dates_fr import duration_fr  # noqa: E402

DATES_JS = ROOT / "src/js/core/01a-dates.js"
HOUR = 3600


def _run(expression: str) -> Any:
    """The value of a JavaScript expression that sees the date module, its no-break spaces as plain ones."""
    code = DATES_JS.read_text(encoding="utf-8") + f"\nconsole.log(JSON.stringify({expression}));"
    done = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, check=True, timeout=20)
    return json.loads(done.stdout.replace("\u00a0", " "))


def _found(pattern: str) -> list[str]:
    """Every line of the page's JavaScript that matches, the date module excepted."""
    return [
        f"{path.name}:{number}: {line.strip()[:100]}"
        for path in page_files("js")
        if path != DATES_JS
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if re.search(pattern, line) and not re.match(r"\s*(?:\*|//|/\*)", line)
    ]


@unittest.skipUnless(shutil.which("node"), "node is needed")
class DateBuildersTest(unittest.TestCase):
    """What the module writes."""

    def test_a_length_reads_the_same_in_the_page_and_in_python(self) -> None:
        lengths = [0, 45, 60, 200, 2520, 3599, HOUR, 3900, 7 * HOUR, 25500, 30 * HOUR]
        page = _run(f"{lengths}.map((s) => [rkDuration(s), rkDuration(s, {{ precise: s > 9 }})])")
        python = [[duration_fr(s), duration_fr(s, precise=True)] for s in lengths]
        self.assertEqual(page, [[text.replace("\u00a0", " ") for text in pair] for pair in python])
        self.assertEqual([pair[0] for pair in page][3:9], ["3 min", "42 min", "1 h", "1 h", "1 h 05", "7 h"])
        self.assertEqual(page[3][1], "3 min 20")

    def test_the_options_of_a_length(self) -> None:
        self.assertEqual(
            _run("[rkDuration(0.04, { precise: true }), rkDuration(3.44, { precise: true }), rkDuration(null)]"),
            ["0,1 s", "3,4 s", "0 s"],
        )
        self.assertEqual(_run("[273600, 259200].map((s) => rkDuration(s, { days: true }))"), ["3 j 4 h", "3 j"])
        ages = _run("[119, 7199, 100000].map((s) => rkDuration(s, { short: true }))")
        self.assertEqual(ages, ["1 min", "1 h", "1 j"])
        self.assertEqual(_run("[rkMinutes(null), rkMinutes(0), rkMinutes(65.4)]"), ["", "0 min", "1 h 05"])

    def test_a_race_time_and_a_clock(self) -> None:
        self.assertEqual(_run("[rkMmss(307), rkChrono(2530), rkChrono(3930)]"), ["5:07", "42:10", "1 h 05:30"])
        self.assertEqual(_run("[rkClock(0), rkClock(1191), rkClock(1440)]"), ["0 h", "19 h 51", "0 h"])

    def test_a_moment(self) -> None:
        moments = _run("""(() => {
          const at = (days) => { const d = new Date(); d.setDate(d.getDate() + days); d.setHours(9, 5, 0, 0);
            return d; };
          return [rkWhen(at(0)), rkWhen(at(-1)), rkWhen(at(1)), rkDayWhen(at(0)), rkWhen(null),
            rkAgo(Date.now() / 1000 - 5), rkAgo(Date.now() / 1000 - 430),
            rkDayTitle(at(-1)).split(' · ')[1], rkDayTitle(at(-3)).includes('·')];
        })()""")
        near = ["à 9 h 05", "hier à 9 h 05", "demain à 9 h 05", "aujourd’hui à 9 h 05", ""]
        self.assertEqual(moments, [*near, "à l’instant", "il y a 7 min", "hier", False])
        self.assertRegex(_run("rkWhen(new Date(2020, 5, 1, 9))"), r"^le lun\. 1er juin 2020$")

    def test_a_day(self) -> None:
        self.assertEqual(
            _run("[rkIsoDay(new Date(2026, 0, 5, 0, 30)), rkShortDate('2020-11-26', 'court')]")[0], "2026-01-05"
        )
        self.assertEqual(
            _run("['janv.', 'déc', 'mai', 'Total', null].map(rkMonthName)"), ["janvier", "décembre", "mai", "Total", ""]
        )


class OneDateFormatTest(unittest.TestCase):
    """What a screen may not write by hand."""

    def test_no_browser_locale_date(self) -> None:
        self.assertEqual(_found(r"\.toLocale(?:Date|Time)String\(|DateTimeFormat"), [], "use rkShortDate")

    def test_no_second_list_of_days_or_months(self) -> None:
        self.assertEqual(
            _found(r"(?i)'(?:janv\.?|janvier|févr\.?)'|\['(?:lun|dim)"), [], "use RK_DAYS_SHORT, RK_MONTHS…"
        )

    def test_no_length_written_by_hand(self) -> None:
        self.assertEqual(_found(r"\+ ' min'|' h ' \+|'\\u00a0min"), [], "use rkMinutes or rkDuration")
        by_hand = re.compile(r"\} h \{[^}]*:02d\}(?!:)|\} min \{[^}]*:02d\}")
        found = [
            f"{path.relative_to(ROOT)}: {line.strip()[:100]}"
            for folder in ("build", "core")
            for path in sorted((ROOT / folder).rglob("*.py"))
            for line in path.read_text(encoding="utf-8").splitlines()
            if by_hand.search(line)
        ]
        self.assertEqual(found, [], "use duration_fr or date_fr")


if __name__ == "__main__":
    unittest.main()
