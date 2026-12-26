#!/usr/bin/env python3
"""The energy card says its verdict in two words. Offline.

python3 -I tests/test_pacing_verdict.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
from build.pacing import _LIGHT_ADVICE  # noqa: E402

DAY_JS = ROOT / "src/js/blocks/03a-pacing-day.js"
VERDICTS = {"vert": "Séance possible", "orange": "Allège", "rouge": "Repos"}
PAGE_STUB = """
const el = (tag, cls, text) => ({ cls, text, children: [], setAttribute() {}, append(...nodes) {
  this.children.push(...nodes); }, appendChild(node) { this.children.push(node); } });
const rkMakeFocusableAction = () => {};
const PACING_LIGHT_LEVELS = { rouge: 1, orange: 2, vert: 3 };
"""


class PacingVerdictTests(unittest.TestCase):
    """From the advice to the words on the card."""

    def test_the_card_shows_the_verdict_alone(self) -> None:
        source = DAY_JS.read_text(encoding="utf-8")
        row = "function pacingLightRow" + source.split("function pacingLightRow", 1)[1].split("\n}\n", 1)[0] + "\n}\n"
        blocks = [{"feu": light, "conseil": advice} for light, advice in _LIGHT_ADVICE.items()]
        call = f"console.log(JSON.stringify({json.dumps(blocks)}.map((b) => pacingLightRow(b).children[0].text)));"
        done = subprocess.run(
            ["node", "-e", PAGE_STUB + row + call], capture_output=True, text=True, check=True, timeout=30
        )
        self.assertEqual(dict(zip(_LIGHT_ADVICE, json.loads(done.stdout), strict=True)), VERDICTS)


if __name__ == "__main__":
    unittest.main()
