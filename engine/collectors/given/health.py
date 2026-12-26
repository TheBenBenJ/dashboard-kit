"""The measures and the workouts given, in the fields of sante.json and the shape of Strava's list of activities."""

from __future__ import annotations

import datetime
from typing import Any

MINUTES_PER_HOUR = 60
SECONDS_PER_MINUTE = 60
METERS_PER_KM = 1000
# The measures that keep their number, by the field of sante.json they fill.
SAME_VALUE = {
    "pas": "steps",
    "distance_km": "distance_km",
    "energie_kcal": "active_kcal",
    "fc_repos": "resting_bpm",
    "hrv_nuit": "hrv_ms",
    "poids_kg": "weight_kg",
}
# The kinds of workouts, in the words of Strava, whose names the collector already knows.
SPORTS = {"run": "Run", "ride": "Ride", "walk": "Walk", "swim": "Swim", "strength": "WeightTraining"}
STRAVA = "Strava"


def given_days(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The measures of `health.json` by day, without the fields nothing measured."""
    days = {}
    for day in data.get("days", []):
        reading = {field: day[measure] for field, measure in SAME_VALUE.items() if day.get(measure) is not None}
        if day.get("sleep_minutes") is not None:
            reading["sommeil_h"] = round(day["sleep_minutes"] / MINUTES_PER_HOUR, 1)
        if reading:
            days[day["day"]] = reading
    return days


def given_activities(data: dict[str, Any]) -> list[dict[str, Any]]:
    """The workouts of `health.json` as activities of Strava's list, so that one reader makes every session."""
    return [_activity(workout) for workout in data.get("workouts", [])]


def is_from_strava(workout_id: str, data: dict[str, Any]) -> bool:
    """Whether a workout has a page on Strava: the other services have none to open."""
    return any(workout["id"] == workout_id and workout.get("source") == STRAVA for workout in data["workouts"])


def _activity(workout: dict[str, Any]) -> dict[str, Any]:
    begun = datetime.datetime.fromisoformat(workout["start"])
    local = begun.astimezone().replace(tzinfo=None) if begun.tzinfo else begun
    seconds = workout["minutes"] * SECONDS_PER_MINUTE
    return {
        "id": workout["id"],
        "name": workout["name"],
        "sport_type": SPORTS.get(workout["kind"]),
        "start_date_local": local.isoformat(timespec="seconds"),
        "distance": (workout.get("km") or 0) * METERS_PER_KM,
        "moving_time": seconds,
        "elapsed_time": seconds,
        "average_heartrate": workout.get("bpm"),
        "calories": workout.get("kcal"),
    }
