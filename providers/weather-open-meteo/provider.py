"""The weather of a town from Open-Meteo: no account, no key."""

import unicodedata
from typing import Any

from kit.contract import Context, ProviderError
from kit.http import Request, send_json, with_query
from kit.shapes import DayForecast, WeatherData

PLACES_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
FORECAST_DAYS = 7
PLACES_READ = 10


def _plain(text: str) -> str:
    """Without accents or capitals, so that « ille et vilaine » finds « Ille-et-Vilaine »."""
    letters = unicodedata.normalize("NFD", text.lower().replace("-", " "))
    return "".join(letter for letter in letters if not unicodedata.combining(letter)).strip()


def _place(context: Context) -> dict[str, Any]:
    """The town, narrowed by what follows the comma."""
    name, _, precision = context.text("city").partition(",")
    query = with_query(PLACES_URL, name=name.strip(), count=PLACES_READ, language="fr", format="json")
    places = send_json(Request(query)).get("results") or []
    if precision.strip():
        wanted = _plain(precision)
        regions = ("admin1", "admin2", "admin3", "country", "country_code")
        places = [place for place in places if any(wanted == _plain(str(place.get(key, ""))) for key in regions)]
    if not places:
        raise ProviderError(f"« {context.text('city')} » est introuvable")
    return places[0]


def collect(context: Context) -> WeatherData:
    """The weather now and over a week."""
    place = _place(context)
    url = with_query(
        FORECAST_URL,
        latitude=place["latitude"],
        longitude=place["longitude"],
        current="temperature_2m,weather_code",
        daily="weather_code,temperature_2m_min,temperature_2m_max,precipitation_probability_max",
        forecast_days=FORECAST_DAYS,
        timezone=context.timezone.key,
    )
    answer = send_json(Request(url))
    daily = answer["daily"]
    days = [
        DayForecast(day, code, low, high, rain)
        for day, code, low, high, rain in zip(
            daily["time"],
            daily["weather_code"],
            daily["temperature_2m_min"],
            daily["temperature_2m_max"],
            daily["precipitation_probability_max"],
            strict=True,
        )
    ]
    current = answer["current"]
    return WeatherData(place["name"], current["temperature_2m"], current["weather_code"], days)


def test(context: Context) -> str:
    """Say which place was understood."""
    place = _place(context)
    where = ", ".join(str(place[key]) for key in ("name", "admin2", "country") if place.get(key))
    return f"{where} : {round(collect(context).temperature)} °C."
