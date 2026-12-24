"""The weather of a town from MET Norway, the service behind yr.no: no account, no key."""

from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from kit.contract import Context
from kit.forecast import Place, Reading, days_of, place_of, told
from kit.http import Request, send_json, with_query
from kit.shapes import DayForecast, HourForecast, WeatherData

FORECAST_URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
SUN_URL = "https://api.met.no/weatherapi/sunrise/3.0/sun"
PERIODS = ("next_1_hours", "next_6_hours")
MOMENT = "%Y-%m-%dT%H:%M"
THUNDER = 95
CLOUDY = 3
# The names of the service, without « _day » or « _night », as WMO codes.
SKIES = {
    "clearsky": 0,
    "fair": 1,
    "partlycloudy": 2,
    "cloudy": CLOUDY,
    "fog": 45,
    "lightrain": 61,
    "rain": 63,
    "heavyrain": 65,
    "lightrainshowers": 80,
    "rainshowers": 81,
    "heavyrainshowers": 82,
    "lightsnow": 71,
    "snow": 73,
    "heavysnow": 75,
    "lightsnowshowers": 85,
    "snowshowers": 85,
    "heavysnowshowers": 86,
}
SLEET = 67


def _code(symbol: str) -> int:
    name = symbol.partition("_")[0]
    if "thunder" in name:
        return THUNDER
    return SLEET if "sleet" in name else SKIES.get(name, CLOUDY)


def _reading(step: dict[str, Any], zone: ZoneInfo) -> Reading | None:
    """One step of the forecast: an hour for two days, then six."""
    data = step["data"]
    period = next((data[name] for name in PERIODS if name in data), None)
    if period is None:  # the last step only closes the previous one
        return None
    moment = datetime.fromisoformat(step["time"]).astimezone(zone)
    temperature = data["instant"]["details"]["air_temperature"]
    hour = HourForecast(moment.strftime(MOMENT), temperature, _code(period["summary"]["symbol_code"]))
    return Reading(hour, period.get("details", {}).get("precipitation_amount") or 0.0)


def _with_sun(day: DayForecast, place: Place, now: datetime) -> DayForecast:
    """The day with its sunrise and its sunset, which the service gives apart."""
    offset = (now.utcoffset() or timedelta()).total_seconds() // 60
    sign, (hours, minutes) = "-" if offset < 0 else "+", divmod(int(abs(offset)), 60)
    query = {
        "lat": place.latitude,
        "lon": place.longitude,
        "date": day.day,
        "offset": f"{sign}{hours:02d}:{minutes:02d}",
    }
    sun = send_json(Request(with_query(SUN_URL, **query)))["properties"]
    times = [(sun.get(name) or {}).get("time") or "" for name in ("sunrise", "sunset")]  # none in the polar night
    return replace(day, sunrise=times[0][:16], sunset=times[1][:16])


def collect(context: Context) -> WeatherData:
    """The weather now, hour by hour and over about nine days."""
    place = place_of(context)
    answer = send_json(Request(with_query(FORECAST_URL, lat=place.latitude, lon=place.longitude)))
    steps = answer["properties"]["timeseries"]
    readings = [reading for step in steps if (reading := _reading(step, context.timezone))]
    first, *others = days_of(readings)
    now = readings[0].hour
    days = [_with_sun(first, place, context.now), *others]
    return WeatherData(place.name, now.temperature, now.code, days, [reading.hour for reading in readings])


def test(context: Context) -> str:
    """Say which place was understood."""
    return told(place_of(context), collect(context))
