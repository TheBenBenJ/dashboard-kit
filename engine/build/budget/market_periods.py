"""Time scales of the Finances charts (24 h to 5 years), built from the histories of the market collector."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from build.formatters import PERCENT, basket
from core.market_models import BarsPeriod, LinesPeriod, QuotePeriod
from core.market_series import history_start_if_short, thin, weekly_with_daily, window, window_stamps
from core.models import LineSeries

MIN_CURVE_POINTS = 3
MAX_CURVE_POINTS = 90  # a card's curve is 200 px wide and eleven cards carry five curves each


@dataclass(slots=True, frozen=True)
class _Scale:
    """One choice of the time scale: its wire id, its label, its length and the history it is read in."""

    key: str
    label: str
    days: int
    history: str


SCALES = (
    _Scale("24h", "24 h", 1, "intraday"),
    _Scale("1s", "1 sem.", 7, "intraday"),
    _Scale("1m", "1 mois", 30, "annee"),
    _Scale("1a", "1 an", 365, "annee"),
    _Scale("5a", "5 ans", 1826, "cinq_ans"),
)


def _history(quote: dict[str, Any], scale: _Scale) -> list[list[Any]]:
    """The history a scale is read in; the weekly one is carried to the last daily close."""
    histories = quote.get("historique") or {}
    points = histories.get(scale.history) or []
    if scale.history == "cinq_ans" and points:
        return weekly_with_daily(points, histories.get("annee") or [])
    return points


def _points(quote: dict[str, Any], scale: _Scale) -> list[list[Any]]:
    """The points of a quote on a scale, empty when its history is too short for a curve."""
    points = window(_history(quote, scale), scale.days)
    return points if len(points) >= MIN_CURVE_POINTS else []


def _comparable_points(quote: dict[str, Any], scale: _Scale) -> list[list[Any]]:
    """The points of a quote that covers the whole scale: bars never compare 2 years of a line with 5 of another."""
    points = _points(quote, scale)
    return [] if history_start_if_short(points, scale.days) else points


def _label(scale: _Scale, points: list[list[Any]]) -> str:
    """The scale's label, or « Depuis AAAA » when the points start well after it."""
    start = history_start_if_short(points, scale.days)
    return f"Depuis {start[:4]}" if start else scale.label


def _change_pct(quote: dict[str, Any], scale: _Scale, points: list[list[Any]]) -> float:
    """Variation from the first point of the scale to the last known price, in percent.

    Over 24 h, an exchange-traded line takes the change of the day: the last 15-minute bar of the day before is not its
    official close, and the card would contradict the « Jour » column. Cryptos trade all day: 24 h is 24 h.
    """
    if scale.days == 1 and quote.get("classe") != "Crypto" and "var_jour_pct" in quote:
        return quote["var_jour_pct"]
    return round((quote["dernier"] / points[0][1] - 1) * PERCENT, 2)


def quote_cards(quotes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The quotes as the page reads them: their raw histories replaced by one thinned curve per scale."""
    cards = []
    for quote in quotes:
        card = {key: value for key, value in quote.items() if key != "historique"}
        periods = [
            QuotePeriod(
                scale.key, _label(scale, points), _change_pct(quote, scale, points), thin(points, MAX_CURVE_POINTS)
            ).to_dict()
            for scale in SCALES
            if (points := _points(quote, scale))
        ]
        if periods:
            card["periodes"] = periods
        cards.append(card)
    return cards


def performance_periods(quotes: list[dict[str, Any]]) -> list[BarsPeriod]:
    """Variation of every line on each scale, best first."""
    periods = []
    for scale in SCALES:
        rows = [
            (quote["nom"], _change_pct(quote, scale, points))
            for quote in quotes
            if (points := _comparable_points(quote, scale))
        ]
        if rows:
            periods.append(_bars(scale, sorted(rows, key=lambda row: -row[1])))
    return periods


def drawdown_periods(quotes: list[dict[str, Any]]) -> list[BarsPeriod]:
    """Distance of every line to its highest price of each scale, furthest first."""
    periods = []
    for scale in SCALES:
        rows = [
            (quote["nom"], round((quote["dernier"] / _highest(quote, points) - 1) * PERCENT, 1))
            for quote in quotes
            if (points := _comparable_points(quote, scale))
        ]
        if rows:
            periods.append(_bars(scale, sorted(rows, key=lambda row: row[1])))
    return periods


def _highest(quote: dict[str, Any], points: list[list[Any]]) -> float:
    """Highest price of the scale, the last known price included."""
    return max(quote["dernier"], *(price for _, price in points))


def _bars(scale: _Scale, rows: list[tuple[str, float]]) -> BarsPeriod:
    """The bars of one scale from `(line name, percent)` rows."""
    return BarsPeriod(scale.key, scale.label, [name for name, _ in rows], [value for _, value in rows])


def basket_periods(classes: dict[str, list[dict[str, Any]]], colors: dict[str, str]) -> list[LinesPeriod]:
    """Base-100 curve of each asset class on each scale, over the stamps every line has."""
    lines = [line for group in classes.values() for line in group]
    periods = []
    for scale in SCALES:
        histories = {line["nom"]: _history(line, scale) for line in lines}
        shared = set.intersection(*({stamp for stamp, _ in points} for points in histories.values()))
        kept = window_stamps(sorted(shared), scale.days)
        if len(kept) < MIN_CURVE_POINTS:
            continue
        stamps = set(kept)
        series = []
        for name, group in classes.items():
            windowed = [
                {**line, "serie": [point for point in histories[line["nom"]] if point[0] in stamps]} for line in group
            ]
            series.append(LineSeries(name, colors.get(name, "serie-1"), thin(basket(windowed), MAX_CURVE_POINTS)))
        periods.append(LinesPeriod(scale.key, _label(scale, [[stamp, None] for stamp in kept]), series))
    return periods
