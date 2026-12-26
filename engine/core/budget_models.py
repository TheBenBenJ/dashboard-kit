"""Typed domain dataclasses for Budget, Bankin' movements, and KPI visuals."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from core.models import serialize


@dataclass(slots=True)
class BarVisual:
    """Mini bar-chart sparkline embedded inside a KPI card (`visuel.type = "barres_b"`)."""

    values: list[float]
    position: int
    labels: list[str]
    title: str
    tooltips: list[str]
    is_days: bool = False
    thresholds: list[float] | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {
            "type": "barres_b",
            "vals": self.values,
            "pos": self.position,
        }
        if self.is_days:
            payload["jours"] = True
        payload["titre"] = self.title
        if self.thresholds is not None:
            payload["seuils"] = self.thresholds
        payload["etiquettes"] = self.labels
        payload["titres"] = self.tooltips
        return payload


@dataclass(slots=True)
class PartVisualSegment:
    """Single colored share inside a `PartVisual`."""

    name: str
    value: float
    color: str

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"nom": self.name, "valeur": self.value, "couleur": self.color}


@dataclass(slots=True)
class PartVisual:
    """Proportional horizontal bar embedded inside a KPI card (`visuel.type = "part_b"`)."""

    unit: str
    segments: list[PartVisualSegment]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"type": "part_b", "unite": self.unit, "segs": serialize(self.segments)}


@dataclass(slots=True)
class GaugeVisual:
    """Progress gauge embedded inside a KPI card (`visuel.type = "jauge"`): a bar filled to `percent`, a caption under its left end and one under its right end."""

    percent: float
    right: str
    left: str

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"type": "jauge", "pct": self.percent, "droite": self.right, "gauche": self.left}


@dataclass(slots=True)
class RankingItem:
    """Single top-expense row inside a `RankingVisual`."""

    name: str
    domain: str | None
    value: int | float
    raw_label: str

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "nom": self.name,
            "domaine": self.domain,
            "valeur": self.value,
            "libelle": self.raw_label,
        }


@dataclass(slots=True)
class RankingVisual:
    """Mini top-3 expense ranking embedded inside a KPI card (`visuel.type = "classement"`)."""

    unit: str
    items: list[RankingItem]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"type": "classement", "unite": self.unit, "items": serialize(self.items)}


@dataclass(slots=True)
class RecurringDebitItem:
    """Single scheduled recurring debit plotted on the monthly timeline (`frise`)."""

    day: int
    label: str
    group: str
    amount: int | float
    color: str
    passed: bool
    is_today: bool
    months: list[int] | None = None
    organization: str | None = None
    excluded_from_total: bool = False

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "jour": self.day,
            "libelle": self.label,
            "groupe": self.group,
            "montant": self.amount,
            "couleur": self.color,
            "passe": self.passed,
            "auj": self.is_today,
            "mois": self.months,
            "organisme": self.organization,
            "hors_total": self.excluded_from_total,
        }


@dataclass(slots=True)
class GroupLegendItem:
    """Group label & color token in a timeline legend."""

    name: str
    color: str

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"nom": self.name, "couleur": self.color}


@dataclass(slots=True)
class RecurringTimelineBlock:
    """Monthly recurring-debits calendar timeline (`type: "frise"`)."""

    title: str
    today_day: int
    days_in_month: int
    items: list[RecurringDebitItem]
    groups: list[GroupLegendItem]
    debited_so_far: int | float
    total: int | float
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "frise",
            "titre": self.title,
            "jour": self.today_day,
            "jours": self.days_in_month,
            "items": serialize(self.items),
            "groupes": serialize(self.groups),
            "sortis": self.debited_so_far,
            "total": self.total,
            "note": self.note,
        }


@dataclass(slots=True)
class EnvelopeSpendBudget:
    """Spent vs budget pair for one envelope over one period."""

    spent: float
    budget: float | None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"depense": self.spent, "budget": self.budget}


@dataclass(slots=True)
class EnvelopeRow:
    """One category row inside `EnvelopesBlock`."""

    name: str
    color: str
    week: EnvelopeSpendBudget
    month: EnvelopeSpendBudget
    monthly_budget: float | None = None
    is_outside: bool = False

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"nom": self.name, "couleur": self.color}
        if self.is_outside:
            payload["hors"] = True
        else:
            payload["budget_mois"] = self.monthly_budget
        payload["semaine"] = self.week.to_dict()
        payload["mois"] = self.month.to_dict()
        return payload


@dataclass(slots=True)
class EnvelopePeriodTab:
    """Period selector tab (`Cette semaine`, `Novembre`) for `EnvelopesBlock`."""

    id: str
    label: str
    days_left: int

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"id": self.id, "libelle": self.label, "jours": self.days_left}


@dataclass(slots=True)
class EnvelopesBlock:
    """Interactive budget envelopes ring & breakdown (`type: "enveloppes"`)."""

    title: str
    periods: list[EnvelopePeriodTab]
    rows: list[EnvelopeRow]
    note: str
    hide_in_section: bool = True

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {
            "type": "enveloppes",
            "titre": self.title,
            "periodes": serialize(self.periods),
            "lignes": serialize(self.rows),
            "note": self.note,
        }
        if self.hide_in_section:
            payload["masque_rubrique"] = True
        return payload


REFUND_MARK_AUTO = "auto"
REFUND_MARKS = (REFUND_MARK_AUTO, "attente", "rembourse", "sans")


@dataclass(slots=True)
class RefundStatus:


    state: str
    text: str
    received: float = 0.0
    mark: str = REFUND_MARK_AUTO
    late: bool = False

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"etat": self.state, "texte": self.text, "recu": round(self.received, 2)}
        payload["pointage"] = self.mark
        if self.late:
            payload["retard"] = True
        return payload


@dataclass(slots=True)
class BudgetOperation:
    """Single transaction inside a monthly or weekly `BudgetPeriodView`."""

    day_index: int
    date_iso: str
    name: str
    raw_label: str
    amount: float
    category: str
    direction: str
    tx_id: str | None = None
    original_date: str | None = None
    hidden: bool = False
    deferrable: bool = False
    domain: str | None = None
    is_fixed: bool = False
    refund: RefundStatus | None = None

    def with_day_index(self, day_index: int) -> BudgetOperation:
        """Return a copy of this operation positioned at `day_index` on the monthly chart."""
        return BudgetOperation(
            day_index=day_index,
            date_iso=self.date_iso,
            name=self.name,
            raw_label=self.raw_label,
            amount=self.amount,
            category=self.category,
            direction=self.direction,
            tx_id=self.tx_id,
            original_date=self.original_date,
            hidden=self.hidden,
            deferrable=self.deferrable,
            domain=self.domain,
            is_fixed=self.is_fixed,
            refund=self.refund,
        )

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {
            "j": self.day_index,
            "d": self.date_iso,
            "nom": self.name,
            "lib": self.raw_label,
            "m": self.amount,
            "cat": self.category,
            "sens": self.direction,
            "id": self.tx_id,
        }
        if self.original_date is not None:
            payload["od"] = self.original_date
        if self.hidden:
            payload["cache"] = True
        if self.deferrable:
            payload["rep"] = True
        if self.domain:
            payload["dom"] = self.domain
        if self.is_fixed:
            payload["fixe"] = True
        if self.refund is not None:
            payload["remb"] = self.refund.to_dict()
        return payload


@dataclass(slots=True)
class BudgetRecurrence:
    """Scheduled recurring debit shown inside a `BudgetPeriodView`."""

    day: int | None
    label: str
    group: str
    amount: int | float
    color: str
    organization: str | None
    passed: bool

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "jour": self.day,
            "libelle": self.label,
            "groupe": self.group,
            "montant": self.amount,
            "couleur": self.color,
            "organisme": self.organization,
            "passe": self.passed,
        }


@dataclass(slots=True)
class BudgetCategoryMeta:
    """Envelope metadata in `MonthlyBudgetBlock.categories`."""

    name: str
    color: str
    monthly_budget: float | None = None
    is_outside: bool = False

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"nom": self.name, "couleur": self.color}
        if self.is_outside:
            payload["hors"] = True
        else:
            payload["budget_mois"] = self.monthly_budget
        return payload


@dataclass(slots=True)
class BudgetFixedGroupMeta:
    """Fixed-charge group metadata in `MonthlyBudgetBlock.fixed_groups`."""

    name: str
    color: str
    fixed_only: bool

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"nom": self.name, "couleur": self.color, "seule": self.fixed_only}


@dataclass(slots=True)
class BudgetOverrunItem:
    """Single overrun envelope entry (`nom`, `valeur`, optional `couleur`)."""

    name: str
    value: float
    color: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"nom": self.name, "valeur": self.value}
        if self.color is not None:
            payload["couleur"] = self.color
        return payload


@dataclass(slots=True)
class BudgetWeekSummary:
    """Header summary for the current week in `MonthlyBudgetBlock`."""

    spent: float
    budget: float
    overrun: float
    days_left: int
    exceeded: list[BudgetOverrunItem] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "depense": self.spent,
            "budget": self.budget,
            "trop": self.overrun,
            "jours": self.days_left,
            "depasse": serialize(self.exceeded),
        }


@dataclass(slots=True)
class BudgetPeriodView:
    """One navigable month or week slice inside `MonthlyBudgetBlock`."""

    id: str
    label: str
    days_count: int
    start_day: int
    today_index: int | None
    budgets: dict[str, float]
    operations: list[BudgetOperation]
    recurrences: list[BudgetRecurrence]
    is_week: bool = False

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"id": self.id}
        if self.is_week:
            payload["semaine"] = True
        payload.update(
            {
                "libelle": self.label,
                "jours": self.days_count,
                "depuis": self.start_day,
                "aujourdhui": self.today_index,
                "budgets": self.budgets,
                "ops": serialize(self.operations),
                "recurrences": serialize(self.recurrences),
            }
        )
        return payload


@dataclass(slots=True)
class MonthlyBudgetBlock:
    """Bankin'-style interactive monthly & weekly budget cockpit (`type: "budget_mois"`)."""

    title: str
    today_iso: str
    categories: list[BudgetCategoryMeta]
    fixed_groups: list[BudgetFixedGroupMeta]
    current_week: BudgetWeekSummary
    months: list[BudgetPeriodView]
    weeks: list[BudgetPeriodView]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "budget_mois",
            "titre": self.title,
            "auj": self.today_iso,
            "cats": serialize(self.categories),
            "fixes": serialize(self.fixed_groups),
            "semaine": self.current_week.to_dict(),
            "mois": serialize(self.months),
            "semaines": serialize(self.weeks),
        }


