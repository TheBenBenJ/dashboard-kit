"""Health refunds: CPAM and mutual insurance credits matched against the care the owner paid.

Bankin' sends every credit, as it does for every debit. A credit from a health payer is a refund of the « Santé et
bien-être » envelope, not an income: it counts as negative spending there. Each refundable care (doctor, pharmacy,
dentist…) is matched with the refunds that came after it, oldest care first, so the Budget can say what is still
awaited. The owner can tick a care by hand (`remboursements-pointage.json`): refunded, nothing to expect, or awaited
when its Bankin' category does not say it is a care.

Everything here is pure: the movements, the marks and the day come in as arguments.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from typing import Any

from build.formatters import plural
from core.budget_models import REFUND_MARK_AUTO, REFUND_MARKS, RefundStatus

# Who refunds care: the health insurance and the mutual insurance (Alan's premium is a debit, never matched here).
HEALTH_PAYER = re.compile(r"\b(?:cpam|c\.p\.a\.m|caisse primaire|assurance maladie|ameli|alan|mutuelle)\b", re.I)
# Above this, a CPAM credit is a daily sickness allowance, an income, not the refund of a care.
HEALTH_REFUND_MAX_EUR = 150.0
# Bankin' categories of a care the insurance refunds (a hairdresser or a spa is health and well-being, not care).
REFUNDABLE_CARE_WORDS = (
    "médecin",
    "medecin",
    "pharmacie",
    "dentiste",
    "opticien",
    "optique",
    "kiné",
    "ostéopathe",
    "osteopathe",
    "psycholog",
    "laboratoire",
    "hôpital",
    "hopital",
    "radiolog",
    "infirmi",
    "santé",
    "sante",
)
# Marks of `remboursements-pointage.json`; « auto » is the absence of a mark.
MARK_AUTO = REFUND_MARK_AUTO
MARK_AWAITED, MARK_REFUNDED, MARK_NOTHING = REFUND_MARKS[1:]
MARKS = REFUND_MARKS
# Wire states of a care.
STATE_AWAITED = "attente"
STATE_PARTIAL = "partiel"
STATE_REFUNDED = "rembourse"
STATE_NOTHING = "sans"
STATE_RECEIVED = "recu"  # a refund itself
# A refund this close to the amount paid settles the care.
SETTLED_TOLERANCE_EUR = 0.01
# A care awaited longer than this is late (CPAM pays within a week, the mutual insurance within two).
REFUND_LATE_DAYS = 30


def _euros(amount: float) -> str:
    """« 9 € », « 24,70 € »: French amount, cents only when there are some."""
    text = f"{amount:,.2f}".replace(",", " ").replace(".", ",").removesuffix(",00")
    return text + " €"


def is_health_refund(tx: dict[str, Any]) -> bool:
    """Whether a movement is a refund of care: a credit from a health payer, up to the allowance threshold."""
    amount = tx.get("montant") or 0
    return 0 < amount <= HEALTH_REFUND_MAX_EUR and bool(HEALTH_PAYER.search(tx.get("libelle") or ""))


def is_refundable_care(tx: dict[str, Any]) -> bool:
    """Whether a debit is a care the insurance refunds, from its Bankin' category."""
    category = (tx.get("categorie") or "").lower()
    return (tx.get("montant") or 0) < 0 and any(word in category for word in REFUNDABLE_CARE_WORDS)


