"""What the person ticks, writes and sorts on the page: tasks, mails set aside, budgets, moved expenses.

The scripts of the page keep their small choices (order of a list, box ticked…) in the browser and send each of them
here, so that every device shows the same.
"""

from __future__ import annotations

import re
import secrets
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any

from kit.contract import ProviderError
from kit.page.blocks import Task
from kit.store import Store

FILE = "page.json"
LABEL_CHARS, KEY_CHARS, VALUE_CHARS, NAME_CHARS = 80, 200, 4000, 60
MAX_MARKS, MAX_TASKS, MAX_PRODUCTS = 4000, 200, 120
MARK_DAYS = 60  # a dated box is forgotten after that
MONTH = re.compile(r"\d{4}-(0[1-9]|1[0-2])")
DATED_MARK = re.compile(r"perso:(\d{4}-\d{2}-\d{2}):")


@dataclass(slots=True)
class Choices:
    """Everything kept. `marks` are the choices of the scripts, as they are; the money ones are by operation."""

    marks: dict[str, str] = field(default_factory=dict)
    tasks: list[Task] = field(default_factory=list)
    muted: list[str] = field(default_factory=list)  # senders the person does not want to see
    budgets: dict[str, float] = field(default_factory=dict)  # by category, for a month
    hidden: list[str] = field(default_factory=list)
    moved: dict[str, str] = field(default_factory=dict)  # the month an operation counts for
    categories: dict[str, str] = field(default_factory=dict)  # by operation
    merchants: dict[str, str] = field(default_factory=dict)  # by label, for the operations to come

    def is_done(self, week: str, task: Task) -> bool:
        """Whether a task was ticked for a week."""
        return self.marks.get(f"perso:tache:{week}:{task.id}") == "1"

    def is_over(self, week: str, task: Task) -> bool:
        """Whether a task that does not come back was already done in another week."""
        ends = f":{task.id}"
        others = (key for key, value in self.marks.items() if value == "1" and key.endswith(ends))
        return not task.weekly and any(key.startswith("perso:tache:") and week not in key for key in others)


def _day(text: Any) -> str:
    """A day (YYYY-MM-DD), empty when there is none."""
    try:
        return date.fromisoformat(str(text or "")).isoformat()
    except ValueError:
        return ""


