"""The home of a service plugged in around this program, behind the same routes as the shortcuts of the Mac."""

from __future__ import annotations

import time
from typing import Any

from api.home.kit import ShortcutStep
from core.given_home import Gesture, ask_state, find_gestures, make_gesture

NO_CONTACT = "ta maison ne répond pas"


def given_state() -> dict[str, Any] | None:
    """The state of the devices, None when nobody answers: the page then keeps what it shows."""
    try:
        return ask_state()
    except OSError:
        return None


def _step(name: str, gesture: Gesture) -> ShortcutStep:
    try:
        make_gesture(gesture)
    except ValueError as error:
        return ShortcutStep(name, ok=False, error=str(error))
    except OSError:
        return ShortcutStep(name, ok=False, error=NO_CONTACT)
    return ShortcutStep(name, ok=True, error="")


def run_given_gesture(name: str, follow_up: str, delay: float) -> dict[str, Any] | None:
    """Turn something on or off, and a second one after `delay` seconds when it is asked; None for an unknown name."""
    names = [name, follow_up] if follow_up else [name]
    try:
        gestures = find_gestures(*names)
    except OSError:
        return {"ok": False, "etapes": [], "erreur": NO_CONTACT}
    if gestures is None:
        return None
    steps = [_step(names[0], gestures[0])]
    if follow_up and steps[0].ok:
        time.sleep(delay)
        steps.append(_step(names[1], gestures[1]))
    failed = next((step.error for step in steps if not step.ok), "")
    return {
        "ok": not failed and len(steps) == len(names),
        "etapes": [step.to_dict() for step in steps],
        "delai": delay if follow_up else None,
        **({"erreur": failed} if failed else {}),
    }
