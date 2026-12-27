#!/usr/bin/env python3
"""Watch data read straight from Garmin Connect, without AI and without going through the iPhone.

Started by refresh.py with .venv-garmin/bin/python; the tokens are created by connexion-garmin.py. Writes the store
garmin.json: per day (the 3 latest) steps, distance, active and resting calories, resting heart rate, sleep (duration,
phases, bedtime, wake-up), Body Battery, stress and the heart rate hour by hour. The health collector merges this file
first. Also keeps garmin-historique.json, the unlimited history of daily energy, activities and strength sets.

The text printed at the end (and for each degraded source) is read back by refresh.py into the refresh journal: keep it
byte for byte. A source that fails never stops the run; the day or the section simply keeps what it had.
"""

from __future__ import annotations

import datetime
import functools
import importlib
import io
import json
import struct
import sys
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, NamedTuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors.shared.incident_log import report_incident  # noqa: E402
from core.owner import owner  # noqa: E402
from core.paths import config_path, store_path  # noqa: E402

Wire = dict[str, Any]
"""A JSON object of the store: French wire keys, read back by build/ and the page."""
GarminClient = Any
"""garminconnect.Garmin: the library ships no type stubs, and lives only in .venv-garmin."""

TOKEN_DIR = Path("~/.config/dashboard/garmin").expanduser()
STORE_NAME = "garmin.json"
HISTORY_STORE_NAME = "garmin-historique.json"

# Which days are read at each run: the 3 latest always, plus up to 10 days missing from the last 45 (the health page
# compares 7 days to the 30 before), plus 8 known days recorded before the newest measures existed.
ALWAYS_READ_DAYS = 3
LOOKBACK_DAYS = 45
MISSING_DAYS_PER_RUN = 10
STALE_DAYS_PER_RUN = 8
STALE_MARKER_KEY = "bb_recharge"
# Day curves (point by point) are only kept for today and yesterday.
CURVE_DAYS = 2
CURVE_KEYS = ("bb_courbe", "stress_heures")
KEPT_DAYS = 60
# Pacing section: minutes above the heart-rate ceiling are backfilled for known days that lack them (or were computed
# with another ceiling), one API call each.
DEFAULT_HR_CEILING_BPM = 140  # top of the watch's zone 2
HR_SAMPLE_INTERVAL_S = 120  # one heart-rate point every 2 minutes
MAX_HR_GAP_S = 300  # a hole of more than 5 minutes does not count as time above the ceiling
CEILING_BACKFILL_FIRST_DAY = 3
CEILING_BACKFILL_END_DAY = 35
CEILING_BACKFILL_MAX_DAYS = 60
WEIGHT_WINDOW_DAYS = 120
VO2MAX_WINDOW_DAYS = 28
VO2MAX_URL = "/metrics-service/metrics/maxmet/daily"  # the library's own method reads a single day of it
ACTIVITIES_LIMIT = 25
RUN_BLOCK_REQUESTS_PER_RUN = 6  # one request per run, kept afterwards
STRENGTH_SET_REQUESTS_PER_RUN = 4  # one request per strength session
MIN_RUN_SEGMENT_M = 50
RUN_MERGE_GAP_S = 15  # a stop of a few seconds stays in the same block
HR_ZONE_COUNT = 5
FIT_EPOCH_OFFSET_S = 631065600  # FIT counts seconds from 1989-12-31
FIT_BATTERY_MESSAGE = 104  # undocumented message, written every 5 minutes
FIT_TIMESTAMP_FIELD = 253
FIT_BATTERY_PERCENT_FIELD = 2
FIT_BATTERY_PERCENT_MAX = 100  # a larger value is the format's invalid marker
FIT_INVALID_BYTE = 255
FIT_DEFINITION_HEADER_BYTES = 5  # reserved, architecture, 2-byte message number, field count
FIT_ARCHITECTURE_OFFSET, FIT_MESSAGE_NUMBER_OFFSET, FIT_FIELD_COUNT_OFFSET = 1, 2, 4  # inside that header
FIT_FIELD_DEFINITION_BYTES = 3  # field number, size, base type
FIT_COMPRESSED_TIMESTAMP_FLAG = 0x80
FIT_DEFINITION_FLAG = 0x40
FIT_DEVELOPER_DATA_FLAG = 0x20
FIT_LOCAL_TYPE_MASK = 0x0F
FIT_COMPRESSED_LOCAL_TYPE_SHIFT = 5
FIT_COMPRESSED_LOCAL_TYPE_MASK = 3
FIT_FILE_SIZE_OFFSET = 4  # the 4-byte data size follows the protocol and profile versions
FIT_FILE_SIZE_BYTES = 4
SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 3600
MILLISECONDS_PER_SECOND = 1000
METERS_PER_KILOMETER = 1000
GRAMS_PER_KILOGRAM = 1000
ISO_DATE_CHARS = 10  # YYYY-MM-DD
ISO_MINUTE_CHARS = 16  # YYYY-MM-DDTHH:MM
SUMMARY_ERROR_CHARS = 120
RUN_BLOCK_ERROR_CHARS = 80
FAILURE_CHARS = 160

PR_TYPES = {
    1: "1 km",
    2: "1 mile",
    3: "5 km",
    4: "10 km",
    7: "Plus longue sortie",
}  # typeId of Garmin's personal records (running)
TRAINING_EFFECT_LABELS = {
    "RECOVERY": "Récupération",
    "AEROBIC_BASE": "Endurance de base",
    "TEMPO": "Tempo",
    "LACTATE_THRESHOLD": "Seuil",
    "VO2MAX": "VO2max",
    "ANAEROBIC_CAPACITY": "Capacité anaérobie",
    "SPEED": "Vitesse",
}
HISTORY_ACTIVITY_KEYS = ("date", "debut", "type", "nom", "duree_min", "kcal", "distance_km", "fc_moy", "fc_max")
STRENGTH_CATCH_UP_KEYS = ("date", "debut", "type", "nom", "duree_min", "kcal", "fc_moy", "fc_max")
HISTORY_DAY_KEYS = ("energie_kcal", "energie_repos_kcal", "pas")

LOCAL_ERRORS: tuple[type[Exception], ...] = (
    OSError,
    ValueError,
    TypeError,
    KeyError,
    IndexError,
    AttributeError,
    ArithmeticError,
    RuntimeError,
    zipfile.BadZipFile,
    struct.error,
)
LIBRARY_ERROR_NAMES = {
    "garminconnect": (
        "GarminConnectConnectionError",
        "GarminConnectAuthenticationError",
        "GarminConnectTooManyRequestsError",
    ),
    "garth.exc": ("GarthException",),
}


