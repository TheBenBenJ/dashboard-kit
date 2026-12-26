#!/usr/bin/env python3
"""Merge the imported history (sante-historique.json) and the files of the iPhone shortcut "Brief santé", then write sante.json."""

from __future__ import annotations

import datetime
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors.given.health import given_days
from core.given import given
from core.paths import config_path, store_path

SETTINGS = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))["sante"]
FIELDS = ["pas", "distance_km", "energie_kcal", "exercice_min", "fc_repos", "poids_kg"]
CUMULATIVE_FIELDS = ("pas", "distance_km", "energie_kcal", "energie_repos_kcal")
LAST_PASS_WINDOW_SECONDS = 120
MINUTES_PER_HOUR = 60
SECONDS_PER_MINUTE = 60
MIN_FIELDS_PER_LINE = 4
SHORT_MONTH_CHARS, LONG_MONTH_CHARS = 3, 4
MORNING_HOUR = 12
KEPT_HEART_RATE_DAYS = 5
MIN_ASLEEP_MINUTES = 30
NIGHT_START_OFFSET_HOURS = 15
GARMIN_SKIPPED_KEYS = ("date", "fc_heures", "bb_courbe", "stress_heures")
GARMIN_ONLY_CUMULATIVE = ("pas", "distance_km", "energie_kcal")
ISO_MOMENT = re.compile(r"(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})")
NUMERIC_MOMENT = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})\D+(\d{1,2})[:h](\d{2})")
FRENCH_MOMENT = re.compile(r"(\d{1,2})\s+([a-zéûô]+)\.?\s+(\d{4})\D+(\d{1,2})[:h](\d{2})")
MONTHS = {
    "janv": 1,
    "févr": 2,
    "fevr": 2,
    "mars": 3,
    "avr": 4,
    "mai": 5,
    "juin": 6,
    "juil": 7,
    "août": 8,
    "aout": 8,
    "sept": 9,
    "oct": 10,
    "nov": 11,
    "déc": 12,
    "dec": 12,
}
SLEEP_PHASES = {
    "core": "leger",
    "light": "leger",
    "principal": "leger",
    "léger": "leger",
    "asleep": "leger",
    "endormi": "leger",
    "deep": "profond",
    "profond": "profond",
    "rem": "rem",
    "paradoxal": "rem",
    "awake": "eveil",
    "éveillé": "eveil",
    "eveille": "eveil",
    "in bed": "lit",
    "au lit": "lit",
}


def say(text: str) -> None:
    """Print the collector's summary line (the refresh journal shows it)."""
    sys.stdout.write(text + "\n")


def parse_number(text: str) -> float | None:
    """The first number of a text, with a decimal comma or a unit around it ("6,2 km" -> 6.2), else None."""
    found = re.search(r"-?\d+(?:[.,]\d+)?", text.replace(" ", "").replace("\xa0", "").replace(" ", ""))
    return float(found.group().replace(",", ".")) if found else None


def _rounded(value: float, field: str) -> float:
    return round(value, 2 if field == "distance_km" else 0)


def _french_month(name: str) -> int | None:
    """The month number of a French month name or abbreviation ("oct", "octobre", "févr."), else None."""
    return (
        MONTHS.get(name[:LONG_MONTH_CHARS])
        or MONTHS.get(name[:SHORT_MONTH_CHARS])
        or MONTHS.get(name[:LONG_MONTH_CHARS].rstrip("e"))
    )


def _day_totals_of_shortcut_folder(folder: Path) -> dict[str, list[tuple[float, float]]]:
    """The values read in the file names of a "brief-<measure>" folder, by day written: [(written at, value)]."""
    by_day: dict[str, list[tuple[float, float]]] = {}
    for file in folder.iterdir():
        value = re.fullmatch(r"(\d+(?:\.\d+)?)(?:-\d+)?\.txt", file.name)
        if value:
            written = file.stat().st_mtime
            by_day.setdefault(datetime.date.fromtimestamp(written).isoformat(), []).append(
                (written, float(value.group(1)))
            )
    return by_day


