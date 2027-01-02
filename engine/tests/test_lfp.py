#!/usr/bin/env python3
"""Characterization test of the Ligue 1 helpers (core/lfp.py): team-name keys, match normalization, standings.

The LFP API is replaced by canned answers: no network. The behaviour below was frozen before the module's readability
refactoring and must not change (only the Python names may).

python3 -I tests/test_lfp.py
"""

from __future__ import annotations

import datetime
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import dates_fr, lfp  # noqa: E402


def club_data(club_id: str, display: str, score: int | None = None, official: str | None = None) -> dict[str, Any]:
    """One LFP club entry of a match side."""
    return {
        "clubId": club_id,
        "score": score,
        "clubIdentity": {
            "displayName": display,
            "name": display,
            "officialName": official or display,
            "assets": {"logo": {"small": f"logo-{club_id}"}},
        },
    }


def played(
    day: str,
    home: dict[str, Any],
    away: dict[str, Any],
    home_score: int | None,
    away_score: int | None,
    period: str = "fullTime",
) -> dict[str, Any]:
    """One finished LFP match with its scores and period."""
    return {
        "matchId": f"{home['clubId']}-{away['clubId']}-{day}",
        "date": f"2026-11-{day}T19:45:00Z",
        "period": period,
        "home": {**home, "score": home_score},
        "away": {**away, "score": away_score},
        "gameWeekNumber": 1,
    }


RENNES = club_data("rn", "Rennes", official="Stade Rennais FC")
PSG = club_data("psg", "Paris SG", official="Paris Saint-Germain")
LENS = club_data("rcl", "Lens")


class TeamKeyTests(unittest.TestCase):
    """Team-name keys: generic words, accents, aliases and longest word."""

    def test_generic_words_and_accents_are_dropped_and_aliases_applied(self) -> None:
        self.assertEqual(lfp.name_words("Stade Rennais FC"), ["rennes"])
        self.assertEqual(lfp.name_words("Paris-SG"), ["psg"])
        self.assertEqual(lfp.name_words("Paris Saint-Germain"), ["psg"])
        self.assertEqual(lfp.name_words("Paris FC"), ["parisfc"])
        self.assertEqual(lfp.name_words("Le Havre"), ["havre"])
        self.assertEqual(lfp.name_words("Brestois"), ["brest"])
        self.assertEqual(lfp.name_words(None), [])

    def test_keys_are_the_name_and_its_longest_word(self) -> None:
        self.assertEqual(lfp.team_keys("Olympique de Marseille"), ["marseille", "marseille"])
        self.assertEqual(lfp.team_keys("Saint-Étienne"), ["saint etienne", "etienne"])
        self.assertEqual(lfp.team_keys("FC"), [])
        self.assertEqual(lfp.team_key("Saint-Étienne"), "etienne")
        self.assertEqual(lfp.team_key(""), "")

    def test_a_name_designates_a_club_through_any_of_its_names(self) -> None:
        club = lfp.club_summary(RENNES)
        self.assertTrue(lfp.is_same_team("Stade Rennais", club))
        self.assertTrue(lfp.is_same_team("Rennais", club))
        self.assertFalse(lfp.is_same_team("Lens", club))
        self.assertFalse(lfp.is_same_team("", club))
        self.assertTrue(lfp.is_same_team("Rennes", {"nom": "Rennes"}))


class ClubTests(unittest.TestCase):
    """Club summaries."""

    def test_a_club_is_summarized(self) -> None:
        club = lfp.club_summary({**PSG, "score": 3})
        self.assertEqual(
            (club["nom"], club["court"], club["logo"], club["score"]), ("Paris SG", "Paris-SG", "logo-psg", 3)
        )
        self.assertEqual(sorted(club["noms"]), ["Paris SG", "Paris Saint-Germain"])

    def test_an_empty_club_has_no_name(self) -> None:
        self.assertEqual(lfp.club_summary({}), {"nom": None, "court": "", "noms": [], "logo": None, "score": None})


class TimeTests(unittest.TestCase):
    """Instants shown in Paris time and French texts."""

    def test_instants_are_parsed_and_shown_in_paris(self) -> None:
        self.assertEqual(
            lfp.parse_instant("2026-11-24T19:45:00Z"), datetime.datetime(2026, 11, 24, 19, 45, tzinfo=datetime.UTC)
        )
        self.assertEqual(lfp.to_paris_time("2026-11-24T19:45:00Z").strftime("%H:%M"), "20:45")
        self.assertEqual(lfp.to_paris_time("2026-07-24T19:45:00Z").strftime("%H:%M"), "21:45")

    def test_french_texts(self) -> None:
        """French date and hour texts use non-breaking spaces and drop zero minutes."""
        with mock.patch.object(dates_fr, "paris_today", return_value=datetime.date(2026, 11, 24)):
            self.assertEqual(lfp.french_when("2026-11-24T19:45:00Z"), "Mar.\u00a024\u00a0nov., 20\u00a0h\u00a045")
            self.assertEqual(lfp.french_hour("17:15"), "17\u00a0h\u00a015")
            self.assertEqual(lfp.french_hour("17:00"), "17\u00a0h")
            self.assertEqual(lfp.short_date(datetime.date(2026, 11, 1)), "dim.\u00a01er\u00a0nov.")