@functools.cache
def garmin_errors() -> tuple[type[Exception], ...]:
    """Failures a Garmin call or a parse of its answer can raise: local ones plus the library's own classes.

    The library lives only in .venv-garmin, so its exception classes are looked up when needed and skipped when absent.
    """
    found: list[type[Exception]] = []
    for module_name, names in LIBRARY_ERROR_NAMES.items():
        try:
            module = importlib.import_module(module_name)
        except ImportError:
            continue
        found.extend(getattr(module, name) for name in names if hasattr(module, name))
    return (*LOCAL_ERRORS, *found)


def report(line: str) -> None:
    """Print one line of the run summary, which refresh.py reads back for the journal."""
    sys.stdout.write(line + "\n")


def seconds_to_hours(seconds: float | None) -> float:
    """Hours rounded to two decimals; Garmin leaves a missing duration out, which counts as zero."""
    return round((seconds or 0) / SECONDS_PER_HOUR, 2)


def local_clock_time(milliseconds: int | None) -> str | None:
    """HH:MM of a Garmin « Local » timestamp: Garmin already shifted it to local time, so it is read as UTC."""
    if not milliseconds:
        return None
    try:
        return datetime.datetime.fromtimestamp(milliseconds / MILLISECONDS_PER_SECOND, datetime.UTC).strftime("%H:%M")
    except (OverflowError, OSError, ValueError, TypeError):
        return None


def _clock(milliseconds: int, pattern: str) -> str:
    """Local time of a UTC timestamp in ms: the heart-rate and stress arrays are UTC, the page shows the Mac's time."""
    return datetime.datetime.fromtimestamp(milliseconds / MILLISECONDS_PER_SECOND).strftime(pattern)


def day_iso(today: datetime.date, days_ago: int) -> str:
    """ISO date `days_ago` days before `today`."""
    return (today - datetime.timedelta(days=days_ago)).isoformat()


@dataclass(slots=True)
class ActivitySummary:
    """One activity under `activites` in garmin.json; the values keep Garmin's units unless the name says otherwise."""

    activity_id: Any
    kind: str
    name: str | None
    start: str
    date: str
    distance_km: float
    duration_min: float
    heart_rate_avg: Any
    heart_rate_max: Any
    cadence: int | None
    kcal: Any
    vo2max: Any
    aerobic_effect: Any
    anaerobic_effect: Any
    effect_label: str | None
    heart_rate_zones_s: list[int]
    best_km_s: Any
    best_5km_s: Any
    best_10km_s: Any
    elevation_gain_m: Any
    place: str | None
    is_record: bool
    vigorous_minutes: Any
    moderate_minutes: Any
    steps: Any

    @classmethod
    def from_garmin(cls, activity: Wire) -> ActivitySummary:
        """Reduce one activity of Garmin's list to what the page shows."""
        start = (activity.get("startTimeLocal") or "")[:ISO_MINUTE_CHARS].replace(" ", "T")
        cadence = activity.get("averageRunningCadenceInStepsPerMinute")
        moving_s = activity.get("movingDuration") or activity.get("duration") or 0
        return cls(
            activity_id=activity.get("activityId"),
            kind=(activity.get("activityType") or {}).get("typeKey", ""),
            name=activity.get("activityName"),
            start=start,
            date=start[:ISO_DATE_CHARS],
            distance_km=round((activity.get("distance") or 0) / METERS_PER_KILOMETER, 2),
            duration_min=round(moving_s / SECONDS_PER_MINUTE, 1),
            heart_rate_avg=activity.get("averageHR"),
            heart_rate_max=activity.get("maxHR"),
            cadence=round(cadence) if cadence else None,
            kcal=activity.get("calories"),
            vo2max=activity.get("vO2MaxValue"),
            aerobic_effect=activity.get("aerobicTrainingEffect"),
            anaerobic_effect=activity.get("anaerobicTrainingEffect"),
            effect_label=TRAINING_EFFECT_LABELS.get(activity.get("trainingEffectLabel") or "", None),
            heart_rate_zones_s=[
                round(activity.get(f"hrTimeInZone_{zone}") or 0) for zone in range(1, HR_ZONE_COUNT + 1)
            ],
            best_km_s=activity.get("fastestSplit_1000"),
            best_5km_s=activity.get("fastestSplit_5000"),
            best_10km_s=activity.get("fastestSplit_10000"),
            elevation_gain_m=activity.get("elevationGain"),
            place=activity.get("locationName"),
            is_record=bool(activity.get("isPR")),
            vigorous_minutes=activity.get("vigorousIntensityMinutes"),
            moderate_minutes=activity.get("moderateIntensityMinutes"),
            steps=activity.get("steps"),
        )

    def to_dict(self) -> Wire:
        """Serialize with the wire keys of garmin.json, in the order the store has always had."""
        return {
            "id": self.activity_id,
            "type": self.kind,
            "nom": self.name,
            "debut": self.start,
            "date": self.date,
            "distance_km": self.distance_km,
            "duree_min": self.duration_min,
            "fc_moy": self.heart_rate_avg,
            "fc_max": self.heart_rate_max,
            "cadence": self.cadence,
            "kcal": self.kcal,
            "vo2max": self.vo2max,
            "te_aerobie": self.aerobic_effect,
            "te_anaerobie": self.anaerobic_effect,
            "te_libelle": self.effect_label,
            "zones_fc_s": self.heart_rate_zones_s,
            "meilleur_km_s": self.best_km_s,
            "meilleur_5km_s": self.best_5km_s,
            "meilleur_10km_s": self.best_10km_s,
            "denivele_m": self.elevation_gain_m,
            "lieu": self.place,
            "pr": self.is_record,
            "minutes_vigoureuses": self.vigorous_minutes,
            "minutes_moderees": self.moderate_minutes,
            "steps": self.steps,
        }


def summarize_activity(activity: Wire) -> Wire:
    """One activity of Garmin's list, reduced to what the page shows (wire keys of garmin.json)."""
    return ActivitySummary.from_garmin(activity).to_dict()


def pacing_ceiling_bpm() -> int:
    """Heart-rate ceiling of the pacing section (routine-config.json, pacing.plafond_fc; 140 bpm by default)."""
    try:
        config = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
        return int((config.get("pacing") or {}).get("plafond_fc") or DEFAULT_HR_CEILING_BPM)
    except (OSError, ValueError, TypeError, AttributeError):
        return DEFAULT_HR_CEILING_BPM


