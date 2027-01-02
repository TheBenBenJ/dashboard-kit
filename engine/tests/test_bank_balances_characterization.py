#!/usr/bin/env python3
"""Characterization test of the Bankin' balances blocks attached to the Budget tab.

The golden file `tests/golden/bank_balances.json` was generated before `attach_bank_balances`
was moved out of `build_site.py`; the output must stay identical.
Regenerate deliberately with `python3 -I tests/test_bank_balances_characterization.py --update`.
"""

from __future__ import annotations

import datetime
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
for _path in (str(TESTS_DIR), str(TESTS_DIR.parent)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_brief_data_baseline  # noqa: E402, F401  (isolates DASHBOARD_DATA before build_site is imported)

import build_site  # noqa: E402
from build_pipeline import bank  # noqa: E402
from core import dates_fr  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden" / "bank_balances.json"


def _days_map(day_count: int) -> dict[str, list[dict[str, Any]]]:
    """Balances of a current account, a savings account and a loan for `day_count` days from 2026-09-01."""
    start = datetime.date(2026, 9, 1)
    days: dict[str, list[dict[str, Any]]] = {}
    for offset in range(day_count):
        day = (start + datetime.timedelta(days=offset)).isoformat()
        days[day] = [
            {
                "banque": "Crédit Agricole de Normandie",
                "compte": "Compte -...1234",
                "genre": "courant",
                "solde": 1500.5 + offset * 3.25 - (offset % 7) * 40,
            },
            {"banque": "Revolut", "compte": "Livret...", "genre": "epargne", "solde": 32000 + offset},
            {"banque": "Crédit Agricole", "compte": "Prêt 1", "genre": "dette", "solde": -150000.0 + offset * 10},
        ]
    return days


def render(day_count: int, blocks: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
    """Run `attach_bank_balances` on a fake builder and return the Budget tab blocks."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "banque-soldes.json"
        path.write_text(json.dumps({"jours": _days_map(day_count)}), encoding="utf-8")
        theme = {"id": "budget", "blocs": blocks}
        fake = types.SimpleNamespace(themes=[theme], balances_loaded=False)
        with (
            mock.patch.object(bank, "store_path", lambda name: path),
            mock.patch.object(dates_fr, "paris_today", return_value=datetime.date(2026, 11, 24)),
        ):
            build_site.DashboardBuilder.attach_bank_balances(fake)
    return json.loads(json.dumps({"blocs": theme["blocs"], "loaded": fake.balances_loaded}))


def _scenarios() -> dict[str, Any]:
    """The balances blocks rendered for a long history, a short one, a single day and an empty theme."""

    def with_anchor() -> list[dict[str, Any]]:
        return [{"type": "kpis"}, {"type": "budget_mois"}, {"type": "table"}]

    return {
        "long_history": render(70, with_anchor()),
        "short_history": render(2, with_anchor()),
        "one_day": render(1, [{"type": "kpis"}]),
        "empty_theme": render(40, []),
    }


class TestBankBalances(unittest.TestCase):
    """The Bankin' balances blocks compared with their golden JSON."""

    def test_matches_golden(self) -> None:
        self.assertEqual(_scenarios(), json.loads(GOLDEN.read_text(encoding="utf-8")))


if __name__ == "__main__":
    if "--update" in sys.argv:
        GOLDEN.write_text(json.dumps(_scenarios(), ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        unittest.main()
