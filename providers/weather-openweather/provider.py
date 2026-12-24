"""The weather of a town from OpenWeather, with the free key of an account."""

from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from kit.contract import Context
from kit.forecast import Reading, days_of, place_of, told
from kit.http import Request, send_json, with_query
from kit.shapes import DayForecast, HourForecast, WeatherData

NOW_URL = "https://api.openweathermap.org/data/2.5/weather"
FORECAST_URL = "https://api.openweathermap.org/data/2.5/forecast"
MOMENT = "%Y-%m-%dT%H:%M"
FOG, CLOUDY = 45, 3
# The conditions of the service as WMO codes; the others follow their family.
CONDITIONS = {
    500: 61,
    501: 63,
    511: 66,
    520: 80,
    521: 81,
    522: 82,
    531: 82,
    600: 71,
    601: 73,
    602: 75,
    620: 85,
    621: 85,
    622: 86,
    800: 0,
    801: 1,
    802: 2,
}
FAMILIES = {2: 95, 3: 53, 5: 65, 6: 67, 7: FOG, 8: CLOUDY}


def _code(weather: list[dict[str, Any]]) -> int:
    condition = int(weather[0]["id"])
    return CONDITIONS.get(condition, FAMILIES.get(condition // 100, CLOUDY))


def _moment(seconds: int, zone: ZoneInfo) -> str:
    return datetime.fromtimestamp(seconds, UTC).astimezone(zone).strftime(MOMENT)


def _reading(step: dict[str, Any], zone: ZoneInfo) -> Reading:
    """Three hours of the forecast."""
    chance = round(float(step.get("pop") or 0) * 100)
    hour = HourForecast(_moment(step["dt"], zone), step["main"]["temp"], _code(step["weather"]), chance)
    return Reading(hour, sum(float((step.get(kind) or {}).get("3h") or 0) for kind in ("rain", "snow")))


def _with_sun(day: DayForecast, city: dict[str, Any], zone: ZoneInfo) -> DayForecast:
    times = [_moment(city[name], zone) if city.get(name) else "" for name in ("sunrise", "sunset")]
    return DayForecast(day.day, day.code, day.low, day.high, day.rain_chance, day.rain_mm, *times)


def collect(context: Context) -> WeatherData:
    """The weather now, every three hours and over five days."""
    place, zone = place_of(context), context.timezone
    query = {"lat": place.latitude, "lon": place.longitude, "units": "metric", "appid": context.text("key")}
    now = send_json(Request(with_query(NOW_URL, **query)))
    answer = send_json(Request(with_query(FORECAST_URL, **query)))
    current = Reading(HourForecast(_moment(now["dt"], zone), now["main"]["temp"], _code(now["weather"])))
    readings = [current, *(_reading(step, zone) for step in answer["list"])]
    first, *others = days_of(readings)
    days = [_with_sun(first, answer.get("city") or {}, zone), *others]
    hours = [reading.hour for reading in readings]
    return WeatherData(place.name, current.hour.temperature, current.hour.code, days, hours)


def test(context: Context) -> str:
    """Say which place was understood."""
    return told(place_of(context), collect(context))
