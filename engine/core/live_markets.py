"""The live market view: today's prices, the portfolio's curve of the day and what happened in it. Pure, no network.

The day starts at midnight in Paris. The events are worked out from the curves at each reading, never stored: every
device sees the same ones, and a restart of the server loses none.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

PERCENT = 100
CURVE_STEP_SECONDS = 300
MAX_EVENTS = 40
INDEX_KIND = "Indice"
DEFAULT_STEP_PCT = 1.0
STEPS_PCT = {INDEX_KIND: 0.5, "ETF": 0.5, "Devise": 0.5}  # calm assets speak at each half percent
PORTFOLIO_STEP_PCT = 0.5
PORTFOLIO_SYMBOL = "portefeuille"
CROSSING, OPENING, CLOSING = "seuil", "ouverture", "cloture"

PricePoint = tuple[int, float]  # epoch seconds, price


@dataclass(slots=True)
class Intraday:
    """The last session of one symbol, as Yahoo gives it."""

    points: list[PricePoint]
    previous_close: float
    session_start: int
    session_end: int

    @property
    def last(self) -> PricePoint:
        """The latest known price."""
        return self.points[-1]

    @property
    def change_pct(self) -> float:
        """Move of the session since the previous close."""
        return (self.last[1] / self.previous_close - 1) * PERCENT

    def is_open(self, now: int) -> bool:
        """Whether the session is under way."""
        return self.session_start <= now < self.session_end

    def is_today(self, midnight: int) -> bool:
        """Whether the symbol was traded since midnight."""
        return self.last[0] >= midnight

    def price_at(self, moment: int, midnight: int) -> float:
        """Price at a moment of today. Before the first trade it is the previous close; with no trade, the last one."""
        if not self.is_today(midnight):
            return self.last[1]
        index = bisect_right(self.points, moment, key=lambda point: point[0])
        return self.points[index - 1][1] if index else self.previous_close


@dataclass(slots=True)
class LiveLine:
    """One line of the list: its latest price, and what is held of it."""

    name: str
    symbol: str
    kind: str
    currency: str | None
    logo: str | None
    quote: Intraday
    value: float | None = None

    def to_dict(self, now: int) -> dict[str, Any]:
        """Serialize with the French wire keys of GET /live/markets."""
        moment, price = self.quote.last
        return {
            "nom": self.name,
            "symbole": self.symbol,
            "classe": self.kind,
            "devise": self.currency,
            "logo": self.logo,
            "dernier": price,
            "var_jour_pct": round(self.quote.change_pct, 2),
            "releve": moment,
            "ouvert": self.quote.is_open(now),
            "valeur": self.value,
        }


@dataclass(slots=True)
class LiveEvent:
    """Something that happened today: a level crossed for the first time, a session that opens or closes."""

    kind: str
    symbol: str
    name: str
    moment: int
    change_pct: float
    price: float | None = None
    currency: str | None = None

    @property
    def key(self) -> str:
        """What the page recognises an event by from one reading to the next."""
        return f"{self.symbol}:{self.kind}:{self.change_pct if self.kind == CROSSING else ''}:{self.moment}"

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the French wire keys of GET /live/markets."""
        return {
            "id": self.key,
            "genre": self.kind,
            "symbole": self.symbol,
            "nom": self.name,
            "publie": self.moment,
            "var_pct": self.change_pct,
            "prix": self.price,
            "devise": self.currency,
        }


