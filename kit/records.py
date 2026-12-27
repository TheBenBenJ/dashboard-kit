"""The records (« fiches ») a part of the dashboard is made of: a loan, a car, a consultation.

The person writes them, or accepts those an AI read in their documents (`kit/intake.py`). Nobody else fills them: what
is checked here is what a form or a model may have written wrong. `provider.json` declares the kinds (`records`).
"""

from __future__ import annotations

import math
import re
import secrets
from collections.abc import Callable, Iterable
from datetime import date
from typing import Any

from kit.contract import Context, Field, Kind, ProviderError
from kit.shapes import Record, RecordsData
from kit.wording import counted

MAX_RECORDS, MAX_PAPERS = 300, 200
LINE_CHARS, TEXT_CHARS, ABOUT_CHARS = 160, 6000, 4000  # a long receipt fits in a text
MOST = 1e9
YEARS = (1900, 2100)
HOURS, MINUTES = 24, 60
NUMBER = re.compile(r"-?\d+(\.\d+)?")
DAY = re.compile(r"(\d{4})-(\d{1,2})(?:-(\d{1,2}))?|(\d{1,2})[/.](\d{1,2})[/.](\d{4})")
TIME = re.compile(r"(\d{1,2})\s*(?::|h|$)\s*(\d{2})?", re.IGNORECASE)
ID_BYTES = 4
Data = dict[str, Any]


def _number(item: Field, text: str) -> float | int:
    """« 1 234,56 € », « 3,45 % » or « 240 mois » as a number."""
    plain = re.sub(r"[\s\u00a0\u202f']", "", text).replace("\u2212", "-")
    if "," in plain:
        plain = plain.replace(".", "").replace(",", ".")
    found = NUMBER.match(plain)
    value = float(found.group()) if found else math.nan
    if not abs(value) <= MOST:
        raise ProviderError(f"{item.label} : écris un nombre")
    return int(value) if value == int(value) else value


def _day(item: Field, text: str) -> str:
    """A day, whether it was written « 2024-03-05 », « 05/03/2024 » or « 2024-03 », which is its first day."""
    found = DAY.fullmatch(text.strip())
    if found:
        year, month, day = (found[1], found[2], found[3] or "1") if found[1] else (found[6], found[5], found[4])
        try:
            read = date(int(year), int(month), int(day))
        except ValueError:
            read = None
        if read and YEARS[0] <= read.year <= YEARS[1]:
            return read.isoformat()
    raise ProviderError(f"{item.label} : écris une date, par exemple 05/03/2024")


def _time(item: Field, text: str) -> str:
    """An hour, whether it was written « 14:30 », « 14h30 » or « 9 h »."""
    found = TIME.fullmatch(text.strip())
    if found and int(found[1]) < HOURS and int(found[2] or 0) < MINUTES:
        return f"{int(found[1]):02d}:{found[2] or '00'}"
    raise ProviderError(f"{item.label} : écris une heure, par exemple 14:30")


def _choice(item: Field, text: str) -> str:
    """The value of a choice, whether its value or its label was written."""
    wanted = text.casefold()
    found = next((one.value for one in item.options if wanted in (one.value.casefold(), one.label.casefold())), "")
    if not found:
        raise ProviderError(f"{item.label} : choisis une réponse de la liste")
    return found


READS: dict[str, Callable[[Field, str], Any]] = {
    **dict.fromkeys(("number", "money", "percent"), _number),
    "day": _day,
    "time": _time,
    "select": _choice,
    "text": lambda _, text: " ".join(text.split())[:LINE_CHARS],
    "textarea": lambda _, text: text[:TEXT_CHARS],
}


def value_of(item: Field, given: Any) -> Any:
    """What was written in a field, in its own type; None when it is empty."""
    text = str(given).strip() if given not in (None, "") else ""
    return READS[item.type](item, text) if text else None


def cleaned(kind: Kind, given: Data) -> Data:
    """The values of a record as they are kept; ProviderError names the field that cannot be read."""
    values = {item.key: value_of(item, given.get(item.key)) for item in kind.fields}
    missing = next((item.label for item in kind.fields if item.required and values[item.key] is None), "")
    if missing:
        raise ProviderError(f"il manque : {missing.lower()}")
    return {key: value for key, value in values.items() if value is not None}


