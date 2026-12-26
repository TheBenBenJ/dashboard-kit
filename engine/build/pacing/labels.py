"""French labels of days and post-effort windows used by the pacing theme and the health builders.

Today comes from `datetime.date.today()`, which the tests patch through `datetime.date`. `build.pacing`
re-exports every name.
"""

from __future__ import annotations

import datetime
from typing import Any

from build.context import date_fr
from build.health.shared import SHORT_WEEKDAYS


def relative_day_label(iso: str, short: bool = False) -> str:
    """Format an ISO date relative to today (`aujourd'hui`, `demain`, `hier`) or French short/full day."""
    day = datetime.date.fromisoformat(iso)
    delta = (day - datetime.date.today()).days
    if delta == 0:
        return "aujourd'hui"
    if delta == 1:
        return "demain"
    if delta == -1:
        return "hier"
    return f"{SHORT_WEEKDAYS[day.weekday()]}. {day.day}" if short else date_fr(day)


def day_in_sentence(iso: str) -> str:
    """Format a day inside a French sentence (`hier`, `le dim. 15 nov.`)."""
    label = relative_day_label(iso)
    return label if label in ("aujourd'hui", "demain", "hier") else "le " + label


def until_label(iso: str) -> str:
    """Format an upper bound date (`jusqu'à demain`, `jusqu'au jeu. 19 nov.`)."""
    label = relative_day_label(iso)
    return ("jusqu'à " if label in ("aujourd'hui", "demain", "hier") else "jusqu'au ") + label


def until_wake_label(iso: str, short: bool = False) -> str:
    """Format the closing morning of a post-effort window (`jusqu'à demain matin`, `jusqu'au réveil du ...`)."""
    label = relative_day_label(iso, short)
    if label == "demain":
        return "jusqu'à demain matin"
    if label == "aujourd'hui":
        return "jusqu'à ce matin"
    return f"jusqu'au réveil du {label}"


def since_window_label(n: int) -> str:
    """Format the lookback phrase for an n-day post-effort window including today."""
    return {1: "depuis hier", 2: "depuis avant-hier"}.get(n, f"ces {n + 1} derniers jours")


def window_cause_label(window: dict[str, Any], ceiling_bpm: int | None = None) -> str:
    """Format the cause that opened a post-effort window (effort, screen load, PEM, or combined)."""
    if window["cause"] == "malaise":
        return f"après le malaise noté {day_in_sentence(window['depuis'])}"
    if ceiling_bpm is None:
        day_label = relative_day_label(window["depuis"])
        return (
            "après la journée chargée "
            + ("et le malaise " if window.get("malaise") else "")
            + {"hier": "d'hier", "aujourd'hui": "d'aujourd'hui"}.get(day_label, "du " + day_label)
        )
    charge = (
        f"{window['min']} min au-dessus de {ceiling_bpm} bpm"
        if window["cause"] == "effort"
        else f"{window['ecran_h']:g} h d'écran"
    )
    return (
        f"après {charge} "
        + ("et le malaise noté " if window.get("malaise") else "")
        + day_in_sentence(window["depuis"])
    )


def current_window_label(window: dict[str, Any]) -> str:
    """Format an active post-effort window summary, mentioning PEM when present."""
    return f"fenêtre post-effort {until_wake_label(window['fin'])}" + (
        f", après le malaise noté {day_in_sentence(window['depuis'])}" if window.get("malaise") else ""
    )


def stage_held(days_without: int, target_days: int) -> bool:
    """Whether the stage's count of days without malaise has reached its target.

    Past the target the count keeps going: shown as « 28 / 21 » it read as a counter gone wrong, so the figures say the
    days and that the stage is held instead.
    """
    return target_days > 0 and days_without >= target_days


def stage_days_value(days_without: int, target_days: int) -> str:
    """The figure of days without malaise: « 12 / 21 » on the way, « 28 jours » once the stage is held."""
    if stage_held(days_without, target_days):
        return f"{days_without} jour{'s' if days_without > 1 else ''}"
    return f"{days_without} / {target_days}"