class ChoiceBook:
    """Reads and changes the choices. Every method may raise ProviderError, whose text is shown."""

    def __init__(self, store: Store) -> None:
        self._store = store

    def read(self) -> Choices:
        """The choices as they are."""
        raw = self._store.read(FILE, {})
        return Choices(**{**raw, "tasks": [Task(**task) for task in raw.get("tasks", [])]})

    def _change(self, change: Any) -> Any:
        with self._store.guard:
            choices = self.read()
            answer = change(choices)
            self._store.write(FILE, asdict(choices))
        return answer

    def marks(self) -> dict[str, str]:
        """The small choices of every device."""
        return self.read().marks

    def mark(self, payload: dict[str, Any], today: date) -> dict[str, Any]:
        """Keep one choice (`k`, `v`) or several (`cles`); an empty value forgets it."""
        given = payload.get("cles") if isinstance(payload.get("cles"), dict) else {payload.get("k"): payload.get("v")}
        oldest = f"{today - timedelta(MARK_DAYS)}"

        def change(choices: Choices) -> None:
            for key, value in (given or {}).items():
                if not isinstance(key, str) or not key.startswith("perso:") or len(key) > KEY_CHARS:
                    continue
                if value is None:
                    choices.marks.pop(key, None)
                else:
                    choices.marks[key] = str(value)[:VALUE_CHARS]
            dated = {key: found[1] for key in choices.marks if (found := DATED_MARK.match(key))}
            kept = {key: value for key, value in choices.marks.items() if dated.get(key, oldest) >= oldest}
            choices.marks = dict(list(kept.items())[-MAX_MARKS:])

        self._change(change)
        return {"ok": True}

    def tick(self, payload: dict[str, Any]) -> dict[str, Any]:
        """A task or a mail done, on every device; `ignorer` also sets its sender aside."""
        key, day = str(payload.get("cle") or "")[:KEY_CHARS], _day(payload.get("date"))
        is_task = key.startswith("tache:")
        name, value = (f"perso:{key}", "1") if is_task else (f"perso:fait:{key}", day)
        sender = str(payload.get("expediteur") or "").strip().lower()[:NAME_CHARS]

        def change(choices: Choices) -> None:
            if payload.get("fait"):
                choices.marks[name] = value
            else:
                choices.marks.pop(name, None)
            if payload.get("ignorer") and sender and sender not in choices.muted:
                choices.muted.append(sender)

        self._change(change)
        return {"ok": True}

    def task(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Add, move or remove a task; answers the one added."""
        actions = {"ajouter": self._add, "deplacer": self._move, "supprimer": self._remove}
        action = actions.get(str(payload.get("action")))
        if action is None:
            raise ProviderError("action inconnue")
        return {"ok": True, **action(payload)}

    def _add(self, payload: dict[str, Any]) -> dict[str, Any]:
        label = " ".join(str(payload.get("libelle") or "").split())[:LABEL_CHARS]
        if not label:
            raise ProviderError("écris d'abord la tâche")
        weekly = payload.get("chaque_semaine") is True
        raw_products = payload.get("liste")
        products = raw_products if isinstance(raw_products, list) else []
        named = [str(name).strip()[:LABEL_CHARS] for name in products[:MAX_PRODUCTS]]
        added = Task(f"task-{secrets.token_hex(4)}", label, _day(payload.get("echeance")), weekly, named)

        def change(choices: Choices) -> None:
            choices.tasks = [*choices.tasks, added][-MAX_TASKS:]

        self._change(change)
        return {"tache": added.to_dict()}

    def _move(self, payload: dict[str, Any]) -> dict[str, Any]:
        def change(choices: Choices) -> None:
            moved = {"due": _day(payload.get("vers"))}
            choices.tasks = [
                Task(**{**asdict(task), **moved}) if task.id == payload.get("cle") else task for task in choices.tasks
            ]

        self._change(change)
        return {}

    def _remove(self, payload: dict[str, Any]) -> dict[str, Any]:
        def change(choices: Choices) -> None:
            choices.tasks = [task for task in choices.tasks if task.id != payload.get("cle")]

        self._change(change)
        return {}

    def set_budget(self, payload: dict[str, Any]) -> dict[str, Any]:
        """The amount a category may spend each month; none takes its budget away."""
        name, amount = str(payload.get("nom") or "")[:NAME_CHARS], payload.get("mois")
        if not name or not (amount is None or isinstance(amount, int | float)):
            raise ProviderError("montant illisible")

        def change(choices: Choices) -> None:
            choices.budgets.pop(name, None)
            if amount is not None and amount >= 0:
                choices.budgets[name] = round(float(amount), 2)

        self._change(change)
        return {"ok": True}

    def hide_expense(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Leave an operation out of the sums, or count it again."""
        ident = str(payload.get("id") or "")

        def change(choices: Choices) -> None:
            others = [item for item in choices.hidden if item != ident]
            choices.hidden = [*others, ident] if payload.get("masque") else others

        self._change(change)
        return {"ok": True}

    def move_expense(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Count an operation in another month; no month puts it back where it was."""
        ident, month = str(payload.get("id") or ""), str(payload.get("mois") or "")

        def change(choices: Choices) -> None:
            choices.moved.pop(ident, None)
            if MONTH.fullmatch(month):
                choices.moved[ident] = month

        self._change(change)
        return {"ok": True}

    def sort_expense(self, payload: dict[str, Any], label: str) -> dict[str, Any]:
        """Give a category to an operation, and to the next ones of the same `label` when it is asked."""
        ident, name = str(payload.get("id") or ""), str(payload.get("categorie") or "")[:NAME_CHARS]
        if not ident or not name:
            raise ProviderError("catégorie illisible")

        def change(choices: Choices) -> None:
            choices.categories[ident] = name
            if payload.get("marchand") and label:
                choices.merchants[label] = name

        self._change(change)
        return {"ok": True}
