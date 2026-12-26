"""The home page: the weather, the week, the reminders, the tasks and the tiles of figures."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from typing import Any

from kit.page.blocks import Mark, Task, Tile, Wire
from kit.page.choices import Choices
from kit.page.french import DAYS, short_day, sky
from kit.wording import counted

WEEK_DAYS = 7
CURVE_HOURS = range(6, 24)
TILES_SHOWN = 6
HOUR_CHARS = 16  # YYYY-MM-DDTHH:MM

Data = dict[str, Any]


def monday(day: date) -> date:
    """The Monday of a day's week."""
    return day - timedelta(day.weekday())


def week_name(day: date) -> str:
    """« 2026-W52 »: the key of a week."""
    year, week, _ = day.isocalendar()
    return f"{year}-W{week:02d}"


def _event_days(event: Data, now: datetime) -> tuple[date, date, str, str]:
    """The first and last day an event covers, and its hours."""
    if event["all_day"]:
        first, last = date.fromisoformat(event["start"]), date.fromisoformat(event["end"]) - timedelta(1)
        return first, max(first, last), "", ""
    begun, ended = (datetime.fromisoformat(event[key]).astimezone(now.tzinfo) for key in ("start", "end"))
    # An evening that ends at midnight does not touch the next day.
    last = max(begun, ended - timedelta(minutes=1)).date()
    return begun.date(), last, f"{begun:%H:%M}", f"{ended:%H:%M}" if ended > begun else ""


def marks_by_day(events: Iterable[Data], now: datetime) -> dict[date, list[Mark]]:
    """The appointments of each day, one that lasts being there on each of its days."""
    days: defaultdict[date, list[Mark]] = defaultdict(list)
    for event in events:
        first, last, start, end = _event_days(event, now)
        for offset in range((last - first).days + 1):
            day = first + timedelta(offset)
            days[day].append(
                Mark(
                    title=event["title"],
                    start=start if day == first else "",
                    end=end if day == last else "",
                    place=event["place"],
                    calendar=event["calendar"],
                    before=day > first,
                    after=day < last,
                )
            )
    return {day: sorted(marks, key=lambda mark: mark.start) for day, marks in days.items()}


def _forecast(day: Data) -> Wire:
    line = {"tmax": round(day["high"]), "tmin": round(day["low"]), "libelle": sky(day["code"])}
    return {**line, "pluie": day["rain_chance"] or 0}


def forecasts(weather: Data | None) -> dict[str, Wire]:
    """The weather of each day known, by day."""
    return {day["day"]: _forecast(day) for day in (weather or {}).get("days", [])}


def _curve(hours: Iterable[Data], today: str) -> list[Wire]:
    """The hours drawn on the curve of the day."""
    return [
        {
            "h": hour["moment"][11:13],
            "t": round(hour["temperature"]),
            "p": hour["rain_chance"] or 0,
            "code": hour["code"],
        }
        for hour in hours
        if hour["moment"].startswith(today) and int(hour["moment"][11:13]) in CURVE_HOURS
    ]


def weather_card(weather: Data | None, today: date) -> Wire | None:
    """The weather of the day; None when no service gives it."""
    if not weather or not weather["days"]:
        return None
    day = next((item for item in weather["days"] if item["day"] == f"{today}"), weather["days"][0])
    card = {"ville": weather["place"], **_forecast(day), "heures": _curve(weather.get("hours", []), day["day"])}
    if day.get("rain_mm"):
        card["mm"] = round(day["rain_mm"], 1)
    if day.get("sunrise") and day.get("sunset"):
        card |= {"lever": day["sunrise"][11:HOUR_CHARS], "coucher": day["sunset"][11:HOUR_CHARS]}
    return card


def _task_mark(task: Task, *, done: bool) -> Wire:
    """A dated task, on its day: the page draws the same when it moves one."""
    count = len(task.products)
    looks = {"ico": "courses" if count else "checks", "detail": counted(count, "produit", "produits") if count else ""}
    line = {"cat": "tache", **looks, "heure": "", "titre": task.label, "theme": "accueil"}
    return {**line, "fait": done, "tache": _task_line(task, done=done)}


def _task_line(task: Task, *, done: bool) -> Wire:
    note = f"pour le {short_day(date.fromisoformat(task.due))}" if task.due else ""
    return task.to_dict(done=done, note=note)


def week_strip(data: Data, choices: Choices, now: datetime) -> Wire:
    """Seven days from today: what is planned, and the weather."""
    today = now.date()
    marks = marks_by_day(data.get("calendar", {}).get("events", []), now)
    skies = forecasts(data.get("weather"))
    days = []
    for offset in range(WEEK_DAYS):
        day = today + timedelta(offset)
        due = [task for task in choices.tasks if task.due == f"{day}" and not choices.is_over(week_name(today), task)]
        lines = [mark.to_strip() for mark in marks.get(day, [])]
        lines += [_task_mark(task, done=choices.is_done(week_name(today), task)) for task in due]
        name = DAYS[day.weekday()]
        line = {"date": f"{day}", "jour": name[:3], "nom": name, "num": day.day, "auj": offset == 0, "marques": lines}
        days.append({**line, "meteo": skies.get(f"{day}")})
    return {"meteo": weather_card(data.get("weather"), today), "jours": days}


def week_tasks(choices: Choices, today: date) -> Wire:
    """The tasks of the week: those of every week, those without a day, and those due before Sunday."""
    first, week = monday(today), week_name(today)
    sunday = first + timedelta(WEEK_DAYS - 1)
    lines = []
    for task in choices.tasks:
        if (not task.due or task.due <= f"{sunday}") and not choices.is_over(week, task):
            lines.append(_task_line(task, done=choices.is_done(week, task)))
    label = f"Semaine du {short_day(first)} au {short_day(sunday)}"
    return {"semaine": week, "semaine_iso": week, "libelle": label, "items": lines}


def tiles(prepared: Iterable[Data], health: Iterable[Tile], mails: Iterable[Wire]) -> list[Wire]:
    """The reminders: the services to complete, the pharmacy and the consultations, then the latest mails."""
    waiting = [
        Tile(f"Brancher {item['name']}", ", ".join(item["missing"]), "Réglages", "services", priority="haute")
        for item in prepared
    ]
    letters = [Tile(item["titre"], item["meta"], "Mail", "a-traiter", mail=item["id"]) for item in mails]
    return [tile.to_dict() for tile in [*waiting, *health, *letters][:TILES_SHOWN]]
