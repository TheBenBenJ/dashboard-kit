#!/usr/bin/env python3
"""Sport events take the TV programme row, its two sides joined by a dash.

Checks `src/js/blocks/02b-sport-events.js` in node with a tiny DOM stand-in and that the Ligue 1, Bleus and MMA
renderers use it instead of their own rows. The posters and the cards of each sport: `tests/test_sport_posters.py`.
Offline: reads the sources only.

python3 -I tests/test_sport_event_rows.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVENTS_JS = ROOT / "src" / "js" / "blocks" / "02b-sport-events.js"
SPORTS_JS = ROOT / "src" / "js" / "blocks" / "02-home-sports.js"
BETS_JS = ROOT / "src" / "js" / "blocks" / "01d-bank-tables-bets.js"
SPORTS_CSS = ROOT / "src" / "css" / "blocks" / "02-sports.css"

DOM_STUB = """
const made = [];
function node(tag, cls, text) {
  const n = { tag, className: cls || '', textContent: text || '', children: [], style: { background: '' }, attrs: {},
    nodeType: 1,
    append(...kids) { this.children.push(...kids); },
    appendChild(c) { this.children.push(c); return c; },
    replaceChildren(...kids) { this.children = kids; },
    setAttribute(k, v) { this.attrs[k] = v; } };
  made.push(n); return n;
}
const el = (tag, cls, text) => node(tag, cls, text);
const document = { createTextNode: (t) => ({ nodeType: 3, textContent: t }) };
const createIcon = (name) => node('svg', 'ico ' + name);
const rkLogo = (domain, name) => node('span', 'rk-marque', domain);
const rkImg = (domain) => node('img', '', domain);
const tvChannelBadge = (name) => name.slice(0, 3).toUpperCase();
const tvChannelTint = () => '#000';
const rkRenderCrest = (badge, name, url) => { badge.crest = url || null; };
const rkFormatNbsp = (t) => t;
const rkListRow = (o) => { const row = node('li', 'rk-li ' + o.className); row.options = o; return row; };
"""


@unittest.skipUnless(shutil.which("node"), "node is needed")
class SportEventsModuleTest(unittest.TestCase):
    """The row, run in node."""

    source = EVENTS_JS.read_text(encoding="utf-8")

    def _run(self, code: str) -> object:
        script = DOM_STUB + self.source + code
        output = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
        return json.loads(output)

    def test_a_match_row(self) -> None:
        result = self._run(
            "const row = sportEventRow({ sides: [{ name: 'Lille', logo: 'l.png' }, { name: 'Auxerre' }],"
            " home: 'Lille', away: 'Auxerre', subtitle: 'Ton club',"
            " chips: [null, node('em', 'chaine', 'Ligue 1+ 2')], right: '17 h 15', className: 'vedette' });"
            "const o = row.options; const time = row.children[row.children.length - 1];"
            "console.log(JSON.stringify({ cls: o.className, pic: o.picture.className,"
            " crests: o.picture.children.map((c) => c.crest),"
            " title: o.title.children.map((c) => [c.className, c.textContent || c.children.map((k) => k.textContent)]),"
            " chips: o.trailing.map((c) => c.textContent),"
            " time: [time.tag, time.className, time.children[0].textContent] }));"
        )
        self.assertEqual(result["cls"], "tv-li sp-ev vedette")
        self.assertEqual(result["pic"], "tv-vis")
        self.assertEqual(result["crests"], ["l.png", None])
        # one box per side, so that a long match wraps between the clubs, not inside a name
        self.assertEqual(result["title"], [["sp-camp", ["Lille", "–"]], ["sp-camp", "Auxerre"]])
        self.assertEqual(result["chips"], ["Ligue 1+ 2"])
        self.assertEqual(result["time"], ["time", "tv-h", "17 h 15"])

    def test_the_loser_of_a_result_is_faded(self) -> None:
        result = self._run(
            "const row = sportEventRow({ sides: [{ name: 'Gane' }, { name: 'Hokit', faded: true }], home: 'Gane',"
            " away: 'Hokit', right: 'KO' });"
            "console.log(JSON.stringify(row.options.picture.children.map((c) => c.className)));"
        )
        self.assertEqual(result, ["blason", "blason battu"])

    def test_a_row_without_time_and_a_row_that_opens(self) -> None:
        result = self._run(
            "const row = sportEventRow({ title: 'Pari', onOpen: () => {} });"
            "console.log(JSON.stringify([row.children.length, typeof row.options.onOpen]));"
        )
        self.assertEqual(result, [0, "function"])

    def test_a_row_without_two_sides_keeps_its_picture_and_title(self) -> None:
        result = self._run(
            "const flag = node('span', 'sp-drap');"
            "const row = sportEventRow({ picture: flag, title: 'GP du Brésil', right: '18 h' });"
            "console.log(JSON.stringify([row.options.picture.className, row.options.logo,"
            " row.options.title.textContent, row.options.trailing]));"
        )
        self.assertEqual(result, ["sp-drap", True, "GP du Brésil", None])


class SportRenderersUseTheRowTest(unittest.TestCase):
    """The Ligue 1, Bleus and MMA renderers build their rows with the shared helper."""

    sports = SPORTS_JS.read_text(encoding="utf-8")

    def _function(self, name: str) -> str:
        match = re.search(rf"^function {name}\(.*?^}}\n", self.sports, re.S | re.M)
        if not match:
            raise AssertionError(f"no function {name}")
        return match.group(0)

    def test_rows(self) -> None:
        for name in (
            "sportRenderLigue1Match",
            "sportRenderFight",
            "sportBleusUpcomingRow",
            "sportBleusResultRow",
            "sportFightResult",
        ):
            with self.subTest(renderer=name):
                self.assertIn("sportEventRow(", self._function(name))

    def test_bets_use_the_row(self) -> None:
        body = re.search(r"^function renderBetRow\(.*?^}\n", BETS_JS.read_text(encoding="utf-8"), re.S | re.M)
        self.assertIsNotNone(body)
        self.assertIn("sportEventRow(", body.group(0))

    def test_a_long_match_wraps_between_the_clubs(self) -> None:
        # « faut corriger »: « Olympiqu… » on a phone
        css = SPORTS_CSS.read_text(encoding="utf-8")
        self.assertRegex(css, r"body\.rk \.tv-li\.sp-ev > \.rk-li-tx > b \{\s*white-space: normal;")
        self.assertRegex(css, r"b > \.sp-camp \{\s*display: inline-block;")


if __name__ == "__main__":
    unittest.main()