@dataclass(slots=True)
class CeilingLoad:
    """Minutes of the day above the pacing heart-rate ceiling, with the ceiling they were counted against."""

    minutes_above: int
    ceiling_bpm: int

    def to_dict(self) -> Wire:
        """Serialize with the day's wire keys in garmin.json."""
        return {"min_plafond": self.minutes_above, "plafond": self.ceiling_bpm}


def ceiling_load(points: Iterable[Iterable[Any]], ceiling: int) -> Wire:
    """Minutes spent above the ceiling, from the day's heart-rate readings [timestamp ms, bpm].

    A point stands for the time up to the next one (2 minutes for the last), and a hole longer than 5 minutes is capped.
    """
    samples = sorted((timestamp, bpm) for timestamp, bpm in points if bpm)
    seconds: float = 0
    for index, (timestamp, bpm) in enumerate(samples):
        if bpm > ceiling:
            gap = (
                (samples[index + 1][0] - timestamp) / MILLISECONDS_PER_SECOND
                if index + 1 < len(samples)
                else HR_SAMPLE_INTERVAL_S
            )
            seconds += min(max(gap, 0), MAX_HR_GAP_S)
    return CeilingLoad(minutes_above=round(seconds / SECONDS_PER_MINUTE), ceiling_bpm=ceiling).to_dict()


@dataclass(slots=True)
class RunBlock:
    """A stretch actually run, in seconds from the start of the session (the holes between blocks are the pauses)."""

    start_s: int
    end_s: int
    meters: int
    heart_rate_avg: int | None
    heart_rate_max: int | None

    def merge(self, *, end_s: float, meters: float, heart_rate_avg: float | None, heart_rate_max: float | None) -> None:
        """Absorb the next segment: distance-weighted average heart rate, same rounding as the page expects."""
        total = self.meters + meters
        if heart_rate_avg and self.heart_rate_avg:
            self.heart_rate_avg = round((self.heart_rate_avg * self.meters + heart_rate_avg * meters) / total)
        self.end_s = round(end_s)
        self.meters = round(total)
        self.heart_rate_max = max(self.heart_rate_max or 0, round(heart_rate_max or 0)) or None

    def to_wire(self) -> list[int | None]:
        """[start, end, meters, average heart rate, max heart rate], the shape of `blocs` in garmin.json."""
        return [self.start_s, self.end_s, self.meters, self.heart_rate_avg, self.heart_rate_max]


def _split_start(split: Wire) -> datetime.datetime | None:
    """Start time of a Garmin split, None when the field is not a date."""
    try:
        return datetime.datetime.fromisoformat(str(split.get("startTimeGMT")).replace("Z", "").split(".")[0])
    except ValueError:
        return None


def _add_run_segment(blocks: list[RunBlock], split: Wire, offset_s: float) -> None:
    """Append a run segment to the blocks, or merge it into the last one when the stop was shorter than 15 s."""
    end_s = offset_s + float(split.get("elapsedDuration") or split.get("duration") or 0)
    meters = float(split.get("distance") or 0)
    heart_rate, heart_rate_max = split.get("averageHR"), split.get("maxHR")
    if blocks and offset_s - blocks[-1].end_s < RUN_MERGE_GAP_S:
        blocks[-1].merge(end_s=end_s, meters=meters, heart_rate_avg=heart_rate, heart_rate_max=heart_rate_max)
        return
    blocks.append(
        RunBlock(
            round(offset_s),
            round(end_s),
            round(meters),
            round(heart_rate) if heart_rate else None,
            round(heart_rate_max) if heart_rate_max else None,
        )
    )


def running_blocks(client: GarminClient, activity_id: int) -> list[list[int | None]]:
    """Stretches run in a session, from Garmin's run / walk / stop split, as [start, end, meters, avg bpm, max bpm].

    The holes between two blocks are the pauses: the watch stops its clock during stops.
    """
    splits = (client.get_activity_typed_splits(int(activity_id)) or {}).get("splits") or []
    origin: datetime.datetime | None = None
    blocks: list[RunBlock] = []
    for split in splits:
        start = _split_start(split)
        if start is None:
            continue
        origin = origin or start
        if split.get("type") != "RWD_RUN" or (split.get("distance") or 0) < MIN_RUN_SEGMENT_M:
            continue
        _add_run_segment(blocks, split, (start - origin).total_seconds())
    return [block.to_wire() for block in blocks]


@dataclass(slots=True)
class PersonalRecord:
    """One personal record under `records` in garmin.json; `value` keeps Garmin's unit (seconds or meters)."""

    kind: str
    value: Any
    date: str
    activity: str | None
    activity_id: int | None

    def to_dict(self) -> Wire:
        """Serialize with the wire keys of garmin.json."""
        return {
            "type": self.kind,
            "valeur": self.value,
            "date": self.date,
            "activite": self.activity,
            "activite_id": self.activity_id,
        }


def personal_record(record: Wire) -> Wire:
    """One personal record, reduced to what the page shows (the caller keeps only the types of PR_TYPES)."""
    return PersonalRecord(
        kind=PR_TYPES[record["typeId"]],
        value=record.get("value"),
        date=(record.get("actStartDateTimeInGMTFormatted") or "")[:ISO_DATE_CHARS],
        activity=record.get("activityName"),
        activity_id=record.get("activityId"),
    ).to_dict()


class FitBattery(NamedTuple):
    """Last battery level noted in a FIT file: (timestamp in FIT seconds, percentage), (None, None) when absent."""

    timestamp: int | None
    level: int | None


@dataclass(slots=True)
class FitDefinition:
    """A FIT definition message: which message number its data messages carry and how their fields are laid out."""

    number: int
    byte_order: Literal["little", "big"]
    fields: list[tuple[int, int]]
    developer_bytes: int


def _read_fit_definition(data: bytes, position: int, header: int) -> tuple[FitDefinition, int]:
    """Parse a definition message whose header byte was just read; returns it and the position after it."""
    byte_order: Literal["little", "big"] = "little" if data[position + FIT_ARCHITECTURE_OFFSET] == 0 else "big"
    number = int.from_bytes(data[position + FIT_MESSAGE_NUMBER_OFFSET : position + FIT_FIELD_COUNT_OFFSET], byte_order)
    count = data[position + FIT_FIELD_COUNT_OFFSET]
    position += FIT_DEFINITION_HEADER_BYTES
    step = FIT_FIELD_DEFINITION_BYTES
    fields = [(data[position + step * k], data[position + step * k + 1]) for k in range(count)]
    position += step * count
    developer_bytes = 0
    if header & FIT_DEVELOPER_DATA_FLAG:
        developer_count = data[position]
        developer_bytes = sum(data[position + 2 + step * k] for k in range(developer_count))
        position += 1 + step * developer_count
    return FitDefinition(number, byte_order, fields, developer_bytes), position