@dataclass(slots=True)
class WeekBudgetCategory:
    """Single category bar inside `WeekBudgetEntry`."""

    name: str
    color: str
    spent: float
    budget: float | None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"nom": self.name, "couleur": self.color, "depense": self.spent, "budget": self.budget}


@dataclass(slots=True)
class WeekBudgetEntry:
    """One week column inside `WeeksBudgetBlock`."""

    monday_iso: str
    spent: float
    budget: float
    overrun: float
    is_current: bool
    categories: list[WeekBudgetCategory]
    exceeded: list[BudgetOverrunItem]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "lundi": self.monday_iso,
            "depense": self.spent,
            "budget": self.budget,
            "trop": self.overrun,
            "en_cours": self.is_current,
            "cats": serialize(self.categories),
            "depasse": serialize(self.exceeded),
        }


@dataclass(slots=True)
class WeeksBudgetBlock:
    """Multi-week comparison chart (`type: "semaines_budget"`)."""

    title: str
    days_left: int
    weeks: list[WeekBudgetEntry]
    note: str
    hide_in_section: bool = True

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {
            "type": "semaines_budget",
            "titre": self.title,
            "jours": self.days_left,
            "semaines": serialize(self.weeks),
            "note": self.note,
        }
        if self.hide_in_section:
            payload["masque_rubrique"] = True
        return payload


