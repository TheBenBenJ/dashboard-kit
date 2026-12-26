"""Treatments and pacing journal mutators of the POST routes (stock of medicine, daily symptoms)."""

from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any

from api.state import LOCK_PACING, LOCK_TREATMENTS, PACING_JOURNAL_FILE, SYMPTOMS
from core.around import tell_around
from core.clock import paris_today
from core.follow_ups import ID_PREFIX as FOLLOW_UP_PREFIX
from core.follow_ups import due_follow_ups, read_follow_ups
from core.given import given
from core.given_treatment import CHANGE_PATH, TREATMENT, list_change
from core.json_store import write_text_atomic
from core.paths import store_path
from core.problem_answers import mark_follow_up

PRIVATE_FILE_MODE = 0o600
TREATMENT_REMAINING_MAX = 2000  # units left in a box
TREATMENT_PER_DAY_RANGE = (1, 30)  # units taken per day
PACING_PAST_DAYS = 7  # a pacing entry may be written for today and this many days before
SYMPTOM_SCALE_MAX = 3  # symptoms are rated 0 to 3
SCREEN_HOURS_MAX = 18
PACING_NOTE_MAX_CHARS = 280


def _is_int_in_range(value: Any, low: float, high: float) -> bool:
    """Whether `value` is a non-boolean whole number within [low, high]."""
    return (
        not isinstance(value, bool) and isinstance(value, (int, float)) and int(value) == value and low <= value <= high
    )


def _save_treatments(path: Path, data: dict[str, Any]) -> None:
    """Write traitements.json atomically with owner-only permissions."""
    write_text_atomic(path, json.dumps(data, ensure_ascii=False, indent=1), mode=PRIVATE_FILE_MODE)


