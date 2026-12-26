#!/usr/bin/env python3
"""The « Apprendre » page of the capture demo holds a full day of cards. Offline.

python3 -I tests/test_capture_demo_knowledge.py
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from capture_demo_knowledge import demo_knowledge  # noqa: E402

from collectors.knowledge import MAX_CARDS  # noqa: E402


class DemoKnowledgeTest(unittest.TestCase):
    """Every domain of the collector, with and without a picture."""

    def test_a_full_day_of_every_domain(self) -> None:
        items = demo_knowledge()["items"]
        self.assertEqual(len(items), MAX_CARDS)
        source = (ROOT / "collectors/knowledge.py").read_text(encoding="utf-8")
        for domain in {item["domaine"] for item in items}:
            self.assertIn(f'"{domain}"', source)
        self.assertEqual(len({item["domaine"] for item in items}), 7)
        self.assertTrue(any(item["image"] is None and "mot" not in item for item in items))


if __name__ == "__main__":
    unittest.main()