class MatchTests(unittest.TestCase):
    """Match normalization and the matches around the current game week."""

    def test_a_match_is_normalized(self) -> None:
        raw = played("22", RENNES, PSG, 2, 1)
        raw.update(
            matchTime=90, isLive=False, broadcasters={"local": [{"name": {"fr-FR": "Ligue 1+"}}, {"code": "DAZN"}, {}]}
        )
        match = lfp.normalize_match(raw)
        self.assertEqual(
            {
                k: match[k]
                for k in ("id", "journee", "debut", "date", "heure", "etat", "en_direct", "minute", "chaines")
            },
            {
                "id": "rn-psg-22",
                "journee": 1,
                "debut": "2026-11-22T19:45:00Z",
                "date": "2026-11-22",
                "heure": "20:45",
                "etat": "fullTime",
                "en_direct": False,
                "minute": 90,
                "chaines": ["Ligue 1+", "DAZN"],
            },
        )
        self.assertEqual((match["domicile"]["court"], match["exterieur"]["court"]), ("Stade Rennais FC", "Paris-SG"))

    def test_the_matches_around_the_current_game_week(self) -> None:
        calendar = {
            "gameWeeks": {
                "1": {"endDate": "2026-11-02T00:00"},
                "2": {"endDate": "2026-11-10T00:00"},
                "3": {"displayEndDate": "2026-11-20T00:00", "endDate": "2026-11-01T00:00"},
                "4": {"endDate": "2026-11-30T00:00"},
            }
        }
        weeks = {
            2: [played("08", RENNES, LENS, 1, 0)],
            3: [played("18", PSG, RENNES, 0, 0), {"matchId": "nodate"}],
            4: [played("28", LENS, PSG, None, None, period="preMatch")],
        }

        def fetch(path: str, timeout: float = 15) -> Any:
            if path == "/championship-calendar/1":
                return calendar
            week = int(path.rsplit("/", 1)[1])
            return {"matches": weeks.get(week, [])}

        now = datetime.datetime(2026, 11, 12, 12, 0, tzinfo=datetime.UTC)
        with mock.patch.object(lfp, "fetch_json", fetch):
            matches, current = lfp.matches_around(before=1, after=1, now=now)
        self.assertEqual(current, 3)
        self.assertEqual([m["date"] for m in matches], ["2026-11-08", "2026-11-18", "2026-11-28"])


class StandingsTests(unittest.TestCase):
    """Standings recomputed from finished matches, missing weeks fetched, last five results."""

    def test_the_table_is_recomputed_from_finished_matches(self) -> None:
        weeks = {
            1: [played("01", RENNES, PSG, 2, 1), played("02", LENS, RENNES, 0, 0, period="preMatch")],
            2: [played("08", PSG, LENS, 3, 0), played("09", RENNES, LENS, 1, 1)],
        }
        table = lfp.standings(2, raw_weeks=weeks)
        self.assertEqual([row["club"]["court"] for row in table], ["Stade Rennais FC", "Paris-SG", "Lens"])
        rennes = table[0]
        self.assertEqual(
            {k: v for k, v in rennes.items() if k != "club"},
            {
                "rang": 1,
                "points": 4,
                "joues": 2,
                "diff": 1,
                "buts": 3,
                "encaisses": 2,
                "v": 1,
                "n": 1,
                "d": 0,
                "forme": ["V", "N"],
            },
        )
        self.assertEqual([row["rang"] for row in table], [1, 2, 3])
        self.assertEqual(table[1]["points"], 3)
        self.assertEqual(table[2]["forme"], ["D", "N"])

    def test_a_missing_week_is_fetched(self) -> None:
        asked = []

        def fetch(path: str, timeout: float = 15) -> dict[str, Any]:
            asked.append(path)
            return {"matches": [played("01", RENNES, PSG, 1, 0)]}

        with mock.patch.object(lfp, "fetch_json", fetch):
            table = lfp.standings(1)
        self.assertEqual(asked, ["/championship-matches/championship/1/game-week/1"])
        self.assertEqual(table[0]["club"]["court"], "Stade Rennais FC")

    def test_the_form_keeps_the_last_five_results(self) -> None:
        weeks = {n: [played(f"{n:02d}", RENNES, LENS, 1, 0)] for n in range(1, 8)}
        self.assertEqual(lfp.standings(7, raw_weeks=weeks)[0]["forme"], ["V"] * 5)


class NationalTeamTests(unittest.TestCase):
    """Names of the national team."""

    def test_the_french_name_and_the_other_forms(self) -> None:
        self.assertEqual(lfp.national_team_names("Wales"), ["Pays de Galles"])
        self.assertEqual(lfp.national_team_names("Netherlands"), ["Pays-Bas", "Hollande", "Holland"])
        self.assertEqual(lfp.national_team_names("Atlantis"), [])
        self.assertEqual(lfp.national_team_names(None), [])


if __name__ == "__main__":
    unittest.main()
