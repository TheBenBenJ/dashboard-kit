"""Demo Finances theme of the captures: invented quotes in the collector's format, drawn by the real builders.

Why a module of its own: the time scales only show on data shaped exactly like the collector's, with one line too
short for 5 years. Everything is invented and deterministic; the caller gives the date.
"""

from __future__ import annotations

import datetime
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build.budget.market_periods import (  # noqa: E402
    basket_periods,
    drawdown_periods,
    performance_periods,
    quote_cards,
)
from build.budget.portfolio import (  # noqa: E402
    MARKET_CLASS_COLORS,
    market_lines_table,
    portfolio_charts_block,
    quote_unit,
)
from build.formatters import INDEX_BASE, basket  # noqa: E402
from core.models import (  # noqa: E402
    BarsBlock,
    ChartSegment,
    DonutBlock,
    LinesBlock,
    LineSeries,
    NoteBlock,
    QuotesBlock,
    Theme,
    TwoColumnBlock,
)

YEAR_DAYS = 365
FIVE_YEARS_WEEKS = 261
QUARTER_DAYS = 92
MONTH_DAYS = 30
INTRADAY_DAYS = 7
INTRADAY_STEP_MINUTES = 15
MINUTES_PER_DAY = 1440
SWING_PERIOD_DAYS = 47  # length of the invented ups and downs
SHORT_LISTING = datetime.date(2024, 1, 8)  # the line listed too late for 5 years


@dataclass(slots=True, frozen=True)
class _DemoLine:
    """One invented line: its identity, its monthly plan and the shape of its price."""

    name: str
    symbol: str
    asset_class: str
    monthly_eur: int
    last: float
    yearly_growth: float  # 0.12: 12 % a year
    swing: float  # share of the price the ups and downs move
    listed: datetime.date | None = None
    held: float = 0  # euros the line is worth
    gain: float = 0  # euros gained since it was bought

    def price(self, age_days: float) -> float:
        """Price `age_days` before today; today's is `last`."""
        trend = (1 + self.yearly_growth) ** (-age_days / YEAR_DAYS)
        wave = 1 + self.swing * math.sin(age_days * math.tau / SWING_PERIOD_DAYS)
        return round(self.last * trend * wave, 2 if self.last > 10 else 4)

    def valuation(self, today: datetime.date) -> dict[str, Any]:
        """The wire fields of a held line, none for a market landmark."""
        if not self.held:
            return {}
        percent = round(self.gain / (self.held - self.gain) * 100, 2)
        return {
            "valeur": self.held,
            "plus_value": self.gain,
            "plus_value_pct": percent,
            "valorise_le": today.isoformat(),
        }


DEMO_LINES = (
    _DemoLine("ETF Monde", "DEMO.PA", "ETF", 200, 112.4, 0.11, 0.03, held=2400, gain=210),
    _DemoLine("ETF Récent", "NEUF.PA", "ETF", 100, 148.2, 0.16, 0.04, SHORT_LISTING, held=1300, gain=164),
    _DemoLine("Bitcoin", "BTC-EUR", "Crypto", 60, 78450.0, 0.35, 0.11, held=850, gain=-155),
    _DemoLine("Ethereum", "ETH-EUR", "Crypto", 40, 2890.0, -0.08, 0.14, held=420, gain=-61),
)
DEMO_MARKS = (
    _DemoLine("CAC 40", "DEMO-CAC", "Indice", 0, 8120.4, 0.06, 0.02),
    _DemoLine("S&P 500", "DEMO-SP", "Indice", 0, 6890.2, 0.12, 0.03),
    _DemoLine("Euro en dollars", "EURUSD=X", "Devise", 0, 1.1712, -0.02, 0.01),
)


def _daily_closes(line: _DemoLine, today: datetime.date) -> list[list[Any]]:
    """One year of daily closes ending today."""
    return [[(today - datetime.timedelta(days=age)).isoformat(), line.price(age)] for age in range(YEAR_DAYS, -1, -1)]


def _weekly_closes(line: _DemoLine, today: datetime.date) -> list[list[Any]]:
    """Five years of Monday closes, fewer for a line listed since."""
    monday = today - datetime.timedelta(days=today.weekday())
    mondays = (monday - datetime.timedelta(weeks=weeks) for weeks in range(FIVE_YEARS_WEEKS, -1, -1))
    return [[day.isoformat(), line.price((today - day).days)] for day in mondays if day >= (line.listed or day)]


def _intraday_prices(line: _DemoLine, today: datetime.date) -> list[list[Any]]:
    """One week of 15-minute prices ending today at noon."""
    noon = datetime.datetime.combine(today, datetime.time(12))
    steps = INTRADAY_DAYS * MINUTES_PER_DAY // INTRADAY_STEP_MINUTES
    ages = (datetime.timedelta(minutes=step * INTRADAY_STEP_MINUTES) for step in range(steps, -1, -1))
    return [[(noon - age).isoformat(timespec="minutes"), line.price(age.total_seconds() / 86400)] for age in ages]


