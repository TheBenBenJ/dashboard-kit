#!/usr/bin/env python3
"""Freeze the MMA evenings placed in the agenda.

python3 -I tests/test_dto_mma_evening.py
"""

from __future__ import annotations

import datetime
import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")

from build import calendar as calendar_mod  # noqa: E402
from build.health import sports_agenda, sports_logos  # noqa: E402


class MmaAgendaEveningTest(unittest.TestCase):
    """The nine keys, their order, and a start that stays a datetime."""

    def test_evening(self) -> None:
        """One event with two bouts, from the first bout to two hours after the last."""
        fighters = [{"court": "Gane"}, {"court": "Aspinall"}]
        event = {
            "nom": "UFC Fight Night: Paris",
            "org": "UFC",
            "debut": "2026-11-28T18:00:00",
            "lieu": "Accor Arena",
            "ville": "Ville inconnue",
            "combats": [
                {"combattants": fighters, "debut": "2026-11-28T18:00:00"},
                {"combattants": fighters, "debut": "2026-11-28T20:00:00"},
            ],
        }
        league = types.SimpleNamespace(to_paris_time=datetime.datetime.fromisoformat)
        with (
            mock.patch.object(calendar_mod, "_read_store_json", return_value={"mma": {"evenements": [event]}}),
            mock.patch.object(calendar_mod, "_format_mma_card_detail", return_value="carte principale"),
            mock.patch.object(sports_logos, "_ligue1_data", return_value=league),
            mock.patch.object(sports_agenda, "mma_channel", return_value="RMC Sport"),
            mock.patch.object(sports_agenda, "mma_event", return_value="UFC Fight Night : Paris"),
        ):
            evenings = calendar_mod.mma_agenda_evenings()
        names = [sports_agenda.strip_accents_mma(name) for name in ("Gane", "Aspinall", "Gane", "Aspinall")]
        expected = {
            "date": "2026-11-28",
            "heure": "18:00",
            "fin": "22:00",
            "titre": "UFC Fight Night : Paris",
            "court": "UFC : Paris",
            "detail": "Carte principale · RMC Sport",
            "lieu": "Accor Arena, Ville inconnue",
            "debut": datetime.datetime(2026, 11, 28, 18, 0),
            "noms": ["ufc", *names],
        }
        self.assertEqual([list(evening.items()) for evening in evenings], [list(expected.items())])


if __name__ == "__main__":
    unittest.main()
