#!/usr/bin/env python3
"""Freeze the probable elevens read from a Rue des joueurs page.

python3 -I tests/test_dto_rdj.py
"""

from __future__ import annotations

import datetime
import json
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from collectors.sports.lineups import press, seams, text  # noqa: E402

NOW = datetime.datetime(2026, 11, 24, 10, 0, tzinfo=datetime.UTC)
PAGE = (
    "<p>La composition probable de Rennes : Samba - Frankowski (ou Merlin), Rouault, Brassier, Truffert - "
    "Rongier, Fofana, Blas - Kalimuendo, Lepaul, Meïté</p><p>Absents : Gelin (blessé).</p><p>Incertains : aucun</p>"
    "<p>La composition probable de Lyon : Perri - Mata, Niakhaté, Tagliafico - Matic, Tolisso, Veretout, Abner - "
    "Cherki, Lacazette, Fofana</p>"
)


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


class RdjTest(unittest.TestCase):
    """compos.json stores these dicts and collectors/lineups.py reads them back."""

    def test_parsed_teams(self) -> None:
        """Two teams, one alternative, one absent player."""
        rennes, lyon = text._parse_rdj_teams(PAGE)
        self.assertEqual([list(rennes), list(lyon)], [["rangs", "absents", "incertains"]] * 2)
        self.assertEqual(rennes["rangs"][0], [("Samba", None)])
        self.assertEqual(rennes["rangs"][1][0], ("Frankowski", "Merlin"))
        self.assertEqual((rennes["absents"], rennes["incertains"]), (["Gelin (blessé)"], []))
        self.assertEqual((lyon["absents"], lyon["incertains"]), ([], []))

    def test_probable_lineups(self) -> None:
        """Each side with its formation, players, alternatives and absences."""
        squad = [{"complet": "Brice Samba", "famille": "Samba", "numero": "30", "poste": "G"}]
        match = {"domicile": {"id": "169"}, "exterieur": {"id": "167"}}
        with (
            mock.patch.object(press, "find_rdj_page", return_value=("https://rdj.test/1", PAGE)),
            mock.patch.object(seams, "current_time", return_value=NOW),
        ):
            result = press.rdj_probable_lineups(match, {"169": squad})
        assert result is not None
        self.assertEqual(list(result), ["source", "lien", "releve_a", "domicile", "exterieur"])
        home = result["domicile"]
        self.assertEqual(list(home), ["systeme", "joueurs", "alternatives", "absents", "incertains"])
        self.assertEqual(
            _wire(home["joueurs"][:2]),
            _wire(
                [
                    {
                        "presse": "Samba",
                        "affiche": press.display_name_from_roster("Samba", squad[0]),
                        "alternative": None,
                    },
                    {"presse": "Frankowski", "affiche": "Frankowski", "alternative": "Merlin"},
                ]
            ),
        )
        self.assertEqual(home["systeme"], "4-3-3")
        self.assertEqual(home["alternatives"], ["Merlin pour Frankowski"])
        self.assertEqual((home["absents"], home["incertains"]), (["Gelin (blessé)"], []))
        self.assertEqual((result["exterieur"]["systeme"], len(result["exterieur"]["joueurs"])), ("3-4-3", 11))


if __name__ == "__main__":
    unittest.main()
