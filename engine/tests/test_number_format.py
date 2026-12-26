#!/usr/bin/env python3
"""Numbers on the page go through the one formatter, `formatNumber` (src/js/core/00-dom-utils.js).

The page once wrote its numbers two ways: `formatNumber` (typographic minus « − », no-break space U+00A0) and two dozen
direct `toLocaleString('fr-FR')` calls (hyphen-minus, narrow space U+202F, which reads as no space in Geist: « 7981 pts
»). Amounts of the Budget, the Drive, the car, trips, the server and the tickets now share the formatter; this test
keeps the direct calls out. Dates have their own rule (tests/test_dates_charter.py). Offline: reads the sources only.

python3 -I tests/test_number_format.py
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

LOCALE_NUMBER = re.compile(r"\.toLocaleString\(|Intl\.NumberFormat\(")
FORMATTER = "src/js/core/00-dom-utils.js"


class NumberFormatTests(unittest.TestCase):
    def test_no_locale_number_outside_the_formatter(self) -> None:
        found = []
        for path in page_files("js"):
            relative = path.relative_to(ROOT).as_posix()
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if LOCALE_NUMBER.search(line) and relative != FORMATTER:
                    found.append(f"{relative}:{number}: {line.strip()[:100]}")
        self.assertEqual(found, [], "use formatNumber(value, decimals, maxDecimals):\n" + "\n".join(found))

    def test_the_formatter_is_the_only_one(self) -> None:
        text = (ROOT / FORMATTER).read_text(encoding="utf-8")
        self.assertEqual(len(LOCALE_NUMBER.findall(text)), 1, "frenchFormat is the one place that builds a format")


if __name__ == "__main__":
    unittest.main()
