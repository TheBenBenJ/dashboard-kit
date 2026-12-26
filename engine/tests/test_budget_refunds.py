#!/usr/bin/env python3
"""Health refunds: which credits are refunds of care, how they are matched to the cares, the hand marks, and how a
refund counts in the budget classification and in the month's savings.

Bankin' notifies every credit: what comes in counts as what goes out does. Checks `build.budget.refunds`,
`assign_budget_category` and `month_cash_flow`. Offline: synthetic movements only.

python3 -I tests/test_budget_refunds.py
"""

from __future__ import annotations

import datetime
import os
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build.budget.bank import assign_budget_category  # noqa: E402
from build.budget.refunds import (  # noqa: E402
    HEALTH_REFUND_MAX_EUR,
    REFUND_LATE_DAYS,
    is_health_refund,
    is_refundable_care,
    match_refunds,
)
from build.budget.tracking.month import MonthPeriod, month_cash_flow  # noqa: E402
from core.budget_categories import SHARED_HEALTH_CATEGORY  # noqa: E402
from core.budget_models import RefundStatus  # noqa: E402

TODAY = datetime.date(2026, 12, 18)
TRACKING = {
    "exclure": [
        {"motif": "virement entre tes comptes", "libelles": ["Camille"], "categories": ["Virements internes"]},
        {"motif": "revenus", "categories": ["Autres rentrées", "Remboursements"], "credits_seulement": True},
    ],
    "enveloppes": [{"nom": SHARED_HEALTH_CATEGORY, "sans_limite": True, "categories": ["Médecin", "Pharmacie"]}],
}
FIXED = [{"groupe": SHARED_HEALTH_CATEGORY, "libelle": "Mutuelle", "montant": 63, "bankin": ["Alan"]}]


def _tx(tx_id: str, day: str, amount: float, label: str, category: str = "") -> dict[str, Any]:
    """A Bankin' movement."""
    return {"id": tx_id, "date": day, "montant": amount, "libelle": label, "categorie": category}


DOCTOR = _tx("doc", "2026-12-01", -30.0, "Dr Martin", "Médecin")
PHARMACY = _tx("pha", "2026-12-05", -24.7, "Phcie du Marché", "Pharmacie")
HAIRDRESSER = _tx("hair", "2026-12-06", -25.0, "Salon Coupe", "Coiffeur")


class HealthRefundTest(unittest.TestCase):
    """Which credits are refunds of care."""

    def test_cpam_and_mutual_credits_are_refunds(self) -> None:
        for label in ("Vir Cpam Du Rhone", "Vir Sepa Assurance Maladie", "Vir Alan Sa", "C.P.A.M. Lyon"):
            with self.subTest(label=label):
                self.assertTrue(is_health_refund(_tx("r", "2026-12-08", 21.0, label, "Remboursements")))

    def test_debits_big_credits_and_other_payers_are_not(self) -> None:
        self.assertFalse(is_health_refund(_tx("a", "2026-12-03", -63.0, "Prlv Alan Insurance …", "Mutuelle")))
        self.assertFalse(is_health_refund(_tx("ij", "2026-12-08", HEALTH_REFUND_MAX_EUR + 1, "Vir Cpam Lyon")))
        self.assertFalse(is_health_refund(_tx("b", "2026-12-08", 12.0, "Balance Ajustement")))
        self.assertFalse(is_health_refund(_tx("s", "2026-12-08", 2000.0, "Vir Inst Camille Pi…")))

    def test_refundable_care_reads_the_category(self) -> None:
        self.assertTrue(is_refundable_care(DOCTOR))
        self.assertTrue(is_refundable_care(PHARMACY))
        self.assertFalse(is_refundable_care(HAIRDRESSER))
        self.assertFalse(is_refundable_care(_tx("c", "2026-12-08", 9.0, "Vir Cpam", "Santé")))


