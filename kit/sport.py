"""The kinds of sessions, whatever the word of the service: « Run », « Course », « EXERCISE_TYPE_RUNNING »."""

from __future__ import annotations

OTHER = "other"
# The kind, its name on the page, and what the services write for it.
KINDS = (
    ("run", "Course", ("run", "course", "jog")),
    ("ride", "Vélo", ("ride", "cycl", "bik", "vélo")),
    ("walk", "Marche", ("walk", "hik", "march", "randonn")),
    ("swim", "Natation", ("swim", "natation")),
    ("strength", "Musculation", ("strength", "weight", "crossfit", "muscu", "force")),
)
NAMES = {kind: name for kind, name, _ in KINDS}


def kind_of(text: str) -> str:
    """The kind a service's word stands for."""
    lowered = text.lower()
    return next((kind for kind, _, words in KINDS if any(word in lowered for word in words)), OTHER)


def name_of(kind: str) -> str:
    """The name of a session nobody named."""
    return NAMES.get(kind, "Séance")
