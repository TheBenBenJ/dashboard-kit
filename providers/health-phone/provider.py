"""What a phone sends by itself: the Health app of an iPhone, or Health Connect on Android, where every watch writes.

Two applications know how to send it: Health Auto Export (iPhone) and Health Connect to Webhook (Android). Both send the
same measure several times, and the second one only what is new: each measure is kept once, by its own key.
"""

from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Any

from kit.contract import Context, ProviderError
from kit.shapes import HealthData, HealthDay, Workout
from kit.sport import kind_of, name_of
from kit.wording import counted

KEPT_DAYS = 62
IPHONE_MOMENT = "%Y-%m-%d %H:%M:%S %z"
EVENING = timedelta(hours=6)  # what is slept after 18:00 belongs to the night that ends the next day
AWAKE = ("awake", "out_of_bed")
IPHONE_ASLEEP = ("Asleep", "Core", "Deep", "REM", "Unspecified")
SUMS = ("steps", "distance_km", "active_kcal", "sleep_minutes")  # the others are averages
WHOLE = ("steps", "active_kcal", "resting_bpm", "sleep_minutes")
IPHONE_METRICS = {
    "step_count": "steps",
    "walking_running_distance": "distance_km",
    "active_energy": "active_kcal",
    "resting_heart_rate": "resting_bpm",
    "heart_rate_variability": "hrv_ms",
    "weight_body_mass": "weight_kg",
}
UNITS = {"mi": 1.609344, "m": 0.001, "lb": 0.45359237, "kJ": 0.239006}  # to kilometres, kilograms and kilocalories
ANDROID_RECORDS = {
    "steps": ("steps", "count", 1),
    "distance": ("distance_km", "meters", 0.001),
    "active_calories": ("active_kcal", "calories", 1),
    "resting_heart_rate": ("resting_bpm", "bpm", 1),
    "heart_rate_variability": ("hrv_ms", "rmssd_millis", 1),
    "weight": ("weight_kg", "kilograms", 1),
}
# The numbers Health Connect gives to its sessions, when the application sends them as they are.
ANDROID_KINDS = {
    "8": "ride",
    "9": "ride",
    "37": "walk",
    "56": "run",
    "57": "run",
    "70": "strength",
    "73": "swim",
    "74": "swim",
    "79": "walk",
    "81": "strength",
}
Data = dict[str, Any]


@dataclass(frozen=True, slots=True)
class Measure:
    """One value, for one day; `source` is the application that wrote it, `key` recognises it when it comes back."""

    what: str
    key: str
    day: str
    source: str
    value: float


def _measured(entry: Data, name: str) -> float:
    value = entry.get(name)
    return float(value["qty"] if isinstance(value, dict) else value or 0)


# ---- iPhone: Health Auto Export ----


def _iphone_night(entry: Data) -> Measure | None:
    """A whole night, or one of its segments, which says when it ends instead of how long the night was."""
    if "qty" not in entry:
        parts = ("asleep", "core", "deep", "rem")
        hours = _measured(entry, "totalSleep") or sum(_measured(entry, part) for part in parts)
        ended = datetime.strptime(entry.get("sleepEnd") or entry["date"], IPHONE_MOMENT)
        day = ended.date().isoformat()
        return Measure("sleep_minutes", day, day, "", hours * 60) if hours else None
    if entry.get("value") not in IPHONE_ASLEEP:
        return None
    night = (datetime.strptime(entry["end"], IPHONE_MOMENT) + EVENING).date().isoformat()
    return Measure("sleep_minutes", entry["start"], night, entry.get("source", ""), _measured(entry, "qty") * 60)


def _iphone_measures(metrics: list[Data]) -> Iterator[Measure]:
    for metric in metrics:
        what, factor = IPHONE_METRICS.get(metric["name"]), UNITS.get(metric.get("units", ""), 1)
        for entry in metric["data"]:
            if metric["name"] == "sleep_analysis":
                night = _iphone_night(entry)
                if night:
                    yield night
            elif what and entry.get("qty") is not None:
                day = datetime.strptime(entry["date"], IPHONE_MOMENT).date().isoformat()
                source = entry.get("source", "")
                yield Measure(what, f"{entry['date']} {source}", day, source, _measured(entry, "qty") * factor)


def _iphone_workout(sent: Data) -> Workout:
    distance, energy = sent.get("distance") or {}, sent.get("activeEnergyBurned") or {}
    begun = datetime.strptime(sent["start"], IPHONE_MOMENT)
    return Workout(
        id=str(sent.get("id") or sent["start"]),
        name=sent["name"],
        kind=kind_of(sent["name"]),
        start=begun.isoformat(),
        minutes=round(_measured(sent, "duration") / 60),
        km=round(_measured(distance, "qty") * UNITS.get(distance["units"], 1), 2) if distance else None,
        bpm=round(_measured(sent, "avgHeartRate")) or None,
        kcal=round(_measured(energy, "qty") * UNITS.get(energy["units"], 1)) if energy else None,
        source="Santé",
    )


# ---- Android: Health Connect to Webhook ----