def shortcut_folder_readings(root: Path, measures: dict[str, str] | None = None, shift_days: int = 0) -> dict[str, Any]:
    """The shortcut saves each measure in a "brief-<measure>.txt" folder: one file per value, named after it."""
    result: dict[str, Any] = {}
    for name, field in (measures if measures is not None else SETTINGS["mesures"]).items():
        folder = root / name
        if not folder.is_dir():
            continue
        by_day = _day_totals_of_shortcut_folder(folder)
        for written_day in sorted(by_day):
            files = by_day[written_day]
            newest = max(stamp for stamp, _ in files)
            batch = [value for stamp, value in files if newest - stamp <= LAST_PASS_WINDOW_SECONDS]
            shifted = bool(shift_days) and written_day >= SETTINGS.get("raccourci_decalage_depuis", "0000")
            morning = datetime.datetime.fromtimestamp(newest).hour < MORNING_HOUR
            cumulative = field in CUMULATIVE_FIELDS
            if sum(1 for value in batch if value) > 1 and not (shifted and morning and cumulative):
                continue
            total = max(batch)
            day = (
                datetime.date.fromisoformat(written_day) - datetime.timedelta(days=shift_days if shifted else 0)
            ).isoformat()
            result.setdefault(day, {})[field] = _rounded(total, field)
            hour = datetime.datetime.fromtimestamp(newest).strftime("%H:%M")
            result[day]["releve_a"] = "lendemain " + hour if shifted else max(result[day].get("releve_a", ""), hour)
    return result


def _day_and_hour(when: str) -> tuple[str, str] | None:

    iso = ISO_MOMENT.search(when)
    numeric = NUMERIC_MOMENT.search(when)
    french = FRENCH_MOMENT.search(when.lower())
    if iso:
        iso_year, iso_month, iso_day, iso_hour, iso_minute = iso.groups()
        return "-".join((iso_year, iso_month, iso_day)), ":".join((iso_hour, iso_minute))
    if numeric:
        day, month, year, hour, minute = numeric.groups()
        return f"{year}-{int(month):02d}-{int(day):02d}", f"{int(hour):02d}:{minute}"
    if french:
        day, month_name, year, hour, minute = french.groups()
        french_month = _french_month(month_name)
        if french_month:
            return f"{year}-{french_month:02d}-{int(day):02d}", f"{int(hour):02d}:{minute}"
    return None


def heart_rate_detail(path: Path) -> dict[str, list[list[Any]]]:
    """Text file of the shortcut, one line "date and time|value" per heart-rate measure -> {day: [[hour, bpm]]}."""
    by_day: dict[str, list[list[Any]]] = {}
    if not path.is_file():
        return by_day
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if "|" not in line:
            continue
        when, value = line.rsplit("|", 1)
        bpm = parse_number(value)
        moment = _day_and_hour(when)
        if moment is None:
            continue
        if bpm:
            day, hour = moment
            by_day.setdefault(day, []).append(
                [hour, round(bpm) if path.name == SETTINGS.get("fichier_fc_detail") else bpm]
            )
    return {day: sorted(values) for day, values in by_day.items()}


def parse_moment(text: str) -> datetime.datetime | None:

    iso = ISO_MOMENT.search(text)
    numeric = NUMERIC_MOMENT.search(text)
    french = FRENCH_MOMENT.search(text.lower())
    try:
        if iso:
            iso_year, iso_month, iso_day, iso_hour, iso_minute = map(int, iso.groups())
            return datetime.datetime(iso_year, iso_month, iso_day, iso_hour, iso_minute)
        if numeric:
            day, month, year, hour, minute = map(int, numeric.groups())
            return datetime.datetime(year, month, day, hour, minute)
        if french:
            day_text, month_name, year_text, hour_text, minute_text = french.groups()
            french_month = _french_month(month_name)
            if french_month:
                return datetime.datetime(int(year_text), french_month, int(day_text), int(hour_text), int(minute_text))
    except ValueError:
        pass
    return None


def _latest_file(path: Path) -> Path | None:
    """The file itself, or the most recent file of the folder the shortcut may have created in its place."""
    if path.is_dir():
        files = [f for f in path.iterdir() if f.is_file()]
        if not files:
            return None
        path = max(files, key=lambda f: f.stat().st_mtime)
    return path if path.is_file() else None


def _samples(path: Path, rank: dict[str, int]) -> list[tuple[int, datetime.datetime, datetime.datetime, str, float]]:
    """(priority, start, end, source, value) of each line "start|end|source|value" of a detail file."""
    samples = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = [x.strip() for x in re.split(r"[|;\t]", line)]
        if len(parts) < MIN_FIELDS_PER_LINE:
            continue
        start_text, end_text, source, value_text = parts[:MIN_FIELDS_PER_LINE]
        start, end, value = parse_moment(start_text), parse_moment(end_text), parse_number(value_text)
        if not start or not end or value is None:
            continue
        if end < start:
            end = start
        samples.append((rank.get(source.lower(), len(rank)), start, end, source, value))
    return samples