@dataclass(slots=True)
class BankEnvelopeTag:
    """Budget envelope pill attached to a recent Bankin' movement."""

    name: str
    color: str
    unlimited: bool | None = None
    fixed_item: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"nom": self.name, "couleur": self.color}
        if self.unlimited is not None:
            payload["sans_limite"] = self.unlimited
        if self.fixed_item is not None:
            payload["poste"] = self.fixed_item
        return payload


@dataclass(slots=True)
class BankMovementItem:
    """Enriched 24-hour Bankin' movement row."""

    date_iso: str | None
    display_name: str
    raw_label: str
    category: str
    amount: float | None
    account: str
    bank: str
    domain: str | None
    url: str | None
    pending: bool = False
    envelope: BankEnvelopeTag | None = None
    needs_sorting: str | None = None
    excluded_reason: str | None = None
    monthly_recurrence: dict[str, Any] | None = None
    movement_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {
            "date": self.date_iso,
            "nom": self.display_name,
            "libelle": self.raw_label,
            "categorie": self.category,
            "montant": self.amount,
            "compte": self.account,
            "banque": self.bank,
            "domaine": self.domain,
            "lien": self.url,
        }
        if self.pending:
            payload["en_attente"] = True
        if self.envelope is not None:
            payload["enveloppe"] = self.envelope.to_dict()
        if self.needs_sorting is not None:
            payload["a_ranger"] = self.needs_sorting
        if self.excluded_reason is not None:
            payload["hors_suivi"] = self.excluded_reason
        if self.monthly_recurrence is not None:
            payload["mensuel"] = self.monthly_recurrence
        if self.movement_id is not None:
            payload["id"] = self.movement_id
        return payload


@dataclass(slots=True)
class BankMovementsBlock:
    """Recent 24-hour Bankin' movements list (`type: "mouvements_banque"`)."""

    title: str
    total: float
    movements: list[Any]
    note: str

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "mouvements_banque",
            "titre": self.title,
            "total": self.total,
            "mouvements": serialize(self.movements),
            "note": self.note,
        }


@dataclass(slots=True)
class MortgageLoanLine:
    """One loan line passed to the interactive mortgage schedule block."""

    name: str
    short_name: str
    principal: float
    duration: int
    rate: float
    color: str
    deferred: int | None = None
    deferred_principal: float | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {
            "nom": self.name,
            "court": self.short_name,
            "capital": self.principal,
            "duree": self.duration,
            "taux": self.rate,
            "couleur": self.color,
        }
        if self.deferred is not None:
            payload["differe"] = self.deferred
        if self.deferred_principal is not None:
            payload["capital_differe"] = self.deferred_principal
        return payload


@dataclass(slots=True)
class MortgageScheduleBlock:
    """Interactive month-by-month and yearly amortization schedule (`type: "echeancier"`)."""

    title: str
    start: str
    due_day: int
    paid_count: int
    step_month: int
    loans: list[MortgageLoanLine]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "echeancier",
            "titre": self.title,
            "debut": self.start,
            "jour_echeance": self.due_day,
            "payees": self.paid_count,
            "palier": self.step_month,
            "prets": serialize(self.loans),
        }
