"""The routines a person writes: what the AI reads, what it is asked, when, and where its answer goes."""

from __future__ import annotations

import secrets
import threading
import time
from dataclasses import asdict, dataclass, replace
from typing import Any

from kit.capabilities import BY_ID, CAPABILITIES
from kit.connections import NAME_CHARS, Connections
from kit.contract import ProviderError
from kit.schedule import AT, EVERY, NEW, Schedule

MODES = (EVERY, AT, NEW)
INSTRUCTION_CHARS = 4000
AGENDA_DAYS, MAX_AGENDA_DAYS = 2, 30


@dataclass(frozen=True, slots=True)
class Routine:
    """One routine. `reads` holds capabilities (all their services) or connections (that one only)."""

    id: str
    name: str
    instruction: str
    reads: tuple[str, ...]
    schedule: Schedule
    ai: str = ""  # a connection; empty: the first AI plugged in
    notify: tuple[str, ...] = ()
    agenda_days: int = AGENDA_DAYS
    fresh: bool = True  # whether the services are read again just before
    quiet: bool = False  # whether it stays silent when nothing deserves attention
    since: float = 0  # when its rhythm was chosen: an hour already gone that day is not caught up

    def to_dict(self) -> dict[str, Any]:
        """Serialize for `config.json` and the page."""
        return {**asdict(self), "schedule": self.schedule.to_dict()}


