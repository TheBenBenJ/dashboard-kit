#!/usr/bin/env python3
"""The TV guide has its own part of Sport, by evening and by sport, and nothing of it stays elsewhere.

Checks the block built by `build_pipeline/sports.py`, the evenings of `core/tv_evenings.py`, the list without a
scrolling box, and that a bet's link opens the part of its programme. Offline.

python3 -I tests/test_tv_tab.py
"""

from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
for folder in (ROOT, ROOT / "tests"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import test_brief_data_baseline as _baseline  # noqa: E402, F401  (isolated DASHBOARD_DATA before any build import)

from build_pipeline import sports  # noqa: E402
from core.tv_evenings import group_by_evening, is_night  # noqa: E402

JS = ROOT / "src" / "js"
TV_JS = (JS / "blocks" / "01b-tv-papers.js").read_text(encoding="utf-8")
HOME_JS = (JS / "blocks" / "02-home-sports.js").read_text(encoding="utf-8")
MENU_JS = (JS / "core" / "04-ranketta.js").read_text(encoding="utf-8")
TODAY = datetime.date.today()


def _guide(*days: datetime.date) -> dict:
    """Web data whose TV guide lists one match on each day."""
    item = {"sport": "Football", "titre": "Lens / Lille", "heure": "21:00", "chaine": "DAZN"}
    return {"tv": {"releve_a": "2026-12-19T07:30", "jours": [{"date": str(d), "items": [dict(item)]} for d in days]}}


class EveningsTest(unittest.TestCase):
    """What starts after midnight belongs to the evening before."""

    def test_the_night_joins_the_evening_before(self) -> None:
        def day(date: str, *hours: str) -> dict:
            return {"date": date, "items": [{"heure": hour} for hour in hours]}

        days = [
            day("2026-12-19", "02:00", "21:00"),
            day("2026-12-20", "00:00", "07:59", "08:00"),
            day("2026-12-18", "20:00"),
        ]
        found = group_by_evening(days, datetime.date(2026, 12, 19))
        self.assertEqual(
            [(date.day, [(item["heure"], item.get("date")) for item in items]) for date, items in found],
            [
                (18, [("02:00", "2026-12-19")]),
                (19, [("21:00", None), ("00:00", "2026-12-20"), ("07:59", "2026-12-20")]),
                (20, [("08:00", None)]),
            ],
        )

    def test_night_hours(self) -> None:
        self.assertEqual([is_night(h) for h in ("21:59", "22:00", "00:00", "07:59", "08:00")], [0, 1, 1, 1, 0])


class TvPartTest(unittest.TestCase):
    """The block and its part of Sport."""

    def _sport(self, web_data: dict) -> dict:
        foot: dict = {"id": "foot", "blocs": []}
        with (
            mock.patch.object(sports, "WEB_DATA", web_data),
            mock.patch.object(sports, "DAY_DATA", {"date": str(TODAY)}),
            mock.patch.object(sports, "apply_logos"),
        ):
            sports.attach_tv_schedule(foot)
        sports.assign_sport_parts(foot)
        return foot

    def test_the_part_holds_the_guide_alone(self) -> None:
        foot = self._sport(_guide(TODAY, TODAY + datetime.timedelta(days=1)))
        self.assertEqual([(b["sport"], b["partie"]) for b in foot["blocs"]], [("", "tv"), ("Football", "foot")])
        self.assertEqual(foot["parties"][-1], {"id": "tv", "titre": "Télé"})
        self.assertEqual([day["libelle"] for day in foot["blocs"][0]["jours"]], ["Aujourd'hui", "Demain"])

    def test_the_night_in_progress_comes_first(self) -> None:
        guide = _guide(TODAY)
        guide["tv"]["jours"][0]["items"].append({"sport": "Basket-ball", "titre": "A / B", "heure": "02:00"})
        days = self._sport(guide)["blocs"][0]["jours"]
        self.assertEqual([day["libelle"] for day in days], ["Cette nuit", "Aujourd'hui"])
        self.assertEqual(days[0]["items"][0]["date"], str(TODAY))

    def test_the_football_part_shows_football_only(self) -> None:
        guide = _guide(TODAY)
        tennis = {"sport": "Tennis", "titre": "A / B", "heure": "20:00"}
        guide["tv"]["jours"][0]["items"].append(tennis)
        whole, football = self._sport(guide)["blocs"]
        self.assertIn(tennis, whole["jours"][0]["items"])
        self.assertEqual({item["sport"] for day in football["jours"] for item in day["items"]}, {"Football"})
        self.assertEqual(football["titre"], "Programme TV")
        # long: it comes after the bets and the readings of the part
        bets = {"type": "liens", "titre": "Paris du soir"}
        self.assertEqual(sports.order_sport_blocks([football, bets, whole]), [whole, bets, football])
        guide["tv"]["jours"][0]["items"] = [tennis]
        self.assertEqual([block["partie"] for block in self._sport(guide)["blocs"]], ["tv"])

    def test_no_part_without_a_listing_to_come(self) -> None:
        foot = self._sport(_guide(TODAY - datetime.timedelta(days=1)))
        self.assertEqual([foot["blocs"], "tv" in [part["id"] for part in foot["parties"]]], [[], False])


class TvScreenTest(unittest.TestCase):
    """The page side."""

    def test_the_menu_has_no_tab_of_its_own(self) -> None:
        self.assertIn("ids: ['accueil', 'a-traiter', 'foot', 'actu']", MENU_JS)
        self.assertNotIn("'tv'", MENU_JS)

    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_airing_across_midnight_and_groups_by_sport(self) -> None:
        functions = "".join(
            re.search(rf"^function {name}\(.*?^}}\n", TV_JS, re.S | re.M).group(0)
            for name in ("tvItemDate", "tvAiring", "tvSportGroups")
        )
        order = re.search(r"^const TV_SPORT_ORDER = .*?;\n", TV_JS, re.S | re.M).group(0)
        script = (
            order
            + functions
            + """
            const day = { date: '2026-12-19' };
            const state = (item, today, nowHm) => {
              const at = tvAiring(day, item, { today, nowHm });
              return Object.keys(at).filter((key) => at[key]).join();
            };
            const late = { heure: '23:00', fin: '01:30' };
            const night = { heure: '02:00', fin: '04:30', date: '2026-12-20' };
            const groups = tvSportGroups([
              { sport: 'Judo', n: 1 }, { sport: 'Basket', n: 2 }, { sport: 'Biathlon', n: 3 },
              { sport: 'Basket-ball', n: 4 }, { sport: 'Football', n: 5 },
            ]);
            console.log(JSON.stringify([
              [
                state(late, '2026-12-19', '22:00'), state(late, '2026-12-20', '01:00'),
                state(late, '2026-12-20', '01:30'), state(night, '2026-12-19', '23:00'),
                state(night, '2026-12-20', '03:00'), state(night, '2026-12-20', '04:30'),
              ],
              groups.map((group) => [group.sport, group.items.map((item) => item.n)]),
            ]));"""
        )
        output = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
        self.assertEqual(
            json.loads(output),
            [
                ["coming", "live", "past", "coming", "live", "past"],
                [["Football", [5]], ["Basket-ball", [2, 4]], ["Biathlon", [3]], ["Judo", [1]]],
            ],
        )

    def test_home_draws_no_tv_tile(self) -> None:
        self.assertNotIn("=== 'tv'", HOME_JS)

    def test_the_list_never_scrolls_on_its_own(self) -> None:
        css = (ROOT / "src" / "css" / "blocks" / "02-sports.css").read_text(encoding="utf-8")
        render = re.search(r"^function renderTvBlock\(.*?^}\n", TV_JS, re.S | re.M).group(0)
        self.assertNotIn("maxHeight", render)
        self.assertNotIn("tv-defile", render + css)
        # a single-column grid, not CSS columns (WebKit drew the first column only) nor cramped multi-column cards
        self.assertRegex(css, r"\.tv-jour:not\(\.replie\) ul \{\s*display: grid;")
        grid = re.search(r"\.tv-jour:not\(\.replie\) ul \{([^}]*)\}", css)
        self.assertIsNotNone(grid)
        self.assertIn("grid-template-columns: minmax(0, 1fr);", grid.group(1))
        self.assertNotIn("repeat(auto-fill", grid.group(1))

    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_a_link_opens_the_part_of_its_row(self) -> None:
        functions = "".join(
            re.search(rf"^function {name}\(.*?^}}\n", TV_JS, re.S | re.M).group(0)
            for name in ("isBetsBlock", "tvSetFolded", "navigateToItem")
        )
        script = (
            "const HIGHLIGHT_MS = 0; const calls = [];"
            "const classes = { add() {}, remove() {}, toggle(name, on) { calls.push((on ? '+' : '-') + name); } };"
            "const firstElementChild = { setAttribute() {} };"
            "const row = { scrollIntoView() { calls.push('scroll'); }, classList: classes,"
            " closest: (selector) => /^.tv-(jour|bloc).replie$/.test(selector) &&"
            " { classList: classes, firstElementChild } };"
            "const document = { getElementById: (id) => { calls.push(id); return row; } };"
            "const rkScrollToSection = (index, part) => calls.push([index, part || null]);"
            "const setTimeout = () => {};"
            "const window = { BRIEF_COURANT: { themes: [{ id: 'accueil' }, { blocs: [{ type: 'liens',"
            " titre: 'Paris du soir', partie: 'accueil foot' }] }, { blocs: [{ type: 'tv', partie: 'tv' }] }] } };"
            + functions
            + "navigateToItem('tv-1-0', (block) => block.type === 'tv'); navigateToItem('pari-0', isBetsBlock);"
            "console.log(JSON.stringify(calls));"
        )
        output = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
        self.assertEqual(
            json.loads(output),
            [
                *([2, "tv"], "tv-1-0", "-replie", "-replie", "scroll"),
                *([1, "accueil foot"], "pari-0", "-replie", "-replie", "scroll"),
            ],
        )

    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_a_sport_folds_in_every_evening_and_is_remembered(self) -> None:
        functions = "".join(
            re.search(rf"^function {name}\(.*?^}}\n", TV_JS, re.S | re.M).group(0)
            for name in ("tvSetFolded", "tvFoldChoices", "tvIsSportFolded", "tvFoldSport")
        )
        script = (
            "const TV_FOLD_KEY = 'k'; const TV_OPEN_SPORT = 'Football'; const store = {};"
            "const readStorage = (key) => store[key] ?? null;"
            "const writeLocalStorage = (key, value) => { store[key] = value; };"
            "const box = (sport) => ({ dataset: { sport }, folded: false, expanded: null,"
            " classList: { toggle(name, on) { this.box.folded = on; } },"
            " firstElementChild: { setAttribute(name, value) { this.box.expanded = value; } } });"
            "const boxes = ['Football', 'Basket-ball', 'Football'].map(box);"
            "boxes.forEach((b) => { b.classList.box = b; b.firstElementChild.box = b; });"
            "const card = { querySelectorAll: () => boxes };"
            + functions
            + "const out = []; const states = () => ['Football', 'Basket-ball', 'Judo'].map(tvIsSportFolded);"
            "const note = () => out.push([boxes.map((b) => b.folded), states()]);"
            "note(); tvFoldSport(card, 'Football', true); tvFoldSport(card, 'Basket-ball', false); note();"
            "out.push(boxes[0].expanded); store.k = '{broken'; out.push(states());"
            "console.log(JSON.stringify(out));"
        )
        output = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
        self.assertEqual(
            json.loads(output),
            [
                [[False, False, False], [False, True, True]],  # no choice yet: football alone is open
                [[True, False, True], [True, False, True]],
                "false",
                [False, True, True],
            ],
        )


if __name__ == "__main__":
    unittest.main()