def _day_total(day_samples: list[Any]) -> tuple[float, dict[str, float]]:
    """The day's total and its split by source, a sample overlapping one of a higher priority source not counted."""
    kept: list[tuple[int, datetime.datetime, datetime.datetime]] = []
    total = 0.0
    by_source: dict[str, float] = {}
    for priority, start, end, source, value in sorted(day_samples, key=lambda e: (e[0], e[1])):
        if any(
            start < other_end and end > other_start
            for other_priority, other_start, other_end in kept
            if other_priority < priority
        ):
            continue
        kept.append((priority, start, end))
        total += value
        by_source[source] = by_source.get(source, 0) + value
    return total, by_source


def merge_sources(root: Path, files: dict[str, str], priority: list[str]) -> dict[str, Any]:
    """Files "brief-<measure>-detail.txt": one line "start|end|source|value" per Health sample, all sources mixed."""
    result: dict[str, Any] = {}
    rank = {source.lower(): i for i, source in enumerate(priority)}
    for name, field in files.items():
        path = _latest_file(root / name)
        if path is None:
            continue
        by_day: dict[str, list[Any]] = {}
        for sample in _samples(path, rank):
            by_day.setdefault(sample[1].date().isoformat(), []).append(sample)
        for day, day_samples in by_day.items():
            total, by_source = _day_total(day_samples)
            if total:
                result.setdefault(day, {})[field] = _rounded(total, field)
                result[day].setdefault("sources", {})[field] = {k: _rounded(v, field) for k, v in by_source.items()}
    return result


def _night_summary(night: dict[str, Any]) -> dict[str, Any] | None:
    asleep = night["leger"] + night["profond"] + night["rem"]
    if asleep < MIN_ASLEEP_MINUTES:
        return None
    summary = {
        "sommeil_h": round(asleep / MINUTES_PER_HOUR, 2),
        "sommeil_profond_h": round(night["profond"] / MINUTES_PER_HOUR, 2),
        "sommeil_rem_h": round(night["rem"] / MINUTES_PER_HOUR, 2),
        "sommeil_eveil_min": round(night["eveil"]),
    }
    if night["lit"]:
        summary["coucher"], summary["lever"] = night["lit"][0].strftime("%H:%M"), night["lit"][1].strftime("%H:%M")
    return summary


def sleep_nights(path: Path) -> dict[str, dict[str, Any]]:
    """File "brief-sleep.txt": one line "start|end|source|phase" per sleep phase (Core, Deep, REM, Awake, In Bed)."""
    nights: dict[str, dict[str, Any]] = {}
    if not path.is_file():
        return nights
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = [x.strip() for x in line.split("|")]
        if len(parts) < MIN_FIELDS_PER_LINE:
            continue
        start_text, end_text, _source, phase_text = parts[:MIN_FIELDS_PER_LINE]
        start, end, phase = parse_moment(start_text), parse_moment(end_text), SLEEP_PHASES.get(phase_text.lower())
        if not start or not end or not phase or end <= start:
            continue
        key = (
            (start - datetime.timedelta(hours=NIGHT_START_OFFSET_HOURS)).date() + datetime.timedelta(days=1)
        ).isoformat()
        night = nights.setdefault(key, {"leger": 0.0, "profond": 0.0, "rem": 0.0, "eveil": 0.0, "lit": None})
        if phase == "lit":
            night["lit"] = (start, end)
        else:
            night[phase] += (end - start).total_seconds() / SECONDS_PER_MINUTE
    summaries = {day: _night_summary(night) for day, night in nights.items()}
    return {day: summary for day, summary in summaries.items() if summary is not None}


def dated_readings(root: Path, files: dict[str, str]) -> dict[str, Any]:
    """Files "brief-<measure>-jours.txt" of the shortcut: one line "date|value" per day ("Group by: Day")."""
    result: dict[str, Any] = {}
    for name, field in files.items():
        path = root / name
        if not path.is_file():
            continue
        for day, measures in heart_rate_detail(path).items():
            result.setdefault(day, {})[field] = _rounded(max(value for _, value in measures), field)
    return result


@dataclass(slots=True)
class _Merge:
    """The days being merged and how many shortcut readings were applied (the printed summary shows it)."""

    days: dict[str, dict[str, Any]]
    read: int = 0

    def day(self, date: str) -> dict[str, Any]:
        """Return the record of a day, creating it when missing."""
        return self.days.setdefault(date, {"date": date})


def _shortcut_root() -> Path:
    return Path(SETTINGS["dossier_raccourci"]).expanduser()


