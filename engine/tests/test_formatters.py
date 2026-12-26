#!/usr/bin/env python3
"""Characterization tests for build/formatters.py (formatting, market basket/simulation, dates, and article images).

python3 -I tests/test_formatters.py
"""

from __future__ import annotations

import datetime
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_context = types.ModuleType("build.context")
_context.ROOT = ROOT
_context.DAY_DATA = {"date": "2026-11-24"}
_context.WEB_DATA = {"flux": {}}
sys.modules.setdefault("build.context", _context)

from build import formatters  # noqa: E402
from core.paths import cache_path  # noqa: E402

CONTEXT = sys.modules["build.context"]


class FormattersTests(unittest.TestCase):
    """Scalar formatters, basket simulation, short dates, table sorting and article images."""

    def test_scalar_formatters(self) -> None:
        """Plurals, euros and signed percentages in French."""
        self.assertEqual(formatters.plural(1, "mail"), "1 mail")
        self.assertEqual(formatters.plural(3, "mail"), "3 mails")
        self.assertEqual(formatters.euros(1250), "1 250 €")
        self.assertEqual(formatters.percent(2.5), "+2,5 %")
        self.assertEqual(formatters.percent(-0.25, 2), "\u22120,25 %")

    def test_basket_and_simulation(self) -> None:
        """The basket averages the lines' series, and the simulation gives the invested and current values."""
        lines = [
            {"mensualite": 100, "dernier": 120.0, "serie": [["2026-08-25", 100.0], ["2026-11-20", 120.0]]},
            {"mensualite": 100, "dernier": 110.0, "serie": [["2026-08-25", 100.0], ["2026-11-20", 110.0]]},
        ]
        self.assertEqual(formatters.basket(lines), [["2026-08-25", 100.0], ["2026-11-20", 115.0]])
        invested, value = formatters.simulation(lines, days=(90,))
        self.assertEqual(invested, 200.0)
        self.assertAlmostEqual(value, 230.0)

    def test_short_date_and_table_sorting(self) -> None:
        """Short French dates are read against a reference day, and table rows are sorted by their date."""
        ref = datetime.date(2026, 11, 24)
        self.assertEqual(formatters.short_date("dim. 29 nov.", ref), datetime.date(2026, 11, 29))
        self.assertEqual(formatters.short_date("1er janv.", ref), datetime.date(2027, 1, 1))
        self.assertEqual(formatters.short_date("6 déc. 2026", ref), datetime.date(2026, 12, 6))
        self.assertIsNone(formatters.short_date("bientôt", ref))

        CONTEXT.DAY_DATA["date"] = "2026-11-24"
        blocks = [
            {
                "type": "table",
                "colonnes": [{"libelle": "Date"}, {"libelle": "Match"}],
                "lignes": [["6 déc.", "B"], ["29 nov.", "A"]],
            }
        ]
        formatters.sort_tables_by_date(blocks)
        self.assertEqual(blocks[0]["lignes"], [["29 nov.", "A"], ["6 déc.", "B"]])

    def test_bare_link_article_date_and_attach_images(self) -> None:
        """Bare links, article dates from the feeds and images attached without duplicates."""
        self.assertEqual(formatters.bare_link("https://ex.com/a/?utm=1#top"), "https://ex.com/a")
        CONTEXT.WEB_DATA["flux"] = {
            "actu": [
                {"lien": "https://ex.com/a?utm=1", "date": "Tue, 24 Nov 2026 08:05:00 +0100", "image": "img-a.jpg"},
                {"lien": "https://ex.com/b", "image": "shared.jpg"},
                {"lien": "https://ex.com/c", "image": "shared.jpg"},
            ]
        }
        self.assertIn("24 nov.", formatters.article_date("fallback", "https://ex.com/a"))
        self.assertEqual(formatters.article_date("raw text"), "raw text")

        CONTEXT.DAY_DATA["date"] = "2026-11-24"
        blocks = [
            {
                "type": "liens",
                "items": [
                    {"lien": "https://ex.com/a"},
                    {"lien": "https://ex.com/b"},
                ],
            }
        ]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with mock.patch.object(formatters, "ROOT", root):
                formatters.attach_images(blocks)
            self.assertEqual(blocks[0]["items"][0].get("image"), "img-a.jpg")
            # Duplicate placeholder image across multiple articles is excluded.
            self.assertNotIn("image", blocks[0]["items"][1])
            cached = json.loads(cache_path("images-cache.json", root=root).read_text(encoding="utf-8"))
            self.assertIn("https://ex.com/a", cached)


if __name__ == "__main__":
    unittest.main()
