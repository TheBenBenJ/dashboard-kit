"""The weather: the town understood, and the same days whatever the service gives."""

import json
import unittest
import urllib.request
from typing import Any

from kit.contract import ProviderError
from kit.forecast import Reading, days_of
from kit.shapes import DayForecast, HourForecast
from tests.support import KitTest, context, provider

TOWNS = [("Saint-Denis", "Île-de-France", 48.9), ("Saint-Denis", "La Réunion", -20.9)]
NOON = 1_798_110_000  # 24 December 2026, in Paris


def towns(request: urllib.request.Request) -> str | None:
    """The answer of the search of towns, None for another request."""
    if "geocoding" not in request.full_url:
        return None
    return json.dumps({"results": [{"name": n, "admin1": a, "latitude": y, "longitude": 1} for n, a, y in TOWNS]})


class Days(unittest.TestCase):
    """`kit/forecast.py`: the days made from the hours."""

    @staticmethod
    def hour(moment: str, temperature: float, code: int, mm: float = 0.0, chance: int | None = None) -> Reading:
        return Reading(HourForecast(f"2026-12-{moment}", temperature, code, chance), mm)

    def test_the_sky_is_the_one_seen_by_day(self) -> None:
        cases = {
            "the usual sky": (
                [self.hour("24T10:00", 4, 1), self.hour("24T12:00", 6, 1), self.hour("24T14:00", 5, 3)],
                1,
            ),
            "a drop changes nothing": (
                [self.hour("24T10:00", 4, 1), self.hour("24T12:00", 6, 1), self.hour("24T14:00", 5, 61, 0.2)],
                1,
            ),
            "a wet day": (
                [self.hour("24T10:00", 4, 1), self.hour("24T12:00", 6, 1), self.hour("24T14:00", 5, 63, 4)],
                63,
            ),
            "the night does not count": ([self.hour("24T03:00", 4, 45), self.hour("24T12:00", 6, 1)], 1),
            "only the evening is left": ([self.hour("24T22:00", 4, 45)], 45),
        }
        for name, (readings, code) in cases.items():
            with self.subTest(case=name):
                self.assertEqual(days_of(readings)[0].code, code)

    def test_a_day_holds_its_extremes_and_its_rain(self) -> None:
        readings = [
            self.hour("24T10:00", 4, 1, 0.4, 20),
            self.hour("24T13:00", 7, 61, 1.1, 60),
            self.hour("25T00:00", 2, 0),
        ]
        self.assertEqual(
            days_of(readings),
            [DayForecast("2026-12-24", 61, 4, 7, 60, 1.5), DayForecast("2026-12-25", 0, 2, 2, None, 0)],
        )


class OpenMeteo(KitTest):
    """`weather-open-meteo`."""

    module = provider("weather-open-meteo")

    def answer(self, request: urllib.request.Request) -> str:
        if found := towns(request):
            return found
        self.assertIn(f"latitude={self.latitude}", request.full_url)
        self.assertIn(f"models={self.model}", request.full_url)
        daily = {"time": ["2026-12-24", "2026-12-25"], "weather_code": [3, None], "temperature_2m_min": [1.2, None]}
        daily |= {
            "temperature_2m_max": [7.8, None],
            "sunrise": ["2026-12-24T08:41", None],
            "precipitation_sum": [0, None],
        }
        hourly = {"time": ["2026-12-24T09:00"], "weather_code": [61], "temperature_2m": [5.4]}
        current = {"temperature_2m": 5.4, "weather_code": 61}
        return json.dumps({"current": current, "daily": daily, "hourly": hourly})

    def test_the_region_after_the_comma_chooses_the_town(self) -> None:
        self.web(self.answer)
        self.model = "best_match"
        for city, self.latitude in (("Saint-Denis", 48.9), ("Saint-Denis, la reunion", -20.9)):
            with self.subTest(city=city):
                data = self.module.collect(context(city=city))
                self.assertEqual((data.temperature, data.code, data.days[0].high), (5.4, 61, 7.8))

    def test_a_model_that_stops_sooner_gives_fewer_days(self) -> None:
        self.web(self.answer)
        self.model, self.latitude = "meteofrance_seamless", 48.9
        data = self.module.collect(context(city="Saint-Denis", model=self.model))
        self.assertEqual(data.days, [DayForecast("2026-12-24", 3, 1.2, 7.8, None, 0, "2026-12-24T08:41", "")])
        self.assertEqual(data.hours, [HourForecast("2026-12-24T09:00", 5.4, 61, None)])

    def test_an_unknown_town_is_named(self) -> None:
        self.web(lambda _: "{}")
        with self.assertRaisesRegex(ProviderError, "« Nulle-Part » est introuvable"):
            self.module.collect(context(city="Nulle-Part"))


