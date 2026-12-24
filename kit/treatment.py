"""The rules of a stock of medicines: what is left on a day, and the last dose. It counts, it never advises."""

from __future__ import annotations

from datetime import date, timedelta

from kit.shapes import Medicine

ROUNDING = 1e-9  # a third of a tablet is not exact in binary


def left_on(medicine: Medicine, day: date) -> float | None:
    """What is left on a day, the doses of that day taken; None when nobody counted."""
    if medicine.left is None or not medicine.amount:
        return medicine.left
    passed = max(0, (day - date.fromisoformat(medicine.left_day)).days)
    return max(0.0, medicine.left - medicine.amount * (passed // medicine.period))


def last_dose(medicine: Medicine) -> date | None:
    """The day of the last whole dose; None when it is taken as needed, or when nobody counted.

    Nobody says on which day a weekly or a monthly one is taken: this is then the last day surely covered.
    """
    if medicine.left is None or not medicine.amount:
        return None
    doses = int(medicine.left / medicine.amount + ROUNDING)
    return date.fromisoformat(medicine.left_day) + timedelta(days=doses * medicine.period)