def _read_fit_fields(data: bytes, position: int, definition: FitDefinition) -> dict[int, int]:
    """Field number -> raw integer value of one data message."""
    values: dict[int, int] = {}
    for field, size in definition.fields:
        values[field] = int.from_bytes(data[position : position + size], definition.byte_order)
        position += size
    return values


def fit_last_battery(data: bytes) -> FitBattery:
    """Last battery level of an activity's FIT file: message 104, undocumented, written every 5 minutes.

    Fields: 253 timestamp, 2 percentage (0 voltage in mV). (None, None) when the file holds none.
    """
    size_end = FIT_FILE_SIZE_OFFSET + FIT_FILE_SIZE_BYTES
    position, end = data[0], data[0] + struct.unpack("<I", data[FIT_FILE_SIZE_OFFSET:size_end])[0]
    definitions: dict[int, FitDefinition] = {}
    timestamp = level = None
    while position < end:
        header, position = data[position], position + 1
        if not header & FIT_COMPRESSED_TIMESTAMP_FLAG and header & FIT_DEFINITION_FLAG:  # a definition message
            definitions[header & FIT_LOCAL_TYPE_MASK], position = _read_fit_definition(data, position, header)
            continue
        compressed = bool(header & FIT_COMPRESSED_TIMESTAMP_FLAG)
        local_type = (
            (header >> FIT_COMPRESSED_LOCAL_TYPE_SHIFT) & FIT_COMPRESSED_LOCAL_TYPE_MASK
            if compressed
            else header & FIT_LOCAL_TYPE_MASK
        )
        definition = definitions[local_type]
        if definition.number == FIT_BATTERY_MESSAGE:
            values = _read_fit_fields(data, position, definition)
            if values.get(FIT_BATTERY_PERCENT_FIELD, FIT_INVALID_BYTE) <= FIT_BATTERY_PERCENT_MAX:
                timestamp, level = values.get(FIT_TIMESTAMP_FIELD), values[FIT_BATTERY_PERCENT_FIELD]
        position += sum(size for _, size in definition.fields) + definition.developer_bytes
    return FitBattery(timestamp, level)


@dataclass(slots=True)
class WatchBattery:
    """The watch's battery under `batterie` in garmin.json, read from the FIT file of one activity."""

    device_name: str
    level: int
    activity_id: Any
    read_at: str

    def to_dict(self) -> Wire:
        """Serialize with the wire keys of garmin.json."""
        return {"nom": self.device_name, "niveau": self.level, "activite_id": self.activity_id, "releve": self.read_at}


def watch_battery(client: GarminClient, activities: list[Wire], previous: Wire | None) -> Wire | None:
    """Battery level of the watch, one reading per new activity.

    Garmin Connect does not give the watch battery (batteryStatusCapable is false on the Forerunner 165), but the
    original FIT file of each activity does.
    """
    activity = next((item for item in activities if item.get("id")), None)
    if not activity or activity["id"] == (previous or {}).get("activite_id"):
        return previous
    archive = zipfile.ZipFile(
        io.BytesIO(client.download_activity(activity["id"], dl_fmt=client.ActivityDownloadFormat.ORIGINAL))
    )
    battery = fit_last_battery(archive.read(archive.namelist()[0]))
    if battery.level is None or battery.timestamp is None:
        return {**(previous or {}), "activite_id": activity["id"]}
    return WatchBattery(
        device_name=(client.get_device_last_used() or {}).get("lastUsedDeviceName") or "Montre",
        level=battery.level,
        activity_id=activity["id"],
        read_at=datetime.datetime.fromtimestamp(battery.timestamp + FIT_EPOCH_OFFSET_S)
        .astimezone()
        .isoformat(timespec="seconds"),
    ).to_dict()


@dataclass(slots=True)
class DailyTotals:
    """The day's totals from Garmin's user summary: steps, energy, heart rate, stress, Body Battery, intensity."""

    steps: Any
    distance_km: float | None
    active_kcal: Any
    resting_kcal: Any
    resting_heart_rate: Any
    heart_rate_min: Any
    heart_rate_max: Any
    stress_avg: Any
    body_battery_max: Any
    body_battery_min: Any
    body_battery_now: Any
    intensity_minutes: int
    floors: Any
    moderate_minutes: Any
    vigorous_minutes: Any
    intensity_minutes_goal: Any
    steps_goal: Any
    body_battery_charged: Any
    body_battery_drained: Any
    sedentary_min: int | None
    active_min: int | None

    @classmethod
    def from_garmin(cls, summary: Wire) -> DailyTotals:
        """Read Garmin's user summary; a vigorous minute counts twice, as on the watch."""
        moderate = summary.get("moderateIntensityMinutes")
        vigorous = summary.get("vigorousIntensityMinutes")
        active_s = (summary.get("activeSeconds") or 0) + (summary.get("highlyActiveSeconds") or 0)
        return cls(
            steps=summary.get("totalSteps"),
            distance_km=round((summary.get("totalDistanceMeters") or 0) / METERS_PER_KILOMETER, 2) or None,
            active_kcal=summary.get("activeKilocalories"),
            resting_kcal=summary.get("bmrKilocalories"),
            resting_heart_rate=summary.get("restingHeartRate"),
            heart_rate_min=summary.get("minHeartRate"),
            heart_rate_max=summary.get("maxHeartRate"),
            stress_avg=summary.get("averageStressLevel"),
            body_battery_max=summary.get("bodyBatteryHighestValue"),
            body_battery_min=summary.get("bodyBatteryLowestValue"),
            body_battery_now=summary.get("bodyBatteryMostRecentValue"),
            intensity_minutes=(moderate or 0) + 2 * (vigorous or 0),
            floors=summary.get("floorsAscended"),
            moderate_minutes=moderate,
            vigorous_minutes=vigorous,
            intensity_minutes_goal=summary.get("intensityMinutesGoal"),
            steps_goal=summary.get("dailyStepGoal"),
            body_battery_charged=summary.get("bodyBatteryChargedValue"),
            body_battery_drained=summary.get("bodyBatteryDrainedValue"),
            sedentary_min=round((summary.get("sedentarySeconds") or 0) / SECONDS_PER_MINUTE) or None,
            active_min=round(active_s / SECONDS_PER_MINUTE) or None,
        )

    def to_dict(self) -> Wire:
        """Serialize with the day's wire keys in garmin.json."""
        return {
            "pas": self.steps,
            "distance_km": self.distance_km,
            "energie_kcal": self.active_kcal,
            "energie_repos_kcal": self.resting_kcal,
            "fc_repos": self.resting_heart_rate,
            "fc_min": self.heart_rate_min,
            "fc_max": self.heart_rate_max,
            "stress_moyen": self.stress_avg,
            "body_battery_max": self.body_battery_max,
            "body_battery_min": self.body_battery_min,
            "body_battery_actuel": self.body_battery_now,
            "minutes_intenses": self.intensity_minutes,
            "etages": self.floors,
            "minutes_moderees": self.moderate_minutes,
            "minutes_vigoureuses": self.vigorous_minutes,
            "objectif_minutes": self.intensity_minutes_goal,
            "objectif_pas": self.steps_goal,
            "bb_recharge": self.body_battery_charged,
            "bb_depense": self.body_battery_drained,
            "sedentaire_min": self.sedentary_min,
            "actif_min": self.active_min,
        }


