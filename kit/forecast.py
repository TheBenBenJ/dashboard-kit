"""What the weather providers share: the town chosen by the person, and the days made from the hours."""

from __future__ import annotations

import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from statistics import mode

from kit.contract import Context, ProviderError
from kit.http import Request, send_json, with_query
from kit.shapes import DayForecast, HourForecast, WeatherData

PLACES_URL = "https://geocoding-api.open-meteo.com/v1/search"
PLACES_READ = 10
PLACE_DIGITS = 4  # about ten metres, and the most MET Norway accepts
DAY_CHARS = 10
WET_MM = 1  # under it, a shower does not make the sky of the day
DAYLIGHT = range(7, 21)


@dataclass(frozen=True, slots=True)
class Place:
    """A town of the world; `label` says which one it is among those of the same name."""

    name: str
    latitude: float
    longitude: float
    label: str


def _plain(text: str) -> str:
    """Without accents or capitals, so that « loire atlantique » finds « Loire-Atlantique »."""
    letters = unicodedata.normalize("NFD", text.lower().replace("-", " "))
    return "".join(letter for letter in letters if not unicodedata.combining(letter)).strip()


def place_of(context: Context) -> Place:
    """The town of the `city` field, narrowed by what follows its comma."""
    name, _, precision = context.text("city").partition(",")
    query = with_query(PLACES_URL, name=name.strip(), count=PLACES_READ, language="fr", format="json")
    places = send_json(Request(query)).get("results") or []
    if precision.strip():
        wanted = _plain(precision)
        regions = ("admin1", "admin2", "admin3", "country", "country_code")
        places = [place for place in places if any(wanted == _plain(str(place.get(key, ""))) for key in regions)]
    if not places:
        raise ProviderError(f"« {context.text('city')} » est introuvable")
    found = places[0]
    label = ", ".join(str(found[key]) for key in ("name", "admin2", "country") if found.get(key))
    return Place(found["name"], round(found["latitude"], PLACE_DIGITS), round(found["longitude"], PLACE_DIGITS), label)


def told(place: Place, data: WeatherData) -> str:
    """What a test answers: which town was understood, and its temperature."""
    return f"{place.label} : {round(data.temperature)} °C."


@dataclass(frozen=True, slots=True)
class Reading:
    """One hour, or a few, as a service gives it: `mm` is the rain of the whole period."""

    hour: HourForecast
    mm: float = 0.0


def _sky(readings: list[Reading], mm: float) -> int:
    """The sky of a day: its worst moment when it is wet, else what it is most of the time."""
    codes = [reading.hour.code for reading in readings if int(reading.hour.moment[11:13]) in DAYLIGHT]
    codes = codes or [reading.hour.code for reading in readings]
    return max(codes) if mm >= WET_MM else mode(codes)


def days_of(readings: Iterable[Reading]) -> list[DayForecast]:
    """The days of a service that only gives hours."""
    by_day: defaultdict[str, list[Reading]] = defaultdict(list)
    for reading in readings:
        by_day[reading.hour.moment[:DAY_CHARS]].append(reading)
    days = []
    for day, hours in by_day.items():
        temperatures = [reading.hour.temperature for reading in hours]
        chances = [reading.hour.rain_chance for reading in hours if reading.hour.rain_chance is not None]
        mm = round(sum(reading.mm for reading in hours), 1)
        rain = max(chances, default=None)
        days.append(DayForecast(day, _sky(hours, mm), min(temperatures), max(temperatures), rain, mm))
    return days
