"""Pure pieces of the home loan: amortization schedules, consolidation, timeline, KPIs, charts and tables.

`build_loan_theme` in `build/wealth/__init__.py` reads the configuration and the day (which the tests patch there) and
assembles these pieces; `build.wealth` re-exports `build_amortization_schedule`.
"""

from __future__ import annotations

import datetime
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from build.formatters import MONTH_ABBREVIATIONS, MONTHS_PER_YEAR, PERCENT
from build.wealth.formatting import _eur
from build.wealth.models import AmortizationRow, AmortizationSchedule
from build.wealth.settings import duration_label
from core.budget_models import MortgageLoanLine, MortgageScheduleBlock
from core.models import (
    AnalysisPoint,
    AreaBlock,
    AreaMarker,
    BarsBlock,
    BarSeries,
    KpiBlock,
    KpiItem,
    TableBlock,
    TableColumn,
)

X_LABEL_STEP_MONTHS = 60


@dataclass(slots=True)
class _MortgageReadingContext:
    """Summary values used to build the editorial reading block for the home loan."""

    cfg: dict[str, Any]
    schedules: list[dict[str, Any]]
    consolidated: list[dict[str, Any]]
    paid_count: int
    total_months: int
    step_month: int
    remaining_cap: float
    paid_interest: float
    total_interest: float
    next_row: dict[str, Any] | None
    next_date: datetime.date | None
    month_label: Callable[[int], str]
    end_label: str

    @property
    def has_step(self) -> bool:
        """Whether some lines end before the others, which changes the payment."""
        return self.step_month < self.total_months

    @property
    def is_smoothed(self) -> bool:
        """Whether a line waits for the end of the short ones, so that the payment stays level."""
        return self.has_step and any(loan.get("differe") for loan in self.cfg["prets"])


def build_amortization_schedule(loan: dict[str, Any]) -> dict[str, Any]:
    """Build monthly amortization schedule for a constant-payment loan (with optional deferred phase)."""
    rate, duration, deferred = loan["taux"] / PERCENT / MONTHS_PER_YEAR, loan["duree"], loan.get("differe", 0)
    remaining, last = loan["capital"], loan.get("derniere", 0)  # `derniere`: a bigger sum due with the last payment
    rows: list[AmortizationRow] = []
    payment: float | None = None
    deferred_payment: float | None = None
    for month_idx in range(1, duration + 1):
        interest = round(remaining * rate, 2)
        if month_idx <= deferred:
            principal = loan.get("capital_differe", 0)
            deferred_payment = round(interest + principal, 2)
        else:
            if payment is None:
                left = duration - month_idx + 1
                payment = (
                    round((remaining - last * (1 + rate) ** -left) * rate / (1 - (1 + rate) ** -left), 2)
                    if rate
                    else round((remaining - last) / left, 2)
                )
            principal = round(payment - interest, 2)
        if month_idx == duration or principal > remaining:
            principal = round(remaining, 2)
        end_balance = round(remaining - principal, 2)
        rows.append(
            AmortizationRow(
                month=month_idx,
                start_balance=remaining,
                payment=round(principal + interest, 2),
                principal=principal,
                interest=interest,
                end_balance=end_balance,
            )
        )
        remaining = end_balance
    return AmortizationSchedule(
        payment=payment,
        deferred_payment=deferred_payment,
        rows=rows,
        total_interest=round(sum(row.interest for row in rows), 2),
        total_paid=round(sum(row.payment for row in rows), 2),
    ).to_dict()


def _consolidate_schedules(schedules: list[dict[str, Any]], total_months: int) -> list[dict[str, Any]]:
    """Sum the per-loan schedules month by month, keeping each loan's own row under `par`."""
    consolidated: list[dict[str, Any]] = []
    for month_idx in range(1, total_months + 1):
        row: dict[str, Any] = {
            "mois": month_idx,
            "debut": 0.0,
            "mensualite": 0.0,
            "capital": 0.0,
            "interets": 0.0,
            "fin": 0.0,
            "par": [],
        }
        for sched in schedules:
            entry = sched["echeances"][month_idx - 1] if month_idx <= len(sched["echeances"]) else None
            row["par"].append(entry)
            if entry:
                for key in ("debut", "mensualite", "capital", "interets", "fin"):
                    row[key] = round(row[key] + entry[key], 2)
        consolidated.append(row)
    return consolidated


def _mortgage_step_point(ctx: _MortgageReadingContext) -> AnalysisPoint | None:
    """Reading point announcing the end of the shortest lines, while it is still ahead."""
    if not ctx.has_step or ctx.paid_count >= ctx.step_month:
        return None
    short = duration_label(ctx.step_month)
    after = "la ligne lissée s'amortit ensuite seule, " if ctx.is_smoothed else "ensuite, "
    step_label = ctx.month_label(ctx.step_month)
    step_payment = _eur(ctx.consolidated[ctx.step_month]["mensualite"])
    return AnalysisPoint(
        tone="info",
        title="Palier.",
        value=step_label,
        subtitle=f"fin des lignes sur {short}, puis mensualité de {step_payment}",
        detail=True,
        text=(
            f"Les lignes sur {short} se terminent en {step_label} ; {after}"
            f"mensualité {step_payment} contre {_eur(ctx.consolidated[0]['mensualite'])} aujourd'hui."
        ),
    )