def _summary_fields(summary: Wire) -> Wire:
    """The day's totals (steps, energy, heart rate, stress, Body Battery, intensity minutes) under their wire keys."""
    return DailyTotals.from_garmin(summary).to_dict()


@dataclass(slots=True)
class NightSleep:
    """Last night's sleep: duration and phases in hours, bedtime and wake-up as local HH:MM, scores."""

    total_h: float
    deep_h: float
    rem_h: float
    light_h: float
    awake_min: int
    bedtime: str | None
    wake_up: str | None
    score: Any
    stress: Any
    awakenings: Any
    heart_rate: Any
    need_min: Any

    @classmethod
    def from_garmin(cls, sleep: Wire) -> NightSleep:
        """Read the `dailySleepDTO` of Garmin's sleep answer."""
        return cls(
            total_h=seconds_to_hours(sleep.get("sleepTimeSeconds")),
            deep_h=seconds_to_hours(sleep.get("deepSleepSeconds")),
            rem_h=seconds_to_hours(sleep.get("remSleepSeconds")),
            light_h=seconds_to_hours(sleep.get("lightSleepSeconds")),
            awake_min=round((sleep.get("awakeSleepSeconds") or 0) / SECONDS_PER_MINUTE),
            bedtime=local_clock_time(sleep.get("sleepStartTimestampLocal")),
            wake_up=local_clock_time(sleep.get("sleepEndTimestampLocal")),
            score=((sleep.get("sleepScores") or {}).get("overall") or {}).get("value"),
            stress=sleep.get("avgSleepStress"),
            awakenings=sleep.get("awakeCount"),
            heart_rate=sleep.get("avgHeartRate"),
            need_min=(sleep.get("sleepNeed") or {}).get("actual"),
        )

    def to_dict(self) -> Wire:
        """Serialize with the day's wire keys in garmin.json."""
        return {
            "sommeil_h": self.total_h,
            "sommeil_profond_h": self.deep_h,
            "sommeil_rem_h": self.rem_h,
            "sommeil_leger_h": self.light_h,
            "sommeil_eveil_min": self.awake_min,
            "coucher": self.bedtime,
            "lever": self.wake_up,
            "score_sommeil": self.score,
            "stress_sommeil": self.stress,
            "reveils": self.awakenings,
            "fc_sommeil": self.heart_rate,
            "besoin_sommeil_min": self.need_min,
        }


def _sleep_fields(sleep: Wire) -> Wire:
    """The night's duration, phases, bedtime, wake-up and scores under their wire keys."""
    return NightSleep.from_garmin(sleep).to_dict()


def _hourly_averages(points: Iterable[tuple[int, int]]) -> list[list[Any]]:
    """[["HH:00", rounded mean]] per local hour, from (timestamp ms, value) points."""
    by_hour: dict[str, list[int]] = {}
    for timestamp, value in points:
        by_hour.setdefault(_clock(timestamp, "%H"), []).append(value)
    return [[f"{hour}:00", round(sum(values) / len(values))] for hour, values in sorted(by_hour.items())]


def _add_summary(client: GarminClient, day_key: str, day: Wire) -> None:
    """Day totals; a failure is recorded in the day itself (`erreur_resume`) instead of stopping the run."""
    try:
        day.update(_summary_fields(client.get_user_summary(day_key) or {}))
    except garmin_errors() as error:
        day["erreur_resume"] = str(error)[:SUMMARY_ERROR_CHARS]


def _add_sleep(client: GarminClient, day_key: str, day: Wire) -> None:
    """Last night's sleep, only when Garmin recorded a duration; a failure is recorded as `erreur_sommeil`."""
    try:
        sleep = (client.get_sleep_data(day_key) or {}).get("dailySleepDTO") or {}
        if sleep.get("sleepTimeSeconds"):
            day.update(_sleep_fields(sleep))
    except garmin_errors() as error:
        day["erreur_sommeil"] = str(error)[:SUMMARY_ERROR_CHARS]


def _add_heart_rate(client: GarminClient, day_key: str, days_ago: int, ceiling: int, day: Wire) -> None:
    """Heart rate per hour, minutes above the pacing ceiling and (today, yesterday) the point-by-point curve."""
    try:
        readings = (client.get_heart_rates(day_key) or {}).get("heartRateValues") or []
        day["fc_heures"] = _hourly_averages((timestamp, bpm) for timestamp, bpm in readings if bpm)
        if readings:
            day.update(ceiling_load(readings, ceiling))
        if days_ago < CURVE_DAYS and readings:
            day["fc_2min"] = [[_clock(timestamp, "%H:%M"), bpm] for timestamp, bpm in sorted(readings) if bpm]
    except garmin_errors() as error:
        day["erreur_fc"] = str(error)[:SUMMARY_ERROR_CHARS]


@dataclass(slots=True)
class HeartRateVariability:
    """The night's heart-rate variability (ms) against the watch's balanced range, and Garmin's status word."""

    last_night: Any
    weekly_avg: Any
    balanced_low: Any
    balanced_high: Any
    status: Any

    def to_dict(self) -> Wire:
        """Serialize with the day's wire keys in garmin.json."""
        return {
            "hrv_nuit": self.last_night,
            "hrv_semaine": self.weekly_avg,
            "hrv_bas": self.balanced_low,
            "hrv_haut": self.balanced_high,
            "hrv_statut": self.status,
        }


