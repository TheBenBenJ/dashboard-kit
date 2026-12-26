"""The medical records of the program around this one, as sections of the file shown to the doctor.

It arranges what the papers say, the most recent first. It never says whether a result is good or bad.
"""

from __future__ import annotations

from collections.abc import Callable

from build.context import date_fr
from build.formatters import plural
from build.health.treatment_models import DossierSection
from core.given_records import GivenRecord, latest_first

TYPES = {"allergy": "Allergie", "illness": "Maladie", "surgery": "Opération"}


def _dated(record: GivenRecord, key: str = "day") -> str:
    return date_fr(record.text(key), "date") if record.text(key) else ""


def _said(name: str, *facts: str) -> str:
    """« Name : fact, fact »."""
    known = ", ".join(fact for fact in facts if fact)
    return f"{name} : {known}" if known else name


def _condition(record: GivenRecord) -> str:
    kind = TYPES.get(record.text("type"), "")
    is_said = kind.casefold() in record.text("name").casefold()  # « Allergie au pollen » needs no « Allergie »
    return _said(record.text("name"), "" if is_said else kind, record.text("since"), record.text("note"))


def _visit(record: GivenRecord) -> str:
    said = _said(record.text("who"), _dated(record), record.text("role"), record.text("reason"))
    asked = f"À demander : {record.text('ask')}" if record.text("ask") else ""
    return ". ".join(part for part in (said, record.text("summary"), asked) if part)


def _vaccine(record: GivenRecord) -> str:
    booster = f"rappel le {_dated(record, 'next')}" if record.text("next") else ""
    return _said(record.text("name"), _dated(record), booster)


def _carer(record: GivenRecord) -> str:
    return _said(record.text("name"), record.text("role"), record.text("phone"), record.text("place"))


def _results(records: list[GivenRecord]) -> list[str]:
    """The last value of each measure, with the one before it."""
    by_name: dict[str, list[GivenRecord]] = {}
    for record in latest_first(records):
        by_name.setdefault(record.text("name").casefold(), []).append(record)
    lines = []
    for last, *before in by_name.values():
        reference = f"référence {last.text('range')}" if last.text("range") else ""
        earlier = f"avant {before[0].text('value')}" if before else ""
        lines.append(_said(last.text("name"), last.text("value"), reference, _dated(last), earlier, last.text("note")))
    return lines


def _each(line: Callable[[GivenRecord], str]) -> Callable[[list[GivenRecord]], list[str]]:
    return lambda records: [line(record) for record in latest_first(records)]


SECTIONS = (
    ("condition", "Antécédents et allergies", "rk-stetho", _each(_condition)),
    ("result", "Résultats", "rk-coeur", _results),
    ("visit", "Consultations", "agenda", _each(_visit)),
    ("vaccine", "Vaccins", "rk-croix", _each(_vaccine)),
    ("carer", "Soignants", "rk-tel", _each(_carer)),
)


def medical_sections(records: list[GivenRecord]) -> list[DossierSection]:
    """One section per kind of record somebody wrote."""
    sections = []
    for kind, title, icon, lines_of in SECTIONS:
        lines = lines_of([record for record in records if record.kind == kind])
        if lines:
            sections.append(DossierSection(title, icon, plural(len(lines), "ligne"), lines))
    return sections
