"""What is personal in the pacing: the symptoms the journal follows, their warning signs and the stages of the plan.

They come from `config/pacing.json`, written with a doctor for one person: the rules (`build/pacing`) are the same for
everyone, these are not. Without the file, a short common list of symptoms and one stage without any heavy day.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from core.paths import config_path

PLAN_FILENAME = "pacing.json"
DEFAULT_ICON = "activite"

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Symptom:
    """A symptom of the journal: its key in the store, its names, and how it is felt when it starts."""

    key: str
    name: str
    short: str
    sign: str = ""
    icon: str = DEFAULT_ICON

    @classmethod
    def from_wire(cls, raw: dict[str, Any]) -> Symptom:
        """One entry of `symptomes`; the short name is the name, in lower case, unless it is given."""
        name = str(raw["nom"])
        short = str(raw.get("court") or name.lower())
        return cls(str(raw["cle"]), name, short, str(raw.get("signe") or ""), str(raw.get("icone") or DEFAULT_ICON))


DEFAULT_SYMPTOMS = (
    Symptom("fatigue", "Fatigue", "fatigue", icon="rk-batterie"),
    Symptom("brouillard", "Brouillard mental", "brouillard", "Brouillard qui monte", "fog"),
    Symptom("douleurs", "Douleurs", "douleurs", "Douleurs qui montent"),
    Symptom("sommeil", "Sommeil non réparateur", "sommeil", "Sommeil qui ne répare pas", "rk-lit"),
)
DEFAULT_STAGES: dict[str, dict[str, Any]] = {
    "1": {"nom": "Palier 1 · Stabiliser", "chargees_max": 0, "semaine": [], "a_eviter": "Aucune journée chargée."}
}
DEFAULT_STOP_SIGNS = "un symptôme qui monte"


@dataclass(frozen=True, slots=True)
class PacingPlan:
    """The personal part of the pacing, typed."""

    symptoms: tuple[Symptom, ...] = DEFAULT_SYMPTOMS
    watched: tuple[str, ...] = ("brouillard", "douleurs", "sommeil")  # keys whose sign is watched after an effort
    morning: tuple[str, ...] = ("brouillard", "douleurs")  # keys the morning check repeats
    stop_signs: str = DEFAULT_STOP_SIGNS
    hrv_floor_ms: int = 0  # a night under it is a signal whatever the baseline; none unless it is known
    stages: dict[str, dict[str, Any]] | None = None

    @classmethod
    def from_wire(cls, raw: dict[str, Any]) -> PacingPlan:
        """The plan described by the content of `config/pacing.json`."""
        return cls(
            symptoms=tuple(Symptom.from_wire(entry) for entry in raw["symptomes"]),
            watched=tuple(raw.get("surveiller") or ()),
            morning=tuple(raw.get("matin") or ()),
            stop_signs=str(raw.get("arret") or DEFAULT_STOP_SIGNS),
            hrv_floor_ms=int(raw.get("vfc_plancher_ms") or 0),
            stages=raw.get("paliers") or None,
        )

    def named(self, keys: tuple[str, ...]) -> list[Symptom]:
        """The symptoms of these keys, in the order of the keys."""
        by_key = {symptom.key: symptom for symptom in self.symptoms}
        return [by_key[key] for key in keys if key in by_key]

    @property
    def signs_text(self) -> str:
        """The watched signs in one sentence."""
        signs = [symptom.sign for symptom in self.named(self.watched) if symptom.sign]
        return ", ".join([*signs[:1], *(sign[0].lower() + sign[1:] for sign in signs[1:])]) + "."


@lru_cache(maxsize=1)
def pacing_plan() -> PacingPlan:
    """The plan of this installation, read once per process; the common one when the file is missing or unreadable."""
    path = config_path(PLAN_FILENAME)
    if not path.exists():
        return PacingPlan()
    try:
        return PacingPlan.from_wire(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.warning("pacing settings unread (%s): %s", path, error)
        return PacingPlan()
