#!/usr/bin/env python3
"""The health refunds of the Budget tab: the hand marks store, the matching over the classified rows of the health
envelope, the « Remboursements santé » table and its reading point, and the page hooks of the check-off.

Checks `build.budget.tracking.refunds` and the JavaScript that opens the check-off. Offline: synthetic rows and a
temporary marks store.

python3 -I tests/test_budget_tracking_refunds.py
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build.budget.tracking import refunds as tracking_refunds  # noqa: E402
from build.budget.tracking.state import UNLIMITED_SUFFIX  # noqa: E402
from core.budget_categories import SHARED_HEALTH_CATEGORY  # noqa: E402

TODAY = datetime.date(2026, 12, 18)
HEALTH = SHARED_HEALTH_CATEGORY + UNLIMITED_SUFFIX
REFUNDS_JS = ROOT / "src" / "js" / "blocks" / "01i-budget-refunds.js"
BUDGET_JS = ROOT / "src" / "js" / "blocks" / "01c-budget.js"
TABLES_JS = ROOT / "src" / "js" / "blocks" / "01d-bank-tables-bets.js"


def _row(tx_id: str, day: str, amount: float, label: str, envelope: str = HEALTH) -> tuple[dict[str, Any], str, Any]:
    """A classified row: the movement, its envelope and the day it counts."""
    tx = {"id": tx_id, "date": day, "montant": amount, "libelle": label, "categorie": "Pharmacie"}
    return tx, envelope, datetime.date.fromisoformat(day)


ROWS = [
    _row("old", "2026-11-02", -9.0, "Dr Martin"),
    _row("pha", "2026-12-02", -24.7, "Phcie du Marché"),
    _row("cpam", "2026-12-04", 5.0, "Vir Cpam"),
    _row("food", "2026-12-03", -40.0, "Carrefour", "Alimentation"),
]


class MarksStoreTest(unittest.TestCase):
    """The marks store: missing is empty, a wrong mark is ignored."""

    def test_missing_and_invalid_marks(self) -> None:
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(tracking_refunds, "ROOT", Path(folder)):
            self.assertEqual(tracking_refunds.load_refund_marks(), {})
            store = Path(folder) / "data" / "stores" / tracking_refunds.MARKS_STORE
            store.parent.mkdir(parents=True)
            store.write_text(json.dumps({"a": "sans", "b": "peut-être"}), encoding="utf-8")
            self.assertEqual(tracking_refunds.load_refund_marks(), {"a": "sans"})
            store.write_text("[", encoding="utf-8")
            with mock.patch.object(tracking_refunds, "INCIDENTS", []) as incidents:
                self.assertEqual(tracking_refunds.load_refund_marks(), {})
            self.assertEqual(len(incidents), 1)


class RefundsLayoutTest(unittest.TestCase):
    """The table lists the cares of the health envelope, the point sums what is awaited."""

    def setUp(self) -> None:
        self.match = tracking_refunds.health_match(ROWS, {})
        self.statuses = tracking_refunds.refund_statuses(self.match, TODAY)

    def test_only_the_health_envelope_is_matched(self) -> None:
        self.assertEqual([care.tx_id for care in self.match.cares], ["old", "pha"])
        self.assertEqual(self.statuses["old"].state, "partiel")
        self.assertEqual(self.statuses["cpam"].text, "Pour : Dr Martin")

    def test_table_rows_newest_first(self) -> None:
        table = tracking_refunds.build_refunds_table(self.match, self.statuses, TODAY, {"old": "op-old", "pha": "p"})
        assert table is not None
        payload = table.to_dict()
        self.assertEqual(payload["titre"], "Remboursements santé")
        self.assertEqual(
            payload["lignes"],
            [
                ["Phcie du Marché", "En attente", "2 déc.", "24,70 €", "–"],
                ["Dr Martin", "En partie", "2 nov.", "9,00 €", "5,00 €"],
            ],
        )
        self.assertEqual(payload["ops"], ["p", "op-old"])
        self.assertTrue(payload["soins"])
        self.assertNotIn("reports", payload)

    def test_no_table_without_care(self) -> None:
        match = tracking_refunds.health_match([ROWS[3]], {})
        self.assertIsNone(tracking_refunds.build_refunds_table(match, {}, TODAY, {}))
        self.assertIsNone(tracking_refunds.build_refunds_point(match, {}))

    def test_point_alerts_on_a_late_care(self) -> None:
        point = tracking_refunds.build_refunds_point(self.match, self.statuses)
        assert point is not None
        self.assertEqual((point.tone, point.value), ("alerte", "28,70 €"))
        self.assertIn("plus d'un mois : 1 soin", point.text)

    def test_point_is_quiet_when_nothing_is_late(self) -> None:
        match = tracking_refunds.health_match(ROWS[1:], {})
        point = tracking_refunds.build_refunds_point(match, tracking_refunds.refund_statuses(match, TODAY))
        assert point is not None
        self.assertEqual(point.tone, "info")


class PageHooksTest(unittest.TestCase):
    """The expense sheet shows the refund row, the refunds table opens the sheet, the check-off posts its route."""

    def test_hooks(self) -> None:
        refunds_js = REFUNDS_JS.read_text(encoding="utf-8")
        self.assertIn("ctx.post('/expense-refund', { id: op.id, pointage: mark })", refunds_js)
        self.assertIn("rkStatusBadge(op.remb.texte)", refunds_js)
        self.assertIn("op.remb ? budgetRefundRow(ctx, op, origin) : null", BUDGET_JS.read_text(encoding="utf-8"))
        self.assertIn(
            "if (block.soins) return renderBudgetRefundsList(block);",
            TABLES_JS.read_text(encoding="utf-8"),
        )


if __name__ == "__main__":
    unittest.main()
