"""Pure pieces of the wealth tab: emergency buffer point, KPI strip, breakdown charts, emergency fund bars.

`build_wealth_theme` in `build/wealth/__init__.py` reads the configuration (which the tests patch there) into a
`_WealthReadingContext` and assembles these pieces.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from build.formatters import PERCENT
from build.wealth.formatting import _eur, _fmt_k, _fr1
from build.wealth.records import OtherDebt
from core.models import AnalysisPoint, BarsBlock, BarSeries, ChartSegment, DonutBlock, KpiBlock, KpiItem, TwoColumnBlock

EMERGENCY_BUFFER_MONTHS = 6
FREELANCE_BUFFER = (
    " Surpondération voulue : en freelance, pas de chômage ni de salaire garanti, le matelas remplace l'employeur."
)
# Colours of the wealth data types, the same in every chart of the tab and on the home banner.
NET_WORTH_COLOR = "rk-c-violet"
ASSET_COLORS = {
    "Immobilier net": "rk-c-violet",
    "Liquidités": "rk-c-ciel",
    "Bourse": "rk-c-bleu",
    "Biens d'usage": "rk-c-ardoise",
}


@dataclass(slots=True)
class _WealthReadingContext:
    """Summary values used to build the editorial reading block for Patrimoine."""

    real_estate: dict[str, Any] | None  # None when nobody told what a home is worth
    ben: dict[str, Any] | None  # what people of the same age own, None when it was not given
    debt: float
    real_estate_net: int
    real_estate_net_low: int
    real_estate_net_high: int
    savings: float
    investments: float
    net_worth: float
    financial_net: float
    charges: float | None
    months_buffer: float | None
    median_ratio: float | None
    position: str
    usage_goods_net: float
    car_debt: float
    savings_brand: str | None = None
    investments_brand: str = ""
    is_freelance: bool = False
    goods_label: str = "tes biens d'usage"
    other_debts: list[OtherDebt] = field(default_factory=list)

    def share_of(self, amount: float) -> float:
        """Percent of the net worth, 0 while the debts are the bigger part."""
        return amount / self.net_worth * PERCENT if self.net_worth > 0 else 0.0


def _buffer_point(ctx: _WealthReadingContext) -> AnalysisPoint:
    """Reading point on the cash buffer versus the median savings and fixed charges."""
    months = f"{ctx.months_buffer:.0f} mois de charges fixes" if ctx.months_buffer and ctx.charges else ""
    ratio, compared = "", ""
    if ctx.ben and ctx.ben.get("epargne_mediane"):
        ratio = f"{_fr1(ctx.savings / ctx.ben['epargne_mediane'])} fois"
        compared = f" contre {_eur(ctx.ben['epargne_mediane'], 0)} d'épargne financière médiane : {ratio} plus"
    savings_brand = ctx.savings_brand if ctx.savings_brand and ctx.savings_brand != ctx.investments_brand else None
    return AnalysisPoint(
        tone="bon",
        title="Trésorerie de précaution.",
        brand=savings_brand,
        value=_eur(ctx.savings, 0),
        subtitle=", ".join(part for part in (months, ratio and f"{ratio} la médiane") if part),
        detail=True,
        text=(
            f"{_eur(ctx.savings, 0)}{compared}"
            + (f", soit {months} ({_eur(ctx.charges, 0)} par mois)" if months and ctx.charges else "")
            + "."
            + (FREELANCE_BUFFER if ctx.is_freelance else "")
        ),
    )


def _wealth_kpi_block(ctx: _WealthReadingContext, cfg: dict[str, Any]) -> KpiBlock:
    """Up to four headline figures of the wealth tab: the net worth, then each part somebody filled."""
    home, months = ctx.real_estate, ctx.months_buffer
    items = [
        KpiItem(
            "Patrimoine net",
            _eur(ctx.net_worth, 0),
            note=f"{_eur(ctx.financial_net, 0)} hors biens d'usage" if ctx.usage_goods_net else "dettes déduites",
            tint=NET_WORTH_COLOR,
        )
    ]
    if home:
        items.append(
            KpiItem(
                "Immobilier net",
                _eur(ctx.real_estate_net, 0),
                note=f"{_eur(home['valeur'], 0)} estimé − {_eur(ctx.debt, 0)} dû",
                brand=home.get("source"),
            )
        )
    if ctx.savings:
        note = f"{months:.0f} mois de charges fixes" if months else cfg["epargne"]["libelle"]
        items.append(KpiItem("Épargne et trésorerie", _eur(ctx.savings, 0), note=note))
    if ctx.investments:
        items.append(
            KpiItem(
                "Placements",
                _eur(ctx.investments, 0),
                note=cfg["placements"]["libelle"],
                brand=ctx.investments_brand or None,
            )
        )
    return KpiBlock(items=items)


def _allocation_block(ctx: _WealthReadingContext) -> DonutBlock:
    """What the net worth is made of. The four parts keep their place: the page reads their colours."""
    parts = (
        ("Immobilier net", "Immobilier", ctx.real_estate_net),
        ("Liquidités", "liquidités", ctx.savings),
        ("Bourse", "bourse", ctx.investments),
        ("Biens d'usage", "biens d'usage", ctx.usage_goods_net),
    )
    shares = [f"{label} {ctx.share_of(amount):.0f} %" for _, label, amount in parts if amount]
    note = ", ".join(shares) + "."
    return DonutBlock(
        title="Répartition de tes actifs",
        subtitle="Immobilier et voiture comptés nets de leur dette"
        if ctx.car_debt
        else "Immobilier compté net de la dette",
        unit="€",
        center=_fmt_k(ctx.net_worth),
        center_sub="net",
        segments=[ChartSegment(name, max(amount, 0), ASSET_COLORS[name]) for name, _, amount in parts],
        note=note[:1].upper() + note[1:],
    )


def _comparison_block(ctx: _WealthReadingContext, ben: dict[str, Any]) -> BarsBlock:
    """The net worth beside what people of the same age own."""
    low, high = ben["patrimoine_moyen"]
    if low == high:
        average = [("Moyenne", low, "moyenne tirée vers le haut par les gros patrimoines")]
        said = f"moyenne {_eur(low, 0)}"
    else:
        average = [
            ("Moyenne basse", low, "moyenne tirée vers le haut par les gros patrimoines"),
            ("Moyenne haute", high, "borne haute des estimations"),
        ]
        said = f"moyenne {_eur(low, 0)} à {_eur(high, 0)}"
    bars = [
        ("Toi", ctx.net_worth, "immobilier net, liquidités, bourse, voiture"),
        ("Médiane", ben["patrimoine_median"], f"la moitié des {ben['tranche']} a moins"),
        *average,
    ]
    return BarsBlock(
        title=f"Face aux Français de {ben['tranche']}",
        subtitle="Patrimoine net, en euros",
        unit="€",
        categories=[name for name, _, _ in bars],
        series=[BarSeries("Patrimoine net", NET_WORTH_COLOR, [amount for _, amount, _ in bars])],
        infos=[info for _, _, info in bars],
        note=(
            f"Médiane {_eur(ben['patrimoine_median'], 0)}, {said}. "
            "La médiane est le bon repère : la moyenne est gonflée par les plus gros patrimoines."
        ),
    )


def _wealth_charts_block(ctx: _WealthReadingContext) -> TwoColumnBlock:
    """Asset allocation donut, next to the benchmark comparison bars when there is a benchmark."""
    comparison = [_comparison_block(ctx, ctx.ben)] if ctx.ben else []
    return TwoColumnBlock(blocks=[_allocation_block(ctx), *comparison])


def _emergency_fund_block(ctx: _WealthReadingContext) -> BarsBlock | None:
    """Bars comparing the cash buffer with the median and six months of fixed charges; None with nothing to compare."""
    charges, ben = ctx.charges, ctx.ben if ctx.ben and ctx.ben.get("epargne_mediane") else None
    if not ctx.savings or not (charges or ben):
        return None
    own = "matelas de sécurité + trésorerie freelance" if ctx.is_freelance else "ton épargne disponible"
    bars = [("Ta trésorerie", ctx.savings, own)]
    landmarks = []
    if ben:
        bars.append(
            (f"Épargne médiane {ben['tranche']}", ben["epargne_mediane"], f"la moitié des {ben['tranche']} a moins")
        )
        landmarks.append("à la médiane")
    if charges:
        six_months = f"{EMERGENCY_BUFFER_MONTHS} mois de charges fixes"
        bars.append(
            (six_months, round(charges * EMERGENCY_BUFFER_MONTHS), f"{_eur(charges, 0)} × {EMERGENCY_BUFFER_MONTHS}")
        )
        landmarks.append("à la règle des six mois de charges")
    return BarsBlock(
        title="Ta trésorerie de précaution",
        subtitle="Épargne disponible face " + " et ".join(landmarks),
        unit="€",
        categories=[name for name, _, _ in bars],
        series=[BarSeries("Montant", ASSET_COLORS["Liquidités"], [amount for _, amount, _ in bars])],
        infos=[info for _, _, info in bars],
        note="En indépendant, viser 6 à 12 mois de charges est la norme ; tu es au-dessus, c'est voulu."
        if ctx.is_freelance
        else "Six mois de charges fixes d'avance est le repère courant.",
    )