def _origin(record: Data) -> str:
    return str((record.get("metadata") or {}).get("data_origin") or "")


def _key(record: Data, moment: str) -> str:
    return str((record.get("metadata") or {}).get("id") or f"{moment} {_origin(record)}")


def _local(moment: str, context: Context) -> datetime:
    """A moment on the clock of the person; without a zone, it already is."""
    read = datetime.fromisoformat(moment)
    return read.astimezone(context.timezone) if read.tzinfo else read.replace(tzinfo=context.timezone)


def _android_measures(context: Context, sent: Data) -> Iterator[Measure]:
    for name, (what, field, factor) in ANDROID_RECORDS.items():
        for record in sent.get(name) or []:
            moment, value = record.get("start_time") or record["time"], record.get(field, record.get("avg"))
            if value is not None:
                day = _local(moment, context).date().isoformat()
                yield Measure(what, _key(record, moment), day, _origin(record), float(value) * factor)
    for night in sent.get("sleep") or []:
        ended = night["session_end_time"]
        awake = sum(
            stage["duration_seconds"]
            for stage in night.get("stages") or []
            if any(word in str(stage["stage"]).lower() for word in AWAKE)
        )
        day, minutes = _local(ended, context).date().isoformat(), (night["duration_seconds"] - awake) / 60
        yield Measure("sleep_minutes", _key(night, ended), day, _origin(night), minutes)


def _android_workout(context: Context, sent: Data) -> Workout:
    written = str(sent.get("type") or "")
    kind = ANDROID_KINDS.get(written) or kind_of(written)
    metres, beats = sent.get("distance_meters"), sent.get("avg_heart_rate_bpm")
    return Workout(
        id=_key(sent, sent["start_time"]),
        name=name_of(kind),
        kind=kind,
        start=_local(sent["start_time"], context).isoformat(),
        minutes=round(sent["duration_seconds"] / 60),
        km=round(metres / 1000, 2) if metres else None,
        bpm=round(beats) if beats else None,
        source="Health Connect",
    )


# ---- what is kept, and what is made of it ----


def _merged(
    kept: Data, measures: Iterable[Measure], workouts: Iterable[Workout], deleted: set[str], since: str
) -> Data:
    values: dict[str, Data] = {what: dict(known) for what, known in kept.get("measures", {}).items()}
    for item in measures:
        values.setdefault(item.what, {})[item.key] = [item.day, item.source, item.value]
    sessions = {**kept.get("workouts", {}), **{item.id: asdict(item) for item in workouts}}
    return {
        "measures": {
            what: {key: value for key, value in known.items() if value[0] >= since and key not in deleted}
            for what, known in values.items()
        },
        "workouts": {key: item for key, item in sessions.items() if item["start"] >= since and key not in deleted},
    }


def receive(context: Context, kept: Data, sent: Data) -> Data:
    """Add to what is kept what the phone has just sent, and forget what is too old."""
    since = (context.now.date() - timedelta(days=KEPT_DAYS)).isoformat()
    try:
        if isinstance(sent.get("data"), dict):
            found = sent["data"]
            measures = list(_iphone_measures(found.get("metrics") or []))
            workouts = [_iphone_workout(item) for item in found.get("workouts") or []]
        else:
            measures = list(_android_measures(context, sent))
            workouts = [_android_workout(context, item) for item in sent.get("exercise") or []]
        deleted = {str(item["id"]) for item in sent.get("deleted") or []}
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise ProviderError("ces mesures ne sont pas dans la forme attendue : vérifie les réglages de l'app") from error
    return {**_merged(kept, measures, workouts, deleted, since), "last": context.now.isoformat()}


def _of_day(what: str, entries: list[tuple[str, float]]) -> float:
    """The value of a day. A phone and a watch both count the steps: the highest count is kept, never the sum."""
    if what not in SUMS:
        return sum(value for _, value in entries) / len(entries)
    by_source: defaultdict[str, float] = defaultdict(float)
    for source, value in entries:
        by_source[source] += value
    return max(by_source.values())


def collect(context: Context) -> HealthData:
    """The days and the sessions made of everything the phone sent."""
    days: defaultdict[str, defaultdict[str, list[tuple[str, float]]]] = defaultdict(lambda: defaultdict(list))
    for what, known in context.received.get("measures", {}).items():
        for day, source, value in known.values():
            days[day][what].append((source, value))
    made = []
    for day, found in sorted(days.items()):
        values = {what: _of_day(what, entries) for what, entries in found.items()}
        made.append(HealthDay(day, **{key: round(item, None if key in WHOLE else 2) for key, item in values.items()}))
    sessions = sorted(context.received.get("workouts", {}).values(), key=lambda item: item["start"], reverse=True)
    return HealthData(made, [Workout(**item) for item in sessions])


def test(context: Context) -> str:
    """Say whether the phone has already sent something."""
    data = collect(context)
    if not context.received:
        return "L'adresse est prête. Enregistre, puis lance un premier envoi depuis ton téléphone."
    sessions = counted(len(data.workouts), "séance", "séances")
    return f"Ton téléphone a envoyé {counted(len(data.days), 'jour', 'jours')} et {sessions}."
