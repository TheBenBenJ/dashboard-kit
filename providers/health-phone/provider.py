"""What a phone sends by itself: the Health app of an iPhone, or Health Connect on Android, where every watch writes.

Two applications know how to send it: Health Auto Export (iPhone) and Health Connect to Webhook (Android). Both send the
same measure several times, and the second one only what is new: each measure is kept once, by its own key. Their shapes
come from help.healthyapps.dev (export format) and from the source of github.com/mcnaveen/health-connect-webhook.
"""

from collections import defaultdict
from collections.abc import Iterable, Iterator
from contextlib import suppress
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Any, NamedTuple

from kit.contract import Context, ProviderError
from kit.shapes import HealthData, HealthDay, Workout
from kit.sport import kind_of, name_of
from kit.wording import counted

KEPT_DAYS = 62
IPHONE_MOMENTS = ("%Y-%m-%d %H:%M:%S %z", "%Y-%m-%d %I:%M:%S %p %z")  # the second one without the 24-hour time
EVENING = timedelta(hours=6)  # what is slept after 18:00 belongs to the night that ends the next day
AWAKE = ("1", "3", "7")  # Health Connect: awake, out of bed, awake in bed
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
# The numbers Health Connect gives to its sessions: those of a kind of the page, then those that only have a name.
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
ANDROID_NAMES = {
    "2": "Badminton",
    "16": "Danse",
    "25": "Vélo elliptique",
    "33": "Respiration",
    "36": "Fractionné",
    "37": "Randonnée",
    "48": "Pilates",
    "51": "Escalade",
    "53": "Aviron",
    "54": "Rameur",
    "61": "Ski",
    "64": "Football",
    "71": "Étirements",
    "76": "Tennis",
    "83": "Yoga",
}
Data = dict[str, Any]


@dataclass(frozen=True, slots=True)
class Measure:
    """One value, for one day; `source` is the application that wrote it, `key` recognises it when it comes back.

    `start` and `end` (seconds) say what a count covers: the day sent whole, then a part of the same day, count once.
    """

    what: str
    key: str
    day: str
    source: str
    value: float
    start: float = 0
    end: float = 0


class Kept(NamedTuple):
    """A measure in the file of what was received, where a phone may write thousands of them."""

    day: str
    source: str
    value: float
    start: float
    end: float


def _measured(entry: Data, name: str) -> float:
    value = entry.get(name)
    return float(value["qty"] if isinstance(value, dict) else value or 0)


# ---- iPhone: Health Auto Export ----


def _iphone_moment(text: str) -> datetime:
    written = text.replace("\u202f", " ").replace("\u00a0", " ").upper().replace(".", "")  # « 8:05:00 p.m. »
    for form in IPHONE_MOMENTS:
        with suppress(ValueError):
            return datetime.strptime(written, form)
    raise ValueError(f"unknown moment: {text}")


def _iphone_night(entry: Data) -> Measure | None:
    """A whole night, or one of its segments, which says when it ends instead of how long the night was."""
    if "qty" not in entry:
        parts = ("asleep", "core", "deep", "rem")
        hours = _measured(entry, "totalSleep") or sum(_measured(entry, part) for part in parts)
        day = _iphone_moment(entry.get("sleepEnd") or entry["date"]).date().isoformat()
        return Measure("sleep_minutes", day, day, "", hours * 60) if hours else None
    if entry.get("value") not in IPHONE_ASLEEP:
        return None
    start, end = entry.get("start") or entry["startDate"], entry.get("end") or entry["endDate"]
    night = (_iphone_moment(end) + EVENING).date().isoformat()
    return Measure("sleep_minutes", start, night, entry.get("source", ""), _measured(entry, "qty") * 60)


def _iphone_measures(metrics: list[Data]) -> Iterator[Measure]:
    for metric in metrics:
        what, factor = IPHONE_METRICS.get(metric["name"]), UNITS.get(metric.get("units", ""), 1)
        for entry in metric["data"]:
            if metric["name"] == "sleep_analysis":
                night = _iphone_night(entry)
                if night:
                    yield night
            elif what and entry.get("qty") is not None:
                moment, source = _iphone_moment(entry["date"]), entry.get("source", "")
                key, day = f"{moment.isoformat()} {source}", moment.date().isoformat()
                yield Measure(what, key, day, source, _measured(entry, "qty") * factor)


