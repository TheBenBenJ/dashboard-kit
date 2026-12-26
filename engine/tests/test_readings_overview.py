#!/usr/bin/env python3
"""Layout of « Toutes les lectures » (`src/js/blocks/02f-readings.js`). Offline.

python3 -I tests/test_readings_overview.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
BLOCKS = ROOT / "src/js/blocks"
PICTURE = "https://reading.test/p.jpg"
STUBS = """
const safeUrl = (url) => (/^https?:/.test(url || '') ? url : '');
const rkWalkBlocks = (blocks, visit) =>
  blocks.forEach((block) => (block.type === 'deux' ? rkWalkBlocks(block.blocs, visit) : visit(block)));
const opened = [];
"""


def _run(expression: str) -> Any:
    """The value of a JavaScript expression that sees the real functions of the page."""
    names = ("../core/02b-card.js", "02a-home-summary.js", "02d-news-overview.js", "02e-learn.js", "02f-readings.js")
    sources = "".join((BLOCKS / name).read_text(encoding="utf-8") for name in names)
    code = STUBS + sources + f"\nconsole.log(JSON.stringify({expression}));"
    done = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, check=True, timeout=20)
    return json.loads(done.stdout)


def _reading(title: str, **more: Any) -> dict[str, Any]:
    return {"type": "analyse", "titre": title, "sur_titre": "Lecture " + title, "points": [], **more}


def _theme(theme_id: str, *blocks: dict[str, Any]) -> dict[str, Any]:
    return {"id": theme_id, "titre": theme_id.title(), "blocs": list(blocks)}


def _collect(themes: list[dict[str, Any]]) -> str:
    return f"readingsCollect({json.dumps({'themes': themes})}, (...where) => opened.push(where))"


@unittest.skipUnless(shutil.which("node"), "node is needed")
class ReadingsOverviewTest(unittest.TestCase):
    """The pure parts of the page."""

    def test_every_reading_has_one_place(self) -> None:
        ids = ["voiture", "forme", "a-traiter", "budget", "constructor", "actu"]
        themes = [_theme(theme_id, _reading(theme_id)) for theme_id in ids]
        nested = {"type": "deux", "blocs": [_reading("missions")]}
        themes.append(_theme("freelance", _reading("freelance"), nested))
        found = _run(f"readingsLayout({_collect(themes)})")
        titles = [card["titre"] for card in found["order"]]
        self.assertEqual(
            titles, ["a-traiter", "budget", "freelance", "missions", "forme", "voiture", "constructor", "actu"]
        )
        self.assertIsNone(found["lead"], "no photo, no poster")

    def test_the_news_then_the_sport_are_on_their_photo(self) -> None:
        story = {"type": "liens", "items": [{"titre": "x"}, {"titre": "y", "image": PICTURE}]}
        match = {"type": "match", "image": PICTURE + "?stadium"}
        sport = _theme("foot", match, _reading("sport"), story)
        both = _run(f"readingsLayout({_collect([sport, _theme('actu', _reading('news'), story)])})")
        self.assertEqual((both["lead"]["titre"], both["second"]["titre"]), ("news", "sport"))
        self.assertEqual(both["second"]["image"], PICTURE + "?stadium")
        alone = _run(f"readingsLayout({_collect([sport])})")
        self.assertEqual((alone["lead"]["titre"], alone["second"]), ("sport", None))

    def test_the_second_reading_of_a_section_says_which_one(self) -> None:
        themes = [_theme("freelance", _reading("a"), _reading("b"))]
        found = _run(f"{_collect(themes)}.map((card) => card.domaine)")
        self.assertEqual(found, ["Freelance", "Freelance · Lecture b"])

    def test_a_reading_opens_its_own_section_and_part(self) -> None:
        themes = [_theme("budget"), _theme("forme", _reading("a", partie="muscu"))]
        self.assertEqual(_run(f"(({_collect(themes)})[0].ouvrir(), opened)"), [[1, "muscu"]])

    def test_the_teaser_is_the_figures_else_the_first_sentence(self) -> None:
        figures = [{"titre": "Semaine.", "valeur": "94"}, {"titre": "Sans."}, {"titre": "Mois.", "valeur": "550"}]
        self.assertEqual(_run(f"readingsTeaser({json.dumps({'points': figures})})"), "Semaine\u00a094 · Mois\u00a0550")
        sentences = [{"titre": "Colis.", "texte": "À retirer."}, {"titre": "Appel.", "texte": "Attendu."}]
        self.assertEqual(_run(f"readingsTeaser({json.dumps({'points': sentences})})"), "À retirer.")
        self.assertEqual(_run("readingsTeaser({})"), "")

    def test_every_halo_exists(self) -> None:
        halos = "[...Object.values(READINGS_HALOS), READINGS_OTHER_HALO]"
        self.assertTrue(_run(f"{halos}.every((name) => Object.hasOwn(RK_HALOS, name))"))


if __name__ == "__main__":
    unittest.main()
