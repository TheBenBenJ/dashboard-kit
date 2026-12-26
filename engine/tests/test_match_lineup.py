#!/usr/bin/env python3
"""The Rennes match card draws an eleven only when it is whole, and shows the club squad otherwise.

Covers the rules (`build/health/match_lineup.py`), the squad article as staderennais.com publishes it now, the rosters
read one by one, and the card drawn by the page. Offline.

python3 -I tests/test_match_lineup.py
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT / "tests"))

from page_owner import OWNER_JS  # noqa: E402

for folder in (ROOT, ROOT / "tests"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import test_brief_data_baseline as _baseline  # noqa: E402, F401  (isolated DASHBOARD_DATA before any build import)

from build.health import match_lineup, sports_betting  # noqa: E402
from collectors import lineups  # noqa: E402
from collectors.sports.lineups import press, seams  # noqa: E402

CARD_JS = (ROOT / "src" / "js" / "blocks" / "01g-program-match-magazine.js").read_text(encoding="utf-8")
ELEVEN = {"systeme": "4-3-3", "joueurs": [f"{n} Joueur" for n in range(1, 12)], "absents": ["Seidu (blessé)"]}
MATCH = {
    "id": "1",
    "ligue": "fra.coupe_de_france",
    "coup_envoi": "2026-12-20T14:45+01:00",
    "domicile": {"id": "12957", "nom": "Sablé FC"},
    "exterieur": {"id": "169", "nom": "Stade Rennais"},
}
BLOCKS = (
    ["Yohann Bopaka", "Nicolas Lemaître"],
    ["Przemysław Frankowski", "Charlie Cresswell", "Anthony Rouault", "Mahamadou Nagida", "Bryan Reynolds"],
    ["Valentin Rongier", "Djaoui Cissé", "Ludovic Blas", "Adrien Thomasson"],
    ["Mousa Al-Tamari", "Boulaye Dia", "Arnaud Nordin"],
)
SQUAD = {"joueurs": [n for b in BLOCKS for n in b], "lignes": list(BLOCKS), "publie": "19 décembre 2026", "lien": "x"}


def _squad_page(title: str, published: str, match_line: str = "") -> str:
    """A squad article with the markup of staderennais.com (an attribute before the class)."""
    box = '<div  data-component-id="front:text" class="text text--wysiwyg">\n      <p>{}</p>\n  </div>'
    listed = "<br><br>".join("<br>".join(f"<span>{name}\u00a0</span>" for name in block) for block in BLOCKS)
    page = f"<title>{title} | Stade Rennais F.C.</title><p>Publié le {published}</p>" + box.format(listed)
    return page + (box.format(match_line) if match_line else "")


class ElevenRulesTest(unittest.TestCase):
    """Which elevens can be drawn."""

    def test_an_eleven_needs_every_place(self) -> None:
        two_open = ["?", "?", *ELEVEN["joueurs"][2:]]
        cases: list[tuple[dict[str, Any] | None, bool]] = [
            (ELEVEN, True),
            ({**ELEVEN, "joueurs": ["?", *ELEVEN["joueurs"][1:]]}, True),
            ({**ELEVEN, "joueurs": two_open}, False),
            ({**ELEVEN, "joueurs": ELEVEN["joueurs"][:10]}, False),
            ({**ELEVEN, "systeme": "4-3"}, False),
            ({"absents": []}, False),
            (None, False),
        ]
        for side, expected in cases:
            with self.subTest(side=side):
                self.assertEqual(match_lineup.is_full_eleven(side), expected)

    def test_the_known_squad_vetoes_an_unchecked_rennes_eleven(self) -> None:
        entry = {"groupe": SQUAD, "probable": {"domicile": ELEVEN, "exterieur": ELEVEN, "controle_groupe": False}}
        kept = match_lineup.drawable_probable(entry, "exterieur")
        self.assertEqual([kept["domicile"], kept["exterieur"]], [ELEVEN, {"absents": ELEVEN["absents"]}])
        entry["probable"]["controle_groupe"] = True
        self.assertEqual(match_lineup.drawable_probable(entry, "exterieur")["exterieur"], ELEVEN)

    def test_the_squad_is_split_by_position_when_the_article_is(self) -> None:
        labels = [line["libelle"] for line in match_lineup.squad_lines(SQUAD)]
        self.assertEqual(labels, ["Gardiens", "Défenseurs", "Milieux", "Attaquants"])
        flat = match_lineup.squad_lines({"joueurs": ["A", "B"]})
        self.assertEqual(flat, [{"libelle": "Groupe", "joueurs": ["A", "B"]}])
        self.assertEqual(match_lineup.squad_lines(None), [])


class MatchCardTest(unittest.TestCase):
    """What `apply_lineups` puts on the match block."""

    def _card(self, store: dict[str, Any], compos: dict[str, Any] | None = None) -> dict[str, Any]:
        block = {"type": "match", "date": "2026-12-20", "domicile": "Sablé FC", "exterieur": "Stade Rennais"}
        theme = {"resume": "", "blocs": [{**block, **({"compos": compos} if compos else {})}]}
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "compos.json").write_text(json.dumps(store), encoding="utf-8")
            with (
                mock.patch.object(sports_betting, "store_path", side_effect=lambda name: Path(tmp) / name),
                mock.patch.dict(sports_betting.DAY_DATA, {"date": "2026-12-20", "tuiles": []}),
            ):
                sports_betting.apply_lineups(theme)
        return theme["blocs"][0].get("compos") or {}

    def test_the_squad_stands_in_for_a_missing_eleven(self) -> None:
        card = self._card({"match": MATCH, "groupe": SQUAD}, {"analyse": "Match piège.", "source": "calcul"})
        self.assertEqual(len(card["exterieur"]["groupe"]), 4)
        self.assertNotIn("joueurs", card["exterieur"])
        self.assertEqual(card["source"], "staderennais.com, publié le 19 décembre 2026")
        self.assertEqual(card["analyse"], "Match piège.")

    def test_an_eleven_replaces_the_squad(self) -> None:
        probable = {"exterieur": ELEVEN, "controle_groupe": True, "releve_a": "2026-12-20T10:00", "lien": "y"}
        card = self._card({"match": MATCH, "groupe": SQUAD, "probable": probable})
        self.assertEqual(card["exterieur"]["joueurs"], ELEVEN["joueurs"])
        self.assertNotIn("groupe", card["exterieur"])

    def test_an_incomplete_eleven_of_the_routine_is_removed(self) -> None:
        written = {"exterieur": {"systeme": "4-3-3", "joueurs": ["30 Samba"], "absents": ["Dia"]}}
        self.assertEqual(self._card({"match": MATCH}, written)["exterieur"], {"absents": ["Dia"]})


class SourcesTest(unittest.TestCase):
    """The squad article and the rosters."""

    def _squad(self, page: str) -> dict | None:
        def fetch(url: str) -> str:
            return '<a href="/actualites/coupe/le-groupe-pour-sable">' if "/coupe/" not in url else page

        with mock.patch.object(seams, "http_get", side_effect=fetch):
            return press.club_squad(MATCH, [])

    def test_the_squad_is_read_with_the_current_markup(self) -> None:
        squad = self._squad(_squad_page("Le groupe", "20 décembre 2026", "Dimanche 20 décembre 2026 – 14h45"))
        assert squad is not None
        self.assertEqual([squad["joueurs"], squad["lignes"]], [SQUAD["joueurs"], SQUAD["lignes"]])

    def test_without_the_match_date_the_title_and_the_day_decide(self) -> None:
        self.assertIsNotNone(self._squad(_squad_page("Sablé/SRFC : le groupe", "19 décembre 2026")))
        self.assertIsNone(self._squad(_squad_page("Sablé/SRFC : le groupe", "10 décembre 2026")))
        self.assertIsNone(self._squad(_squad_page("SRFC/Zagreb : le groupe", "19 décembre 2026")))

    def test_one_roster_down_keeps_the_other(self) -> None:
        def roster(league: str, team_id: str) -> list[dict[str, str]]:
            if team_id == "12957":
                raise OSError("down")
            return [{"complet": league}]

        state: dict[str, Any] = {}
        errors: list[str] = []
        with mock.patch.object(lineups, "fetch_roster", side_effect=roster):
            lineups._refresh_rosters(state, MATCH, lambda key, minutes: True, errors)
        self.assertEqual([list(state["effectifs"]), len(errors)], [["169"], 1])


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class PageTest(unittest.TestCase):
    """The card of the page, with the drawing helpers stubbed."""

    def _render(self, compos: dict[str, Any]) -> dict[str, Any] | None:
        start = CARD_JS.index("const LINEUP_MARGIN_PX")
        source = CARD_JS[start : CARD_JS.index("* Renders the list of deadlines")].rsplit("/**", 1)[0]
        sizes = "\n".join(re.findall(r"^const LINEUP_(?:WIDTH|HEIGHT)_PX.*$", CARD_JS, re.M))
        script = f"""
          {OWNER_JS}
          const node = (tag, cls, text) => ({{ tag, cls, text, childNodes: [],
            appendChild(child) {{ this.childNodes.push(child); }} }});
          const el = node;
          const svg = (tag, attrs) => Object.assign(node(tag, attrs.class), {{ attrs }});
          const document = {{ createTextNode: (text) => node('#', null, text) }};
          const safeUrl = (url) => url;
          {sizes}
          {source}
          lineupAppendPitch = () => {{}};
          lineupPlaceTeam = () => {{}};
          const card = renderLineupsBlock({{ domicile: 'A', exterieur: 'B', compos: {json.dumps(compos)} }});
          const all = (n) => [n, ...n.childNodes.flatMap(all)];
          const nodes = card ? all(card) : [];
          console.log(JSON.stringify(card && {{
            title: nodes.find((n) => n.tag === 'h4').text,
            box: (nodes.find((n) => n.cls === 'terrain') || {{ attrs: {{}} }}).attrs.viewBox || null,
            lines: nodes.filter((n) => n.cls === 'lib').map((n) => n.text),
          }}));"""
        run = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=False)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_no_pitch_without_an_eleven(self) -> None:
        squad = {"exterieur": {"groupe": match_lineup.squad_lines(SQUAD)}}
        self.assertEqual(
            self._render(squad),
            {"title": "Groupe de Rennes", "box": None, "lines": list(match_lineup.SQUAD_LINE_LABELS)},
        )

    def test_no_card_without_an_eleven_or_a_squad(self) -> None:
        """Without a line-up, the poster alone fills its frame."""
        reading = {"analyse": "Match piège.", "cles": ["Onze à venir."], "liens": [{"titre": "T", "lien": "x"}]}
        absentees = {"exterieur": {"absents": ["Dia"], "groupe": []}}
        for compos in (reading, absentees, {"exterieur": {}}):
            with self.subTest(compos=compos):
                self.assertIsNone(self._render(compos))

    def test_a_single_eleven_gets_its_half(self) -> None:
        team = {"joueurs": ELEVEN["joueurs"], "systeme": "4-3-3"}
        boxes = [
            (self._render(compos) or {})["box"]
            for compos in ({"domicile": team}, {"exterieur": team}, {"domicile": team, "exterieur": team})
        ]
        self.assertEqual(boxes, ["0 0 300 220", "0 220 300 220", "0 0 300 440"])


if __name__ == "__main__":
    unittest.main()