def _change_pct(line: _DemoLine, since: float) -> float:
    """Change from the price `since` to the last one, in percent."""
    return round((line.last / since - 1) * 100, 2)


def _quote(line: _DemoLine, today: datetime.date) -> dict[str, Any]:
    """The line as `web-data.json` holds it once named by the configuration."""
    year = _daily_closes(line, today)
    quarter = year[-QUARTER_DAYS:]
    return {
        "nom": line.name,
        "symbole": line.symbol,
        "classe": line.asset_class,
        "devise": "EUR",
        "mensualite": line.monthly_eur,
        "dernier": line.last,
        "var_jour_pct": _change_pct(line, year[-2][1]),
        "var_1m_pct": _change_pct(line, year[-MONTH_DAYS - 1][1]),
        "var_3m_pct": _change_pct(line, quarter[0][1]),
        "plus_haut_3m": max(price for _, price in quarter),
        "serie": quarter,
        **line.valuation(today),
        "historique": {
            "intraday": _intraday_prices(line, today),
            "annee": year,
            "cinq_ans": _weekly_closes(line, today),
            "cinq_ans_du": today.isoformat(),
        },
    }


def _curves_block(quotes: list[dict[str, Any]]) -> LinesBlock:
    """ETF against cryptos, base 100."""
    classes: dict[str, list[dict[str, Any]]] = {}
    for quote in quotes:
        classes.setdefault(quote["classe"], []).append(quote)
    return LinesBlock(
        title="ETF contre cryptos, base 100",
        subtitle="Paniers pondérés par tes mensualités",
        reference=INDEX_BASE,
        series=[LineSeries(name, MARKET_CLASS_COLORS[name], basket(group)) for name, group in classes.items()],
        periods=basket_periods(classes, MARKET_CLASS_COLORS),
    )


def _bars_block(quotes: list[dict[str, Any]]) -> TwoColumnBlock:
    """Performance and distance to the highest price."""
    by_month = sorted(quotes, key=lambda quote: -quote["var_1m_pct"])
    lows = sorted(quotes, key=lambda quote: quote["dernier"] / quote["plus_haut_3m"])
    return TwoColumnBlock(
        [
            BarsBlock(
                title="Performance par ligne",
                subtitle="Variation du cours, en %",
                orientation="horizontale",
                signed=True,
                unit="%",
                categories=[quote["nom"] for quote in by_month],
                values=[quote["var_1m_pct"] for quote in by_month],
                periods=performance_periods(by_month),
            ),
            BarsBlock(
                title="Écart au plus haut",
                subtitle="Où en est chaque ligne par rapport à son sommet récent, en %",
                orientation="horizontale",
                unit="%",
                categories=[quote["nom"] for quote in lows],
                values=[round((quote["dernier"] / quote["plus_haut_3m"] - 1) * 100, 1) for quote in lows],
                periods=drawdown_periods(lows),
            ),
        ]
    )


def _monthly_donut(quotes: list[dict[str, Any]]) -> DonutBlock:
    """Monthly payments by class."""
    by_class: dict[str, float] = {}
    for quote in quotes:
        by_class[quote["classe"]] = by_class.get(quote["classe"], 0) + quote["mensualite"]
    total = f"{sum(by_class.values()):.0f} €"
    return DonutBlock(
        title=f"Où vont tes {total} par mois",
        subtitle="Versements mensuels par classe d'actifs",
        unit="€",
        center=total,
        center_sub="par mois",
        segments=[ChartSegment(name, value, MARKET_CLASS_COLORS[name]) for name, value in by_class.items()],
    )


def demo_finances_theme(today: datetime.date) -> dict[str, Any]:
    """The Finances tab of a demo capture, in wire form; its reading comes from `capture_demo_home`."""
    quotes = [_quote(line, today) for line in DEMO_LINES]
    marks = [{**quote, "devise": quote_unit(quote)} for quote in (_quote(line, today) for line in DEMO_MARKS)]
    blocks = [
        portfolio_charts_block(quotes),
        TwoColumnBlock([_monthly_donut(quotes), _curves_block(quotes)]),
        QuotesBlock("Mon portefeuille", quote_cards(quotes)),
        _bars_block(quotes),
        QuotesBlock("Repères de marché", quote_cards(marks)),
        market_lines_table(quotes),
        NoteBlock("Cours inventés pour les captures."),
    ]
    return Theme(id="finances", title="Finances", summary=None, blocks=blocks).to_dict()
