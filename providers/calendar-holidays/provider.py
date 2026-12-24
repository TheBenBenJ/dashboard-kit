"""The public holidays of a country, and the French school holidays: two public calendars, without an account."""

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from kit.contract import Context
from kit.http import Request, send_json, with_query
from kit.shapes import CalendarData, Event

HOLIDAYS_URL = "https://date.nager.at/api/v3/PublicHolidays"
SCHOOL_URL = "https://data.education.gouv.fr/api/explore/v2.1/catalog/datasets/fr-en-calendrier-scolaire/records"
FRANCE = "FR"
DAYS_AHEAD = 120
PERIODS_READ = 20
TEACHERS = "Enseignants"
# The names of the service in French; the feasts of one country alone keep their own.
NAMES = {
    "All Saints Day": "Toussaint",
    "All Saints' Day": "Toussaint",
    "Armistice Day": "Armistice de 1918",
    "Ascension Day": "Ascension",
    "Assumption": "Assomption",
    "Assumption Day": "Assomption",
    "Belgian National Day": "Fête nationale",
    "Canada Day": "Fête du Canada",
    "Christmas Day": "Noël",
    "Corpus Christi": "Fête-Dieu",
    "Easter Monday": "Lundi de Pâques",
    "Easter Sunday": "Pâques",
    "Epiphany": "Épiphanie",
    "Europe Day": "Journée de l'Europe",
    "German Unity Day": "Jour de l'unité allemande",
    "Good Friday": "Vendredi saint",
    "Immaculate Conception": "Immaculée Conception",
    "International Workers Day": "Fête du Travail",
    "Labour Day": "Fête du Travail",
    "National Day for Truth and Reconciliation": "Journée de la vérité et de la réconciliation",
    "New Year's Day": "Jour de l'an",
    "Pentecost": "Pentecôte",
    "Sovereign's birthday": "Fête nationale",
    "St. Stephen's Day": "Lendemain de Noël",
    "Swiss National Day": "Fête nationale suisse",
    "Thanksgiving": "Action de grâce",
    "Victoria Day": "Fête de la Reine",
    "Whit Monday": "Lundi de Pentecôte",
}
HOLIDAYS, SCHOOL = "Jours fériés", "Vacances scolaires"


def _whole_day(title: str, day: date, calendar: str) -> Event:
    return Event(title, f"{day}", f"{day + timedelta(1)}", True, "", calendar)


def _holidays(country: str, first: date, last: date) -> list[Event]:
    """The days off of the whole country, not of one of its regions."""
    days = [
        item
        for year in range(first.year, last.year + 1)
        for item in send_json(Request(f"{HOLIDAYS_URL}/{year}/{country}"), may_be_empty=True) or []
        if item.get("global")
    ]
    return [
        _whole_day(NAMES.get(item["name"], item["localName"]), date.fromisoformat(item["date"]), HOLIDAYS)
        for item in days
    ]


def _day(moment: str, zone: ZoneInfo) -> date:
    return datetime.fromisoformat(moment).astimezone(zone).date()


def _school(zone_name: str, first: date) -> list[Event]:
    """The first day of each break and the day school starts again: a line on every day between them says nothing."""
    fields = "description,population,start_date,end_date"
    where = f'zones="{zone_name}" and end_date>="{first}"'
    query = with_query(SCHOOL_URL, select=fields, group_by=fields, where=where, limit=PERIODS_READ)
    periods: list[dict[str, Any]] = send_json(Request(query)).get("results") or []
    paris = ZoneInfo("Europe/Paris")  # the ministry writes the midnight of Paris, whatever the zone
    events = []
    for period in periods:
        if period.get("population") == TEACHERS:
            continue
        start, end = _day(period["start_date"], paris), _day(period["end_date"], paris)
        events.append(_whole_day(period["description"], start, SCHOOL))
        if end > start:
            events.append(_whole_day("Reprise de l'école", end, SCHOOL))
    return events


def collect(context: Context) -> CalendarData:
    """The days off of the coming months."""
    first = context.now.date()
    last = first + timedelta(days=DAYS_AHEAD)
    country = context.text("country") or FRANCE
    events = _holidays(country, first, last)
    if country == FRANCE and context.text("school"):
        events += _school(context.text("school"), first)
    kept = [event for event in events if f"{first}" <= event.start <= f"{last}"]
    return CalendarData(sorted(kept, key=lambda event: event.start))


def test(context: Context) -> str:
    """Say the next day off."""
    events = collect(context).events
    if not events:
        return "Aucun jour férié dans les mois qui viennent."
    day = date.fromisoformat(events[0].start)
    return f"Prochaine date : {events[0].title}, le {day:%d/%m/%Y}."