def _apply_summary_file(merge: _Merge) -> Path | None:
    """The summary file of the shortcut (first existing one of the settings), merged line by line."""
    path = next((p for p in (Path(c).expanduser() for c in SETTINGS["fichiers"]) if p.exists()), None)
    if path is None:
        return None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        cells = [c.strip() for c in line.split("|")]
        date = re.search(r"\d{4}-\d{2}-\d{2}", cells[0]) if cells else None
        if not date or len(cells) < 2:
            continue
        reading = {
            c: parse_number(v) for c, v in zip(FIELDS, cells[1:], strict=False) if v and parse_number(v) is not None
        }
        merge.day(date.group()).update(reading)
        merge.read += 1
    return path


def _apply_folder_readings(merge: _Merge) -> dict[str, Any]:
    readings = shortcut_folder_readings(_shortcut_root(), shift_days=SETTINGS.get("raccourci_decalage_jours", 0))
    for date, reading in readings.items():
        merge.day(date).update(reading)
        merge.days[date]["appareil_pas"] = "raccourci"
        merge.read += 1
    return readings


def _apply_next_morning(merge: _Merge) -> None:
    """Next-morning readings (folders "brief-<measure>-hier.txt"): synced overnight, they beat the evening's."""
    readings = shortcut_folder_readings(_shortcut_root(), SETTINGS.get("mesures_veille", {}), shift_days=1)
    for date, reading in readings.items():
        evening = merge.days.get(date, {})
        if reading.get("pas") is not None and evening.get("pas") and reading["pas"] < evening["pas"]:
            say(
                f"santé : relevé du lendemain ignoré pour {date} ({int(reading['pas'])} pas, "
                f"moins que les {int(evening['pas'])} du soir : mauvais jour choisi dans le raccourci)"
            )
            continue
        merge.day(date).update(reading)
        merge.days[date]["appareil_pas"] = "raccourci, lendemain"
        merge.read += 1


def _apply_fusion(merge: _Merge) -> None:
    """Watch + phone merged like the Health app (files "brief-<measure>-detail.txt"): beats one-value readings."""
    fusion = SETTINGS.get("fusion", {})
    merged = merge_sources(_shortcut_root(), fusion.get("fichiers", {}), fusion.get("priorite", []))
    for date, reading in merged.items():
        day = merge.day(date)
        day.update({k: v for k, v in reading.items() if k != "sources"})
        day["sources"] = reading.get("sources", {})
        day["appareil_pas"] = (
            "fusion " + " + ".join(sorted(reading.get("sources", {}).get("pas", {}).keys()))
            if reading.get("pas")
            else day.get("appareil_pas")
        )
        day.pop("releve_a", None)
        merge.read += 1


def _apply_sleep_and_dated(merge: _Merge) -> None:
    for date, night in sleep_nights(_shortcut_root() / SETTINGS.get("fichier_sommeil", "brief-sleep.txt")).items():
        merge.day(date).update(night)
    for date, reading in dated_readings(_shortcut_root(), SETTINGS.get("fichiers_dates", {})).items():
        merge.day(date).update(reading)
        merge.days[date]["appareil_pas"] = "raccourci, daté"
        merge.days[date].pop("releve_a", None)
        merge.read += 1


def _apply_manual_entries_legacy(merge: _Merge) -> None:
    for entry in SETTINGS.get("saisies", []):
        merge.day(entry["date"]).update({k: v for k, v in entry.items() if k != "date"})


def _sessions_with_strava(base: dict[str, Any]) -> tuple[list[dict[str, Any]], bool]:
    """The imported sessions up to the date of the Strava file, then the Strava sessions; whether the file exists."""
    sessions = base.get("seances", [])
    strava = store_path("seances-strava.json")
    if strava.exists():
        reading = json.loads(strava.read_text(encoding="utf-8"))
        sessions = [x for x in sessions if x["date"] < reading["depuis"]] + reading["seances"]
    return sessions, strava.exists()


def _apply_session_energy(merge: _Merge, sessions: list[dict[str, Any]]) -> None:
    """No energy reading for the day (shortcut not run): the sessions give at least their calories."""
    for session in sessions:
        day = merge.days.get(session["date"])
        if (
            session.get("energie_kcal")
            and day is not None
            and not day.get("energie_kcal")
            and not day.get("energie_seances_kcal")
        ):
            total = sum(y.get("energie_kcal") or 0 for y in sessions if y["date"] == session["date"])
            day.update(
                {
                    "energie_kcal": total,
                    "energie_seances_kcal": total,
                    "_note_energie": "calories des séances seulement, le raccourci n'a pas relevé ce jour",
                }
            )


