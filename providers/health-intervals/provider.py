"""Intervals.icu: the sessions and the nights of the watches that are linked to it, with a key and no application."""

from datetime import datetime, timedelta
from typing import Any

from kit.contract import Context, ProviderError
from kit.http import HttpFailure, Request, basic_auth, send_json, with_query
from kit.shapes import HealthData, HealthDay, Workout
from kit.sport import kind_of, name_of
from kit.wording import counted

API = "https://intervals.icu/api/v1/athlete/0"  # 0 is the owner of the key
SOURCE = "Intervals.icu"
SHOWN_DAYS = 60
REFUSED = (401, 403)


def _get(context: Context, what: str) -> list[dict[str, Any]]:
    newest = context.now.date()
    url = with_query(f"{API}/{what}", oldest=newest - timedelta(days=SHOWN_DAYS), newest=newest)
    try:
        answer: list[dict[str, Any]] = send_json(
            Request(url, headers={"Authorization": basic_auth("API_KEY", context.text("key"))})
        )
    except HttpFailure as error:
        if error.status in REFUSED:
            raise ProviderError("Intervals.icu refuse cette clé : copie-la à nouveau depuis ses réglages") from error
        raise
    return answer


def _day(item: dict[str, Any]) -> HealthDay:
    slept = item.get("sleepSecs")
    return HealthDay(
        day=item["id"],
        steps=item.get("steps"),
        resting_bpm=item.get("restingHR"),
        hrv_ms=item.get("hrv"),
        sleep_minutes=round(slept / 60) if slept else None,
        weight_kg=item.get("weight"),
    )


def _workout(context: Context, item: dict[str, Any]) -> Workout:
    kind, metres = kind_of(item.get("type") or ""), item.get("distance")
    return Workout(
        id=str(item["id"]),
        name=item.get("name") or name_of(kind),
        kind=kind,
        start=datetime.fromisoformat(item["start_date_local"]).replace(tzinfo=context.timezone).isoformat(),
        minutes=round((item.get("moving_time") or 0) / 60),
        km=round(metres / 1000, 2) if metres else None,
        bpm=item.get("average_heartrate"),
        kcal=item.get("calories"),
        source=SOURCE,
    )


def collect(context: Context) -> HealthData:
    """The measures and the sessions of the last two months. A session that came from Strava is an empty shell."""
    measured = ("steps", "restingHR", "hrv", "sleepSecs", "weight")
    days = [_day(item) for item in _get(context, "wellness") if any(item.get(key) for key in measured)]
    sessions = [_workout(context, item) for item in _get(context, "activities") if item.get("moving_time")]
    return HealthData(days, sorted(sessions, key=lambda item: item.start, reverse=True))


def test(context: Context) -> str:
    """Count what is readable."""
    data = collect(context)
    sessions = counted(len(data.workouts), "séance", "séances")
    return f"Intervals.icu répond : {sessions}, {counted(len(data.days), 'jour mesuré', 'jours mesurés')}."