class MetNorway(KitTest):
    """`weather-met-norway`."""

    module = provider("weather-met-norway")

    @staticmethod
    def step(time: str, temperature: float, **periods: Any) -> dict[str, Any]:
        details = {"instant": {"details": {"air_temperature": temperature}}}
        return {"time": time, "data": {**details, **periods}}

    def answer(self, request: urllib.request.Request) -> str:
        if found := towns(request):
            return found
        if "/sunrise/" in request.full_url:
            self.assertIn("offset=%2B01%3A00", request.full_url)
            return json.dumps({"properties": {"sunrise": {"time": "2026-12-24T08:41+01:00"}, "sunset": None}})
        rain = {"summary": {"symbol_code": "lightrainshowers_day"}, "details": {"precipitation_amount": 1.2}}
        steps = [
            self.step("2026-12-24T09:00:00Z", 5.4, next_1_hours=rain, next_6_hours={"summary": {"symbol_code": "x"}}),
            self.step("2026-12-24T23:00:00Z", 2, next_6_hours={"summary": {"symbol_code": "heavysleetandthunder"}}),
            self.step("2026-12-25T05:00:00Z", 1),
        ]
        return json.dumps({"properties": {"timeseries": steps}})

    def test_hours_become_days_here(self) -> None:
        self.web(self.answer)
        data = self.module.collect(context(city="Saint-Denis"))
        self.assertEqual((data.place, data.temperature, data.code), ("Saint-Denis", 5.4, 80))
        self.assertEqual([hour.moment for hour in data.hours], ["2026-12-24T10:00", "2026-12-25T00:00"])
        first, second = data.days
        self.assertEqual((first.rain_mm, first.sunrise, first.sunset), (1.2, "2026-12-24T08:41", ""))
        self.assertEqual((second.day, second.code), ("2026-12-25", 95))
        self.assertIn("Saint-Denis : 5 °C", self.module.test(context(city="Saint-Denis")))


class OpenWeather(KitTest):
    """`weather-openweather`."""

    module = provider("weather-openweather")

    def answer(self, request: urllib.request.Request) -> str:
        if found := towns(request):
            return found
        self.assertIn("appid=k", request.full_url)
        now = {"dt": NOON, "main": {"temp": 5.4}, "weather": [{"id": 741}]}
        if "/weather?" in request.full_url:
            return json.dumps(now)
        wet = {"dt": NOON + 10800, "main": {"temp": 7}, "weather": [{"id": 501}], "pop": 0.62, "rain": {"3h": 2.5}}
        return json.dumps({"list": [wet], "city": {"sunrise": NOON - 12000}})

    def test_the_present_opens_the_forecast(self) -> None:
        self.web(self.answer)
        data = self.module.collect(context(city="Saint-Denis", key="k"))
        self.assertEqual((data.temperature, data.code, len(data.hours)), (5.4, 45, 2))
        self.assertEqual(data.days, [DayForecast("2026-12-24", 63, 5.4, 7, 62, 2.5, "2026-12-24T08:40", "")])

    def test_a_refused_key_does_not_show(self) -> None:
        self.web(lambda request: towns(request) or (401, "{}"))
        with self.assertRaises(ProviderError) as caught:
            self.module.collect(context(city="Saint-Denis", key="secret"))
        self.assertNotIn("secret", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
