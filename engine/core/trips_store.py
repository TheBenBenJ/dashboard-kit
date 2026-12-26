"""Google Maps location history (Timeline) for the Déplacements tab.


Since 2024 Google keeps the Timeline on the phone only: no API, nothing in Takeout. The Maps app exports it to a JSON
file (Your Timeline -> ... -> Location and privacy settings -> Export Timeline data), which the owner mails to
themselves; collectors/trips.py finds that mail.

Read here, whatever the source:
- the phone export, Android shape (`semanticSegments`, `rawSignals`, `userLocationProfile`, coordinates written
  "48.11°, -1.67°");
- the phone export, iPhone shape (a top-level list of segments, coordinates written "geo:48.11,-1.67", numbers as
  strings);
- the former Takeout files: `Semantic Location History/YYYY/YYYY_MONTH.json` (`timelineObjects`) and `Records.json`
  (`locations`).

Everything becomes visits, moves and GPS points, merged into deplacements-historique.json (each export replaces the days
it covers and keeps the others: the phone forgets after its retention period, this file does not). Shared by
collectors/trips.py (import, summary) and server.py (one day, read live: no position is ever baked into the page).

The keys of the stored history and of the dicts sent to the page (`visites`, `trajets`, `t0`, `lat`, `km`...) are the
French wire contract: they are never renamed here.
"""

from __future__ import annotations

import datetime
import json
import logging
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.clock import PARIS_TZ, paris_wall_now
from core.paths import cache_path, store_path

logger = logging.getLogger(__name__)

# Off since the Déplacements tab was judged useless: no tab, no mail collection. The code and the stored history stay,
# so True brings both back.
TRIPS_ENABLED = False

HISTORY_FILE = store_path("deplacements-historique.json")
SUMMARY_FILE = store_path("deplacements.json")
PLACES_CACHE_FILE = cache_path("lieux-cache.json")
POINT_INTERVAL_SECONDS = 60  # one GPS point a minute at most: the raw signals come every few seconds
MAX_ACCURACY_METERS = 250  # a raw point less precise than this is dropped
EARTH_RADIUS_METERS = 6_371_000
MILLISECONDS_PER_SECOND = 1000
POINTS_WEIGHT = 20  # in comparing two versions of a day, this many GPS points count as one visit or move
FREQUENT_PLACES_LIMIT = 30
MAX_LATITUDE_DEGREES = 90
MAX_LONGITUDE_DEGREES = 180
COORDINATE_DECIMALS = 6  # about 0.1 m: enough for a place, small in the stored file
SECONDS_PER_MINUTE = 60
E7_DEGREE_SCALE = 1e7  # Google's latitudeE7/longitudeE7 are degrees times 10^7
ISO_DATE_CHARS = 10  # YYYY-MM-DD
ISO_MONTH_CHARS = 7  # YYYY-MM
ISO_YEAR_CHARS = 4
ISO_MONTH_START = 5
DAYS_PER_WEEK = 7
MONTHS_PER_YEAR = 12
SECONDS_PER_HOUR = 3600
METERS_PER_KILOMETER = 1000
FORMAT_SNIFF_SEGMENTS = 50  # how many leading segments are inspected to recognise an export shape
RECENT_IMPORTS_SHOWN = 5
WEEKS_SHOWN = 52
PLACE_TYPE_MIN_SHARE = 5  # a place is home or work when at least a fifth of its visits say so
EMPTY_HISTORY: dict[str, Any] = {"imports": [], "visites": [], "trajets": [], "points": {}, "noms": {}}

# Google's activity types -> the tab's modes, in the order of the legend
MODE_TYPES = {
    "voiture": (
        "IN_PASSENGER_VEHICLE",
        "IN_VEHICLE",
        "DRIVING",
        "IN_CAR",
        "IN_TAXI",
        "IN_ROAD_VEHICLE",
        "MOTORCYCLING",
        "MOTORCYCLE",
    ),
    "marche": ("WALKING", "ON_FOOT", "WALK", "HIKING"),
    "course": ("RUNNING",),
    "velo": ("CYCLING", "ON_BICYCLE", "BIKING", "BICYCLE"),
    "transports": (
        "IN_BUS",
        "IN_TRAIN",
        "IN_SUBWAY",
        "IN_TRAM",
        "IN_RAIL_VEHICLE",
        "IN_FERRY",
        "IN_CABLECAR",
        "IN_FUNICULAR",
        "IN_GONDOLA_LIFT",
    ),
    "avion": ("FLYING", "IN_PLANE", "IN_AIRPLANE"),
}
MODE_LABELS = {
    "voiture": "Voiture",
    "marche": "Marche",
    "course": "Course",
    "velo": "Vélo",
    "transports": "Transports",
    "avion": "Avion",
    "autre": "Autre",
}
PLACE_TYPES = {
    "HOME": "domicile",
    "TYPE_HOME": "domicile",
    "INFERRED_HOME": "domicile",
    "WORK": "travail",
    "TYPE_WORK": "travail",
    "INFERRED_WORK": "travail",
}
# Windows of the totals, in days back from the last day with data ("tout" starts at the first day).
SUMMARY_WINDOWS = {"7j": 6, "30j": 29, "12m": 364}


