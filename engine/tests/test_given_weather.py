"""The weather of a service the person chose: some tell no chance of rain nor wind, some ask to be named."""

from __future__ import annotations

import datetime
import json
import os
import shutil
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
from collectors.given.web import given_weather  # noqa: E402
from core import around  # noqa: E402

DAY = "2026-12-24"
NAV_JS = ROOT / "src" / "js" / "core" / "03-nav.js"
CREDIT = {"name": "Un service", "link": "https://weather.example/"}


def forecast(rain_chance: int | None, **more: Any) -> dict[str, Any]:
    """What `web-data.json` keeps of a service that gives one day, hour by hour, and no wind."""
    hours = [
        {"moment": f"{DAY}T{hour:02}:00", "temperature": 12, "code": 61, "rain_chance": rain_chance}
        for hour in range(24)
    ]
    day = {"day": DAY, "code": 61, "low": 4, "high": 12, "rain_chance": rain_chance}
    told = {"place": "Lille", "days": [day], "hours": hours, **more}
    return given_weather(told, {61: "pluie"}, datetime.datetime(2026, 12, 24, 9))


class PoorerForecastTests(unittest.TestCase):
    """The page is built all the same."""

    def show(self, weather: dict[str, Any]) -> None:
        for name, value in (("WEB_DATA", {"meteo": weather}), ("DAY_DATA", {"date": DAY})):
            patch = mock.patch.object(calendar, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_a_run_is_proposed_without_the_wind(self) -> None:
        self.show(forecast(20))
        with mock.patch.object(calendar.datetime, "date", wraps=datetime.date) as today:
            today.today.return_value = datetime.date(2026, 12, 23)
            slot = calendar.run_slot()
        assert slot is not None
        self.assertEqual((slot["pluie"], slot["vent"]), (20, 0))
        self.assertNotIn("vent", slot["texte"])

    def test_without_the_chance_of_rain_nothing_is_made_up(self) -> None:
        self.show(forecast(None))
        self.assertIsNone(calendar.run_slot())
        weather = calendar.today_weather()
        assert weather is not None
        self.assertEqual((weather["aujourdhui"]["libelle"], weather["aujourdhui"]["pluie_pct"]), ("pluie", None))
        self.assertEqual(weather["aujourdhui"]["moment"], "")

    def test_the_service_is_named_only_when_it_asks(self) -> None:
        for more, named in (({}, None), ({"credits": [CREDIT]}, [{"nom": "Un service", "lien": CREDIT["link"]}])):
            self.show(forecast(20, **more))
            today = calendar._populate_week_weather({}, DAY)
            assert today is not None
            self.assertEqual(today.get("mentions"), named)


class RefreshTests(unittest.TestCase):
    """« Actualiser » also has the services chosen around read again."""

    def test_the_program_around_is_asked_and_its_silence_stops_nothing(self) -> None:
        with mock.patch.object(around, "URL", ""), mock.patch.object(around, "tell_around") as told:
            around.have_services_read()
            told.assert_not_called()
        with (
            mock.patch.object(around, "URL", "http://127.0.0.1:1/key"),
            mock.patch.object(around, "tell_around", side_effect=OSError("http://127.0.0.1:1/key")) as told,
            self.assertLogs(around.logger, "WARNING") as said,
        ):
            around.have_services_read()
        told.assert_called_once_with("/refresh", {})
        self.assertNotIn("key", said.output[0])


@unittest.skipUnless(shutil.which("node"), "node is needed")
class SkyTests(unittest.TestCase):
    """The colour of the weather card, in node."""

    def sky(self, chance: int | None, label: str) -> str:
        day = json.dumps({"isNight": False, "isToday": True, "current": {"h": "10", "p": chance}})
        code = f"{NAV_JS.read_text(encoding='utf-8')}\nconsole.log(navSkyOf({json.dumps({'libelle': label})}, {day}));"
        page = "const window = { addEventListener() {} }, document = { addEventListener() {} };"
        done = subprocess.run(["node", "-e", page + code], capture_output=True, text=True, check=True, timeout=30)
        return done.stdout.strip()

    def test_the_label_decides_when_the_chance_of_rain_is_not_told(self) -> None:
        self.assertEqual(self.sky(0, "pluie"), "soleil")
        self.assertEqual(self.sky(None, "pluie"), "pluie")
        self.assertEqual(self.sky(None, "couvert"), "nuage")


if __name__ == "__main__":
    unittest.main()