class MatchRefundsTest(unittest.TestCase):
    """Refunds settle the oldest open cares paid on or before their day."""

    def test_two_payers_settle_one_care(self) -> None:
        refunds = [_tx("cpam", "2026-12-04", 21.0, "Vir Cpam"), _tx("alan", "2026-12-09", 9.0, "Vir Alan Sa")]
        match = match_refunds([DOCTOR], refunds, {})
        statuses = match.statuses(TODAY, {"doc": "Dr Martin"})
        self.assertEqual(statuses["doc"].state, "rembourse")
        self.assertEqual(statuses["doc"].text, "Remboursé : 30 €")
        self.assertEqual(statuses["alan"], RefundStatus("recu", "Pour : Dr Martin"))
        self.assertEqual(match.unmatched, 0.0)

    def test_oldest_care_first_and_partial(self) -> None:
        match = match_refunds([PHARMACY, DOCTOR], [_tx("cpam", "2026-12-10", 40.0, "Vir Cpam")], {})
        statuses = match.statuses(TODAY, {})
        self.assertEqual(statuses["doc"].state, "rembourse")
        self.assertEqual((statuses["pha"].state, statuses["pha"].received), ("partiel", 10.0))
        self.assertEqual(statuses["pha"].text, "10 € reçus sur 24,70 €")

    def test_care_paid_after_the_refund_waits(self) -> None:
        match = match_refunds([PHARMACY], [_tx("cpam", "2026-12-02", 15.0, "Vir Cpam")], {})
        statuses = match.statuses(TODAY, {})
        self.assertEqual(statuses["pha"].state, "attente")
        self.assertEqual(statuses["pha"].text, "En attente depuis 13 jours")
        self.assertEqual(statuses["cpam"].text, "Aucun soin en attente ne lui correspond")
        self.assertEqual(match.unmatched, 15.0)

    def test_late_after_a_month(self) -> None:
        old = _tx("old", (TODAY - datetime.timedelta(days=REFUND_LATE_DAYS + 1)).isoformat(), -9.0, "Dr", "Médecin")
        self.assertTrue(match_refunds([old], [], {}).statuses(TODAY, {})["old"].late)
        self.assertFalse(match_refunds([PHARMACY], [], {}).statuses(TODAY, {})["pha"].late)


class HandMarksTest(unittest.TestCase):
    """A mark by hand wins over the matching."""

    def test_nothing_to_expect_is_skipped_by_the_matching(self) -> None:
        match = match_refunds([DOCTOR, PHARMACY], [_tx("cpam", "2026-12-10", 24.7, "Vir Cpam")], {"doc": "sans"})
        statuses = match.statuses(TODAY, {})
        self.assertEqual(statuses["doc"], RefundStatus("sans", "Rien à attendre, pointé par toi", 0.0, "sans"))
        self.assertEqual(statuses["pha"].state, "rembourse")

    def test_refunded_by_hand(self) -> None:
        statuses = match_refunds([DOCTOR], [], {"doc": "rembourse"}).statuses(TODAY, {})
        self.assertEqual((statuses["doc"].state, statuses["doc"].mark), ("rembourse", "rembourse"))

    def test_awaited_follows_a_care_its_category_does_not_name(self) -> None:
        self.assertEqual(match_refunds([HAIRDRESSER], [], {}).cares, [])
        match = match_refunds([HAIRDRESSER], [], {"hair": "attente"})
        self.assertEqual([care.tx_id for care in match.cares], ["hair"])

    def test_wire_form(self) -> None:
        status = RefundStatus("attente", "En attente depuis 40 jours", 0.0, "auto", True)
        self.assertEqual(
            status.to_dict(),
            {"etat": "attente", "texte": "En attente depuis 40 jours", "recu": 0.0, "pointage": "auto", "retard": True},
        )


class BudgetClassificationTest(unittest.TestCase):
    """A refund counts in the health envelope, not as an income."""

    def test_refund_before_the_income_exclusion(self) -> None:
        refund = _tx("cpam", "2026-12-08", 21.0, "Vir Cpam Du Rhone", "Remboursements")
        self.assertEqual(assign_budget_category(refund, TRACKING, FIXED), ("remboursement", SHARED_HEALTH_CATEGORY))

    def test_premium_salary_and_allowance_unchanged(self) -> None:
        premium = _tx("p", "2026-12-03", -63.0, "Prlv Alan Insurance …", "Mutuelle")
        self.assertEqual(assign_budget_category(premium, TRACKING, FIXED)[0], "poste")
        allowance = _tx("ij", "2026-12-08", 600.0, "Vir Cpam Du Rhone", "Remboursements")
        self.assertEqual(assign_budget_category(allowance, TRACKING, FIXED), ("exclu", "revenus"))
        transfer = _tx("t", "2026-12-08", 2000.0, "Vir Inst Camille Pi…", "Autres rentrées")
        self.assertEqual(assign_budget_category(transfer, TRACKING, FIXED), ("exclu", "virement entre tes comptes"))

    def test_refund_lowers_the_month_spending(self) -> None:
        period = MonthPeriod(datetime.date(2026, 12, 1), datetime.date(2026, 12, 31))
        movements = [DOCTOR, _tx("cpam", "2026-12-08", 21.0, "Vir Cpam"), _tx("pay", "2026-12-10", 3000.0, "Salaire")]
        flow = month_cash_flow(movements, TRACKING, FIXED, period, {})
        self.assertEqual((flow.income, flow.spending), (3000.0, 9.0))


if __name__ == "__main__":
    unittest.main()