@dataclass(slots=True)
class LiveMarkets:
    """The answer of GET /live/markets. Without a held line, the value and its curve stay empty."""

    read_at: int
    lines: list[LiveLine]
    marks: list[LiveLine]
    curve: list[PricePoint] = field(default_factory=list)
    events: list[LiveEvent] = field(default_factory=list)
    holdings: float | None = None  # every held line, one without a live price at its last known one

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the French wire keys of GET /live/markets."""
        value = self.curve[-1][1] if self.curve else None
        start = self.curve[0][1] if self.curve else None
        stocks = [line.quote for line in self.lines if _is_stock(line)]
        ends = [quote.session_end for quote in stocks if quote.is_open(self.read_at)]
        return {
            "lu_a": self.read_at,
            "valeur": value,
            "placements": self.holdings,
            "jour": round(value - start, 2) if value is not None and start is not None else None,
            "jour_pct": round((value / start - 1) * PERCENT, 2) if value and start else None,
            "courbe": [list(point) for point in self.curve],
            "bourse_jusqu_a": max(ends, default=None),
            "lignes": [line.to_dict(self.read_at) for line in self.lines],
            "reperes": [line.to_dict(self.read_at) for line in self.marks],
            "evenements": [event.to_dict() for event in self.events],
        }


def _is_stock(line: LiveLine) -> bool:
    """Whether a line follows the hours of an exchange."""
    return line.kind in ("ETF", "Actions")


def read_quotes(payload: Mapping[str, Any]) -> dict[str, Intraday]:
    """The sessions of a Yahoo « spark » answer, by symbol; a symbol without price is left out."""
    quotes = {}
    for symbol, raw in payload.items():
        if not isinstance(raw, Mapping):
            continue
        prices = zip(raw.get("timestamp") or [], raw.get("close") or [], strict=False)
        points = [(int(moment), float(price)) for moment, price in prices if price]
        if not points or not raw.get("previousClose"):
            continue
        quotes[symbol] = Intraday(
            points=points,
            previous_close=float(raw["previousClose"]),
            session_start=int(raw.get("start") or 0),
            session_end=int(raw.get("end") or 0),
        )
    return quotes


def portfolio_curve(lines: Iterable[LiveLine], midnight: int, now: int) -> list[PricePoint]:
    """Worth of the held lines since midnight, every five minutes and now.

    Each line is worth its value times its price then over its price now: the exchange rate of the day is left out,
    which only touches the lines quoted in dollars.
    """
    held = [line for line in lines if line.value]
    if not held:
        return []
    moments = [*range(midnight, now, CURVE_STEP_SECONDS), now]
    return [
        (
            moment,
            round(
                sum((line.value or 0) * line.quote.price_at(moment, midnight) / line.quote.last[1] for line in held), 2
            ),
        )
        for moment in moments
    ]


def crossings(points: Iterable[PricePoint], reference: float, step: float) -> list[tuple[int, float, float]]:
    """`(moment, level in percent, price)` each time a curve goes further than it ever did today, one level at a time.

    A level is told once: a price that hesitates around +1 % would otherwise fill the list.
    """
    found = []
    highest = lowest = 0
    for moment, price in points:
        level = int((price / reference - 1) * PERCENT / step)
        if level > highest or level < lowest:
            found.append((moment, level * step, price))
            highest, lowest = max(highest, level), min(lowest, level)
    return found


def _line_events(line: LiveLine, midnight: int, now: int) -> list[LiveEvent]:
    """The levels a line crossed today, and the hours of its session when it is an index."""
    quote = line.quote
    if not quote.is_today(midnight):
        return []
    points = [point for point in quote.points if point[0] >= midnight]
    events = [
        LiveEvent(CROSSING, line.symbol, line.name, moment, level, price, line.currency)
        for moment, level, price in crossings(points, quote.previous_close, STEPS_PCT.get(line.kind, DEFAULT_STEP_PCT))
    ]
    if line.kind == INDEX_KIND:
        opening = (points[0][1] / quote.previous_close - 1) * PERCENT
        events.append(LiveEvent(OPENING, line.symbol, line.name, quote.session_start, round(opening, 2)))
        if now >= quote.session_end:
            events.append(LiveEvent(CLOSING, line.symbol, line.name, quote.session_end, round(quote.change_pct, 2)))
    return events


def day_events(lines: Iterable[LiveLine], curve: list[PricePoint], midnight: int, now: int) -> list[LiveEvent]:
    """What happened today, the newest first."""
    events = [event for line in lines for event in _line_events(line, midnight, now)]
    if curve:
        events += [
            LiveEvent(CROSSING, PORTFOLIO_SYMBOL, "Ton portefeuille", moment, level, value, "EUR")
            for moment, level, value in crossings(curve, curve[0][1], PORTFOLIO_STEP_PCT)
        ]
    return sorted(events, key=lambda event: (-event.moment, event.name))[:MAX_EVENTS]
