#!/usr/bin/env python3
"""The temperature curve of the home card follows the tenths of the forecast, not whole degrees. Offline.

python3 -I tests/test_weather_curve.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
from build import calendar  # noqa: E402
from collectors.shared.weather import WeatherHour  # noqa: E402

DAY = "2026-12-26"
MORNING = (11.4, 11.2, 11.1, 10.9, 11.0, 10.6, 10.5)  # 11 or 10 once rounded: a step
NAV_JS = (ROOT / "src/js/core/03-nav.js").read_text(encoding="utf-8")
PAGE_STUB = "const window = { addEventListener() {} }, document = { addEventListener() {} };"


def collected(temperatures: tuple[float, ...]) -> list[dict[str, Any]]:
    """The hours as web-data.json keeps them."""
    return [WeatherHour(f"{i:02d}:00", DAY, value, 0, 0, 3, 5).to_dict() for i, value in enumerate(temperatures)]


def run_js(expression: str) -> Any:
    """The value of an expression evaluated beside 03-nav.js."""
    code = f"{PAGE_STUB}\n{NAV_JS}\nconsole.log(JSON.stringify({expression}));"
    done = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
    return json.loads(done.stdout)


def drawn(hours: list[dict[str, Any]]) -> list[float]:
    """The ordinates of the curve."""
    told = json.dumps(hours)
    return run_js(f"((h) => h.map((_, i) => navWeatherScale(h).y(navSmoothTemperature(h, i))))({told})")


class WeatherCurveTests(unittest.TestCase):
    """Tenths from the collector to the curve."""

    def test_the_page_receives_whole_degrees_and_tenths(self) -> None:
        day = {"date": DAY, "tmin": 9, "tmax": 12, "libelle": "bruine", "heures": collected(MORNING)}
        with mock.patch.object(calendar, "WEB_DATA", {"meteo": {"ville": "Lille", "jours": [day]}}):
            today = calendar._populate_week_weather({}, DAY)
        assert today is not None
        self.assertEqual([hour["t"] for hour in today["heures"]][:4], [11, 11, 11, 11])
        self.assertEqual([hour["t_exact"] for hour in today["heures"]], list(MORNING))

    def test_a_slow_cooling_is_a_slope_not_a_step(self) -> None:
        heights = drawn(collected(MORNING))
        self.assertTrue(all(after > before for before, after in zip(heights, heights[1:], strict=False)), heights)

    def test_a_forecast_kept_without_tenths_is_still_drawn(self) -> None:
        hours = [{"h": f"{i:02d}", "t": value} for i, value in enumerate((4, 6, 8, 10))]
        heights = drawn(hours)
        self.assertEqual(heights, sorted(heights, reverse=True))

    def test_a_day_that_hardly_changes_stays_calm_in_the_middle(self) -> None:
        flat, calm = drawn(collected((10.0,) * 4)), drawn(collected((10.0, 10.1, 10.2, 10.3)))
        self.assertEqual(len(set(flat)), 1)
        self.assertLess(max(calm) - min(calm), 10)
        self.assertAlmostEqual((max(calm) + min(calm)) / 2, flat[0])


if __name__ == "__main__":
    unittest.main()
