#!/usr/bin/env python3
"""Strava sessions straight from the official API, without any AI: updates seances-strava.json (the routine's format).

Tokens live in the secrets store (`python3 core/keychain_secrets.py set strava`). The access token is renewed
automatically. Three files are written:
- seances-strava.json: the sessions since `depuis`, with the details read a few at a time (splits, best efforts,
  calories, the pace and heart-rate curve of the last runs);
- courses-historique.json: every run of the account, for the fitness index of the builders (once a day);
- muscu-historique.json: every strength session, with the watch's calories and the description where the owner notes
  their exercises (once a day, details a few per run).

The lines printed are shown by the refresh journal and the JSON keys are read by the builders: both are a contract
and stay in French. Entry point: `python3 collectors/strava.py` (exit 0, or 1 and a "strava : échec" line).
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors.given.health import given_activities, is_from_strava  # noqa: E402
from core.clock import paris_today  # noqa: E402
from core.given import given  # noqa: E402
from core.keychain_secrets import read_json_secret, write_secret  # noqa: E402
from core.owner import owner  # noqa: E402
from core.paths import store_path  # noqa: E402

API_URL = "https://www.strava.com/api/v3"
TOKEN_URL = "https://www.strava.com/oauth/token"
REQUEST_TIMEOUT_SECONDS = 25
TOKEN_REFRESH_MARGIN_SECONDS = 120  # a token about to expire is renewed
SESSION_PAGES_MAX = 6  # pages of 100 activities
SESSION_PAGE_SIZE = 100
HISTORY_PAGES_MAX = 10  # pages of 200 activities
HISTORY_PAGE_SIZE = 200
HISTORY_OVERLAP_DAYS = 3  # an incremental history rereads this many days before its last known activity
MIN_DETAIL_KM = 2  # a run shorter than this gets no detail and no curve
MAX_RUN_DETAILS_PER_PASS = 8  # one request per run
MAX_STRENGTH_CALORIE_READS_PER_PASS = 4
SERIES_RUNS = 3  # the curve is drawn for the last runs only
SERIES_MIN_POINTS = 60
SERIES_MAX_POINTS = 240
MIN_RUNNING_SPEED_MS = 0.6  # below it the pace is not shown
SECONDS_PER_MINUTE = 60
METERS_PER_KM = 1000
KM_DECIMALS = 3  # distance points of a curve are kept to the metre
LOCAL_START_CHARS = 19  # YYYY-MM-DDTHH:MM:SS of `start_date_local`
ISO_DATE_CHARS = 10  # YYYY-MM-DD
CLOCK_START, CLOCK_END = 11, 16  # HH:MM inside an ISO timestamp
KILOJOULES_TO_KCAL = 0.239
STRENGTH_DETAILS_DEFAULT = "6"  # environment MUSCU_DETAILS: details read per pass in the strength history
BEST_EFFORT_NAMES = ("400m", "1K", "1 mile", "5K", "10K", "Half-Marathon")
RUN_TYPES = ("Run", "TrailRun", "VirtualRun")
STRENGTH_TYPES = ("WeightTraining", "Workout", "Crossfit")
GIVEN_SOURCE = "service branché"
KEPT_FROM_PREVIOUS = ("splits", "efforts", "detail_le", "serie", "kcal_lu")
# What a request or the reading of its answer can raise: the network (OSError covers timeouts and HTTP errors), bad
# JSON (ValueError), a missing or null field (KeyError, TypeError, IndexError, AttributeError).
STRAVA_READ_ERRORS = (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError)
TYPES: dict[str | None, str] = {
    "Run": "Course",
    "TrailRun": "Course",
    "VirtualRun": "Course",
    "WeightTraining": "Musculation",
    "Workout": "Musculation",
    "Ride": "Vélo",
    "Walk": "Marche",
    "Swim": "Natation",
    "Soccer": "Football",
    "Yoga": "Yoga",
}


def say(text: str) -> None:
    """Print one line of the collector's summary (the refresh journal shows it)."""
    sys.stdout.write(text + "\n")


