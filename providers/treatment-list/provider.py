"""The medicines the person writes in the page: nothing is read outside, everything stays in the data folder."""

import math
import secrets
from collections.abc import Callable
from dataclasses import asdict, replace
from datetime import date
from typing import Any

from kit.contract import Context, ProviderError
from kit.shapes import USUAL_UNIT, Medicine, TreatmentData
from kit.treatment import end_of, left_on
from kit.wording import counted

MAX_MEDICINES, TEXT_CHARS = 60, 80
MOST_UNITS, MOST_TAKEN, LEAST_TAKEN = 2000, 50, 0.25
PERIODS = (1, 7, 30)  # days: a dose each day, each week or each month
WARNING_DAYS = (1, 90)
REFILL_DAYS, RENEWAL_DAYS = 10, 21
SHORT_DAYS = 28  # a prescription this short, not renewed, is a treatment that ends with it
MOST_RENEWALS = 12
AS_NEEDED = "0"
FORM = ("name", "usage", "unit", "amount", "box", "prescriber", "until", "stops")
Data = dict[str, Any]


def _text(given: Data, key: str) -> str:
    return " ".join(str(given.get(key) or "").split())[:TEXT_CHARS]


def _number(given: Data, key: str, label: str, most: int, least: float = 0) -> float | None:
    """A quantity, or None when the field is empty."""
    if given.get(key) in (None, ""):
        return None
    try:
        value = float(str(given[key]).replace(",", "."))
    except ValueError as error:
        raise ProviderError(f"{label} : écris un nombre") from error
    if not math.isfinite(value) or not least <= value <= most:
        raise ProviderError(f"{label} : écris un nombre entre {least:g} et {most}".replace("0.25", "0,25"))
    return value


def _day(given: Data, key: str, label: str) -> str:
    try:
        return date.fromisoformat(str(given[key])).isoformat() if given.get(key) else ""
    except ValueError as error:
        raise ProviderError(f"{label} : date illisible") from error


def _counted(medicine: Medicine, left: float | None, today: date) -> Medicine:
    """The same medicine with what is left today."""
    return replace(medicine, left=left, left_day="" if left is None else today.isoformat())


def _written(given: Data, known: Medicine | None, today: date) -> Medicine:
    """The medicine of the form, new or changed."""
    name = _text(given, "name")
    if not name:
        raise ProviderError("écris d'abord le nom du médicament")
    period = given.get("period")
    box = _number(given, "box", "une boîte en contient", MOST_UNITS)
    usage = _text(given, "usage")
    unit = _text(given, "unit") or USUAL_UNIT
    amount = _number(given, "amount", "tu en prends", MOST_TAKEN, LEAST_TAKEN) if period else None
    step = int(period) if period in PERIODS else 1
    box_count = int(box) if box else None
    prescriber = _text(given, "prescriber")
    until = _day(given, "until", "fin de l'ordonnance")
    stops = _day(given, "stops", "fin du traitement")
    left = _number(given, "left", "il t'en reste", MOST_UNITS)
    if known is None:
        fresh = Medicine(
            id=secrets.token_hex(4),
            name=name,
            usage=usage,
            unit=unit,
            amount=amount,
            period=step,
            box=box_count,
            prescriber=prescriber,
            until=until,
            stops=stops,
        )
        return _counted(fresh, left, today)
    changed = replace(
        known,
        name=name,
        usage=usage,
        unit=unit,
        amount=amount,
        period=step,
        box=box_count,
        prescriber=prescriber,
        until=until,
        stops=stops,
    )
    # The form shows an estimate: sent back as it was, the day it was really counted stays, with its weekly dose.
    is_same = left == left_on(known, today) and (known.amount, known.period) == (changed.amount, changed.period)
    return changed if is_same else _counted(changed, left, today)


def _recounted(change: Data, known: Medicine, today: date) -> Medicine:
    left = _number(change, "left", "il t'en reste", MOST_UNITS)
    if left is None:
        raise ProviderError("écris combien il t'en reste")
    return _counted(known, left, today)