def _apply_garmin(merge: _Merge) -> dict[str, Any]:
    """Garmin Connect live (collectors/garmin.py): the safest source, beats the shortcut for the days it covers."""
    path = store_path("garmin.json")
    heart_rates: dict[str, Any] = {}
    if not path.exists():
        return heart_rates
    for date, garmin in json.loads(path.read_text(encoding="utf-8")).get("jours", {}).items():
        day = merge.day(date)
        day.update({k: v for k, v in garmin.items() if k not in GARMIN_SKIPPED_KEYS and not k.startswith("erreur")})
        day["appareil_pas"] = "garmin direct"
        day.pop("_note", None)
        if garmin.get("fc_heures"):
            heart_rates[date] = garmin["fc_heures"]
    return heart_rates


def _apply_given(merge: _Merge) -> None:
    """The measures of the watch or the phone another program reads: they beat what was known of these days."""
    for date, reading in given_days(given("health") or {}).items():
        day = merge.day(date)
        day.update(reading)
        if "pas" in reading:
            day["appareil_pas"] = "service branché"


def _apply_manual_entries_garmin_only(merge: _Merge) -> None:
    """Garmin only: hand entries fill what the watch did not see (forgotten, flat battery)."""
    for entry in SETTINGS.get("saisies", []):
        day = merge.day(entry["date"])
        for field, value in entry.items():
            if field not in FIELDS or value is None:
                continue
            current = day.get(field)
            if current is None or (field in GARMIN_ONLY_CUMULATIVE and value > current):
                day[field] = value
                day["_note_saisie"] = entry.get("_note", "saisie à la main")


def _heart_rate_by_day(base: dict[str, Any], garmin_rates: dict[str, Any], garmin_only: bool) -> dict[str, Any]:
    rates = {} if garmin_only else dict(base.get("fc_journee", {}))
    if not garmin_only:
        rates.update(heart_rate_detail(_shortcut_root() / SETTINGS["fichier_fc_detail"]))
    rates.update(garmin_rates)
    return {day: rates[day] for day in sorted(rates)[-KEPT_HEART_RATE_DAYS:]}


def main() -> None:
    """Merge every source into sante.json and print the summary line."""
    garmin_only = SETTINGS.get("source") == "garmin"
    history = store_path("sante-historique.json")
    base = json.loads(history.read_text(encoding="utf-8")) if history.exists() else {"jours": [], "seances": []}
    merge = _Merge({} if garmin_only else {j["date"]: j for j in base["jours"]})
    summary_path = None if garmin_only else _apply_summary_file(merge)
    folder_readings = {} if garmin_only else _apply_folder_readings(merge)
    if not garmin_only:
        _apply_next_morning(merge)
        _apply_fusion(merge)
        _apply_sleep_and_dated(merge)
        _apply_manual_entries_legacy(merge)
    sessions, has_strava = _sessions_with_strava(base)
    if not garmin_only:
        _apply_session_energy(merge, sessions)
    garmin_rates = _apply_garmin(merge)
    _apply_given(merge)
    if garmin_only:
        _apply_manual_entries_garmin_only(merge)
    days = [merge.days[d] for d in sorted(merge.days)][-SETTINGS["jours_gardes"] :]
    output = {
        "genere_a": datetime.datetime.now().isoformat(timespec="minutes"),
        "source": "garmin" if garmin_only else "fusion",
        "historique_importe_le": None if garmin_only else base.get("importe_le"),
        "raccourci": str(summary_path)
        if summary_path
        else (SETTINGS["dossier_raccourci"] if folder_readings else None),
        "jours": days,
        "seances": sorted(sessions, key=lambda x: x["date"]),
        "strava": has_strava,
        "taille_cm": SETTINGS.get("taille_cm"),
        "fc_journee": _heart_rate_by_day(base, garmin_rates, garmin_only),
    }
    store_path("sante.json", ensure=True).write_text(json.dumps(output, ensure_ascii=False), encoding="utf-8")
    last = days[-1]["date"] if days else "aucun"
    if garmin_only:
        say(f"santé : {len(days)} jour(s) Garmin, dernier {last}, raccourci iPhone ignoré")
    else:
        none = "" if (summary_path or folder_readings) else " (rien du raccourci)"
        say(f"santé : {len(days)} jour(s) gardés, dernier {last}, {merge.read} ligne(s) du raccourci{none}")


if __name__ == "__main__":
    main()
