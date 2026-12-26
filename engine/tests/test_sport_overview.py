#!/usr/bin/env python3
"""Layout of Sport (`src/js/blocks/02c-sport-overview.js`): the next events, their dates, nothing lost.

python3 -I tests/test_sport_overview.py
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
SPORT_JS = [
    ROOT / "src/js/blocks" / name
    for name in ("02b1-sport-posters.js", "02b2-sport-cards.js", "02b3-sport-wall.js", "02c-sport-overview.js")
]
STUBS = """
const SPORT_ISO_DATE_LENGTH = 10, AGENDA_DAY_MS = 864e5, AGENDA_NOON_ISO_SUFFIX = 'T12:00:00';
const RK_DAYS_SHORT = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'];
const EVENING_START = '18:00';
const rkShortDate = (value, form) =>
  form === 'heure' ? Number(value.slice(-5, -3)) + ' h' : 'jeu. ' + value.slice(8, 10) + ' mars';
const isBetsBlock = (block) => block.titre === 'Paris du soir';
"""


def _run(expression: str) -> Any:
    """The value of a JavaScript expression that sees the real layout functions."""
    code = (
        STUBS
        + "".join(path.read_text(encoding="utf-8") for path in SPORT_JS)
        + f"\nconsole.log(JSON.stringify({expression}));"
    )
    done = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, check=True, timeout=20)
    return json.loads(done.stdout)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class SportOverviewTest(unittest.TestCase):
    """The pure parts of the layout."""

    def test_the_date_of_an_event_is_as_short_as_its_distance_allows(self) -> None:
        dates = ["2026-12-23T21:00", "2026-12-23T15:00", "2026-12-27T15:00", "2027-03-25T20:45", "2026-12-20T20:45"]
        found = _run(f"{json.dumps(dates)}.map((when) => sportShortWhen(when, '2026-12-23'))")
        self.assertEqual(found, ["ce soir 21 h", "aujourd’hui 15 h", "dim. 15 h", "25 mars", "20 mars"])

    def test_a_match_without_a_time_is_only_dated(self) -> None:
        self.assertEqual(_run("sportShortDay('2026-12-23T', '2026-12-23')"), "aujourd’hui")

    def test_each_sport_gives_its_next_event(self) -> None:
        blocks = [
            {"type": "f1", "prochain": {"nom": "Grand Prix du Test", "quand": "2026-12-27T15:00"}},
            {
                "type": "mma",
                "soirees": [
                    {
                        "org": "PFL",
                        "nom": "PFL Test",
                        "quand": "2026-12-26T21:00",
                        "combats": [
                            {"combattants": [{"nom": "Autre"}]},
                            {"principal": True, "combattants": [{"nom": "Jean Un", "court": "Un"}, {"nom": "Deux"}]},
                        ],
                    }
                ],
            },
            {
                "type": "bleus",
                "prochains": [{"domicile": "France", "exterieur": "Italie", "quand": "2027-03-25T20:45"}],
            },
        ]
        found = _run(f"sportNextEvents({json.dumps(blocks)}).map((event) => [event.title, event.part])")
        self.assertEqual(
            found, [["Grand Prix du Test", "f1"], ["Un\u00a0– Deux", "omnisports"], ["France\u00a0– Italie", "foot"]]
        )

    def test_a_sport_without_a_next_event_has_no_card(self) -> None:
        blocks = [{"type": "f1"}, {"type": "mma", "soirees": []}, {"type": "bleus", "prochains": []}]
        self.assertEqual(_run(f"sportNextEvents({json.dumps(blocks)})"), [])

    def test_a_block_goes_to_its_first_part_and_a_pair_counts_as_two(self) -> None:
        found = _run(
            """sportCollectCards(
              { parties: [{ id: 'accueil' }], blocs: [
                { type: 'deux', partie: 'foot', blocs: [{ type: 'ligue1' }, { type: 'ligue1', vue: 'classement' }] },
                { type: 'liens', partie: 'f1 accueil' }, { type: 'mma' }] },
              [2, 1, 1].map((count) => ({ querySelectorAll: () => Array(count).fill({}) }))
            ).map(({ block, part }) => [block.type, block.vue || '', part])"""
        )
        self.assertEqual(
            found,
            [["ligue1", "", "foot"], ["ligue1", "classement", "foot"], ["liens", "", "f1"], ["mma", "", "accueil"]],
        )

    def test_a_tab_takes_its_headlines_then_its_latest_articles_once(self) -> None:
        def story(link: str, part: str, when: str) -> dict[str, str]:
            return {"titre": link, "lien": f"https://sport.test/{link}#rss", "partie": part, "quand": when}

        headlines = [story("un", "foot", "2026-12-22"), story("deux", "f1", "2026-12-23")]
        theme = {
            "parties": [{"id": "accueil"}, {"id": "foot"}],
            "blocs": [
                {"type": "liens", "titre": "À la une", "partie": "accueil", "items": headlines},
                {
                    "type": "liens",
                    "titre": "À lire",
                    "partie": "foot",
                    "items": [
                        story("trois", "foot", "2026-12-20"),
                        story("un", "foot", "2026-12-22"),
                        story("quatre", "foot", "2026-12-21"),
                    ],
                },
                {"type": "liens", "titre": "Paris du soir", "partie": "accueil", "items": [story("cote", "", "")]},
            ],
        }
        found = _run(f"['accueil', 'foot'].map((part) => sportArticles({json.dumps(theme)}, part).map((a) => a.titre))")
        self.assertEqual(found, [["un", "deux"], ["un", "quatre", "trois"]])

    def test_every_halo_exists(self) -> None:
        halos = (ROOT / "src/js/core/02b-card.js").read_text(encoding="utf-8")
        for name in set(_run("[...Object.values(SPORT_HALOS), SPORT_BETS_HALO, SPORT_NEWS_HALO, SPORT_RESULTS_HALO]")):
            self.assertRegex(halos, rf"\n  {re.escape(name)}: \{{ main:")

    def test_the_views_share_a_height_on_wide_screens_only(self) -> None:
        # on a phone the matchday is longer: the standings ended on a large gap
        css = (ROOT / "src/css/blocks/02c-sport-overview.css").read_text(encoding="utf-8")
        self.assertIn("\n  :root body.rk .so-even ", css)  # indented: inside the media query of wide screens
        self.assertNotIn("\n:root body.rk .so-even ", css)
        opening = css.rindex("@media", 0, css.index(".so-even "))
        self.assertTrue(css.startswith("@media (min-width: 861px)", opening))

    def test_the_photos_beside_ligue_1_take_the_height_it_leaves(self) -> None:
        # seven articles stretched the row: « gros vide ici » under the standings
        css = (ROOT / "src/css/blocks/02c-sport-overview.css").read_text(encoding="utf-8")
        rule = css.split("  :root body.rk .so-col > .so-wall.so-following {", 1)[1].split("}", 1)[0]
        self.assertIn("contain: size", rule)


if __name__ == "__main__":
    unittest.main()