def api_request(url: str, data: bytes | None = None, token: str | None = None) -> Any:
    """One call to the Strava API (a POST when `data` is given), the answer decoded from JSON."""
    request = urllib.request.Request(url, data=data, headers={"Authorization": f"Bearer {token}"} if token else {})
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        return json.loads(response.read().decode())


def _midnight_timestamp(day: datetime.date) -> int:
    return int(datetime.datetime.combine(day, datetime.time()).timestamp())


def _refreshed_token(app: dict[str, str], token: dict[str, Any]) -> dict[str, Any]:
    """Renew the access token and keep the new one in the secrets store."""
    answer = api_request(
        TOKEN_URL,
        urllib.parse.urlencode(
            {
                "client_id": app["client_id"],
                "client_secret": app["client_secret"],
                "grant_type": "refresh_token",
                "refresh_token": token["refresh_token"],
            }
        ).encode(),
    )
    renewed = {
        "refresh_token": answer["refresh_token"],
        "access_token": answer["access_token"],
        "expires_at": answer["expires_at"],
    }
    write_secret("strava_jeton", json.dumps(renewed))
    return renewed


@dataclass(slots=True)
class StravaSession:
    """One session of seances-strava.json, from one activity of Strava's list (distance in km, durations in min)."""

    session_id: str
    name: str
    kind: str
    date: str
    time: str
    place: str
    distance_km: float | None
    moving_min: float
    elapsed_min: float
    climb_m: int
    effort: Any
    energy_kcal: Any
    achievements: Any
    records: Any
    link: str
    track: str | None
    heart_rate_avg: int | None
    heart_rate_max: int | None

    @classmethod
    def from_activity(cls, activity: dict[str, Any]) -> StravaSession:
        """Read one activity of Strava's list; the energy comes from the kilojoules when Strava has them."""
        start = activity.get("start_date_local", "")[:LOCAL_START_CHARS]
        sport = activity.get("sport_type") or activity.get("type")
        return cls(
            session_id=str(activity["id"]),
            name=activity.get("name", ""),
            kind=TYPES.get(sport, sport or "Autre"),
            date=start[:ISO_DATE_CHARS],
            time=start[CLOCK_START:CLOCK_END],
            place="",
            distance_km=round(activity.get("distance", 0) / METERS_PER_KM, 2) or None,
            moving_min=round(activity.get("moving_time", 0) / SECONDS_PER_MINUTE, 1),
            elapsed_min=round(activity.get("elapsed_time", 0) / SECONDS_PER_MINUTE, 1),
            climb_m=round(activity.get("total_elevation_gain", 0)),
            effort=activity.get("suffer_score"),
            energy_kcal=(
                round(activity["kilojoules"] * KILOJOULES_TO_KCAL)
                if activity.get("kilojoules")
                else activity.get("calories")
            ),
            achievements=activity.get("achievement_count", 0),
            records=activity.get("pr_count", 0),
            link=f"https://www.strava.com/activities/{activity['id']}",
            track=(activity.get("map") or {}).get("summary_polyline") or None,
            heart_rate_avg=round(activity["average_heartrate"]) if activity.get("average_heartrate") else None,
            heart_rate_max=round(activity["max_heartrate"]) if activity.get("max_heartrate") else None,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of seances-strava.json."""
        return {
            "id": self.session_id,
            "nom": self.name,
            "type": self.kind,
            "date": self.date,
            "heure": self.time,
            "lieu": self.place,
            "distance_km": self.distance_km,
            "duree_min": self.moving_min,
            "duree_totale_min": self.elapsed_min,
            "denivele_m": self.climb_m,
            "effort": self.effort,
            "energie_kcal": self.energy_kcal,
            "succes": self.achievements,
            "records": self.records,
            "lien": self.link,
            "trace": self.track,
            "fc_moy": self.heart_rate_avg,
            "fc_max": self.heart_rate_max,
        }


def _session_of(activity: dict[str, Any]) -> dict[str, Any]:
    """One activity of the list as a session of seances-strava.json."""
    return StravaSession.from_activity(activity).to_dict()


def _fetch_sessions(since: datetime.date, token: str) -> list[dict[str, Any]]:
    after = _midnight_timestamp(since)
    sessions: list[dict[str, Any]] = []
    for page in range(1, SESSION_PAGES_MAX + 1):
        batch = api_request(
            f"{API_URL}/athlete/activities?after={after}&per_page={SESSION_PAGE_SIZE}&page={page}", token=token
        )
        if not batch:
            break
        sessions.extend(_session_of(activity) for activity in batch)
    return sessions


def _keep_previous_details(sessions: list[dict[str, Any]], known: list[dict[str, Any]]) -> None:
    """Keep the place the routine knew and the details already read: an empty list never erases them."""
    previous = {s["id"]: s for s in known}
    for session in sessions:
        if session["id"] not in previous:
            continue
        old = previous[session["id"]]
        if not session["lieu"]:
            session["lieu"] = old.get("lieu", "")
        keys: tuple[str, ...] = KEPT_FROM_PREVIOUS
        if session["type"] == "Musculation" and not session.get("energie_kcal"):
            keys += ("energie_kcal",)
        for key in keys:
            if key in old and (key not in session or session.get(key) is None):
                session[key] = old[key]


def _newest_first(sessions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(sessions, key=lambda s: s["date"], reverse=True)


def _read_run_detail(session: dict[str, Any], token: str) -> None:
    """Splits per kilometre and best efforts of a run (one request); the assignments follow the answer's order."""
    detail = api_request(f"{API_URL}/activities/{session['id']}", token=token)
    session["splits"] = [
        {
            "km": split["split"],
            "m": round(split["distance"]),
            "s": split["moving_time"],
            "fc": round(split["average_heartrate"]) if split.get("average_heartrate") else None,
            "deniv": split.get("elevation_difference"),
        }
        for split in detail.get("splits_metric") or []
    ]
    session["efforts"] = [
        {"nom": effort["name"], "s": effort["elapsed_time"], "rang": effort.get("pr_rank")}
        for effort in detail.get("best_efforts") or []
        if effort["name"] in BEST_EFFORT_NAMES
    ]
    if detail.get("max_heartrate"):
        session["fc_max"] = round(detail["max_heartrate"])
    if detail.get("calories") and not session.get("energie_kcal"):
        session["energie_kcal"] = round(detail["calories"])
    session["detail_le"] = datetime.date.today().isoformat()


def _read_run_details(sessions: list[dict[str, Any]], token: str) -> None:
    """Details of the runs of MIN_DETAIL_KM and more, newest first, a few per pass."""
    read = 0
    for session in _newest_first(sessions):
        if (
            session["type"] != "Course"
            or (session.get("distance_km") or 0) < MIN_DETAIL_KM
            or "splits" in session
            or read >= MAX_RUN_DETAILS_PER_PASS
        ):
            continue
        try:
            _read_run_detail(session, token)
            read += 1
        except STRAVA_READ_ERRORS as error:
            say(f"strava : détail {session['id']} non relevé ({error})")


def _read_strength_calories(sessions: list[dict[str, Any]], token: str) -> None:
    """Calories of the strength sessions, missing from the list: the activity's detail gives them (watch)."""
    read = 0
    for session in _newest_first(sessions):
        if (
            session["type"] != "Musculation"
            or session.get("energie_kcal")
            or session.get("kcal_lu")
            or read >= MAX_STRENGTH_CALORIE_READS_PER_PASS
        ):
            continue
        try:
            detail = api_request(f"{API_URL}/activities/{session['id']}", token=token)
            session["energie_kcal"] = round(detail["calories"]) if detail.get("calories") else None
            session["kcal_lu"] = datetime.date.today().isoformat()
            read += 1
        except STRAVA_READ_ERRORS as error:
            say(f"strava : calories {session['id']} non relevées ({error})")


def _curve_of(streams: dict[str, Any]) -> list[list[Any]] | None:
    """[second, km, pace in s/km, heart rate] reduced to about SERIES_MAX_POINTS points, or None when too short."""
    times = (streams.get("time") or {}).get("data") or []
    distances = (streams.get("distance") or {}).get("data") or []
    speeds = (streams.get("velocity_smooth") or {}).get("data") or []
    heart_rates = (streams.get("heartrate") or {}).get("data") or []
    count = min(len(times), len(distances), len(speeds))
    if count < SERIES_MIN_POINTS:
        return None
    step = max(1, count // SERIES_MAX_POINTS)
    curve = []
    for i in range(0, count, step):
        window_speeds = [x for x in speeds[i : i + step] if x is not None]
        window_rates = [x for x in heart_rates[i : i + step] if x] if heart_rates else []
        speed = sum(window_speeds) / len(window_speeds) if window_speeds else 0
        curve.append(
            [
                int(times[i]),
                round(distances[i] / METERS_PER_KM, KM_DECIMALS),
                round(METERS_PER_KM / speed) if speed > MIN_RUNNING_SPEED_MS else None,
                round(sum(window_rates) / len(window_rates)) if window_rates else None,
            ]
        )
    return curve


def _read_run_curves(sessions: list[dict[str, Any]], token: str) -> None:
    """The pace and heart-rate curve of the last SERIES_RUNS runs (Strava streams, like the Garmin graphs)."""
    runs = [
        s for s in _newest_first(sessions) if s["type"] == "Course" and (s.get("distance_km") or 0) >= MIN_DETAIL_KM
    ]
    for session in runs[:SERIES_RUNS]:
        if "serie" in session:
            continue
        try:
            streams = api_request(
                f"{API_URL}/activities/{session['id']}/streams?keys=time,distance,heartrate,velocity_smooth&key_by_type=true",
                token=token,
            )
            curve = _curve_of(streams)
            if curve is not None:
                session["serie"] = curve
        except STRAVA_READ_ERRORS as error:
            say(f"strava : courbe {session['id']} non relevée ({error})")


def _safe_history(label: str, reader: Any, token: str) -> None:
    try:
        reader(token)
    except STRAVA_READ_ERRORS as error:
        say(f"strava : {label} non relevé ({error})")


def _merged(known: list[dict[str, Any]], read: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The sessions known and those just read, once each, in their order."""
    sessions = {session["id"]: session for session in known}
    for session in read:
        sessions[session["id"]] = {**sessions.get(session["id"], {}), **session}
    return sorted(sessions.values(), key=lambda session: (session["date"], session["heure"]))


def _keep_history(name: str, key: str, read: list[dict[str, Any]]) -> None:
    """Add the runs or the strength sessions just read to their history file, which keeps them for good."""
    path = store_path(name, ensure=True)
    known = json.loads(path.read_text(encoding="utf-8"))[key] if path.exists() else []
    state = {"releve_le": paris_today().isoformat(), "source": GIVEN_SOURCE, key: _merged(known, read)}
    path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def keep_given(data: dict[str, Any]) -> str:
    """Write the three files from the workouts another program reads (`core/given.py`)."""
    activities = given_activities(data)
    read = [_session_of(activity) for activity in activities]
    for session in read:
        if not is_from_strava(session["id"], data):
            session["lien"] = None
    path = store_path("seances-strava.json", ensure=True)
    known = json.loads(path.read_text(encoding="utf-8"))["seances"] if path.exists() else []
    sessions = _merged(known, read)
    today = paris_today().isoformat()
    since = min((session["date"] for session in sessions), default=today)
    state = {"depuis": since, "releve_le": today, "seances": sessions, "source": GIVEN_SOURCE}
    path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    runs = [_run_entry(activity) for activity in activities if activity["sport_type"] in RUN_TYPES]
    _keep_history("courses-historique.json", "courses", runs)
    strength = [activity for activity in activities if activity["sport_type"] in STRENGTH_TYPES]
    entries = [{"id": a["id"], **_strength_entry(a), "kcal": a["calories"], "detail_lu": True} for a in strength]
    _keep_history("muscu-historique.json", "seances", entries)
    return f"séances : {len(read)} reçue(s) d'un service branché, {len(sessions)} gardée(s)"


def main() -> int:
    """Update the three files; 0 when done (or when Strava is not configured)."""
    plugged = given("health")
    if plugged and plugged.get("workouts"):
        say(keep_given(plugged))
        return 0
    app, token = read_json_secret("strava_app"), read_json_secret("strava_jeton")
    if not app or not token:
        say("strava non configuré (python3 secrets_trousseau.py set strava)")
        return 0
    if token["expires_at"] < time.time() + TOKEN_REFRESH_MARGIN_SECONDS:
        token = _refreshed_token(app, token)
    access = token["access_token"]
    path = store_path("seances-strava.json", ensure=True)
    history = owner().history
    since = history.first_day(history.workouts_since, paris_today())
    state: dict[str, Any] = (
        json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"depuis": since, "seances": []}
    )
    sessions = _fetch_sessions(datetime.date.fromisoformat(state["depuis"]), access)
    _keep_previous_details(sessions, state.get("seances", []))
    _read_run_details(sessions, access)
    _read_strength_calories(sessions, access)
    _read_run_curves(sessions, access)
    sessions.sort(key=lambda s: (s["date"], s["heure"]))
    state.update({"releve_le": datetime.date.today().isoformat(), "seances": sessions, "source": "API Strava"})
    path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    last = sessions[-1]["date"] if sessions else "-"
    say(f"strava : {len(sessions)} séance(s) depuis {state['depuis']}, dernière {last}")
    _safe_history("historique des courses", read_run_history, access)
    _safe_history("historique de la musculation", read_strength_history, access)
    return 0


def _detail_limit(maximum: int | None) -> int:
    return maximum or int(os.environ.get("MUSCU_DETAILS", STRENGTH_DETAILS_DEFAULT))


def _history_after(known_days: list[str]) -> str:
    """The `&after=` parameter that rereads only the days near the last known activity ("" for everything)."""
    if not known_days:
        return ""
    since = datetime.date.fromisoformat(max(known_days)) - datetime.timedelta(days=HISTORY_OVERLAP_DAYS)
    return f"&after={_midnight_timestamp(since)}"


def _history_pages(token: str, after: str) -> Any:
    """The activities of the account page after page (HISTORY_PAGE_SIZE each), stopping at the last page."""
    for page in range(1, HISTORY_PAGES_MAX + 1):
        batch = api_request(
            f"{API_URL}/athlete/activities?per_page={HISTORY_PAGE_SIZE}&page={page}{after}", token=token
        )
        yield from batch or []
        if not batch or len(batch) < HISTORY_PAGE_SIZE:
            return


@dataclass(slots=True)
class StrengthEntry:
    """The listed fields of one strength session in the strength history (merged into the stored session)."""

    date: str
    time: str
    name: str
    duration_min: float
    heart_rate_avg: int | None
    heart_rate_max: int | None
    effort: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the strength history file."""
        return {
            "date": self.date,
            "heure": self.time,
            "nom": self.name,
            "duree_min": self.duration_min,
            "fc_moy": self.heart_rate_avg,
            "fc_max": self.heart_rate_max,
            "effort": self.effort,
        }


@dataclass(slots=True)
class RunEntry:
    """One run of the whole-account history (courses-historique.json), in meters and seconds."""

    run_id: str
    date: str
    time: str
    meters: int
    moving_s: int
    elapsed_s: int
    climb_m: int
    heart_rate_avg: float | None
    heart_rate_max: int | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the short wire keys of courses-historique.json."""
        return {
            "id": self.run_id,
            "date": self.date,
            "heure": self.time,
            "m": self.meters,
            "s": self.moving_s,
            "s_tot": self.elapsed_s,
            "deniv": self.climb_m,
            "fc": self.heart_rate_avg,
            "fc_max": self.heart_rate_max,
        }


def _strength_entry(activity: dict[str, Any]) -> dict[str, Any]:
    start = activity.get("start_date_local", "")[:LOCAL_START_CHARS]
    return StrengthEntry(
        date=start[:ISO_DATE_CHARS],
        time=start[CLOCK_START:CLOCK_END],
        name=activity.get("name", ""),
        duration_min=round((activity.get("moving_time") or 0) / SECONDS_PER_MINUTE, 1),
        heart_rate_avg=round(activity["average_heartrate"]) if activity.get("average_heartrate") else None,
        heart_rate_max=round(activity["max_heartrate"]) if activity.get("max_heartrate") else None,
        effort=activity.get("suffer_score"),
    ).to_dict()


def _read_strength_details(sessions: dict[str, dict[str, Any]], token: str, maximum: int | None) -> int:
    """Calories and description of the newest sessions, a few per pass; Strava's rate limit stops the pass."""
    read = 0
    for session in sorted(sessions.values(), key=lambda s: s["date"], reverse=True):
        if session.get("detail_lu") or read >= _detail_limit(maximum):
            continue
        try:
            detail = api_request(f"{API_URL}/activities/{session['id']}", token=token)
        except STRAVA_READ_ERRORS as error:  # Strava's request limit: keep what is read, the rest at the next pass
            say(f"strava : détail de la séance {session['id']} non relevé ({error})")
            break
        session.update(
            {
                "kcal": detail.get("calories") or None,
                "description": (detail.get("description") or "").strip(),
                "appareil": detail.get("device_name"),
                "detail_lu": True,
            }
        )
        read += 1
    return read


def read_strength_history(token: str, maximum: int | None = None) -> None:
    """Every strength session of the account, for the Forme tab: muscu-historique.json.

    The list is read once a day (every page the first time), then the detail of each session, newest first, a few per
    pass: the watch's calories and the description, where the exercises are sometimes noted ("- x4 54kg 8RM rowing"),
    which the page build reads.
    """
    path = store_path("muscu-historique.json", ensure=True)
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"seances": []}
    sessions = {s["id"]: s for s in state["seances"]}
    today = datetime.date.today().isoformat()
    if state.get("releve_le") != today:
        after = _history_after([s["date"] for s in sessions.values()])
        for activity in _history_pages(token, after):
            if (activity.get("sport_type") or activity.get("type")) in STRENGTH_TYPES:
                session = sessions.setdefault(str(activity["id"]), {"id": str(activity["id"])})
                session.update(_strength_entry(activity))
        state["releve_le"] = today
    read = _read_strength_details(sessions, token, maximum)
    listed = sorted(sessions.values(), key=lambda s: (s["date"], s.get("heure", "")))
    path.write_text(
        json.dumps(
            {"releve_le": state.get("releve_le"), "source": "API Strava", "seances": listed},
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    detailed = sum(1 for s in listed if s.get("detail_lu"))
    say(f"strava : musculation, {len(listed)} séances, {detailed} détaillées ({read} ce passage)")


def _run_entry(activity: dict[str, Any]) -> dict[str, Any]:
    start = activity.get("start_date_local", "")[:LOCAL_START_CHARS]
    return RunEntry(
        run_id=str(activity["id"]),
        date=start[:ISO_DATE_CHARS],
        time=start[CLOCK_START:CLOCK_END],
        meters=round(activity.get("distance") or 0),
        moving_s=activity.get("moving_time") or 0,
        elapsed_s=activity.get("elapsed_time") or 0,
        climb_m=round(activity.get("total_elevation_gain") or 0),
        heart_rate_avg=round(activity["average_heartrate"], 1) if activity.get("average_heartrate") else None,
        heart_rate_max=round(activity["max_heartrate"]) if activity.get("max_heartrate") else None,
    ).to_dict()


def read_run_history(token: str) -> None:
    """Every run of the account since the start (the API's list, no detail): courses-historique.json.

    The page build makes the fitness index of several years from it. Read once a day; after the first pass (every page)
    only the last known days and beyond. `s_tot`, the total time stops included: everything is reread once for the runs
    noted without it.
    """
    path = store_path("courses-historique.json", ensure=True)
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"courses": []}
    today = datetime.date.today().isoformat()
    complete = all("s_tot" in run for run in state["courses"])
    if state.get("releve_le") == today and complete:
        return
    after = _history_after([run["date"] for run in state["courses"]]) if complete else ""
    runs = {run["id"]: run for run in state["courses"]}
    for activity in _history_pages(token, after):
        if (activity.get("sport_type") or activity.get("type")) in RUN_TYPES:
            runs[str(activity["id"])] = _run_entry(activity)
    listed = sorted(runs.values(), key=lambda run: (run["date"], run["heure"]))
    path.write_text(
        json.dumps(
            {"releve_le": today, "source": "API Strava (liste des activités)", "courses": listed},
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    first = listed[0]["date"] if listed else "-"
    say(f"strava : historique, {len(listed)} courses depuis {first}")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # noqa: BLE001  # the script's last line of defence: one line for the journal, exit 1
        say(f"strava : échec {type(error).__name__} {error}")
        sys.exit(1)
