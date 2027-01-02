#!/usr/bin/env python3
"""Characterization test of `write_brief.build_match_analysis` on synthetic lineup data.

Golden file: `tests/golden/match_analysis.json` (generated before the readability refactor).
Regenerate deliberately with `python3 -I tests/test_match_analysis_characterization.py --update`.
"""

from __future__ import annotations

import datetime
import json
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
for _path in (str(TESTS_DIR), str(TESTS_DIR.parent)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_write_brief  # noqa: E402

from core import dates_fr  # noqa: E402
from write_brief_parts import sports_pipeline  # noqa: E402
from write_brief_parts.context import RunContext  # noqa: E402

GOLDEN = TESTS_DIR / "golden" / "match_analysis.json"
TODAY = datetime.date(2026, 11, 24)
NOW = datetime.datetime(2026, 11, 24, 8, 30)


def _lineups(*, official: bool, kickoff: str = "2026-11-24T21:00:00") -> dict[str, Any]:
    """Lineups of a Rennes - Lyon match, official or probable, with the absent players and an article."""
    squad = {
        "systeme": "4-3-3",
        "joueurs": ["1 Gertjan Samba", "5 Arthur Theate", "10 Ludovic Blas"],
        "absents": ["Jean Gelin", "Seko Fofana", "Mikayil Faye", "Hans Hateboer", "Quentin Merlin"],
    }
    rival = {"systeme": "4-2-3-1", "absents": ["Joueur A", "Joueur B"]}
    lineup = {"domicile": squad, "exterieur": rival, "source": "L'Équipe"}
    return {
        "match": {
            "coup_envoi": kickoff,
            "domicile": {"nom": "Rennes", "id": "169"},
            "exterieur": {"nom": "Lyon", "id": "167"},
            "competition": "Ligue 1",
            "ligue": "fra.1",
        },
        "officielle" if official else "probable": lineup,
        "articles": [{"titre": "Avant-match", "resume": "x" * 600}],
    }


def _run(module: Any, files: dict[str, Any], rennes: dict[str, Any]) -> Any:
    """Build the match analysis with these data files and Rennes summary."""

    def fake_read_json(name: str, default: Any = None) -> Any:
        return files.get(name, default)

    ctx = test_write_brief.make_context(NOW)
    with (
        mock.patch.object(RunContext, "read_json", side_effect=fake_read_json),
        mock.patch.object(sports_pipeline, "evening_sports_matches", return_value=[{"affiche": "Rennes - Lyon"}]),
    ):
        return sports_pipeline.build_match_analysis(ctx, rennes)


def scenarios(module: Any) -> dict[str, Any]:
    """Run every scenario and return a JSON-able dict."""
    last = {"affiche": "Rennes - Nice", "score": "2-1", "date": "20 novembre"}
    claude_reading = {
        "date": TODAY.isoformat(),
        "lectures": {"42": {"analyse": "Lecture Claude", "resume": "Résumé", "a_verifier": "Compo.", "sources": "RMC"}},
    }
    followed = {"date": TODAY.isoformat(), "matchs": [{"cle": 42, "suivie": True}]}
    out = {
        "fallback_probable": _run(module, {"compos.json": _lineups(official=False)}, {"dernier": last}),
        "fallback_official_no_last": _run(module, {"compos.json": _lineups(official=True)}, {}),
        "claude_reading": _run(
            module,
            {"compos.json": _lineups(official=True), "paris-lecture.json": claude_reading, "paris.json": followed},
            {"dernier": last},
        ),
        "tomorrow_early": _run(module, {"compos.json": _lineups(official=False, kickoff="2026-11-25T14:00:00")}, {}),
        "tomorrow_late": _run(module, {"compos.json": _lineups(official=False, kickoff="2026-11-25T18:00:00")}, {}),
        "empty_squad": _run(
            module,
            {"compos.json": {**_lineups(official=False), "probable": {"domicile": {}, "exterieur": {}}}},
            {},
        ),
    }
    return json.loads(json.dumps(out, ensure_ascii=False))


class TestMatchAnalysis(unittest.TestCase):
    """`build_match_analysis` compared with its golden JSON."""

    @classmethod
    def setUpClass(cls) -> None:
        test_write_brief.WriteBriefHelpersTests.setUpClass.__func__(cls)  # type: ignore[attr-defined]

    @classmethod
    def tearDownClass(cls) -> None:
        test_write_brief.WriteBriefHelpersTests.tearDownClass.__func__(cls)  # type: ignore[attr-defined]

    def test_matches_golden(self) -> None:
        with mock.patch.object(dates_fr, "paris_today", return_value=TODAY):
            self.assertEqual(scenarios(self.module), json.loads(GOLDEN.read_text(encoding="utf-8")))

    def test_matches_golden_key_order_included(self) -> None:
        with mock.patch.object(dates_fr, "paris_today", return_value=TODAY):
            written = json.dumps(scenarios(self.module), ensure_ascii=False, indent=1)
        self.assertEqual(written, GOLDEN.read_text(encoding="utf-8"))


if __name__ == "__main__":
    if "--update" in sys.argv:
        test_write_brief.WriteBriefHelpersTests.setUpClass.__func__(TestMatchAnalysis)  # type: ignore[attr-defined]
        GOLDEN.write_text(
            json.dumps(scenarios(TestMatchAnalysis.module), ensure_ascii=False, indent=1), encoding="utf-8"
        )
    else:
        unittest.main()