def _iphone_workout(sent: Data) -> Workout:
    distance, energy = sent.get("distance") or {}, sent.get("activeEnergyBurned") or {}
    begun = _iphone_moment(sent["start"])
    seconds = _measured(sent, "duration") or (_iphone_moment(sent["end"]) - begun).total_seconds()
    return Workout(
        id=str(sent.get("id") or sent["start"]),
        name=sent["name"],
        kind=kind_of(sent["name"]),
        start=begun.isoformat(),
        minutes=round(seconds / 60),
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
                start, end = (_local(text, context) for text in (moment, record.get("end_time") or moment))
                key, day = _key(record, moment), start.date().isoformat()
                yield Measure(
                    what, key, day, _origin(record), float(value) * factor, start.timestamp(), end.timestamp()
                )
    for night in sent.get("sleep") or []:
        ended, end = night["session_end_time"], _local(night["session_end_time"], context)
        awake = sum(stage["duration_seconds"] for stage in night.get("stages") or [] if str(stage["stage"]) in AWAKE)
        minutes, start = (night["duration_seconds"] - awake) / 60, end.timestamp() - night["duration_seconds"]
        key, day = _key(night, ended), end.date().isoformat()
        yield Measure("sleep_minutes", key, day, _origin(night), minutes, start, end.timestamp())


def _android_workout(context: Context, sent: Data) -> Workout:
    written = str(sent.get("type") or "")
    kind = ANDROID_KINDS.get(written) or kind_of(written)
    metres, beats = sent.get("distance_meters"), sent.get("avg_heart_rate_bpm")
    return Workout(
        id=_key(sent, sent["start_time"]),
        name=sent.get("title") or ANDROID_NAMES.get(written) or name_of(kind),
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
        values.setdefault(item.what, {})[item.key] = [item.day, item.source, item.value, item.start, item.end]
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
    if sent.get("test"):  # the button « Tester le webhook » sends invented measures
        return {**kept, "tried": True}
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
    return _merged(kept, measures, workouts, deleted, since)


def _added(counts: list[Kept], *, is_sleep: bool) -> float:
    """The sum of what one application counted, without what a longer count already holds.

    Two overlapping nights are one, written again. The totals without a source, made by the application that sends, may
    cover the same day twice."""
    total, reached = 0.0, 0.0
    for item in sorted(counts, key=lambda item: (item.start, -item.end)):
        if item.start < reached and (is_sleep or not item.source):
            continue
        total, reached = total + item.value, max(reached, item.end)
    return total


def _of_day(what: str, entries: list[Kept]) -> float:
    """The value of a day. A phone and a watch both count the steps: the highest count is kept, never the sum."""
    if what not in SUMS:
        return sum(item.value for item in entries) / len(entries)
    by_source: defaultdict[str, list[Kept]] = defaultdict(list)
    for item in entries:
        by_source[item.source].append(item)
    return max(_added(counts, is_sleep=what == "sleep_minutes") for counts in by_source.values())


def _distinct(sessions: Iterable[Workout]) -> list[Workout]:
    """The sessions, the latest first. Two at the same time are one, told by the watch and by the phone."""
    found: list[Workout] = []
    for item in sorted(sessions, key=lambda item: (datetime.fromisoformat(item.start), -item.minutes)):
        begun = datetime.fromisoformat(item.start)
        if found and begun < datetime.fromisoformat(found[-1].start) + timedelta(minutes=found[-1].minutes):
            continue
        found.append(item)
    return found[::-1]


def collect(context: Context) -> HealthData:
    """The days and the sessions made of everything the phone sent."""
    days: defaultdict[str, defaultdict[str, list[Kept]]] = defaultdict(lambda: defaultdict(list))
    for what, known in context.received.get("measures", {}).items():
        for item in (Kept(*fields) for fields in known.values()):
            days[item.day][what].append(item)
    made = []
    for day, found in sorted(days.items()):
        values = {what: _of_day(what, entries) for what, entries in found.items()}

        def whole(key: str) -> int | None:
            return round(values[key]) if key in values else None

        def decimal(key: str) -> float | None:
            return round(values[key], 2) if key in values else None

        made.append(
            HealthDay(
                day,
                steps=whole("steps"),
                distance_km=decimal("distance_km"),
                active_kcal=whole("active_kcal"),
                resting_bpm=whole("resting_bpm"),
                hrv_ms=decimal("hrv_ms"),
                sleep_minutes=whole("sleep_minutes"),
                weight_kg=decimal("weight_kg"),
            )
        )
    return HealthData(made, _distinct(Workout(**item) for item in context.received.get("workouts", {}).values()))


def test(context: Context) -> str:
    """Say whether the phone has already sent something."""
    data = collect(context)
    if not data.days and not data.workouts:
        if context.received.get("tried"):
            return "Ton téléphone joint bien le Dashboard. Il reste à lancer un vrai envoi."
        return "L'adresse est prête. Enregistre, puis lance un premier envoi depuis ton téléphone."
    sessions = counted(len(data.workouts), "séance", "séances")
    return f"Ton téléphone a envoyé {counted(len(data.days), 'jour', 'jours')} et {sessions}."
