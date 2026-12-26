"""Number and date formatting shared by the loan and wealth builders (euros, thousands, French dates)."""

from __future__ import annotations

import datetime
from typing import Any

from build.formatters import MONTH_ABBREVIATIONS, MONTH_NAMES, THOUSAND
from core.models import serialize

COMPACT_K_THRESHOLD = 10_000


def _eur(amount: float, decimals: int = 2) -> str:
    """Format a euro value with French spacing and decimal comma."""
    return f"{amount:,.{decimals}f}".replace(",", " ").replace(".", ",") + " €"


def _fmt_k(amount: float) -> str:
    """Format amounts >= 10 k€ compactly in k€, otherwise as whole euros."""
    return f"{amount / THOUSAND:.0f} k€" if amount >= COMPACT_K_THRESHOLD else _eur(amount, 0)


def _fr1(value: float) -> str:
    """Format a decimal ratio to 1 French decimal place, dropping trailing ',0'."""
    return str(round(value, 1)).replace(".", ",").replace(",0", "")


def _full_date(day: datetime.date) -> str:
    """Format a date as '24 novembre 2026' (French month name)."""
    return f"{day.day}{'er' if day.day == 1 else ''} {MONTH_NAMES[day.month - 1]} {day.year}"


def _short_date(day: datetime.date) -> str:
    """Format a date as '24 nov. 2026' (French abbreviated month)."""
    return f"{day.day} {MONTH_ABBREVIATIONS[day.month - 1]} {day.year}"


def _entry_date(entry: dict[str, Any]) -> datetime.date:
    """Parse the ISO `date` field of a car plan entry."""
    return datetime.date.fromisoformat(entry["date"])


def _tag_section(blocks: list[Any], section: str) -> list[dict[str, Any]]:
    """Serialize blocks and tag each top-level block with its sub-tab `partie`."""
    serialized = serialize(blocks)
    for block in serialized:
        block["partie"] = section
    return serialized