@dataclass(frozen=True, slots=True)
class Template:
    """A routine ready to be adapted."""

    routine: Routine
    summary: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize for the page."""
        return {**self.routine.to_dict(), "summary": self.summary}


DAY = Routine(
    "routine-day",
    "Résumé du jour",
    "Résume ma journée en quatre phrases au plus. Commence par ce qui demande une action aujourd'hui, avec les heures, "
    "puis le reste d'utile.",
    ("calendar", "weather", "news"),
    Schedule(AT, hours=("07:30",)),
)
TEMPLATES = (
    Template(DAY, "Chaque matin, ce qui t'attend."),
    Template(
        Routine(
            "tomorrow",
            "Préparer demain",
            "Dis-moi ce qui m'attend demain : le premier rendez-vous, les déplacements, la météo. Termine par ce que "
            "je peux préparer ce soir.",
            ("calendar", "weather"),
            Schedule(AT, hours=("20:00",)),
        ),
        "Le soir, un coup d'œil sur le lendemain.",
    ),
    Template(
        Routine(
            "mail",
            "Mails à traiter",
            "Dis-moi quels mails attendent une réponse ou une action de ma part, avec l'expéditeur. Ignore les "
            "publicités et les lettres d'information.",
            ("mail",),
            Schedule(NEW, minutes=30, start="08:00", end="20:00"),
            quiet=True,
        ),
        "Quand un mail arrive, seulement s'il demande quelque chose.",
    ),
    Template(
        Routine(
            "press",
            "Revue de presse",
            "Choisis les cinq sujets les plus importants et résume chacun en une phrase. Regroupe les articles qui "
            "parlent de la même chose.",
            ("news",),
            Schedule(AT, hours=("12:30",)),
        ),
        "Les sujets importants, sans les doublons.",
    ),
    Template(
        Routine(
            "week",
            "Ma semaine",
            "Présente ma semaine jour par jour, une ligne par jour. Signale les journées chargées et les conflits "
            "d'horaires.",
            ("calendar", "weather"),
            Schedule(AT, hours=("18:00",), days=(7,)),
            agenda_days=8,
        ),
        "Le dimanche soir, les sept jours à venir.",
    ),
    Template(
        Routine(
            "budget",
            "Point budget",
            "Fais le point sur mes dernières opérations : les plus gros montants, les abonnements, ce qui sort de "
            "l'ordinaire. Reste factuel.",
            ("bank",),
            Schedule(AT, hours=("18:00",), days=(5,)),
        ),
        "Une fois par semaine, ce qui est sorti du compte.",
    ),
    Template(Routine("own", "", "", (), Schedule(AT, hours=("08:00",))), "Ta consigne, tes services, ton rythme."),
)


def _texts(value: Any) -> tuple[str, ...]:
    return tuple(dict.fromkeys(str(item) for item in value)) if isinstance(value, list | tuple) else ()


def stored(raw: dict[str, Any]) -> Routine:
    """A routine as `config.json` holds it."""
    schedule = Schedule.from_payload(raw.get("schedule"), MODES)
    lists = {key: _texts(raw.get(key)) for key in ("reads", "notify")}
    return Routine(**{**raw, **lists, "schedule": schedule})


class Routines:
    """Reads and changes the routines of one dashboard."""

    def __init__(self, connections: Connections) -> None:
        self._connections = connections
        self._lock = threading.Lock()

    def all(self) -> list[Routine]:
        """The saved routines; a new dashboard starts with the summary of the day."""
        raw = self._connections.config()["routines"]
        return [DAY] if raw is None else [stored(item) for item in raw]

    def find(self, ident: str) -> Routine | None:
        """One routine, None when it is gone."""
        return next((routine for routine in self.all() if routine.id == ident), None)

    def draft(self, payload: dict[str, Any]) -> Routine:
        """Read the page's form; ProviderError says what is missing."""
        name = str(payload.get("name") or "").strip()[:NAME_CHARS]
        instruction = str(payload.get("instruction") or "").strip()
        if not name or not instruction:
            raise ProviderError("il manque : " + ("Nom" if not name else "Consigne"))
        if len(instruction) > INSTRUCTION_CHARS:
            raise ProviderError(f"la consigne dépasse {INSTRUCTION_CHARS} caractères")
        reads = self._known(payload.get("reads"), {item.id for item in CAPABILITIES if item.shape}, shaped=True)
        if not reads:
            raise ProviderError("choisis au moins une chose à lire")
        days = payload.get("agenda_days")
        return Routine(
            id=str(payload.get("id") or ""),
            name=name,
            instruction=instruction,
            reads=reads,
            schedule=Schedule.from_payload(payload.get("schedule"), MODES),
            ai=next(iter(self._known([payload.get("ai")], set(), "ai")), ""),
            notify=self._known(payload.get("notify"), set(), "notify"),
            agenda_days=min(max(days, 1), MAX_AGENDA_DAYS) if isinstance(days, int) else AGENDA_DAYS,
            fresh=bool(payload.get("fresh", True)),
            quiet=bool(payload.get("quiet", False)),
        )

    def _known(self, given: Any, words: set[str], capability: str = "", *, shaped: bool = False) -> tuple[str, ...]:
        """What is given and exists: some words, and the connections of a capability (or of any that has data)."""
        allowed = set(words)
        for connection in self._connections.all():
            served = self._connections.manifest(connection).capability
            if served == capability or (shaped and BY_ID[served].shape):
                allowed.add(connection.id)
        return tuple(item for item in _texts(given) if item in allowed)

    def save(self, draft: Routine) -> Routine:
        """Add a routine, or replace the one that has this id."""
        with self._lock:
            routines = self.all()
            before = next((item for item in routines if item.id == draft.id), None)
            if draft.id and before is None:
                raise ProviderError("cette routine n'existe plus")
            kept = before is not None and before.schedule == draft.schedule
            saved = replace(
                draft,
                id=draft.id or f"routine-{secrets.token_hex(4)}",
                since=before.since if before and kept else time.time(),
            )
            changed = [saved if item.id == saved.id else item for item in routines]
            self._write(changed if before else [*routines, saved])
        return saved

    def delete(self, ident: str) -> None:
        """Forget a routine."""
        with self._lock:
            self._write([item for item in self.all() if item.id != ident])

    def _write(self, routines: list[Routine]) -> None:
        self._connections.change_config(routines=[item.to_dict() for item in routines])
