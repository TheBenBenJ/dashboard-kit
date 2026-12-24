"""The sessions of a Strava account, through the application the person created there.

Strava's terms forbid giving its data to an AI, and keeping it more than seven days: the manifest says so, and the core
applies it.
"""

from datetime import datetime, timedelta
from typing import Any

from kit.contract import Context, ProviderError
from kit.http import HttpFailure, Request, send_json, with_query
from kit.shapes import HealthData, Workout
from kit.sport import kind_of
from kit.wording import counted

ACTIVITIES = "https://www.strava.com/api/v3/athlete/activities"
SOURCE = "Strava"
SHOWN_DAYS = 60
PAGE_SIZE, MAX_PAGES = 100, 3
REFUSED = (402, 403)


def _page(context: Context, after: int, page: int) -> list[dict[str, Any]]:
    if context.access_token is None:
        raise ProviderError("appuie d'abord sur « Autoriser »")
    url = with_query(ACTIVITIES, after=after, per_page=PAGE_SIZE, page=page)
    try:
        answer: list[dict[str, Any]] = send_json(
            Request(url, headers={"Authorization": f"Bearer {context.access_token()}"})
        )
    except HttpFailure as error:
        if error.status in REFUSED:
            raise ProviderError(
                "Strava refuse l'accès : vérifie que ton abonnement est actif et que l'application voit tes activités"
            ) from error
        raise
    return answer


def _workout(context: Context, item: dict[str, Any]) -> Workout:
    metres, beats = item.get("distance"), item.get("average_heartrate")
    return Workout(
        id=str(item["id"]),
        name=item["name"],
        kind=kind_of(item.get("sport_type") or item.get("type") or ""),
        start=datetime.fromisoformat(item["start_date"]).astimezone(context.timezone).isoformat(),
        minutes=round(item["moving_time"] / 60),
        km=round(metres / 1000, 2) if metres else None,
        bpm=round(beats) if beats else None,
        source=SOURCE,
    )


def collect(context: Context) -> HealthData:
    """The sessions of the last two months, the latest first."""
    after = int((context.now - timedelta(days=SHOWN_DAYS)).timestamp())
    found: list[dict[str, Any]] = []
    for page in range(1, MAX_PAGES + 1):
        answer = _page(context, after, page)
        found += answer
        if len(answer) < PAGE_SIZE:
            break
    sessions = [_workout(context, item) for item in found]
    return HealthData(workouts=sorted(sessions, key=lambda item: item.start, reverse=True))


def test(context: Context) -> str:
    """Count what is readable, without naming it."""
    count = len(collect(context).workouts)
    return f"Strava répond : {counted(count, 'séance', 'séances')} en deux mois."