def _update_treatment_reminder(path: Path, data: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """Tick or untick a reminder."""
    reminder = next((x for x in data.get("rappels") or [] if x.get("id") == body.get("rappel")), None)
    if not reminder or not isinstance(body.get("fait"), bool):
        raise ValueError("rappel inconnu")
    reminder["fait"] = datetime.date.today().isoformat() if body["fait"] else None
    _save_treatments(path, data)
    return {"rappel": reminder["id"], "fait": reminder.get("fait")}


def _update_treatment_fraction(
    path: Path, data: dict[str, Any], med: dict[str, Any], body: dict[str, Any]
) -> dict[str, Any]:
    """Record the share of the current box left (or a new box)."""
    fraction = 1 if body.get("boite_neuve") is True else body.get("fraction")
    if isinstance(fraction, bool) or not isinstance(fraction, (int, float)) or not 0 <= fraction <= 1:
        raise ValueError("part de la boîte : de 0 à 1")
    today_iso = datetime.date.today().isoformat()
    if med.get("boite_jours"):
        med["stock"] = {"fraction": round(float(fraction), 2), "le": today_iso}
    elif med.get("boite") and med.get("par_jour"):
        med["stock"] = {"reste": int(round(fraction * med["boite"])), "le": today_iso}
    else:
        raise ValueError("taille de boîte inconnue : indique ce qui te reste")
    data["maj"] = today_iso
    _save_treatments(path, data)
    return {"id": med["id"], "stock": med["stock"]}


def _update_treatment_remaining(
    path: Path, data: dict[str, Any], med: dict[str, Any], body: dict[str, Any]
) -> dict[str, Any]:
    """Record the exact quantity left, and optionally the daily dose."""
    remaining, per_day = body.get("reste"), body.get("par_jour")
    if not _is_int_in_range(remaining, 0, TREATMENT_REMAINING_MAX):
        raise ValueError("quantité : un nombre entier de 0 à 2000")
    if per_day not in (None, ""):
        if not _is_int_in_range(per_day, *TREATMENT_PER_DAY_RANGE):
            raise ValueError("par jour : de 1 à 30")
        med["par_jour"] = int(per_day)
    if remaining and not med.get("par_jour"):
        raise ValueError("indique combien tu en prends par jour")
    today_iso = datetime.date.today().isoformat()
    med["stock"] = {"reste": int(remaining), "le": today_iso}  # type: ignore[arg-type]  # checked by _is_int_in_range
    data["maj"] = today_iso
    _save_treatments(path, data)
    return {"id": med["id"], "stock": med["stock"], "par_jour": med.get("par_jour")}


def _change_list(body: dict[str, Any]) -> dict[str, Any]:
    """Write in the list of the program around this one, which refuses in its own words; the build then reads it."""
    try:
        tell_around(CHANGE_PATH, list_change(body))
    except OSError as error:
        raise ValueError("ta liste ne répond pas, réessaie") from error
    return {"id": body.get("id")}


def write_treatments(body: Any) -> dict[str, Any]:
    """Update a medicine (in the list it comes from) or the state of a reminder; traitements.json is kept 0600."""
    if not isinstance(body, dict):
        raise ValueError("demande invalide")
    if str(body.get("rappel", "")).startswith(FOLLOW_UP_PREFIX):
        return _update_follow_up(body)
    if given(TREATMENT) is not None:
        return _change_list(body)
    path = store_path("traitements.json", ensure=True)
    with LOCK_TREATMENTS:
        data = json.loads(path.read_text(encoding="utf-8"))
        if "rappel" in body:
            return _update_treatment_reminder(path, data, body)
        med = next((x for x in data.get("traitements") or [] if x.get("id") == body.get("id")), None)
        if not med:
            raise ValueError("traitement inconnu")
        if "fraction" in body or body.get("boite_neuve") is True:
            return _update_treatment_fraction(path, data, med, body)
        return _update_treatment_remaining(path, data, med, body)


def _update_follow_up(body: dict[str, Any]) -> dict[str, Any]:
    """A dated follow-up of the « Rappels » card: ticked through the same route as a treatment reminder."""
    identifier, done = str(body["rappel"]), body.get("fait")
    if not isinstance(done, bool):
        raise ValueError("fait : oui ou non")
    document = read_follow_ups(store_path("follow-ups.json"))
    if identifier not in {follow_up.identifier for follow_up in due_follow_ups(document, paris_today())}:
        raise ValueError("rappel inconnu")
    mark_follow_up(identifier, done)
    return {"rappel": identifier, "fait": done}


def _parse_pacing_day(raw_date: Any) -> datetime.date:
    """The journal day, which must be today or one of the 7 days before."""
    try:
        day = datetime.date.fromisoformat(str(raw_date))
    except ValueError as error:
        raise ValueError("date invalide") from error
    today = datetime.date.today()
    if not (today - datetime.timedelta(days=PACING_PAST_DAYS) <= day <= today):
        raise ValueError("seulement aujourd'hui ou les 7 jours d'avant")
    return day


def _build_pacing_entry(values: dict[str, Any]) -> dict[str, Any]:
    """Validated symptoms, post-exertion malaise, screen hours and note of one day."""
    entry: dict[str, Any] = {}
    for key in SYMPTOMS:
        if values.get(key) is None or values.get(key) == "":
            continue
        if not _is_int_in_range(values[key], 0, SYMPTOM_SCALE_MAX):
            raise ValueError(key + " : de 0 à 3")
        entry[key] = int(values[key])
    if "mpe" in values:
        if not isinstance(values["mpe"], bool):
            raise ValueError("malaise post-effort : oui ou non")
        entry["mpe"] = values["mpe"]
    if values.get("ecran_h") not in (None, ""):
        try:
            hours = round(float(str(values["ecran_h"]).replace(",", ".")), 1)
        except ValueError as error:
            raise ValueError("heures d'écran : un nombre") from error
        if not 0 <= hours <= SCREEN_HOURS_MAX:
            raise ValueError("heures d'écran : de 0 à 18")
        entry["ecran_h"] = hours
    if values.get("note"):
        entry["note"] = " ".join(str(values["note"]).split())[:PACING_NOTE_MAX_CHARS]
    return entry


def write_pacing(body: Any) -> dict[str, Any]:
    """Validate and store a daily pacing journal entry (today or previous 7 days only)."""
    if not isinstance(body, dict) or not isinstance(body.get("valeurs"), dict):
        raise ValueError("valeurs attendues")
    day = _parse_pacing_day(body.get("date", ""))
    entry = _build_pacing_entry(body["valeurs"])
    if not entry:
        raise ValueError("rien à enregistrer")
    entry["maj"] = datetime.datetime.now().isoformat(timespec="minutes")
    with LOCK_PACING:
        try:
            store = json.loads(PACING_JOURNAL_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            store = {}
        store.setdefault("jours", {})[day.isoformat()] = entry
        write_text_atomic(PACING_JOURNAL_FILE, json.dumps(store, ensure_ascii=False, indent=1))
    return entry
