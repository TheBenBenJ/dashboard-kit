"""Time-scale variants of the market blocks sent to the page (`periodes` of `cours`, `barres` and `lignes`)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.models import LineSeries


@dataclass(slots=True)
class QuotePeriod:
    """The curve of a quote on one time scale and its variation in percent."""

    key: str
    label: str
    change_pct: float
    points: list[list[Any]]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front."""
        return {"id": self.key, "libelle": self.label, "variation_pct": self.change_pct, "points": self.points}


@dataclass(slots=True)
class BarsPeriod:
    """The bars of a `BarsBlock` on one time scale."""

    key: str
    label: str
    categories: list[str]
    values: list[float]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front."""
        return {"id": self.key, "libelle": self.label, "categories": self.categories, "valeurs": self.values}


@dataclass(slots=True)
class LinesPeriod:
    """The curves of a `LinesBlock` on one time scale."""

    key: str
    label: str
    series: list[LineSeries]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front."""
        return {"id": self.key, "libelle": self.label, "series": [entry.to_dict() for entry in self.series]}
