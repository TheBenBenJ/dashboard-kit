#!/usr/bin/env python3
"""Characterization test of `collectors.sports.lineups.official.lfp_match_sheet`.

The LFP payload is a synthetic offline fixture: two eleven-man sides (4-4-2 and 3-5-2) with the Opta places a real sheet
gives, benches with unordered jersey numbers, a roster family name that overrides the LFP spelling, and the invalid
shapes (unusable formation, short starting eleven, formation that does not add up) that make the sheet unavailable. A
real 4-3-3 of Rennes (LFP places) against a synthetic Monaco 3-4-2-1 pins the meaning of each Opta place per formation:
in a 4-3-3 the 9 is the centre-forward and the 10 the right winger.

python3 -I tests/test_lineups_official_sheet.py
"""

from __future__ import annotations

import datetime
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors.sports.lineups import official  # noqa: E402

FROZEN_NOW = datetime.datetime(2026, 11, 24, 18, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=1)))

MATCH = {
    "id": "700101",
    "ligue": "fra.1",
    "domicile": {"id": "169", "nom": "Stade Rennais"},
    "exterieur": {"id": "167", "nom": "Olympique Lyonnais"},
}

SQUADS = {"169": [{"complet": "Jeremy Jacquet", "famille": "Jacquet", "numero": "3", "poste": "D"}]}


def starter(first: str, last: str, number: int, place: int, position: int, ultra: int) -> dict:
    """Build one LFP starter (formation place set)."""
    return {
        "playerIdentity": {"firstName": first, "lastName": last, "jerseyNumber": number},
        "formationPlace": place,
        "position": position,
        "realUltraPosition": ultra,
    }


def substitute(last: str, number: int | None, position: int | None) -> dict:
    """Build one LFP bench player (no formation place)."""
    return {
        "playerIdentity": {"firstName": "X", "lastName": last, "jerseyNumber": number},
        "position": position,
    }


def side(formation: str, starters: list[dict], bench: list[dict]) -> dict:
    """Build one LFP side payload with players keyed by arbitrary ids."""
    players = {str(i): p for i, p in enumerate(starters + bench)}
    return {"formation": formation, "players": players}


HOME_STARTERS = [
    starter("Brice", "Samba", 30, 1, 1, 10),
    starter("Lorenz", "Assignon", 24, 2, 2, 21),
    starter("Jeremy", "Jacquet", 3, 5, 2, 20),
    starter("Abdelhamid", "Ait Boudlal", 4, 6, 2, 20),
    starter("Quentin", "Merlin", 29, 3, 2, 21),
    starter("Glen", "Kamara", 8, 4, 3, 30),
    starter("Baptiste", "Santamaria", 28, 7, 3, 31),
    starter("Ludovic", "Blas", 10, 8, 3, 30),
    starter("Mousa", "Al-Tamari", 11, 11, 3, 31),
    starter("Esteban", "Lepaul", 9, 10, 4, 40),
    starter("Arnaud", "Kalimuendo", 7, 9, 4, 40),
]
AWAY_STARTERS = [
    starter("Lucas", "Perri", 1, 1, 1, 10),
    starter("Ainsley", "Maitland-Niles", 98, 2, 2, 21),
    starter("Moussa", "Niakhate", 19, 6, 2, 20),
    starter("Duje", "Caleta-Car", 4, 5, 2, 20),
    starter("Nemanja", "Matic", 18, 4, 2, 20),
    starter("Tanner", "Tessmann", 8, 7, 3, 30),
    starter("Rayan", "Cherki", 18, 8, 3, 31),
    starter("Corentin", "Tolisso", 8, 11, 3, 30),
    starter("Tyler", "Morton", 23, 3, 2, 21),
    starter("Alexandre", "Lacazette", 10, 10, 4, 40),
    starter("Georges", "Mikautadze", 69, 9, 4, 40),
]
HOME_BENCH = [substitute("Rochet", 16, 1), substitute("Bourigeaud", 14, 3), substitute("Sulemana", None, None)]
AWAY_BENCH = [substitute("Descamps", 40, 1), substitute("Fofana", 6, 3)]


def payload(home_formation: str = "442", away_formation: str = "352", home: list[dict] | None = None) -> dict:
    """Build the whole `/championship-match/<id>` response."""
    return {
        "home": side(home_formation, home or HOME_STARTERS, HOME_BENCH),
        "away": side(away_formation, AWAY_STARTERS, AWAY_BENCH),
        "officials": [{"type": 2, "name": "Linesman"}, {"type": 1, "name": "Clement Turpin"}],
    }


def run_sheet(data: dict, squads: dict | None = None) -> dict | None:
    """Call `lfp_match_sheet` with the match id, the LFP fetch and the clock replaced by offline stubs."""
    with (
        mock.patch.object(official, "lfp_match_id", return_value="L1-1"),
        mock.patch("core.lfp.fetch_json", return_value=data) as fetch,
        mock.patch.object(official.seams, "current_time", return_value=FROZEN_NOW),
    ):
        result = official.lfp_match_sheet(MATCH, squads)
    fetch.assert_called_once_with("/championship-match/L1-1")
    return result


