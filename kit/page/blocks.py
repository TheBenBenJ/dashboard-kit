"""What the page draws: its blocks and its lists, in Python names, with the French keys its scripts read."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

Wire = dict[str, Any]


def _present(**values: Any) -> Wire:
    """Only what has a value: the page tests whether a key is there."""
    return {key: value for key, value in values.items() if value not in (None, "", False)}


def documents_block(capability: str) -> Wire:
    """The last card of a part made of records: the documents they come from, and the way to add some."""
    return {"type": "ecran", "nom": "documents", "besoin": capability}


@dataclass(frozen=True, slots=True)
class Mark:
    """One line of a day: an appointment. `before` and `after` say that it also covers the day before or after."""

    title: str
    start: str = ""
    end: str = ""
    place: str = ""
    calendar: str = ""
    before: bool = False
    after: bool = False

    def to_strip(self) -> Wire:
        """The form of the week on the home page."""
        detail = " · ".join(filter(None, (self.place, self.calendar)))
        line = {"cat": "agenda", "heure": self.start, "titre": self.title, "theme": "a-traiter"}
        return {**line, **_present(fin=self.end, detail=detail)}

    def to_calendar(self) -> Wire:
        """The form of the calendar."""
        line = {"cat": "agenda", "titre": self.title}
        hours = _present(heure=self.start, fin=self.end, avant=self.before, apres=self.after)
        return {**line, **hours, **_present(lieu=self.place, detail=self.calendar)}


@dataclass(frozen=True, slots=True)
class Point:
    """One line of a reading, or of the summary of a card."""

    title: str
    value: str = ""
    text: str = ""
    icon: str = ""
    tint: str = ""
    tone: str = "info"

    def to_dict(self) -> Wire:
        """Serialize for the page."""
        line = {"ton": self.tone, "titre": self.title}
        return {**line, **_present(valeur=self.value, texte=self.text, ico=self.icon, teinte=self.tint)}


@dataclass(frozen=True, slots=True)
class Reading:
    """A text of the AI, or the summary of a screen when `hidden`: the home page alone reads it then."""

    title: str
    points: list[Point] = field(default_factory=list)
    eyebrow: str = ""
    part: str = ""
    hidden: bool = False

    def to_dict(self) -> Wire:
        """Serialize for the page."""
        points = [point.to_dict() for point in self.points]
        extra = _present(sur_titre=self.eyebrow, partie=self.part, masque_rubrique=self.hidden)
        return {"type": "analyse", "titre": self.title, "points": points, **extra}


@dataclass(frozen=True, slots=True)
class Figure:
    """One tile of the home page; `theme` is the screen it opens."""

    label: str
    value: str
    note: str = ""
    theme: str = ""
    icon: str = ""
    tint: str = ""
    bars: tuple[float, ...] = ()

    def to_dict(self) -> Wire:
        """Serialize for the page."""
        visual = {"type": "barres", "vals": list(self.bars)} if any(self.bars) else None
        extra = _present(note=self.note, theme=self.theme, ico=self.icon, teinte=self.tint, visuel=visual)
        return {"libelle": self.label, "valeur": self.value, **extra}


@dataclass(frozen=True, slots=True)
class Tile:
    """One line of « Rappels »; `mail` is the item it stands for, `screen` what it opens."""

    title: str
    reason: str
    rubric: str
    screen: str
    mail: str = ""
    priority: str = "basse"

    def to_dict(self) -> Wire:
        """Serialize for the page."""
        line = {"titre": self.title, "motif": self.reason, "rubrique": self.rubric, "theme": self.screen}
        return {**line, "priorite": self.priority, **_present(ref=self.mail)}


@dataclass(frozen=True, slots=True)
class Task:
    """One task of the person; `due` is a day, `weekly` comes back every week, `products` is its shopping list."""

    id: str
    label: str
    due: str = ""
    weekly: bool = False
    products: list[str] = field(default_factory=list)

    def to_dict(self, *, done: bool = False, note: str = "") -> Wire:
        """Serialize for the page."""
        line = {"cle": self.id, "libelle": self.label, "fait": done, "auto": False, "supprimable": True}
        more = _present(sous=note, liste=self.products or None)
        return {**line, "ponctuelle": not self.weekly, "echeance": self.due or None, **more}


@dataclass(frozen=True, slots=True)
class Theme:
    """One screen of the menu."""

    id: str
    title: str
    blocks: list[Wire] = field(default_factory=list)
    parts: tuple[tuple[str, str], ...] = ()

    def to_dict(self) -> Wire:
        """Serialize for the page."""
        parts = [{"id": ident, "titre": title} for ident, title in self.parts]
        return {"id": self.id, "titre": self.title, "blocs": self.blocks, **_present(parties=parts or None)}