@dataclass(slots=True)
class CareRefund:
    """One care followed for its refund: what was paid, what came back and from which credits."""

    tx_id: str
    date: datetime.date
    label: str
    paid: float
    mark: str = MARK_AUTO
    received: float = 0.0
    refund_ids: list[str] = field(default_factory=list)

    @property
    def open(self) -> bool:
        """Whether a refund can still be matched to this care."""
        return self.mark in (MARK_AUTO, MARK_AWAITED) and self.received < self.paid - SETTLED_TOLERANCE_EUR

    def status(self, today: datetime.date) -> RefundStatus:
        """The care's refund state on `today`: a mark by hand wins over the matching."""
        if self.mark == MARK_NOTHING:
            return RefundStatus(STATE_NOTHING, "Rien à attendre, pointé par toi", self.received, self.mark)
        if self.mark == MARK_REFUNDED:
            return RefundStatus(STATE_REFUNDED, "Remboursé, pointé par toi", self.received, self.mark)
        if self.received >= self.paid - SETTLED_TOLERANCE_EUR:
            return RefundStatus(STATE_REFUNDED, f"Remboursé : {_euros(self.received)}", self.received, self.mark)
        days = (today - self.date).days
        late = days > REFUND_LATE_DAYS
        if self.received > 0:
            text = f"{_euros(self.received)} reçus sur {_euros(self.paid)}"
            return RefundStatus(STATE_PARTIAL, text, self.received, self.mark, late)
        text = f"En attente depuis {plural(days, 'jour')}" if days > 0 else "En attente depuis aujourd'hui"
        return RefundStatus(STATE_AWAITED, text, 0.0, self.mark, late)


@dataclass(slots=True)
class RefundMatch:
    """The result of the matching: the cares followed (oldest first) and what each refund was matched to."""

    cares: list[CareRefund]
    refunds: dict[str, list[str]]  # refund id -> care ids
    unmatched: float  # euros of refunds that found no open care

    def statuses(self, today: datetime.date, labels: dict[str, str]) -> dict[str, RefundStatus]:
        """Status of every care and refund by movement id; `labels` names a care in a refund's text."""
        found = {care.tx_id: care.status(today) for care in self.cares}
        for refund_id, care_ids in self.refunds.items():
            names = ", ".join(dict.fromkeys(labels.get(care_id, "un soin") for care_id in care_ids))
            text = f"Pour : {names}" if care_ids else "Aucun soin en attente ne lui correspond"
            found[refund_id] = RefundStatus(STATE_RECEIVED, text)
        return found


def _followed_cares(cares: list[dict[str, Any]], marks: dict[str, str]) -> list[CareRefund]:
    """The cares to follow, oldest first: a refundable category, or any mark by hand."""
    followed = []
    for tx in sorted(cares, key=lambda entry: (entry["date"], entry.get("id") or "")):
        mark = marks.get(tx.get("id") or "", MARK_AUTO)
        if tx["montant"] >= 0 or (mark == MARK_AUTO and not is_refundable_care(tx)):
            continue
        followed.append(
            CareRefund(
                tx_id=tx.get("id") or "",
                date=datetime.date.fromisoformat(tx["date"]),
                label=tx["libelle"],
                paid=-tx["montant"],
                mark=mark,
            )
        )
    return followed


def match_refunds(cares: list[dict[str, Any]], refunds: list[dict[str, Any]], marks: dict[str, str]) -> RefundMatch:
    """Match each refund, oldest first, to the oldest open cares paid on or before its day.

    A refund may settle several cares, and a care be settled by several refunds (CPAM, then the mutual insurance).
    """
    followed = _followed_cares(cares, marks)
    matched: dict[str, list[str]] = {}
    unmatched = 0.0
    for refund in sorted(refunds, key=lambda entry: (entry["date"], entry.get("id") or "")):
        left = refund["montant"]
        day = datetime.date.fromisoformat(refund["date"])
        care_ids = matched.setdefault(refund.get("id") or "", [])
        for care in followed:
            if left <= SETTLED_TOLERANCE_EUR:
                break
            if care.date > day or not care.open:
                continue
            taken = min(left, care.paid - care.received)
            care.received += taken
            care.refund_ids.append(refund.get("id") or "")
            care_ids.append(care.tx_id)
            left -= taken
        unmatched += max(0.0, left)
    return RefundMatch(cares=followed, refunds=matched, unmatched=round(unmatched, 2))