def kind_of(kinds: Iterable[Kind], ident: object) -> Kind:
    """The kind of this name."""
    found = next((kind for kind in kinds if kind.id == ident), None)
    if found is None:
        raise ProviderError("ce type de fiche n'existe pas")
    return found


def same_as(kind: Kind, values: Data, records: Iterable[Data]) -> str:
    """The id of the record already there under the same name: a new paper corrects it instead of adding another."""
    wanted = _named(kind, values)
    return next(
        (item["id"] for item in records if item["kind"] == kind.id and _named(kind, item["values"]) == wanted), ""
    )


def _named(kind: Kind, values: Data) -> tuple[str, ...]:
    """What tells a record from the others of its kind."""
    return tuple(str(values.get(key, "")).casefold() for key in (kind.title, *kind.apart))


def _saved(kinds: tuple[Kind, ...], kept: Data, change: Data) -> Data:
    """One record more, or the new content of one; None of the others moves."""
    records, ident = kept.get("records", []), str(change.get("id") or "")
    known = next((item for item in records if item["id"] == ident), None)
    kind = kind_of(kinds, known["kind"] if known else change.get("kind"))
    raw_given = change.get("values")
    given = raw_given if isinstance(raw_given, dict) else {}
    # What a paper does not say stays; an emptied field of the form is sent, and goes.
    values = cleaned(kind, {**known["values"], **given} if known else given)
    paper = str(change.get("paper") or (known or {}).get("paper", ""))
    record = {"id": ident if known else secrets.token_hex(ID_BYTES), "kind": kind.id, "values": values, "paper": paper}
    if known:
        return {**kept, "records": [record if item["id"] == ident else item for item in records]}
    if len(records) >= MAX_RECORDS:
        raise ProviderError(f"la rubrique est pleine : {counted(MAX_RECORDS, 'fiche', 'fiches')} au plus")
    return {**kept, "records": [*records, record]}


def changed(kinds: tuple[Kind, ...], kept: Data, change: Data) -> Data | None:
    """What is kept after one gesture of the page; None when the record belongs to another list."""
    action, ident = change.get("action"), change.get("id")
    if ident and all(item["id"] != ident for item in kept.get("records", [])):
        return None
    if action == "remove":
        return {**kept, "records": [item for item in kept["records"] if item["id"] != ident]}
    if action == "save":
        return _saved(kinds, kept, change)
    raise ProviderError("action inconnue")


def shown(item: Field, value: Any) -> str:
    """A value in words, for an AI or for a line."""
    if item.type == "select":
        return next((one.label for one in item.options if one.value == value), str(value))
    unit = {"money": "€", "percent": "%"}.get(item.type, item.unit)
    return " ".join(filter(None, (str(value), unit)))


def in_words(kind: Kind, values: Data) -> dict[str, str]:
    """A record under the names a person gives to its fields."""
    return {item.label: shown(item, values[item.key]) for item in kind.fields if values.get(item.key) is not None}


class Written:
    """What stands for the `provider.py` of a part made of records: there is no service to read."""

    def __init__(self, kinds: tuple[Kind, ...]) -> None:
        self._kinds = {kind.id: kind for kind in kinds}

    def records(self, kept: Data) -> list[Data]:
        """The records of a list, as they are kept."""
        return list(kept.get("records", []))

    def collect(self, context: Context) -> RecordsData:
        """The records of a list, as the screens and the routines read them."""
        records = []
        for item in context.received.get("records", []):
            kind = self._kinds.get(item["kind"])
            if kind:  # a plugin may have dropped one since
                said = {"Fiche": kind.name, **in_words(kind, item["values"])}
                records.append(Record(f"{context.connection}.{item['id']}", kind.id, item["values"], said))
        return RecordsData(records, context.received.get("about", ""), context.settings)

    def test(self, context: Context) -> str:
        """Whether the list is ready, and what it holds."""
        count = len(context.received.get("records", []))
        if count:
            return f"{counted(count, 'fiche', 'fiches')} dans cette rubrique."
        return "La rubrique est prête : importe un document, ou écris une première fiche."
