#!/usr/bin/env python3
"""Characterization tests for rules wave 1 left uncovered: the loan statement check and unpaid HelloFresh invoices.

python3 -I tests/test_build_wave3_rules.py
"""

from __future__ import annotations

import datetime
import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

import build.groceries.boxes as groceries_boxes  # noqa: E402
import build.wealth as wealth  # noqa: E402


def _context(statement: dict | None, ends: list[float]) -> types.SimpleNamespace:
    """Mortgage context: the statement of the config, if any, and one schedule per remaining balance in `ends`."""
    schedules = [{"echeances": [{"fin": end}, {"fin": end}]} for end in ends]
    return types.SimpleNamespace(cfg={"releve": statement} if statement else {}, schedules=schedules)


class MortgageStatementTests(unittest.TestCase):
    """The mortgage statement check against the amortization model."""

    STATEMENT = {"echeances": 2, "restant": [100.0, 200.0, 300.0], "date": "2026-11-20", "source": "Crédit Agricole"}

    def test_no_statement_gives_no_point(self) -> None:
        self.assertIsNone(wealth._mortgage_statement_point(_context(None, [100.0])))

    def test_model_matching_the_statement_is_good(self) -> None:
        with mock.patch.object(wealth, "date_fr", lambda value: "20 novembre"):
            point = wealth._mortgage_statement_point(_context(self.STATEMENT, [100.0, 200.01, 300.0]))
        assert point is not None
        self.assertEqual(point.tone, "bon")
        self.assertEqual(point.title, "Contrôle.")
        self.assertIn("modèle juste au centime", point.text)
        self.assertIn("Relevé Crédit Agricole du 20 novembre après 2 échéances", point.text)

    def test_gap_above_tolerance_is_flagged_with_the_largest_amount(self) -> None:
        with mock.patch.object(wealth, "date_fr", lambda value: "20 novembre"):
            point = wealth._mortgage_statement_point(_context(self.STATEMENT, [100.0, 200.0, 305.5]))
        assert point is not None
        self.assertEqual(point.tone, "mauvais")
        self.assertIn("écart de", point.text)
        self.assertIn("à vérifier", point.text)


class HelloFreshUnpaidInvoiceTests(unittest.TestCase):
    """The unpaid HelloFresh invoices and their reminder silence window."""

    TODAY = datetime.date(2026, 11, 24)

    def test_recent_unpaid_invoice_inside_the_silence_window(self) -> None:
        """Unpaid invoices inside the silence window are recent and all still to remind."""
        tracking = {"hellofresh": {"impayes": [{"date": "2026-11-20"}, {"date": "2026-11-22"}]}}
        recent, unpaid = groceries_boxes._recent_unpaid_invoices(tracking, {}, self.TODAY)
        self.assertEqual(len(recent), 2)
        self.assertEqual(unpaid, recent)

    def test_old_invoices_are_dropped(self) -> None:
        tracking = {"hellofresh": {"impayes": [{"date": "2026-10-01"}]}}
        self.assertEqual(groceries_boxes._recent_unpaid_invoices(tracking, {}, self.TODAY), ([], []))

    def test_reminder_silence_is_configurable(self) -> None:
        tracking = {"hellofresh": {"impayes": [{"date": "2026-11-17"}]}}
        recent, unpaid = groceries_boxes._recent_unpaid_invoices(tracking, {}, self.TODAY)
        self.assertEqual((len(recent), unpaid), (1, []))
        recent, unpaid = groceries_boxes._recent_unpaid_invoices(tracking, {"relance_silence_jours": 10}, self.TODAY)
        self.assertEqual(unpaid, recent)

    def test_no_invoice_at_all(self) -> None:
        """No unpaid invoice gives nothing recent and nothing to remind."""
        self.assertEqual(groceries_boxes._recent_unpaid_invoices({}, {}, self.TODAY), ([], []))


if __name__ == "__main__":
    unittest.main()