@dataclass(slots=True)
class _LoanTimeline:
    """Calendar of the consolidated schedule: month number (1-based) to date and label."""

    start_year: int
    start_month: int

    def month_date(self, month_number: int) -> datetime.date:
        """First day of the given 1-based month of the schedule."""
        total = (self.start_month - 1) + (month_number - 1)
        return datetime.date(self.start_year + total // MONTHS_PER_YEAR, total % MONTHS_PER_YEAR + 1, 1)

    def month_label(self, month_number: int) -> str:
        """French abbreviated month and year of the given 1-based month."""
        day = self.month_date(month_number)
        return f"{MONTH_ABBREVIATIONS[day.month - 1]} {day.year}"


@dataclass(slots=True)
class _YearBucket:
    """Calendar-year totals of the consolidated loan schedule."""

    installments: float = 0.0
    principal: float = 0.0
    interest: float = 0.0
    end_balance: float = 0.0
    months: int = 0


def paid_installment_count(
    today: datetime.date, start_year: int, start_month: int, due_day: int, total_months: int
) -> int:
    """Count installments already paid at `today`, clamped to the loan duration."""
    paid = (today.year - start_year) * MONTHS_PER_YEAR + (today.month - start_month) + 1
    paid -= 1 if today.day < due_day else 0
    return max(0, min(total_months, paid))


def _yearly_buckets(consolidated: list[dict[str, Any]], timeline: _LoanTimeline) -> dict[int, _YearBucket]:
    """Group consolidated schedule rows by calendar year."""
    by_year: dict[int, _YearBucket] = {}
    for row in consolidated:
        bucket = by_year.setdefault(timeline.month_date(row["mois"]).year, _YearBucket())
        bucket.installments += row["mensualite"]
        bucket.principal += row["capital"]
        bucket.interest += row["interets"]
        bucket.end_balance = row["fin"]
        bucket.months += 1
    return by_year


def _loan_kpi_block(ctx: _MortgageReadingContext, timeline: _LoanTimeline) -> KpiBlock:
    """Four headline figures of the home loan."""
    next_row, next_date = ctx.next_row, ctx.next_date
    return KpiBlock(
        items=[
            KpiItem(
                label="Restant dû",
                value=_eur(ctx.remaining_cap, 0),
                note=f"sur {_eur(ctx.cfg['operation']['total'], 0)} empruntés",
            ),
            KpiItem(
                label="Mensualité",
                value=_eur(next_row["mensualite"]) if next_row else "soldé",
                note=(
                    f"prochaine le {next_date.day} {timeline.month_label(ctx.paid_count + 1)}"
                    if next_row and next_date
                    else ""
                ),
            ),
            KpiItem(
                label="Échéances",
                value=f"{ctx.paid_count} / {ctx.total_months}",
                note=f"fin en {ctx.end_label}",
            ),
            KpiItem(
                label="Intérêts payés",
                value=_eur(ctx.paid_interest, 0),
                note=f"sur {_eur(ctx.total_interest, 0)} au total",
            ),
        ]
    )


def _loan_area_blocks(ctx: _MortgageReadingContext, timeline: _LoanTimeline) -> list[AreaBlock]:
    """Stacked-area charts: remaining principal and monthly payment profile, one series per loan."""
    loans = ctx.cfg["prets"]
    total_months, paid_count = ctx.total_months, ctx.paid_count
    x_labels = [[k - 1, f"M{k}"] for k in [1] + list(range(X_LABEL_STEP_MONTHS, total_months + 1, X_LABEL_STEP_MONTHS))]
    short = duration_label(ctx.step_month)
    markers = (
        [AreaMarker(index=ctx.step_month - 1, label=f"Fin des lignes {short} (M{ctx.step_month})")]
        if ctx.has_step
        else []
    )
    if 0 < paid_count < total_months:
        markers.append(AreaMarker(index=paid_count - 1, label=f"Aujourd'hui · M{paid_count}", accent=True))
    order = sorted(range(len(loans)), key=lambda i: -loans[i]["duree"])
    categories = [timeline.month_label(k) + f" (M{k})" for k in range(1, total_months + 1)]

    def stacked(field: str) -> list[BarSeries]:
        """One stacked series per loan for the given consolidated row field."""
        return [
            BarSeries(
                name=loans[i]["court"],
                color=loans[i]["couleur"],
                values=[(row["par"][i][field] if row["par"][i] else 0) for row in ctx.consolidated],
            )
            for i in order
        ]

    return [
        AreaBlock(
            title="Capital restant dû",
            subtitle="Mois par mois, empilé par ligne de prêt",
            unit="€",
            categories=categories,
            x_labels=x_labels,
            markers=markers,
            series=stacked("fin"),
        ),
        AreaBlock(
            title="Profil de la mensualité",
            subtitle="Mensualité globale dans le temps, par ligne"
            + (f" ; la ligne lissée compense la fin des lignes sur {short}" if ctx.is_smoothed else ""),
            unit="€",
            categories=categories,
            x_labels=x_labels,
            markers=markers,
            series=stacked("mensualite"),
        ),
    ]


def _loan_lines_table(ctx: _MortgageReadingContext, timeline: _LoanTimeline) -> TableBlock:
    """Table of the loan lines with rate, duration, payment and remaining principal."""
    paid_count = ctx.paid_count
    rows = []
    for loan, sched in zip(ctx.cfg["prets"], ctx.schedules):
        if paid_count and paid_count <= len(sched["echeances"]):
            remaining = sched["echeances"][paid_count - 1]["fin"]
        else:
            remaining = loan["capital"] if not paid_count else 0
        rows.append(
            [
                loan["nom"],
                _eur(loan["capital"], 0),
                f"{loan['taux']:.2f} %".replace(".", ","),
                duration_label(loan["duree"])
                + (f", lissé {duration_label(loan['differe'])}" if loan.get("differe") else ""),
                (_eur(sched["mensualite1"]) + " puis " + _eur(sched["mensualite"]))
                if sched["mensualite1"] is not None
                else _eur(sched["mensualite"]),
                _eur(sched["interets"]),
                _eur(remaining),
                timeline.month_label(loan["duree"]),
            ]
        )
    lender = next(
        (
            str(row[1])
            for row in ctx.cfg.get("fiche") or []
            if isinstance(row, list) and len(row) > 1 and row[0] == "Banque" and row[1]
        ),
        None,
    )
    return TableBlock(
        title="Les lignes de prêt",
        columns=[
            TableColumn("Ligne"),
            TableColumn("Capital", numeric=True),
            TableColumn("Taux"),
            TableColumn("Durée"),
            TableColumn("Mensualité", numeric=True),
            TableColumn("Intérêts", numeric=True),
            TableColumn("Restant dû", numeric=True),
            TableColumn("Fin"),
        ],
        rows=rows,
        brands=[lender] * len(rows) if lender else None,
    )


def _yearly_bars_block(by_year: dict[int, _YearBucket]) -> BarsBlock:
    """Principal versus interest paid per calendar year."""
    years = sorted(by_year)
    return BarsBlock(
        title="Capital remboursé et intérêts",
        subtitle="Par année civile, toutes lignes confondues, en euros",
        unit="€",
        stacked=True,
        categories=[str(year)[2:] for year in years],
        series=[
            BarSeries("Capital amorti", "serie-1", [round(by_year[year].principal) for year in years]),
            BarSeries("Intérêts", "cat-2", [round(by_year[year].interest) for year in years]),
        ],
    )


def _mortgage_schedule_block(ctx: _MortgageReadingContext) -> MortgageScheduleBlock:
    """Interactive month-by-month and yearly amortization schedule embedded in Patrimoine."""
    loans = [
        MortgageLoanLine(
            name=loan["nom"],
            short_name=loan["court"],
            principal=loan["capital"],
            duration=loan["duree"],
            rate=loan["taux"],
            color=loan["couleur"],
            deferred=loan.get("differe"),
            deferred_principal=loan.get("capital_differe"),
        )
        for loan in ctx.cfg["prets"]
    ]
    return MortgageScheduleBlock(
        title="Échéancier",
        start=ctx.cfg["debut"],
        due_day=ctx.cfg.get("jour_echeance", 1),
        paid_count=ctx.paid_count,
        step_month=ctx.step_month,
        loans=loans,
    )


def _mortgage_context(cfg: dict[str, Any], today: datetime.date, timeline: _LoanTimeline) -> _MortgageReadingContext:
    """Compute the payment progress of every loan at `today`."""
    loans = cfg["prets"]
    schedules = [build_amortization_schedule(loan) for loan in loans]
    total_months = max(loan["duree"] for loan in loans)
    consolidated = _consolidate_schedules(schedules, total_months)
    due_day = cfg.get("jour_echeance", 1)
    paid_count = paid_installment_count(today, timeline.start_year, timeline.start_month, due_day, total_months)
    next_row = consolidated[paid_count] if paid_count < total_months else None
    return _MortgageReadingContext(
        cfg=cfg,
        schedules=schedules,
        consolidated=consolidated,
        paid_count=paid_count,
        total_months=total_months,
        step_month=min(loan["duree"] for loan in loans),
        remaining_cap=consolidated[paid_count - 1]["fin"] if paid_count else cfg["operation"]["total"],
        paid_interest=round(sum(row["interets"] for row in consolidated[:paid_count]), 2),
        total_interest=round(sum(sched["interets"] for sched in schedules), 2),
        next_row=next_row,
        next_date=timeline.month_date(paid_count + 1).replace(day=due_day) if next_row else None,
        month_label=timeline.month_label,
        end_label=timeline.month_label(total_months),
    )
