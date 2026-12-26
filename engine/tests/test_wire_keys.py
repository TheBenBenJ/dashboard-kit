#!/usr/bin/env python3
"""Guard the wire keys that the front reads but no synthetic fixture exercises.

A readability pass once renamed `coupee` to `is_cut_short` and `soiree` to `event_evening` on the Python side only,
and the page silently lost the data: the baseline fixture never reaches those branches. Each pair below names the
Python module that must keep writing the key (the `to_dict()` of its dataclass) and the JavaScript file that reads it.

python3 -I tests/test_wire_keys.py
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

WIRE_KEYS = [
    ("build/health/training_models.py", '"coupee"', "src/js/blocks/03f-records-strength.js", "point.week.coupee"),
    ("build/health/sport_models.py", '"soiree"', "src/js/blocks/02-home-sports.js", "fightResult.soiree"),
]


class WireKeyTests(unittest.TestCase):
    """The wire keys the front reads are still written by Python."""

    def test_python_still_writes_the_keys_the_front_reads(self) -> None:
        for python_file, python_literal, js_file, js_read in WIRE_KEYS:
            with self.subTest(key=python_literal):
                self.assertIn(js_read, (ROOT / js_file).read_text(encoding="utf-8"))
                self.assertIn(python_literal, (ROOT / python_file).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
