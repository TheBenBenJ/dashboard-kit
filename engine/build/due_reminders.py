"""The reminders of Accueil about a date or a mileage to come: the car's due dates, the boosters of the vaccines.

Pure: `build_pipeline/tiles.py` reads the logbook and the records, and gives the day.
"""

from __future__ import annotations

import datetime
from typing import Any

from build.context import date_fr
from core.given_records import GivenRecord, latest_first
from core.models import ActionTile

HORIZON_DAYS = 60
URGENT_DAYS = 14
HORIZON_KM = 1500
URGENT_KM = 300


def _days_left(day: str | None, today: datetime.date) -> int | None:
    return (datetime.date.fromisoformat(day) - today).days if day else None


def _distance_text(left_km: float) -> str:
    distance = f"{abs(left_km):,.0f}\u00a0km".replace(",", "\u00a0")
    return f"dans {distance}" if left_km > 0 else f"dépassé de {distance}" if left_km else "maintenant"


def car_due_tiles(logbook: dict[str, Any], mileage: float | None, today: datetime.date) -> list[dict[str, Any]]:
    """One tile per due date of the logbook that is near, by its day or by the car's mileage when it is known."""
    tiles = []
    for due in logbook.get("echeances") or []:
        days = _days_left(due.get("date"), today)
        left_km = due["a_km"] - mileage if due.get("a_km") and mileage else None
        is_day_near = days is not None and days <= HORIZON_DAYS
        is_km_near = left_km is not None and left_km <= HORIZON_KM
        if not is_day_near and not is_km_near:
            continue
        is_urgent = (days is not None and days <= URGENT_DAYS) or (left_km is not None and left_km <= URGENT_KM)
        reasons = [
            date_fr(due["date"], "date+rel") if is_day_near else "",
            _distance_text(left_km) if is_km_near and left_km is not None else "",
        ]
        tiles.append(
            ActionTile(
                theme="voiture",
                section="Voiture",
                icon="voiture",
                title=due["titre"],
                reason=", ou ".join(reason for reason in reasons if reason),
                priority="haute" if is_urgent else "moyenne",
            ).to_dict()
        )
    return tiles


def booster_tiles(records: list[GivenRecord], today: datetime.date) -> list[dict[str, Any]]:
    """One tile per vaccine whose booster is near or late; the last injection written of a vaccine alone counts."""
    last: dict[str, GivenRecord] = {}
    for record in latest_first([item for item in records if item.kind == "vaccine"]):
        last.setdefault(record.text("name").casefold(), record)
    tiles = []
    for record in last.values():
        days = _days_left(record.text("next"), today)
        if days is None or days > HORIZON_DAYS:
            continue
        tiles.append(
            ActionTile(
                theme="pacing",
                section="Vaccins",
                icon="rk-croix",
                title=f"Rappel de vaccin : {record.text('name')}",
                reason=date_fr(record.text("next"), "date+rel"),
                priority="haute" if days <= URGENT_DAYS else "moyenne",
            ).to_dict()
        )
    return tiles