class LfpMatchSheetTest(unittest.TestCase):
    """Frozen output of the LFP sheet on synthetic data."""

    def test_full_sheet(self) -> None:
        """Both sides are ordered goalkeeper, then each line right-to-left, bench by position and number."""
        expected = EXPECTED_SHEET
        self.assertEqual(run_sheet(payload(), SQUADS), expected)

    def test_rennes_monaco_places(self) -> None:
        """Each Opta place is read in its formation: in the 4-3-3, Mayenda (10) on the right, Lepaul (9) central."""
        data = {"home": side("433", RENNES_433, []), "away": side("3421", MONACO_3421, [])}
        sheet = run_sheet(data)
        self.assertEqual(sheet["domicile"]["joueurs"], EXPECTED_RENNES_433)
        self.assertEqual(sheet["exterieur"]["systeme"], "3-4-2-1")
        self.assertEqual(sheet["exterieur"]["joueurs"], EXPECTED_MONACO_3421)

    def test_unknown_formation_falls_back_on_depth(self) -> None:
        """A formation missing from the Opta table is still laid out, by depth then place."""
        sheet = run_sheet(payload(home_formation="3232"))
        self.assertEqual(sheet["domicile"]["systeme"], "3-2-3-2")
        self.assertEqual(sheet["domicile"]["joueurs"][-2:], ["7 Kalimuendo", "9 Lepaul"])

    def test_unavailable_sheets(self) -> None:
        """An unusable formation, a short eleven or a formation that does not add up give None."""
        self.assertIsNone(run_sheet(payload(home_formation="4-4-2")))
        self.assertIsNone(run_sheet(payload(home_formation="")))
        self.assertIsNone(run_sheet(payload(home_formation="432")))
        self.assertIsNone(run_sheet(payload(home=HOME_STARTERS[:10])))

    def test_unknown_match_has_no_sheet(self) -> None:
        """Without an LFP id the API is never called."""
        with (
            mock.patch.object(official, "lfp_match_id", return_value=None),
            mock.patch("core.lfp.fetch_json") as fetch,
        ):
            self.assertIsNone(official.lfp_match_sheet(MATCH))
        fetch.assert_not_called()


RENNES_433 = [
    starter("Mathys", "Belazzoug", 60, 1, 1, 10),
    starter("Przemyslaw", "Frankowski", 95, 2, 2, 21),
    starter("Quentin", "Nagida", 18, 3, 2, 21),
    starter("Valentin", "Rongier", 21, 4, 3, 30),
    starter("Christopher", "Rouault", 24, 5, 2, 20),
    starter("Nayef", "Oliveira", 5, 6, 2, 20),
    starter("Sebastian", "Szymanski", 17, 7, 3, 31),
    starter("Adrien", "Thomasson", 28, 8, 3, 31),
    starter("Esteban", "Lepaul", 9, 9, 4, 40),
    starter("Sekou", "Mayenda", 12, 10, 4, 40),
    starter("Habib", "Dia", 22, 11, 4, 40),
]
MONACO_3421 = [
    starter("Lukas", "Hradecky", 1, 1, 1, 10),
    starter("Jordan", "Teze", 4, 2, 2, 21),
    starter("Christian", "Mawissa", 13, 3, 2, 21),
    starter("Eric", "Dier", 3, 4, 2, 20),
    starter("Thilo", "Sane", 72, 5, 2, 20),
    starter("Mohamed", "Camara", 8, 6, 2, 20),
    starter("Denis", "Zakaria", 6, 7, 3, 30),
    starter("Lamine", "Diop", 37, 8, 3, 30),
    starter("Folarin", "Balogun", 9, 9, 4, 40),
    starter("Takumi", "Minamino", 18, 10, 3, 31),
    starter("Sofiane", "Abline", 11, 11, 3, 31),
]
EXPECTED_RENNES_433 = [
    "60 Belazzoug",
    "95 Frankowski",
    "24 Rouault",
    "5 Oliveira",
    "18 Nagida",
    "17 Szymanski",
    "21 Rongier",
    "28 Thomasson",
    "12 Mayenda",
    "9 Lepaul",
    "22 Dia",
]
EXPECTED_MONACO_3421 = [
    "1 Hradecky",
    "8 Camara",
    "72 Sane",
    "3 Dier",
    "4 Teze",
    "6 Zakaria",
    "37 Diop",
    "13 Mawissa",
    "18 Minamino",
    "11 Abline",
    "9 Balogun",
]

EXPECTED_SHEET: dict = {
    "source": "LFP (ligue1.com)",
    "lien": "https://www.ligue1.com/ligue1/calendrier-resultats",
    "releve_a": "2026-11-24T18:00+01:00",
    "arbitre": "Clement Turpin",
    "domicile": {
        "systeme": "4-4-2",
        "joueurs": [
            "30 Samba",
            "24 Assignon",
            "3 Jacquet",
            "4 Ait\xa0Boudlal",
            "29 Merlin",
            "28 Santamaria",
            "8 Kamara",
            "10 Blas",
            "11 Al-Tamari",
            "9 Lepaul",
            "7 Kalimuendo",
        ],
        "remplacants": ["16 Rochet", "14 Bourigeaud", "Sulemana"],
    },
    "exterieur": {
        "systeme": "3-5-2",
        "joueurs": [
            "1 Perri",
            "19 Niakhate",
            "4 Caleta-Car",
            "18 Matic",
            "98 Maitland-Niles",
            "8 Tessmann",
            "8 Tolisso",
            "18 Cherki",
            "23 Morton",
            "10 Lacazette",
            "69 Mikautadze",
        ],
        "remplacants": ["40 Descamps", "6 Fofana"],
    },
}

if __name__ == "__main__":
    unittest.main()