@dataclass(slots=True)
class BloodOxygen:
    """The day's average and lowest SpO2, in percent."""

    average: Any
    lowest: Any

    def to_dict(self) -> Wire:
        """Serialize with the day's wire keys in garmin.json."""
        return {"spo2_moy": self.average, "spo2_min": self.lowest}


@dataclass(slots=True)
class Respiration:
    """Breaths per minute, asleep and awake."""

    asleep: Any
    awake: Any

    def to_dict(self) -> Wire:
        """Serialize with the day's wire keys in garmin.json."""
        return {"resp_sommeil": self.asleep, "resp_eveil": self.awake}


def _hrv_fields(client: GarminClient, day_key: str) -> Wire:
    summary = (client.get_hrv_data(day_key) or {}).get("hrvSummary") or {}
    baseline = summary.get("baseline") or {}
    return HeartRateVariability(
        last_night=summary.get("lastNightAvg"),
        weekly_avg=summary.get("weeklyAvg"),
        balanced_low=baseline.get("balancedLow"),
        balanced_high=baseline.get("balancedUpper"),
        status=summary.get("status"),
    ).to_dict()


def _spo2_fields(client: GarminClient, day_key: str) -> Wire:
    data = client.get_spo2_data(day_key) or {}
    return BloodOxygen(average=data.get("averageSpO2"), lowest=data.get("lowestSpO2")).to_dict()


def _respiration_fields(client: GarminClient, day_key: str) -> Wire:
    data = client.get_respiration_data(day_key) or {}
    return Respiration(
        asleep=data.get("avgSleepRespirationValue"), awake=data.get("avgWakingRespirationValue")
    ).to_dict()


def _body_battery_curve(client: GarminClient, day_key: str) -> Wire:
    battery = client.get_body_battery(day_key) or []
    values = (battery[0] if battery else {}).get("bodyBatteryValuesArray") or []
    return {"bb_courbe": [[_clock(timestamp, "%H:%M"), value] for timestamp, value in values if value is not None]}


def _stress_hours(client: GarminClient, day_key: str) -> Wire:
    values = (client.get_stress_data(day_key) or {}).get("stressValuesArray") or []
    points = ((timestamp, value) for timestamp, value in values if value is not None and value >= 0)
    return {"stress_heures": _hourly_averages(points)}


def _add_optional(day: Wire, producers: Iterable[Callable[[], Wire]]) -> None:
    """Merge each optional measure into the day; one that fails is left out of the day and goes to the journal only.

    The page never shows the failure; the incident names the measure (the producer's function) and the cause.
    """
    for produce in producers:
        try:
            day.update(produce())
        except garmin_errors() as error:
            measure = getattr(getattr(produce, "func", produce), "__name__", "measure")
            report_incident("garmin", f"optional day measure {measure}", error)


def read_day(client: GarminClient, day_key: str, days_ago: int, ceiling: int, previous_day: Wire) -> Wire:
    """Everything the page keeps for one day, without the empty values.

    Today's and yesterday's curves are read again; older days keep the curves recorded earlier.
    """
    day: Wire = {"date": day_key}
    _add_summary(client, day_key, day)
    _add_sleep(client, day_key, day)
    _add_heart_rate(client, day_key, days_ago, ceiling, day)
    _add_optional(
        day,
        [
            functools.partial(_hrv_fields, client, day_key),
            functools.partial(_spo2_fields, client, day_key),
            functools.partial(_respiration_fields, client, day_key),
        ],
    )
    if days_ago < CURVE_DAYS:
        _add_optional(
            day,
            [
                functools.partial(_body_battery_curve, client, day_key),
                functools.partial(_stress_hours, client, day_key),
            ],
        )
    else:
        for key in CURVE_KEYS:
            if previous_day.get(key):
                day[key] = previous_day[key]
    return {key: value for key, value in day.items() if value not in (None, [], "")}


def days_to_read(today: datetime.date, known_days: Wire) -> list[int]:
    """Day offsets to read at this run: the latest days, days never read, and known days lacking the new measures."""
    to_read = list(range(ALWAYS_READ_DAYS))
    to_read += [n for n in range(ALWAYS_READ_DAYS, LOOKBACK_DAYS) if day_iso(today, n) not in known_days][
        :MISSING_DAYS_PER_RUN
    ]
    stale = [
        n
        for n in range(ALWAYS_READ_DAYS, LOOKBACK_DAYS)
        if n not in to_read
        and day_iso(today, n) in known_days
        and STALE_MARKER_KEY not in known_days[day_iso(today, n)]
    ]
    return to_read + stale[:STALE_DAYS_PER_RUN]


def refresh_days(client: GarminClient, today: datetime.date, ceiling: int, days: Wire) -> list[int]:
    """Read the due days into `days` (in place) and return the offsets that were read."""
    offsets = days_to_read(today, days)
    for days_ago in offsets:
        day_key = day_iso(today, days_ago)
        days[day_key] = read_day(client, day_key, days_ago, ceiling, days.get(day_key, {}))
    return offsets


def _fill_ceiling(client: GarminClient, day_key: str, ceiling: int, day: Wire) -> None:
    """Minutes above the ceiling of one known day, one API call; a failure leaves the day as it was."""
    try:
        readings = (client.get_heart_rates(day_key) or {}).get("heartRateValues") or []
        if readings:
            day.update(ceiling_load(readings, ceiling))
    except garmin_errors() as error:
        report_incident("garmin", "minutes above the ceiling", error)
        return


def backfill_ceiling(
    client: GarminClient, today: datetime.date, ceiling: int, days: Wire, already_read: list[int]
) -> None:
    """Minutes above the ceiling for known days that lack them or were computed with another ceiling.

    Stops as soon as every known day carries the current ceiling.
    """
    candidates = [n for n in range(CEILING_BACKFILL_FIRST_DAY, CEILING_BACKFILL_END_DAY) if n not in already_read]
    for days_ago in candidates[:CEILING_BACKFILL_MAX_DAYS]:
        day_key = day_iso(today, days_ago)
        if day_key not in days or days[day_key].get("plafond") == ceiling:
            continue
        _fill_ceiling(client, day_key, ceiling, days[day_key])
        if all(day.get("plafond") == ceiling for day in days.values()):
            break


