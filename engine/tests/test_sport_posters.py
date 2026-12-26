#!/usr/bin/env python3
"""The events and cards of Sport (`02b1-sport-posters.js`, `02b2-sport-cards.js`).

The pure parts run in node: which result is still news, when a season is over, and what an event is called.

python3 -I tests/test_sport_posters.py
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
BLOCKS = ROOT / "src" / "js" / "blocks"
POSTERS_JS = (BLOCKS / "02b1-sport-posters.js").read_text(encoding="utf-8")
CARDS_JS = (BLOCKS / "02b2-sport-cards.js").read_text(encoding="utf-8")
WALL_JS = (BLOCKS / "02b3-sport-wall.js").read_text(encoding="utf-8")
HOME_JS = (BLOCKS / "02-home-sports.js").read_text(encoding="utf-8")
STUBS = """
const SPORT_ISO_DATE_LENGTH = 10, AGENDA_DAY_MS = 864e5, AGENDA_NOON_ISO_SUFFIX = 'T12:00:00';
const RK_DAYS_SHORT = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'];
const EVENING_START = '18:00';
const rkShortDate = (value, form) =>
  form === 'heure' ? Number(value.slice(-5, -3)) + ' h' : 'jeu. ' + value.slice(8, 10) + ' mars';
"""


def _function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _run(expression: str) -> Any:
    """The value of a JavaScript expression that sees both modules."""
    helpers = "".join(_function(HOME_JS, name) for name in ("sportShortMethod", "sportFightSubtitle"))
    code = STUBS + helpers + POSTERS_JS + CARDS_JS + WALL_JS + f"\nconsole.log(JSON.stringify({expression}));"
    done = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, check=True, timeout=20)
    return json.loads(done.stdout)


def _match(home: str, away: str, day: str, **more: Any) -> dict[str, Any]:
    """A finished match in the wire shape."""
    return {"domicile": home, "exterieur": away, "quand": f"{day}T21:00", "score": [2, 1], "etat": "fini", **more}


def _fight(winner: str, loser: str, day: str, **more: Any) -> dict[str, Any]:
    """A bout result in the wire shape."""
    return {"combattants": [{"nom": winner}, {"nom": loser}], "quand": f"{day}T21:00", "gagnant": winner, **more}


@unittest.skipUnless(shutil.which("node"), "node is needed")
class RecentResultTest(unittest.TestCase):
    """The result Général shows as a tile."""

    race = {
        "type": "f1",
        "dernier": {
            "nom": "Grand Prix du Test",
            "quand": "2026-12-20T14:00",
            "podium": [{"nom": "Ana Un", "court": "Un"}],
        },
    }
    fights = {"type": "mma", "resultats": [_fight("Un", "Deux", "2026-12-21", methode="KO")]}

    def _result(self, *blocks: dict[str, Any], today: str = "2026-12-22") -> Any:
        """The result of the tile, null without one."""
        return _run(f"sportRecentResult({json.dumps(blocks)}, '{today}')")

    def test_the_followed_club_goes_before_a_fresher_result(self) -> None:
        league = {
            "type": "ligue1",
            "matchs": [_match("Lens", "Lille", "2026-12-21"), _match("Rennes", "Lyon", "2026-12-19", suivi=True)],
        }
        found = self._result(league, self.fights, self.race)
        self.assertEqual((found["home"], found["right"], found["tone"]), ("Rennes", "2 – 1", "foot"))

    def test_without_the_club_the_latest_result_stands(self) -> None:
        found = self._result(self.race, self.fights)
        self.assertEqual((found["title"], found["right"]), ("Un bat Deux", "KO"))
        self.assertEqual(self._result(self.race)["right"], "Un")

    def test_a_result_older_than_three_days_is_gone(self) -> None:
        self.assertIsNone(self._result(self.race, self.fights, today="2026-12-25"))
        self.assertIsNotNone(self._result(self.fights, today="2026-12-24"))

    def test_another_match_of_ligue_1_is_no_news(self) -> None:
        self.assertIsNone(self._result({"type": "ligue1", "matchs": [_match("Lens", "Lille", "2026-12-21")]}))

    def test_the_figure_gives_the_result_the_matchday_no_longer_has(self) -> None:
        figure = {
            "libelle": "Dernier match",
            "valeur": "3 - 0",
            "note": "Rennes - Monaco, Ligue 1",
            "date": "2026-12-20",
        }
        found = self._result({"type": "kpis", "items": [figure]})
        self.assertEqual((found["home"], found["away"], found["right"]), ("Rennes", "Monaco", "3 – 0"))
        undated = {key: value for key, value in figure.items() if key != "date"}
        self.assertIsNone(self._result({"type": "kpis", "items": [undated]}))


@unittest.skipUnless(shutil.which("node"), "node is needed")
class SeasonTest(unittest.TestCase):
    """The tile of Formula 1: a countdown, or the champion between two seasons."""

    def _is_over(self, **block: Any) -> bool:
        """Whether the season counts as run on the day of the test."""
        season = {"manches": 23, "classement": {"manche": 23, "pilotes": [{"nom": "Ana Un"}]}, **block}
        return bool(_run(f"sportSeasonIsOver({json.dumps(season)}, '2026-12-24')"))

    def test_the_champion_stands_between_two_seasons(self) -> None:
        self.assertTrue(self._is_over())
        self.assertTrue(self._is_over(prochain={"quand": "2027-03-14T05:00"}))

    def test_a_race_to_come_or_a_round_left_keeps_the_countdown(self) -> None:
        self.assertFalse(self._is_over(prochain={"quand": "2027-01-10T14:00"}))
        self.assertFalse(self._is_over(manches=24))
        self.assertFalse(self._is_over(classement=None))


@unittest.skipUnless(shutil.which("node"), "node is needed")
class PosterTextTest(unittest.TestCase):
    """What an event is called."""

    def test_the_place_of_a_race(self) -> None:
        names = ["Grand Prix du Qatar", "Grand Prix d'Abou Dabi", "Grand Prix des Pays-Bas", "Sprint"]
        self.assertEqual(_run(f"{json.dumps(names)}.map(sportRacePlace)"), ["Qatar", "Abou Dabi", "Pays-Bas", "Sprint"])

    def test_a_night_is_named_without_its_fighters(self) -> None:
        nights = [{"org": "PFL", "nom": "PFL Lyon : Un – Deux"}, {"org": "UFC", "nom": "Fight Night : A – B"}]
        self.assertEqual(_run(f"{json.dumps(nights)}.map(sportNightName)"), ["PFL Lyon", "UFC · Fight Night"])

    def test_the_form_stops_at_five_letters(self) -> None:
        form = [{"issue": letter} for letter in ("Victoire", "Nul", "Défaite", "Victoire", "Victoire", "Nul")]
        self.assertEqual(_run(f"sportPosterForm({json.dumps(form)})"), "Forme V N D V V")
        self.assertEqual(_run("sportPosterForm([])"), "")


class CardDrawingTest(unittest.TestCase):
    """No bar in the standings."""

    def test_the_standings_are_figures(self) -> None:
        body = _function(CARDS_JS, "sportStandingsCard")
        self.assertIn("' pts'", body)
        self.assertNotIn("style.width", body)


if __name__ == "__main__":
    unittest.main()
