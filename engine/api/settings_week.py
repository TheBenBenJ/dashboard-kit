"""The settings ticked on a week: the meals something covers (a day, 0 for Monday, and a meal), or some of its days."""

from __future__ import annotations

from typing import Any

WEEK, DAYS = "semaine", "jours"  # the types of these fields
DAYS_PER_WEEK = 7
MEALS = ("midi", "soir")


def validate_week(field: dict[str, Any], value: Any) -> list[list[Any]]:
    """The pairs sent by the page, in the order of the week, each once; ValueError names the setting."""
    if not isinstance(value, list):
        raise ValueError(f"repas attendus pour {field['libelle']}")
    chosen = set()
    for pair in value:
        if not isinstance(pair, list) or len(pair) != len(("day", "meal")):
            raise ValueError(f"{field['libelle']} : repas illisible")
        day, meal = pair
        if type(day) is not int or not 0 <= day < DAYS_PER_WEEK or meal not in MEALS:
            raise ValueError(f"{field['libelle']} : repas inconnu")
        chosen.add((day, meal))
    return [list(pair) for pair in sorted(chosen)]


def validate_days(field: dict[str, Any], value: Any) -> list[int]:
    """The days sent by the page, in the order of the week, each once; ValueError names the setting."""
    if not isinstance(value, list) or any(type(day) is not int or not 0 <= day < DAYS_PER_WEEK for day in value):
        raise ValueError(f"jours attendus pour {field['libelle']}")
    return sorted(set(value))