def add_weights(client: GarminClient, today: datetime.date, days: Wire) -> None:
    """Weigh-ins entered in Garmin Connect (or from a Garmin scale) over the last 120 days, for the known days."""
    try:
        composition = client.get_body_composition(day_iso(today, WEIGHT_WINDOW_DAYS), today.isoformat()) or {}
        for entry in composition.get("dateWeightList") or []:
            day_key = (entry.get("calendarDate") or "")[:ISO_DATE_CHARS]
            if entry.get("weight") and day_key in days:
                days[day_key]["poids_kg"] = round(entry["weight"] / GRAMS_PER_KILOGRAM, 1)
    except garmin_errors() as error:
        report_incident("garmin", "weigh-ins", error)
        return


def _update_vo2max(client: GarminClient, today: datetime.date, fitness: Wire, days: Wire) -> None:
    """The latest VO2max of the last weeks, and the one of each known day.

    Garmin answers only for the days it computed one, after a run: asking for today alone would miss every value that
    came after the day's last reading.
    """
    try:
        url = f"{VO2MAX_URL}/{day_iso(today, VO2MAX_WINDOW_DAYS)}/{today.isoformat()}"
        readings = [reading.get("generic") or {} for reading in client.connectapi(url) or []]
        for reading in sorted(readings, key=lambda reading: reading.get("calendarDate") or ""):
            value = reading.get("vo2MaxPreciseValue") or reading.get("vo2MaxValue")
            if not value:
                continue
            fitness["vo2max"] = value
            if reading.get("calendarDate") in days:
                days[reading["calendarDate"]]["vo2max"] = value
    except garmin_errors() as error:
        report_incident("garmin", "VO2max", error)
        return


def _update_fitness_age(client: GarminClient, today_iso: str, fitness: Wire) -> None:
    try:
        data = client.get_fitnessage_data(today_iso) or {}
        fitness.update(
            {
                "age": data.get("chronologicalAge"),
                "age_physique": round(data["fitnessAge"], 1) if data.get("fitnessAge") else None,
                "age_atteignable": round(data["achievableFitnessAge"], 1) if data.get("achievableFitnessAge") else None,
            }
        )
    except garmin_errors() as error:
        report_incident("garmin", "fitness age", error)
        return


def _update_race_predictions(client: GarminClient, fitness: Wire) -> None:
    try:
        predictions = client.get_race_predictions() or {}
        if isinstance(predictions, list):
            predictions = predictions[0] if predictions else {}
        fitness.update(
            {
                "pred_5k_s": predictions.get("time5K"),
                "pred_10k_s": predictions.get("time10K"),
                "pred_semi_s": predictions.get("timeHalfMarathon"),
                "pred_marathon_s": predictions.get("timeMarathon"),
            }
        )
    except garmin_errors() as error:
        report_incident("garmin", "race predictions", error)
        return


def update_fitness(client: GarminClient, today: datetime.date, fitness: Wire, days: Wire) -> None:
    """VO2max, fitness age and race predictions (the watch has no « training status »).

    Read at every run, not once a day: a session changes them, and it comes after the first run of the day.
    """
    today_iso = today.isoformat()
    _update_vo2max(client, today, fitness, days)
    _update_fitness_age(client, today_iso, fitness)
    _update_race_predictions(client, fitness)
    fitness["releve"] = today_iso


def fetch_activities(client: GarminClient, fallback: list[Wire]) -> list[Wire]:
    """The latest activities for the fitness section; the earlier list stays when Garmin does not answer."""
    try:
        return [summarize_activity(activity) for activity in client.get_activities(0, ACTIVITIES_LIMIT)]
    except garmin_errors() as error:
        report(f"garmin : activités non relevées ({error})")
        return fallback


def attach_run_blocks(client: GarminClient, activities: list[Wire], previous_activities: list[Wire]) -> None:
    """Run blocks and pauses of each run (the session strip of the fitness section).

    Known blocks are kept; only six new runs are requested per run, one request each.
    """
    known = {activity.get("id"): activity for activity in previous_activities}
    requested = 0
    for activity in activities:
        if activity.get("type") != "running":
            continue
        if (known.get(activity.get("id")) or {}).get("blocs") is not None:
            activity["blocs"] = known[activity["id"]]["blocs"]
            continue
        if requested >= RUN_BLOCK_REQUESTS_PER_RUN:
            continue
        try:
            activity["blocs"] = running_blocks(client, activity["id"])
            requested += 1
        except garmin_errors() as error:
            reason = str(error)[:RUN_BLOCK_ERROR_CHARS]
            report(f"garmin : morceaux de la sortie {activity.get('id')} non relevés ({reason})")


def update_heart_rate_zones(client: GarminClient, today_iso: str, fitness: Wire, activities: list[Wire]) -> None:
    """The watch's heart-rate zones (lower bounds of zones 1 to 5), once a day, from the latest run."""
    if fitness.get("zones_le") == today_iso and fitness.get("zones_fc"):
        return
    try:
        run = next((activity for activity in activities if activity.get("type") == "running"), None)
        if not run:
            return
        zones = client.get_activity_hr_in_timezones(int(run["id"])) or []
        bounds = [
            zone.get("zoneLowBoundary")
            for zone in sorted(zones, key=lambda zone: zone.get("zoneNumber") or 0)
            if zone.get("zoneLowBoundary")
        ]
        if len(bounds) == HR_ZONE_COUNT:
            fitness["zones_fc"], fitness["zones_le"] = bounds, today_iso
    except garmin_errors() as error:
        report_incident("garmin", "heart-rate zones", error)
        return


def fetch_records(client: GarminClient, fallback: list[Wire]) -> list[Wire]:
    """Personal records for the fitness section; the earlier list stays when Garmin does not answer."""
    try:
        return [
            personal_record(record)
            for record in client.get_personal_record() or []
            if record.get("typeId") in PR_TYPES and record.get("value")
        ]
    except garmin_errors() as error:
        report(f"garmin : records non relevés ({error})")
        return fallback


def _merge_daily_energy(daily: Wire, days: Wire, today_iso: str) -> None:
    """Energy and steps of every finished day, which garmin.json forgets after 60 days."""
    for day_key, day in days.items():
        if day_key < today_iso and day.get("energie_kcal") is not None:
            daily[day_key] = {key: day[key] for key in HISTORY_DAY_KEYS if day.get(key) is not None}


def _merge_activities(per_activity: Wire, activities: list[Wire]) -> None:
    """Add the activities of this run to the history, keyed by id."""
    for activity in activities:
        if activity.get("id"):
            per_activity.setdefault(str(activity["id"]), {}).update(
                {key: activity[key] for key in HISTORY_ACTIVITY_KEYS if activity.get(key) is not None}
            )


