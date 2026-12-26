"""The health refunds of the Budget tab: the hand marks, the refund state of each movement of the shared health
envelope, the « Remboursements santé » table and the reading point on what is late.

The matching itself is pure (`build.budget.refunds`); this module reads the marks store and lays the result out.
"""

from __future__ import annotations

import datetime
import json
from typing import Any

from build.budget.bank import merchant_name
from build.budget.refunds import (
    MARKS,
    STATE_AWAITED,
    STATE_NOTHING,
    STATE_PARTIAL,
    STATE_REFUNDED,
    RefundMatch,
    match_refunds,
)
from build.budget.tracking.state import UNLIMITED_SUFFIX, _eur2, _short_date
from build.context import INCIDENTS, ROOT
from build.formatters import plural
from build.store_incidents import report_store_failure
from core import budget_categories
from core.budget_models import RefundStatus
from core.models import AnalysisPoint, TableBlock, TableColumn
from core.owner import owner
from core.paths import store_path

MARKS_STORE = "remboursements-pointage.json"
HEALTH_ENVELOPE_NAMES = frozenset(
    {budget_categories.SHARED_HEALTH_CATEGORY, budget_categories.SHARED_HEALTH_CATEGORY + UNLIMITED_SUFFIX}
)
# The cares shown: every open one, and the settled ones of the last weeks.
SETTLED_SHOWN_DAYS = 45
REFUNDS_TABLE_LIMIT = 20
STATE_LABELS = {
    STATE_AWAITED: "En attente",
    STATE_PARTIAL: "En partie",
    STATE_REFUNDED: "Remboursé",
    STATE_NOTHING: "Rien à attendre",
}
REFUNDS_NOTE = (
    "Les soins payés (médecin, pharmacie, dentiste…) et ce que la CPAM et la mutuelle t'ont rendu, d'après "
    f"{owner().banks.read_in}. Chaque remboursement va aux soins les plus anciens encore ouverts, payés avant lui ; "
    "dans l'enveloppe Santé et bien-être, il compte en moins. Un virement de la CPAM de plus de 150 € reste un revenu "
    "(indemnités journalières). Un clic sur un soin ouvre sa fiche : « Remboursement » permet de le pointer "
    "toi-même, remboursé ou rien à attendre."
)


def load_refund_marks() -> dict[str, str]:
    """The hand marks {movement id: mark}; {} when the store is missing, an incident when it is damaged."""
    try:
        raw = json.loads(store_path(MARKS_STORE, root=ROOT).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "budget", MARKS_STORE, "Remboursements santé", error)
        return {}
    if not isinstance(raw, dict):
        return {}
    return {str(key): value for key, value in raw.items() if value in MARKS}


def health_match(classified: list[tuple[dict[str, Any], str, datetime.date]], marks: dict[str, str]) -> RefundMatch:
    """Match the refunds of the health envelope to its cares."""
    rows = [tx for tx, name, _ in classified if name in HEALTH_ENVELOPE_NAMES]
    return match_refunds([tx for tx in rows if tx["montant"] < 0], [tx for tx in rows if tx["montant"] > 0], marks)


def refund_statuses(match: RefundMatch, today: datetime.date) -> dict[str, RefundStatus]:
    """The refund state of every care and refund, by movement id."""
    return match.statuses(today, {care.tx_id: care.label for care in match.cares})


def _shown_cares(match: RefundMatch, statuses: dict[str, RefundStatus], today: datetime.date) -> list[Any]:
    """Open cares, and settled ones of the last weeks, newest first."""
    since = today - datetime.timedelta(days=SETTLED_SHOWN_DAYS)
    shown = [
        care
        for care in match.cares
        if statuses[care.tx_id].state in (STATE_AWAITED, STATE_PARTIAL) or care.date >= since
    ]
    return list(reversed(shown))[:REFUNDS_TABLE_LIMIT]


def build_refunds_table(
    match: RefundMatch, statuses: dict[str, RefundStatus], today: datetime.date, operations: dict[str, Any]
) -> TableBlock | None:
    """« Remboursements santé »: one row per care, its state as a pill; None when no care is followed.

    `operations` gives each care's budget operation, so a row opens the same expense sheet as the Budget.
    """
    cares = _shown_cares(match, statuses, today)
    if not cares:
        return None
    return TableBlock(
        title="Remboursements santé",
        fixed=True,
        columns=[
            TableColumn("Soin"),
            TableColumn("État"),
            TableColumn("Jour"),
            TableColumn("Payé", numeric=True),
            TableColumn("Remboursé", numeric=True),
        ],
        rows=[
            [
                merchant_name(care.label),
                STATE_LABELS[statuses[care.tx_id].state],
                _short_date(care.date),
                _eur2(care.paid),
                _eur2(care.received) if care.received else "–",
            ]
            for care in cares
        ],
        merchants=True,
        operations=[operations[care.tx_id] for care in cares] if all(c.tx_id in operations for c in cares) else None,
        cares=True,
        note=REFUNDS_NOTE,
    )


def build_refunds_point(match: RefundMatch, statuses: dict[str, RefundStatus]) -> AnalysisPoint | None:
    """Reading point on the cares still awaited, an alert when one waits for more than a month; None when none."""
    awaited = [care for care in match.cares if statuses[care.tx_id].state in (STATE_AWAITED, STATE_PARTIAL)]
    if not awaited:
        return None
    due = sum(care.paid - care.received for care in awaited)
    late = [care for care in awaited if statuses[care.tx_id].late]
    oldest = awaited[0]
    text = (
        f"{plural(len(awaited), 'soin')} sans remboursement complet, le plus ancien du {_short_date(oldest.date)} "
        f"({oldest.label})."
    )
    if late:
        waiting = plural(len(late), "soin")
        text += f" En attente depuis plus d'un mois : {waiting}, à vérifier sur ameli ou auprès de ta mutuelle."
    return AnalysisPoint(
        tone="alerte" if late else "info",
        title="Remboursements santé.",
        value=_eur2(due),
        subtitle="encore attendus",
        icon="budget",
        tint="marche",
        text=text,
    )
