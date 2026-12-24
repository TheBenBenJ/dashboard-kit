"""The weather of a town from Open-Meteo: no account, no key, and the model of the weather service of one's choice."""

from typing import Any

from kit.contract import Context
from kit.forecast import place_of, told
from kit.http import Request, send_json, with_query
from kit.shapes import DayForecast, HourForecast, WeatherData

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
FORECAST_DAYS = 7
DAILY = {
    "code": "weather_code",
    "low": "temperature_2m_min",
    "high": "temperature_2m_max",
    "rain_chance": "precipitation_probability_max",
    "rain_mm": "precipitation_sum",
    "sunrise": "sunrise",
    "sunset": "sunset",
}
HOURLY = {"temperature": "temperature_2m", "code": "weather_code", "rain_chance": "precipitation_probability"}
BEST = "best_match"


def _lines(block: dict[str, Any], names: dict[str, str]) -> list[dict[str, Any]]:
    """One line per moment, from the columns of the answer. A model that stops sooner leaves the last ones empty."""
    columns = {key: block.get(name) or [None] * len(block["time"]) for key, name in names.items()}
    lines = [
        {key: column[index] for key, column in columns.items()} | {"at": moment}
        for index, moment in enumerate(block["time"])
    ]
    return [line for line in lines if line["code"] is not None]


def _day(line: dict[str, Any]) -> DayForecast:
    return DayForecast(line.pop("at"), **{**line, "sunrise": line["sunrise"] or "", "sunset": line["sunset"] or ""})


def collect(context: Context) -> WeatherData:
    """The weather now, hour by hour and over a week."""
    place = place_of(context)
    url = with_query(
        FORECAST_URL,
        latitude=place.latitude,
        longitude=place.longitude,
        current="temperature_2m,weather_code",
        hourly=",".join(HOURLY.values()),
        daily=",".join(DAILY.values()),
        forecast_days=FORECAST_DAYS,
        timezone=context.timezone.key,
        models=context.text("model") or BEST,
    )
    answer = send_json(Request(url))
    current = answer["current"]
    return WeatherData(
        place=place.name,
        temperature=current["temperature_2m"],
        code=current["weather_code"] or 0,
        days=[_day(line) for line in _lines(answer["daily"], DAILY)],
        hours=[HourForecast(line.pop("at"), **line) for line in _lines(answer["hourly"], HOURLY)],
    )


def test(context: Context) -> str:
    """Say which place was understood."""
    return told(place_of(context), collect(context))