def _catch_up_strength(client: GarminClient, per_activity: Wire, today_iso: str) -> None:
    """All the watch's strength sessions since the start, once (garmin.json only has the last 25 activities)."""
    history = owner().history
    since = history.first_day(history.strength_since, datetime.date.fromisoformat(today_iso))
    for item in client.get_activities_by_date(since, today_iso) or []:
        if (item.get("activityType") or {}).get("typeKey") == "strength_training":
            summary = summarize_activity(item)
            per_activity.setdefault(str(summary["id"]), {}).update(
                {key: summary[key] for key in STRENGTH_CATCH_UP_KEYS if summary.get(key) is not None}
            )


def _strength_series(exercise_sets: Wire) -> list[list[Any]]:
    """[exercise, variant, repetitions, load in kg (0 when not entered)] for each active set."""
    series = []
    for exercise_set in exercise_sets.get("exerciseSets") or []:
        if exercise_set.get("setType") != "ACTIVE":
            continue
        exercise = (exercise_set.get("exercises") or [{}])[0]
        series.append(
            [
                exercise.get("category") or "UNKNOWN",
                exercise.get("name"),
                exercise_set.get("repetitionCount") or 0,
                round((exercise_set.get("weight") or 0) / GRAMS_PER_KILOGRAM, 1),
            ]
        )
    return series


def _fetch_strength_sets(client: GarminClient, per_activity: Wire) -> None:
    """Sets of the latest strength sessions that have none yet, one request per session, four at most per run."""
    requested = 0
    for key, item in sorted(per_activity.items(), key=lambda entry: entry[1].get("debut", ""), reverse=True):
        if (
            item.get("type") == "strength_training"
            and "series" not in item
            and requested < STRENGTH_SET_REQUESTS_PER_RUN
        ):
            item["series"] = _strength_series(client.get_activity_exercise_sets(int(key)) or {})
            requested += 1


@dataclass(slots=True)
class GarminHistory:
    """The content of garmin-historique.json: daily energy and every activity, kept without limit."""

    read_at: str
    strength_caught_up: str | None
    days: Wire
    activities: Wire

    def to_dict(self) -> Wire:
        """Serialize with the wire keys of garmin-historique.json."""
        return {
            "releve_a": self.read_at,
            "muscu_rattrape": self.strength_caught_up,
            "jours": self.days,
            "activites": self.activities,
        }


def write_history(
    client: GarminClient, today: datetime.date, days: Wire, activities: list[Wire], released_at: str
) -> None:
    """Keep garmin-historique.json: daily energy and activities without limit (monthly energy of the health page)."""
    today_iso = today.isoformat()
    path = store_path(HISTORY_STORE_NAME, ensure=True)
    history = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    daily, per_activity = history.get("jours") or {}, history.get("activites") or {}
    _merge_daily_energy(daily, days, today_iso)
    _merge_activities(per_activity, activities)
    if not history.get("muscu_rattrape"):
        _catch_up_strength(client, per_activity, today_iso)
        history["muscu_rattrape"] = today_iso
    _fetch_strength_sets(client, per_activity)
    document = GarminHistory(
        read_at=released_at,
        strength_caught_up=history.get("muscu_rattrape"),
        days=dict(sorted(daily.items())),
        activities=per_activity,
    )
    path.write_text(json.dumps(document.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")


@dataclass(slots=True)
class GarminSnapshot:
    """The content of garmin.json, read by the health collector and the page."""

    read_at: str
    source: str
    fitness: Wire
    activities: list[Wire]
    records: list[Wire]
    days: Wire
    battery: Wire | None

    def to_dict(self) -> Wire:
        """Serialize with the wire keys of garmin.json."""
        return {
            "releve_a": self.read_at,
            "source": self.source,
            "forme": self.fitness,
            "activites": self.activities,
            "records": self.records,
            "jours": self.days,
            "batterie": self.battery,
        }


def build_snapshot(client: GarminClient, today: datetime.date, previous: Wire) -> Wire:
    """The content of garmin.json: refreshed days, fitness, activities, records and watch battery."""
    today_iso = today.isoformat()
    ceiling = pacing_ceiling_bpm()
    days = dict(previous.get("jours", {}))
    offsets = refresh_days(client, today, ceiling, days)
    backfill_ceiling(client, today, ceiling, days, offsets)
    add_weights(client, today, days)
    fitness = dict(previous.get("forme") or {})
    update_fitness(client, today, fitness, days)
    cutoff = day_iso(today, KEPT_DAYS)
    days = {key: day for key, day in days.items() if key >= cutoff}
    activities = fetch_activities(client, previous.get("activites") or [])
    attach_run_blocks(client, activities, previous.get("activites") or [])
    update_heart_rate_zones(client, today_iso, fitness, activities)
    records = fetch_records(client, previous.get("records") or [])
    battery = previous.get("batterie")
    try:
        battery = watch_battery(client, activities, battery)
    except garmin_errors() as error:
        report(f"garmin : batterie de la montre non relevée ({error})")
    return GarminSnapshot(
        read_at=datetime.datetime.now().isoformat(timespec="minutes"),
        source="Garmin Connect",
        fitness={key: value for key, value in fitness.items() if value is not None},
        activities=activities,
        records=records,
        days=days,
        battery=battery,
    ).to_dict()


def has_tokens() -> bool:
    """True when connexion-garmin.py has stored login tokens."""
    return TOKEN_DIR.exists() and any(TOKEN_DIR.iterdir())


def main() -> int:
    """Refresh garmin.json and garmin-historique.json, then print the one-line summary the journal shows."""
    if not has_tokens():
        report("garmin non configuré (.venv-garmin/bin/python connexion-garmin.py)")
        return 0
    from garminconnect import Garmin

    client = Garmin()
    client.login(tokenstore=str(TOKEN_DIR))
    today = datetime.date.today()
    path = store_path(STORE_NAME, ensure=True)
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    snapshot = build_snapshot(client, today, previous)
    path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        write_history(client, today, snapshot["jours"], snapshot["activites"], snapshot["releve_a"])
    except garmin_errors() as error:
        report(f"garmin : historique non écrit ({error})")
    today_day = snapshot["jours"].get(today.isoformat(), {})
    report(
        f"garmin : {len(snapshot['jours'])} jours, aujourd'hui {today_day.get('pas', '?')} pas, "
        f"FC repos {today_day.get('fc_repos', '?')}, sommeil {today_day.get('sommeil_h', '?')} h"
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (*garmin_errors(), ImportError) as error:  # type: ignore[misc]  # mypy cannot type a starred exception tuple
        report(f"garmin : échec {type(error).__name__} {str(error)[:FAILURE_CHARS]}")
        sys.exit(1)