def _with_a_box(_: Data, known: Medicine, today: date) -> Medicine:
    if not known.box:
        raise ProviderError("écris d'abord combien une boîte en contient")
    return _counted(known, min((left_on(known, today) or 0) + known.box, MOST_UNITS), today)


def _from_record(values: Data, known: Medicine | None, today: date) -> Data:
    """What was read in a prescription, in the words of the form; what it does not say stays as it was."""
    given: Data = {"period": 1}
    if known:
        given = {**asdict(known), "left": left_on(known, today), "period": known.period if known.amount else None}
    given |= values
    if "period" in values:
        given["period"] = int(values["period"]) or None
    return given


def _saved(change: Data, known: Medicine | None, today: date) -> Medicine:
    """The medicine of the form of the page, or the one of a record."""
    values = change.get("values")
    given = _from_record(values, known, today) if isinstance(values, dict) else change.get("medicine") or {}
    medicine, paper = _written(given, known, today), str(change.get("paper") or "")
    return replace(medicine, paper=paper) if paper else medicine


CHANGES: dict[str, Callable[[Data, Medicine, date], Medicine | None]] = {
    "save": _saved,
    "count": _recounted,
    "box": _with_a_box,
    "remove": lambda *_: None,
}


def _medicines(kept: Data) -> list[Medicine]:
    return [Medicine(**item) for item in kept.get("medicines", [])]


def edit(context: Context, kept: Data, change: Data) -> Data | None:
    """The list after one gesture in the page; None when the medicine belongs to another list."""
    medicines, today, ident = _medicines(kept), context.now.date(), change.get("id")
    action = CHANGES.get(str(change.get("action")))
    if action is None:
        raise ProviderError("action inconnue")
    if not ident:
        if change["action"] != "save":
            return None
        if len(medicines) >= MAX_MEDICINES:
            raise ProviderError(f"la liste est pleine : {MAX_MEDICINES} médicaments au plus")
        medicines.append(_saved(change, None, today))
    elif all(item.id != ident for item in medicines):
        return None
    else:
        changed = [action(change, item, today) if item.id == ident else item for item in medicines]
        medicines = [item for item in changed if item]
    return {"medicines": [asdict(item) for item in medicines]}


def records(kept: Data) -> list[Data]:
    """The list as records (`provider.json`), for the settings and to know the medicines a prescription renews."""
    found = []
    for item in _medicines(kept):
        values = {key: value for key, value in asdict(item).items() if key in FORM and value not in (None, "")}
        period = str(item.period) if item.amount else AS_NEEDED
        found.append({"id": item.id, "kind": "medicine", "values": {**values, "period": period}, "paper": item.paper})
    return found


def settle(values: Data) -> Data:
    """How long a prescription goes: worked out here from its date, its length and its renewals, not by the AI."""
    if not values.get("written") or not values.get("lasts"):
        return values
    day, renewals = date.fromisoformat(values["written"]), min(int(values.get("renewals", 0)), MOST_RENEWALS)
    until = end_of(day, values["lasts"], 1 + max(renewals, 0))
    if until is None:
        return values
    is_short = renewals == 0 and (until - day).days < SHORT_DAYS
    return {**values, "until": until.isoformat(), **({"stops": until.isoformat()} if is_short else {})}


def _warning(context: Context, key: str, default: int) -> int:
    least, most = WARNING_DAYS
    return min(max(context.number(key, default), least), most)


def collect(context: Context) -> TreatmentData:
    """The list, with whom it is for and the pharmacy."""
    who = context.text("who")
    return TreatmentData(
        medicines=[replace(item, who=who) for item in _medicines(context.received)],
        pharmacy=context.text("pharmacy"),
        phone=context.text("phone"),
        refill_days=_warning(context, "refill_days", REFILL_DAYS),
        renewal_days=_warning(context, "renewal_days", RENEWAL_DAYS),
    )


def test(context: Context) -> str:
    """Whether the list is ready, and what it holds."""
    count = len(_medicines(context.received))
    if count:
        return f"{counted(count, 'médicament', 'médicaments')} dans ta liste."
    return "Ta liste est prête. Enregistre, puis ajoute tes médicaments dans l'écran « Traitement »."
