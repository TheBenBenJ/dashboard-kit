"""The sessions of the week somebody trains by: the programme's file, or what they typed in the settings of Forme.

`config/programme-sport.json` holds a programme with its history and its running plan. Who has none types sessions
from the page (`sport.seances`): a name, its days, its exercises. Both give the same shape, so that nothing after this
door knows where the programme comes from.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.exercise_names import known_exercise
from core.paths import ROOT, config_path

PROGRAM_FILE, SETTINGS_FILE = "programme-sport.json", "routine-config.json"
STRENGTH, CARDIO = "muscu", "cardio"
PACE, DISTANCE, FORMAT = "Allure", "Distance", "Format"


@dataclass(slots=True)
class TypedExercise:
    """An exercise, or a figure of a run: its name, the group shown beside it, its sheet when it is a known one."""

    name: str
    group: str = ""
    reference: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the shape of the file."""
        return {"groupe": self.group, "nom": self.name, **({"ref": self.reference} if self.reference else {})}


@dataclass(slots=True)
class TypedSession:
    """A session of the settings."""

    name: str
    category: str
    days: list[int]
    exercises: list[TypedExercise] = field(default_factory=list)

    @property
    def detail(self) -> str:
        """The groups a strength session works, « Pecs, dos »: the figures of a run speak for themselves."""
        if self.category == CARDIO:
            return ""
        groups = list(dict.fromkeys(exercise.group for exercise in self.exercises if exercise.group))
        return ", ".join(groups).capitalize()

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the shape of the file."""
        exercises = [exercise.to_dict() for exercise in self.exercises]
        return {"nom": self.name, "cat": self.category, "detail": self.detail, "exercices": exercises}


def _run_figure(text: str) -> TypedExercise:
    """A line of a run under the word that says what it is: a pace, a distance, or how it goes."""
    if re.search(r"\d\s*[:'’]\s*\d\d|/\s*km", text):
        return TypedExercise(text, PACE)
    return TypedExercise(text, DISTANCE if re.fullmatch(r"[\d,. àa-]+\s*km", text.strip()) else FORMAT)


def _strength_exercise(name: str) -> TypedExercise:
    known = known_exercise(name)
    return TypedExercise(name, known.group, known.reference) if known else TypedExercise(name)


def _typed_session(line: Mapping[str, Any]) -> TypedSession:
    category = CARDIO if line.get("cat") == CARDIO else STRENGTH
    read = _run_figure if category == CARDIO else _strength_exercise
    exercises = [read(str(text)) for text in line.get("exercices") or []]
    return TypedSession(str(line["nom"]), category, list(line.get("jours") or []), exercises)


def typed_program(lines: Iterable[Mapping[str, Any]]) -> dict[str, Any] | None:
    """The programme made of the typed sessions, None when none has a day. Two on the same day: the first one stays."""
    sessions = [_typed_session(line) for line in lines if line.get("nom")]
    days: dict[int, str] = {}
    for session in sessions:
        for day in session.days:
            days.setdefault(day, session.name)
    if not days:
        return None
    by_name = {session.name: session.to_dict() for session in reversed(sessions)}
    kept = [by_name[name] for name in dict.fromkeys(session.name for session in sessions)]
    return {"seances": kept, "plan": {str(day): days[day] for day in sorted(days)}}


def has_program_file(root: Path = ROOT) -> bool:
    """Whether the programme is kept in its own file: the page then only chooses the day of each session."""
    return config_path(PROGRAM_FILE, root=root).exists()


def read_program(root: Path = ROOT) -> dict[str, Any] | None:
    """The programme followed, None for who has none. A damaged file raises, as any other setting."""
    if has_program_file(root):
        program: dict[str, Any] = json.loads(config_path(PROGRAM_FILE, root=root).read_text(encoding="utf-8"))
        return program
    settings = config_path(SETTINGS_FILE, root=root)
    if not settings.exists():
        return None
    return typed_program((json.loads(settings.read_text(encoding="utf-8")).get("sport") or {}).get("seances") or [])