def travel_mode(google_type: Any) -> str:
    """The tab's mode ("voiture", "marche"...) of a Google activity type, "autre" when unknown."""
    normalized = re.sub(r"[\s-]+", "_", str(google_type or "").strip().upper())
    for mode, types in MODE_TYPES.items():
        if normalized in types:
            return mode
    return "autre"


def parse_time(value: Any) -> datetime.datetime | None:
    """ISO time, or milliseconds since 1970 -> aware datetime (the export's own offset, else Paris)."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)) or re.fullmatch(r"\d{12,14}", str(value)):
        return datetime.datetime.fromtimestamp(int(value) / MILLISECONDS_PER_SECOND, PARIS_TZ)
    text = str(value).strip().replace("Z", "+00:00")
    text = re.sub(r"(\.\d{6})\d+", r"\1", text)
    try:
        parsed = datetime.datetime.fromisoformat(text)
    except ValueError as error:
        logger.debug("unparseable trip timestamp: %s", error)
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=PARIS_TZ)
    elif parsed.utcoffset() == datetime.timedelta(0):
        parsed = parsed.astimezone(PARIS_TZ)
    return parsed


def parse_coordinates(value: Any) -> tuple[float, float] | None:
    """ "48.11°, -1.67°", "geo:48.11,-1.67", {"latLng": ...}, {"latitudeE7": ...} -> (lat, lon), or None."""
    if value is None:
        return None
    if isinstance(value, dict):
        for key in ("latLng", "LatLng", "point", "placeLocation", "location"):
            if key in value:
                return parse_coordinates(value[key])
        lat = value.get("latitudeE7", value.get("latE7"))
        lon = value.get("longitudeE7", value.get("lngE7"))
        if lat is not None and lon is not None:
            return int(lat) / E7_DEGREE_SCALE, int(lon) / E7_DEGREE_SCALE
        return None
    found = re.match(r"\s*(?:geo:)?\s*(-?\d+(?:\.\d+)?)°?\s*,\s*(-?\d+(?:\.\d+)?)°?", str(value))
    if not found:
        return None
    lat, lon = float(found.group(1)), float(found.group(2))
    if not (
        -MAX_LATITUDE_DEGREES <= lat <= MAX_LATITUDE_DEGREES and -MAX_LONGITUDE_DEGREES <= lon <= MAX_LONGITUDE_DEGREES
    ) or (lat == 0 and lon == 0):
        return None
    return lat, lon


def to_float(value: Any, default: float | None = None) -> float | None:
    """`value` as a float, `default` when it is not a number."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def distance_meters(first: tuple[float, float], second: tuple[float, float]) -> float:
    """Great-circle distance between two (lat, lon) points."""
    lat1, lat2 = math.radians(first[0]), math.radians(second[0])
    d_lat, d_lon = lat2 - lat1, math.radians(second[1] - first[1])
    half_chord = math.sin(d_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(d_lon / 2) ** 2
    return 2 * EARTH_RADIUS_METERS * math.asin(math.sqrt(min(1, half_chord)))


def iso_seconds(moment: datetime.datetime) -> str:
    """ISO text of a time, down to the second."""
    return moment.isoformat(timespec="seconds")


def day_of(iso_time: Any) -> str:
    """The "YYYY-MM-DD" day of an ISO time."""
    return str(iso_time)[:ISO_DATE_CHARS]


@dataclass(slots=True)
class PlaceLabel:
    """What a source says about a visited place: its id, its Google type, its name and its address."""

    place_id: Any = None
    google_type: Any = None
    name: Any = None
    address: Any = None


@dataclass(slots=True)
class MoveRoute:
    """Where a move went: its ends and the (time, position) pairs measured on the way."""

    origin: tuple[float, float] | None = None
    destination: tuple[float, float] | None = None
    path: Any = ()


@dataclass(slots=True)
class TimelineVisit:
    """A stay of the stored history (`visites`): ISO times with offset, position, the source's place id and type."""

    start: str
    end: str
    lat: float
    lon: float
    place_id: str | None = None
    place_type: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the history's wire keys; `lieu` and `type` only when the source gave them."""
        visit: dict[str, Any] = {"t0": self.start, "t1": self.end, "lat": self.lat, "lon": self.lon}
        if self.place_id:
            visit["lieu"] = self.place_id
        if self.place_type:
            visit["type"] = self.place_type
        return visit


@dataclass(slots=True)
class TimelineMove:
    """A move of the stored history (`trajets`): ISO times, the tab's mode, meters, and its ends when known."""

    start: str
    end: str
    mode: str
    meters: int
    origin: list[float] | None = None
    destination: list[float] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the history's wire keys; `de` and `a` only when the ends are known."""
        move: dict[str, Any] = {"t0": self.start, "t1": self.end, "mode": self.mode, "m": self.meters}
        if self.origin:
            move["de"] = self.origin
        if self.destination:
            move["a"] = self.destination
        return move


class ExportContent:
    """What one file gave: visits, moves, points ([epoch s, lat, lon, UTC offset in minutes]), named places."""

    def __init__(self) -> None:
        self.visits: list[dict[str, Any]] = []
        self.moves: list[dict[str, Any]] = []
        self.points: list[list[Any]] = []
        self.place_names: dict[str, dict[str, Any]] = {}
        self.format: str | None = None

    def add_visit(
        self, start: Any, end: Any, position: tuple[float, float] | None, place: PlaceLabel | None = None
    ) -> None:
        """Record a stay; one that ends before it starts, or has no position, is dropped."""
        place = place or PlaceLabel()
        begin, finish = parse_time(start), parse_time(end)
        if not begin or not finish or not position or finish < begin:
            return
        visit = TimelineVisit(
            start=iso_seconds(begin),
            end=iso_seconds(finish),
            lat=round(position[0], COORDINATE_DECIMALS),
            lon=round(position[1], COORDINATE_DECIMALS),
            place_id=str(place.place_id) if place.place_id else None,
            place_type=PLACE_TYPES.get(str(place.google_type or "").upper()),
        )
        if place.place_id and (place.name or place.address):
            names = (("nom", place.name), ("adresse", place.address))
            self.place_names[str(place.place_id)] = {key: value for key, value in names if value}
        self.visits.append(visit.to_dict())

    def add_move(self, start: Any, end: Any, google_type: Any, meters: Any, route: MoveRoute | None = None) -> None:
        """Record a move; without a distance it is measured between its ends."""
        route = route or MoveRoute()
        origin, destination = route.origin, route.destination
        begin, finish = parse_time(start), parse_time(end)
        if not begin or not finish or finish < begin:
            return
        distance = to_float(meters)
        if distance is None and origin and destination:
            distance = distance_meters(origin, destination)
        move = TimelineMove(
            start=iso_seconds(begin),
            end=iso_seconds(finish),
            mode=travel_mode(google_type),
            meters=round(distance or 0),
            origin=[round(origin[0], COORDINATE_DECIMALS), round(origin[1], COORDINATE_DECIMALS)] if origin else None,
            destination=[round(destination[0], COORDINATE_DECIMALS), round(destination[1], COORDINATE_DECIMALS)]
            if destination
            else None,
        )
        self.moves.append(move.to_dict())
        for when, position in route.path:
            self.add_point(when, position)

    def add_point(self, when: Any, position: tuple[float, float] | None, accuracy: Any = None) -> None:
        """Record a GPS point; one without a time or a position, or less precise than the limit, is dropped."""
        moment = when if isinstance(when, datetime.datetime) else parse_time(when)
        acc = to_float(accuracy, 0.0)
        if not moment or not position or (accuracy is not None and acc is not None and acc > MAX_ACCURACY_METERS):
            return
        utcoffset = moment.utcoffset()
        offset_minutes = int(utcoffset.total_seconds() // SECONDS_PER_MINUTE) if utcoffset is not None else 0
        self.points.append(
            [
                int(moment.timestamp()),
                round(position[0], COORDINATE_DECIMALS),
                round(position[1], COORDINATE_DECIMALS),
                offset_minutes,
            ]
        )


def _read_visit_segment(segment: dict[str, Any], visit: dict[str, Any], content: ExportContent) -> None:
    candidate = visit.get("topCandidate") or {}
    # A level-1 visit is the same stay seen as a wider place (a shopping centre around a shop).
    if str(visit.get("hierarchyLevel", 0)) == "0":
        content.add_visit(
            segment.get("startTime"),
            segment.get("endTime"),
            parse_coordinates(candidate.get("placeLocation")),
            PlaceLabel(candidate.get("placeId") or candidate.get("placeID"), candidate.get("semanticType")),
        )


def _read_path_segment(segment: dict[str, Any], path: list[Any], content: ExportContent) -> None:
    start = parse_time(segment.get("startTime"))
    for point in path:
        if not isinstance(point, dict):
            continue
        when = point.get("time")
        offset = point.get("durationMinutesOffsetFromStartTime")
        if when is None and start is not None and offset is not None:
            offset_minutes = to_float(offset, 0.0)
            if offset_minutes is not None:
                when = start + datetime.timedelta(minutes=offset_minutes)
        content.add_point(when, parse_coordinates(point.get("point")))


def read_segments(segments: list[Any], content: ExportContent) -> None:
    """The phone export's segments, Android or iPhone shape."""
    for segment in segments:
        if not isinstance(segment, dict):
            continue
        visit = segment.get("visit")
        if isinstance(visit, dict):
            _read_visit_segment(segment, visit, content)
        activity = segment.get("activity")
        if isinstance(activity, dict):
            candidate = activity.get("topCandidate") or {}
            content.add_move(
                segment.get("startTime"),
                segment.get("endTime"),
                candidate.get("type"),
                activity.get("distanceMeters"),
                MoveRoute(parse_coordinates(activity.get("start")), parse_coordinates(activity.get("end"))),
            )
        path = segment.get("timelinePath")
        if isinstance(path, list):
            _read_path_segment(segment, path, content)


def read_timeline_objects(objects: list[dict[str, Any]], content: ExportContent) -> None:
    """Former Takeout, Semantic Location History: one file per month."""
    for item in objects:
        place_visit, activity = item.get("placeVisit"), item.get("activitySegment")
        if isinstance(place_visit, dict):
            location, duration = place_visit.get("location") or {}, place_visit.get("duration") or {}
            content.add_visit(
                duration.get("startTimestamp") or duration.get("startTimestampMs"),
                duration.get("endTimestamp") or duration.get("endTimestampMs"),
                parse_coordinates(location),
                PlaceLabel(
                    location.get("placeId"), location.get("semanticType"), location.get("name"), location.get("address")
                ),
            )
        if isinstance(activity, dict):
            duration = activity.get("duration") or {}
            path = [
                (p.get("timestamp") or p.get("timestampMs"), parse_coordinates(p))
                for p in (activity.get("simplifiedRawPath") or {}).get("points") or []
            ]
            content.add_move(
                duration.get("startTimestamp") or duration.get("startTimestampMs"),
                duration.get("endTimestamp") or duration.get("endTimestampMs"),
                activity.get("activityType"),
                activity.get("distance"),
                MoveRoute(
                    parse_coordinates(activity.get("startLocation")),
                    parse_coordinates(activity.get("endLocation")),
                    path,
                ),
            )


def _read_phone_export(data: dict[str, Any], content: ExportContent) -> None:
    """The Android phone export: segments, then raw signals (a timestamped position with its accuracy)."""
    content.format = content.format or "android"
    read_segments(data.get("semanticSegments") or [], content)
    for raw in data.get("rawSignals") or []:
        position = raw.get("position") if isinstance(raw, dict) else None
        if isinstance(position, dict):
            where = parse_coordinates(position.get("LatLng") or position.get("latLng"))
            content.add_point(position.get("timestamp"), where, position.get("accuracyMeters"))


def _read_takeout_locations(locations: list[Any], content: ExportContent) -> None:
    """The former Takeout "Records": one point per entry."""
    content.format = content.format or "takeout"
    for point in locations:
        if isinstance(point, dict):
            content.add_point(
                point.get("timestamp") or point.get("timestampMs"), parse_coordinates(point), point.get("accuracy")
            )


def read_export(data: Any, content: ExportContent | None = None) -> ExportContent:
    """One decoded JSON file -> ExportContent (format left at None when nothing in it is a location history)."""
    content = content or ExportContent()
    if isinstance(data, list):
        shapes = ("visit", "activity", "timelinePath")
        if any(isinstance(s, dict) and any(shape in s for shape in shapes) for s in data[:FORMAT_SNIFF_SEGMENTS]):
            content.format = content.format or "iphone"
            read_segments(data, content)
        return content
    if not isinstance(data, dict):
        return content
    if "semanticSegments" in data or "rawSignals" in data:
        _read_phone_export(data, content)
    if "timelineObjects" in data:
        content.format = content.format or "takeout"
        read_timeline_objects(data["timelineObjects"] or [], content)
    if isinstance(data.get("locations"), list):
        _read_takeout_locations(data["locations"], content)
    return content


def load_history(path: Path | str = HISTORY_FILE) -> dict[str, Any]:
    """The stored history, or an empty one when the file is missing or damaged."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {key: type(value)() for key, value in EMPTY_HISTORY.items()}


def _thin_points(raw_points: list[list[Any]]) -> dict[str, list[list[Any]]]:
    """GPS points by day as [second of the day, lat, lon], at most one per POINT_INTERVAL_SECONDS."""
    by_day: dict[str, list[list[Any]]] = {}
    for timestamp, lat, lon, offset_minutes in sorted(raw_points):
        moment = datetime.datetime.fromtimestamp(
            timestamp, datetime.timezone(datetime.timedelta(minutes=offset_minutes))
        )
        day_points = by_day.setdefault(moment.date().isoformat(), [])
        second = moment.hour * SECONDS_PER_HOUR + moment.minute * SECONDS_PER_MINUTE + moment.second
        if day_points and second - day_points[-1][0] < POINT_INTERVAL_SECONDS:
            continue
        day_points.append([second, lat, lon])
    return by_day


def _day_weight(visits: list[Any], moves: list[Any], points: list[Any]) -> float:
    return len(visits) + len(moves) + len(points) / POINTS_WEIGHT


def _on_day(items: list[dict[str, Any]], day: str) -> list[dict[str, Any]]:
    return [item for item in items if day_of(item["t0"]) == day]


def merge_into_history(history: dict[str, Any], content: ExportContent) -> set[str]:
    """The days the new file covers replace the same days of the history; the other days stay.

    Returns the replaced days.
    """
    days = {day_of(v["t0"]) for v in content.visits} | {day_of(m["t0"]) for m in content.moves}
    points = _thin_points(content.points)
    days |= set(points)
    if days:
        # The export's first day is often cut by the phone's retention: kept as it was if the history knew more of it.
        first = min(days)
        before = _day_weight(
            _on_day(history.get("visites", []), first),
            _on_day(history.get("trajets", []), first),
            history.get("points", {}).get(first, []),
        )
        after = _day_weight(_on_day(content.visits, first), _on_day(content.moves, first), points.get(first, []))
        if before > after:
            days.discard(first)
            content.visits = [v for v in content.visits if day_of(v["t0"]) != first]
            content.moves = [m for m in content.moves if day_of(m["t0"]) != first]
            points.pop(first, None)
    kept_visits = [v for v in history.get("visites", []) if day_of(v["t0"]) not in days]
    history["visites"] = sorted(kept_visits + content.visits, key=lambda v: v["t0"])
    kept_moves = [m for m in history.get("trajets", []) if day_of(m["t0"]) not in days]
    history["trajets"] = sorted(kept_moves + content.moves, key=lambda m: m["t0"])
    stored_points = history.get("points", {})
    for day in days:
        stored_points.pop(day, None)
    stored_points.update(points)
    history["points"] = dict(sorted(stored_points.items()))
    history.setdefault("noms", {}).update(content.place_names)
    return days


def place_key(visit: dict[str, Any]) -> str:
    """The key of a visit's place: the source's place id, else its coordinates to four decimals."""
    return visit.get("lieu") or "{:.4f},{:.4f}".format(visit["lat"], visit["lon"])


def place_types(history: dict[str, Any]) -> dict[str, str]:
    """Home or work for a place, from all its visits.

    Google types only some of them ("Home" on one stay, "Unknown" on the next, at the same address). The type kept is
    the one of at least a fifth of the place's visits.
    """
    counts: dict[str, dict[str, int]] = {}
    for visit in history.get("visites", []):
        place_counts = counts.setdefault(place_key(visit), {"n": 0})
        place_counts["n"] += 1
        if visit.get("type"):
            place_counts[visit["type"]] = place_counts.get(visit["type"], 0) + 1
    result = {}
    for key, place_counts in counts.items():
        kept = max(("domicile", "travail"), key=lambda t: place_counts.get(t, 0))
        if place_counts.get(kept, 0) and place_counts[kept] >= place_counts["n"] / PLACE_TYPE_MIN_SHARE:
            result[key] = kept
    return result


def place_name(key: str, visit: dict[str, Any], history: dict[str, Any], cache: dict[str, Any]) -> tuple[Any, Any]:
    """(name, address or city) of a place.

    The name is the source's (former Takeout), else Domicile / Travail, else the reverse geocoding cache, else None.
    """
    named = (history.get("noms") or {}).get(key) or {}
    if named.get("nom"):
        return named["nom"], named.get("adresse")
    if visit.get("type") == "domicile":
        return "Domicile", None
    if visit.get("type") == "travail":
        return "Travail", None
    cached = cache.get(key) or {}
    if cached.get("nom"):
        return cached["nom"], cached.get("ville")
    return None, cached.get("ville")


def minutes_between(start: Any, end: Any) -> float:
    """Minutes from `start` to `end` (ISO times), 0 when either is unreadable or the order is reversed."""
    begin, finish = parse_time(start), parse_time(end)
    return max(0, (finish - begin).total_seconds() / SECONDS_PER_MINUTE) if begin and finish else 0


def _all_days(history: dict[str, Any]) -> list[str]:
    return sorted(
        {day_of(m["t0"]) for m in history.get("trajets", [])}
        | {day_of(v["t0"]) for v in history.get("visites", [])}
        | set(history.get("points", {}))
    )


@dataclass(slots=True)
class ModeTotal:
    """Kilometres, minutes and number of moves of one mode over one window of the summary (`totaux`)."""

    km: float = 0
    minutes: float = 0
    count: int = 0

    def add(self, km: float, minutes: float) -> None:
        """Count one more move."""
        self.km += km
        self.minutes += minutes
        self.count += 1

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the summary's wire keys, rounded to the precision the page shows."""
        return {"km": round(self.km, 1), "min": round(self.minutes), "n": self.count}


@dataclass(slots=True)
class FrequentPlace:
    """One place of the summary's `lieux`: visits and minutes spent, first and last visit, type, name and city."""

    key: str
    lat: float
    lon: float
    first_visit: str
    last_visit: str
    place_type: str | None
    visits: int = 0
    minutes: float = 0
    name: Any = None
    city: Any = None

    def add_visit(self, visit: dict[str, Any]) -> None:
        """Count one more stay at this place."""
        self.visits += 1
        self.minutes += minutes_between(visit["t0"], visit["t1"])
        self.last_visit = max(self.last_visit, visit["t0"])
        self.first_visit = min(self.first_visit, visit["t0"])

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the summary's wire keys (minutes rounded)."""
        return {
            "cle": self.key,
            "lat": self.lat,
            "lon": self.lon,
            "visites": self.visits,
            "min": round(self.minutes),
            "premiere": self.first_visit,
            "derniere": self.last_visit,
            "type": self.place_type,
            "nom": self.name,
            "ville": self.city,
        }


def _accumulate_moves(moves: list[dict[str, Any]], windows: dict[str, datetime.date]) -> tuple[dict[str, Any], ...]:
    """Totals per window and mode, and the km per mode by day, week (Monday) and month."""
    mode_totals: dict[str, dict[str, ModeTotal]] = {name: {} for name in windows}
    by_day: dict[str, dict[str, float]] = {}
    by_week: dict[str, dict[str, float]] = {}
    by_month: dict[str, dict[str, float]] = {}
    for move in moves:
        day = datetime.date.fromisoformat(day_of(move["t0"]))
        km, minutes, mode = (
            move.get("m", 0) / METERS_PER_KILOMETER,
            minutes_between(move["t0"], move["t1"]),
            move["mode"],
        )
        for name, start in windows.items():
            if day >= start:
                mode_totals[name].setdefault(mode, ModeTotal()).add(km, minutes)
        monday = (day - datetime.timedelta(days=day.weekday())).isoformat()
        for table, key in ((by_day, day.isoformat()), (by_week, monday), (by_month, day.isoformat()[:ISO_MONTH_CHARS])):
            table.setdefault(key, {})
            table[key][mode] = table[key].get(mode, 0) + km
    totals = {
        name: {mode: entry.to_dict() for mode, entry in per_mode.items()} for name, per_mode in mode_totals.items()
    }
    return totals, by_day, by_week, by_month


def _frequent_places(history: dict[str, Any], cache: dict[str, Any]) -> list[dict[str, Any]]:
    visits = history.get("visites", [])
    types = place_types(history)
    places: dict[str, FrequentPlace] = {}
    for visit in visits:
        key = place_key(visit)
        if key not in places:
            places[key] = FrequentPlace(
                key=key,
                lat=visit["lat"],
                lon=visit["lon"],
                first_visit=visit["t0"],
                last_visit=visit["t0"],
                place_type=types.get(key),
            )
        places[key].add_visit(visit)
    frequent = sorted(places.values(), key=lambda place: (-place.visits, -place.minutes))[:FREQUENT_PLACES_LIMIT]
    for place in frequent:
        place.name, place.city = place_name(place.key, {"type": place.place_type}, history, cache)
    return [place.to_dict() for place in frequent]


def _week_starts(first_day: str, last_day: datetime.date) -> list[str]:
    """Mondays from the first day's week (at most WEEKS_SHOWN back) to the last day's week, empty weeks included."""
    last_monday = last_day - datetime.timedelta(days=last_day.weekday())
    first = datetime.date.fromisoformat(first_day)
    first_monday = max(
        first - datetime.timedelta(days=first.weekday()), last_monday - datetime.timedelta(weeks=WEEKS_SHOWN - 1)
    )
    return [
        (first_monday + datetime.timedelta(weeks=i)).isoformat()
        for i in range((last_monday - first_monday).days // DAYS_PER_WEEK + 1)
    ]


def _month_keys(first_day: str, last_day: datetime.date) -> list[str]:
    """ "YYYY-MM" from the first day's month to the last day's month, empty months included."""
    year, month = int(first_day[:ISO_YEAR_CHARS]), int(first_day[ISO_MONTH_START:ISO_MONTH_CHARS])
    keys = []
    while (year, month) <= (last_day.year, last_day.month):
        keys.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == MONTHS_PER_YEAR else (year, month + 1)
    return keys


@dataclass(slots=True)
class TripsSummary:
    """The content of deplacements.json (an empty history writes only `maj`, `jours` and `imports`)."""

    updated_at: str
    first_day: str
    last_day: str
    day_count: int
    totals: dict[str, Any]
    places_last_30_days: int
    weeks: list[dict[str, Any]]
    months: list[dict[str, Any]]
    days: list[dict[str, Any]]
    places: list[dict[str, Any]]
    imports: list[Any]
    modes: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of deplacements.json."""
        return {
            "maj": self.updated_at,
            "premier": self.first_day,
            "dernier": self.last_day,
            "n_jours": self.day_count,
            "totaux": self.totals,
            "lieux_30j": self.places_last_30_days,
            "semaines": self.weeks,
            "mois": self.months,
            "jours": self.days,
            "lieux": self.places,
            "imports": self.imports,
            "modes": self.modes,
        }


def build_summary(history: dict[str, Any], cache: dict[str, Any]) -> dict[str, Any]:
    """deplacements.json: totals per mode over several windows, per week and month, frequent places, days with data."""
    moves, visits = history.get("trajets", []), history.get("visites", [])
    days = _all_days(history)
    now = paris_wall_now().isoformat(timespec="minutes")
    recent_imports = history.get("imports", [])[-RECENT_IMPORTS_SHOWN:]
    if not days:
        return {"maj": now, "jours": [], "imports": recent_imports}
    last_day = datetime.date.fromisoformat(days[-1])
    windows = {name: last_day - datetime.timedelta(days=back) for name, back in SUMMARY_WINDOWS.items()}
    windows["tout"] = datetime.date.fromisoformat(days[0])
    totals, by_day, by_week, by_month = _accumulate_moves(moves, windows)
    frequent = _frequent_places(history, cache)
    since_30_days = windows["30j"].isoformat()
    recent_places = {place_key(v) for v in visits if day_of(v["t0"]) >= since_30_days}

    def rounded(per_mode: dict[str, float]) -> dict[str, float]:
        """Kilometres per mode to one decimal, the precision the page shows."""
        return {mode: round(km, 1) for mode, km in per_mode.items()}

    return TripsSummary(
        updated_at=now,
        first_day=days[0],
        last_day=days[-1],
        day_count=len(days),
        totals=totals,
        places_last_30_days=len(recent_places),
        weeks=[{"lundi": k, "km": rounded(by_week.get(k, {}))} for k in _week_starts(days[0], last_day)],
        months=[{"mois": k, "km": rounded(by_month.get(k, {}))} for k in _month_keys(days[0], last_day)],
        days=[{"d": d, "km": round(sum(by_day.get(d, {}).values()), 1)} for d in days],
        places=frequent,
        imports=recent_imports,
        modes=MODE_LABELS,
    ).to_dict()


@dataclass(slots=True)
class DayVisit:
    """A stay of one day as the page shows it: times, position, the place's name, city and type, minutes."""

    start: str
    end: str
    lat: float
    lon: float
    name: Any
    city: Any
    place_type: str | None
    minutes: int

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the day sent to the page."""
        return {
            "t0": self.start,
            "t1": self.end,
            "lat": self.lat,
            "lon": self.lon,
            "nom": self.name,
            "ville": self.city,
            "type": self.place_type,
            "min": self.minutes,
        }


@dataclass(slots=True)
class DayMove:
    """A move of one day as the page shows it: times, mode, km, minutes and its ends (None when unknown)."""

    start: str
    end: str
    mode: str
    km: float
    minutes: int
    origin: Any
    destination: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the day sent to the page."""
        return {
            "t0": self.start,
            "t1": self.end,
            "mode": self.mode,
            "km": self.km,
            "min": self.minutes,
            "de": self.origin,
            "a": self.destination,
        }


@dataclass(slots=True)
class TripsDay:
    """One day of the Déplacements tab, read live by server.py: stays, moves, track, km per mode, neighbour days."""

    date: str
    visits: list[dict[str, Any]]
    moves: list[dict[str, Any]]
    track: list[Any]
    km_by_mode: dict[str, float]
    previous_day: str | None
    next_day: str | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the day sent to the page."""
        return {
            "date": self.date,
            "visites": self.visits,
            "trajets": self.moves,
            "trace": self.track,
            "km": self.km_by_mode,
            "precedent": self.previous_day,
            "suivant": self.next_day,
        }


def _day_visits(visits: list[dict[str, Any]], history: dict[str, Any], cache: dict[str, Any]) -> list[dict[str, Any]]:
    types = place_types(history)
    result = []
    for visit in visits:
        key = place_key(visit)
        typed = {**visit, "type": types.get(key)}
        name, city = place_name(key, typed, history, cache)
        result.append(
            DayVisit(
                start=typed["t0"],
                end=typed["t1"],
                lat=typed["lat"],
                lon=typed["lon"],
                name=name,
                city=city,
                place_type=typed["type"],
                minutes=round(minutes_between(typed["t0"], typed["t1"])),
            ).to_dict()
        )
    return result


def _day_moves(moves: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        DayMove(
            start=move["t0"],
            end=move["t1"],
            mode=move["mode"],
            km=round(move.get("m", 0) / METERS_PER_KILOMETER, 1),
            minutes=round(minutes_between(move["t0"], move["t1"])),
            origin=move.get("de"),
            destination=move.get("a"),
        ).to_dict()
        for move in moves
    ]


def _day_track(
    history: dict[str, Any], day: str, visits: list[dict[str, Any]], moves: list[dict[str, Any]]
) -> list[Any]:
    track = [[p[1], p[2]] for p in history.get("points", {}).get(day, [])]
    if len(track) >= 2:
        return track
    # No GPS point that day: the track joins the stays and the moves' ends, in time order.
    steps = [(v["t0"], [v["lat"], v["lon"]]) for v in visits]
    for move in moves:
        if move.get("de"):
            steps.append((move["t0"], move["de"]))
        if move.get("a"):
            steps.append((move["t1"], move["a"]))
    return [position for _, position in sorted(steps, key=lambda step: step[0])]


def build_day(history: dict[str, Any], cache: dict[str, Any], day: str) -> dict[str, Any]:
    """One day for the page: visits with their place's name, moves, the GPS track (points, else stays)."""
    visits = _on_day(history.get("visites", []), day)
    moves = _on_day(history.get("trajets", []), day)
    day_visits, day_moves = _day_visits(visits, history, cache), _day_moves(moves)
    days = _all_days(history)
    earlier = [d for d in days if d < day]
    later = [d for d in days if d > day]
    km_by_mode: dict[str, float] = {}
    for move in day_moves:
        km_by_mode[move["mode"]] = round(km_by_mode.get(move["mode"], 0) + move["km"], 1)
    return TripsDay(
        date=day,
        visits=day_visits,
        moves=day_moves,
        track=_day_track(history, day, visits, moves),
        km_by_mode=km_by_mode,
        previous_day=earlier[-1] if earlier else None,
        next_day=later[0] if later else None,
    ).to_dict()
