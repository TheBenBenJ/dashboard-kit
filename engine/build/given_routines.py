"""What the routines of the program around this one wrote last, as the readings at the top of Accueil.

Run inside dashboard-kit, the person writes their own routines there (what to read, what to ask the AI, when). Each
answer they keep on Accueil comes here as plain text.
"""

from __future__ import annotations

import re
from typing import Any

from core.given import given
from core.models import AnalysisBlock, AnalysisPoint

ROUTINES = "routines"  # the kind of data, for `core/given.py`
SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")
BULLETS = " -*•#\t"


def _reading(name: str, text: str) -> dict[str, Any]:
    """An answer as a card: its first sentence is the title, each of the others a point."""
    lines = [line.strip(BULLETS) for line in text.splitlines()]
    title, *others = [part for line in lines if line for part in SENTENCE_END.split(line)] or [name]
    points = [AnalysisPoint(tone="info", title="", text=other) for other in others]
    return AnalysisBlock(eyebrow=name, title=title, points=points).to_dict()


def routine_readings() -> list[dict[str, Any]]:
    """The answers there are, in the order the person chose; a routine that has nothing to say has none."""
    answers = (given(ROUTINES) or {}).get("answers", [])
    return [_reading(answer["name"], answer["text"]) for answer in answers if answer["text"].strip()]
