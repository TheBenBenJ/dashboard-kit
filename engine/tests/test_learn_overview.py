#!/usr/bin/env python3
"""Layout of Apprendre (`src/js/blocks/02e-learn.js`): place, order and teaser of the cards. Offline.

python3 -I tests/test_learn_overview.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
LEARN_JS = ROOT / "src/js/blocks/02e-learn.js"
HALOS_JS = ROOT / "src/js/core/02b-card.js"
PICTURE = "https://learn.test/p.jpg"


def _run(expression: str) -> Any:
    """The value of a JavaScript expression that sees the real layout functions."""
    stub = "const safeUrl = (url) => (/^https?:/.test(url || '') ? url : '');\n"
    code = stub + LEARN_JS.read_text(encoding="utf-8") + f"\nconsole.log(JSON.stringify({expression}));"
    done = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, check=True, timeout=20)
    return json.loads(done.stdout)


def _layout(items: list[dict[str, Any]]) -> Any:
    return _run(f"learnLayout({json.dumps(items)})")


def _titles(items: list[dict[str, Any]]) -> list[str]:
    return [item["titre"] for item in items]


@unittest.skipUnless(shutil.which("node"), "node is needed")
class LearnOverviewTest(unittest.TestCase):
    """The pure parts of the page."""

    def test_every_card_has_one_place_whatever_its_domain(self) -> None:
        domains = ["Science", "Ce jour-là", "Le saviez-vous ?", "constructor", "Image du jour", "Espace"]
        items = [{"titre": str(number), "domaine": domain} for number, domain in enumerate(domains)]
        items.append({"titre": "word", "domaine": "Mot du jour", "mot": "word"})
        found = _layout(items)
        self.assertEqual(sorted(_titles(found["order"])), sorted(_titles(items)))
        self.assertIsNone(found["lead"])
        self.assertEqual(found["order"][0]["titre"], "word")
        self.assertEqual(_titles(found["lists"][-1]["items"]), ["2", "3", "4"])

    def test_the_picture_of_the_day_opens_the_page_else_any_picture(self) -> None:
        science = {"titre": "science", "domaine": "Science", "image": PICTURE}
        picture = {"titre": "picture", "domaine": "Image du jour", "image": PICTURE}
        self.assertEqual(_layout([science, picture])["lead"]["titre"], "picture")
        self.assertEqual(_layout([science])["lead"]["titre"], "science")
        self.assertEqual(_layout([science])["lists"], [])

    def test_the_dates_go_by_year(self) -> None:
        items = [{"titre": str(year), "domaine": "Ce jour-là", "annee": year} for year in (1972, 1888, 1951)]
        self.assertEqual(_titles(_layout(items)["lists"][0]["items"]), ["1888", "1951", "1972"])

    def test_the_year_is_not_written_twice(self) -> None:
        self.assertEqual(_run("learnTitle({ titre: '1888 · Tramway', annee: 1888 })"), "Tramway")
        self.assertEqual(_run("learnTitle({ titre: 'Tramway' })"), "Tramway")

    def test_a_teaser_stops_at_the_end_of_a_sentence(self) -> None:
        first = "Une phrase courte."
        long_text = f"{first} Une autre {'bien trop longue ' * 12}pour tenir."
        self.assertEqual(_run(f"learnTeaser({{ texte: {json.dumps(long_text)} }})"), first)
        endless = "mot " * 60
        self.assertEqual(_run(f"learnTeaser({{ texte: {json.dumps(endless)} }})"), endless)

    def test_an_anecdote_is_shown_alone(self) -> None:
        card = {"domaine": "Le saviez-vous ?", "texte": "Anecdote. Résumé.", "contenu": ["Anecdote.", "Résumé."]}
        self.assertEqual(_run(f"learnTeaser({json.dumps(card)})"), "Anecdote.")

    def test_every_halo_exists(self) -> None:
        halos = HALOS_JS.read_text(encoding="utf-8")
        for name in _run("Object.values(LEARN_DOMAINS).map((domain) => domain.halo)"):
            self.assertRegex(halos, rf"\n  {re.escape(name)}: \{{ main:")


if __name__ == "__main__":
    unittest.main()
