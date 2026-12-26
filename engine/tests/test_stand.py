#!/usr/bin/env python3
"""The stand (« Socle »): what it says and when, its alerts, and the lamps it offers.

python3 -I tests/test_stand.py
"""

from __future__ import annotations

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

from core.home_order import StandHome  # noqa: E402
from core.live_alerts import ALERT_WINDOW_SECONDS, MAX_ALERTS, recent_alerts  # noqa: E402
from core.live_markets import CROSSING, LiveEvent  # noqa: E402
from core.live_news import LiveStory  # noqa: E402
from core.shared_reading import SourceUnavailableError  # noqa: E402
from panels import live  # noqa: E402

NOW = 1_798_110_000
JS = ROOT / "src" / "js"
# 24 December 2026, a Thursday, at 14:00 in Paris
CLOCK = "const now = new Date('2026-12-24T14:00');\n"


def notification(age: int, state: str = "sent", title: str = "Colis arrivé") -> dict[str, Any]:
    """An entry of the journal of notifications."""
    return {"time": NOW - age, "title": title, "message": "Au relais", "state": state}


def crossing(age: int) -> LiveEvent:
    """A level crossed by a line."""
    return LiveEvent(kind=CROSSING, symbol="BTC-EUR", name="Bitcoin", moment=NOW - age, change_pct=2)


def dispatch(age: int, title: str = "Une dépêche") -> LiveStory:
    """A dispatch."""
    return LiveStory(
        title=title, summary="", source="Journal", url="https://news.test/a", image=None, published=NOW - age
    )


class AlertsTest(unittest.TestCase):
    """What just happened, in one list."""

    def test_the_three_sources_come_newest_first(self) -> None:
        alerts = recent_alerts([notification(300)], [crossing(60)], [dispatch(120)], NOW)
        self.assertEqual([alert.to_dict()["genre"] for alert in alerts], ["bourse", "depeche", "notification"])

    def test_a_market_event_keeps_its_figures(self) -> None:
        wire = recent_alerts([], [crossing(60)], [], NOW)[0].to_dict()
        self.assertEqual((wire["titre"], wire["evenement"]["var_pct"]), ("", 2))
        self.assertEqual(wire["id"], "b:" + wire["evenement"]["id"])

    def test_what_is_old_to_come_or_was_not_sent_stays_out(self) -> None:
        entries = [notification(ALERT_WINDOW_SECONDS + 1), notification(-5), notification(10, state="muted")]
        self.assertEqual(recent_alerts(entries, [], [], NOW), [])

    def test_a_burst_is_cut(self) -> None:
        entries = [notification(age, title=f"N{age}") for age in range(MAX_ALERTS + 4)]
        alerts = recent_alerts(entries, [], [], NOW)
        self.assertEqual(len(alerts), MAX_ALERTS)
        self.assertEqual(alerts[0].title, "N0")

    def test_a_source_that_fails_hides_neither_of_the_others(self) -> None:
        moment = mock.Mock(timestamp=lambda: NOW)
        with (
            mock.patch.object(live, "paris_now", return_value=moment),
            mock.patch.object(live, "_latest_notifications", return_value=[notification(5)]),
            mock.patch.object(live, "_read_day", side_effect=SourceUnavailableError("bourse")),
            mock.patch.object(live, "_read_thread", side_effect=OSError("network")),
        ):
            answer = live.live_alerts({})
        self.assertEqual([alert["titre"] for alert in answer["alertes"]], ["Colis arrivé"])


class LampsTest(unittest.TestCase):
    """The accessories of the configuration."""

    def test_only_names_are_kept(self) -> None:
        home = StandHome.from_config({"bureau": ["Lampe TV", 3], "retour": "Séjour"})
        self.assertEqual(home.to_dict(), {"bureau": ["Lampe TV"], "retour": []})
        self.assertEqual(StandHome.from_config(None).to_dict(), {"bureau": [], "retour": []})


@unittest.skipUnless(shutil.which("node"), "node is needed")
class RulesTest(unittest.TestCase):
    """What the page decides, a Thursday at 14:00."""

    def _run(self, expression: str) -> Any:
        """The value of a JavaScript expression that sees the rules of the stand."""
        code = (
            "const Clock = Date;\n"
            "globalThis.Date = class extends Clock {\n"
            "  constructor(...parts) { super(...(parts.length ? parts : ['2026-12-24T14:00'])); }\n"
            "  static now() { return new Clock('2026-12-24T14:00').getTime(); }\n"
            "};\n"
            "const rkCapitalize = (text) => text.charAt(0).toUpperCase() + text.slice(1);\n"
            "const safeUrl = (url) => (/^https?:/.test(url || '') ? url : null);\n"
        )
        code += (JS / "core/01a-dates.js").read_text(encoding="utf-8")
        code += (JS / "core/02a-weather-glyphs.js").read_text(encoding="utf-8")
        code += (JS / "blocks/14c-stand-rules.js").read_text(encoding="utf-8")
        code += (JS / "blocks/14d-stand-sky.js").read_text(encoding="utf-8")
        code += CLOCK + f"console.log(JSON.stringify({expression}));"
        env = {**os.environ, "TZ": "Europe/Paris"}
        done = subprocess.run(
            ["node", "-"], input=code, capture_output=True, text=True, check=True, timeout=20, env=env
        )
        return json.loads(done.stdout)

    def _next(self, days: dict[str, list[dict[str, Any]]], wanted: str = "undefined") -> str | None:
        agenda = json.dumps([{"date": date, "evenements": events} for date, events in days.items()])
        return self._run(f"standNextAppointment({agenda}, now, {wanted})?.event.titre ?? null")

    def test_the_next_appointment_skips_what_is_over_and_what_has_no_hour(self) -> None:
        day = [
            {"cat": "agenda", "titre": "Passé", "heure": "10:00", "fin": "11:00"},
            {"cat": "budget", "titre": "Prélèvement", "heure": "15:00"},
            {"cat": "agenda", "titre": "Toute la journée"},
            {"cat": "agenda", "titre": "Colis", "heure": "18:00", "lieu": "Relais"},
        ]
        self.assertEqual(self._next({"2026-12-24": day}), "Colis")
        under_way = {"cat": "agenda", "titre": "Visio", "heure": "13:30", "lieu": "Google Meet"}
        self.assertEqual(self._next({"2026-12-24": [*day, under_way]}), "Visio")
        self.assertEqual(self._next({"2026-12-24": [*day, under_way]}, "standHasPlace"), "Colis")
        self.assertIsNone(self._next({"2026-12-23": day}))

    def _sky(self, hours: list[dict[str, Any]], day: str = "2026-12-24") -> dict[str, Any] | None:
        """The sky at 14:00 of a day said cloudy, whose sun is up from 9:00 to 17:00."""
        today = {"libelle": "couvert", "tmax": 12, "tmin": 4, "lever": "09:00", "coucher": "17:00"}
        week = {"jours": [{"date": day, "auj": True}], "meteo": {"heures": hours}}
        return self._run(f"standSkyNow({json.dumps({'meteo_du_lieu': {'aujourdhui': today}, 'semaine': week})}, now)")

    def test_the_sky_is_the_one_of_the_hour(self) -> None:
        hours = [{"h": "08", "t": 5, "code": 0}, {"h": "14", "t": 9, "code": 63}, {"h": "15", "t": 9, "code": 95}]
        sky = self._sky(hours)
        self.assertEqual(sky, {"kind": "rain", "label": "Pluie", "degrees": 9, "light": "day", "height": 0.92})

    def test_without_its_hour_the_sky_is_the_one_of_the_day(self) -> None:
        for sky in (
            self._sky([]),
            self._sky([{"h": "08", "t": 5, "code": 0}]),
            self._sky([{"h": "14", "t": 9, "code": 63}], day="2026-12-23"),
        ):
            self.assertEqual((sky["kind"], sky["label"], sky["degrees"]), ("cloud", "Couvert", 12))
        self.assertIsNone(self._run("standSkyNow({}, now)"))

    def test_the_light_follows_the_sun(self) -> None:
        sun = '{ lever: "09:00", coucher: "17:00" }'
        minutes = "[180, 530, 570, 780, 1010, 1050, 1320]"
        lights = self._run(f"{minutes}.map((minute) => standSkyLight(minute, {sun}))")
        self.assertEqual(
            [entry["light"] for entry in lights], ["night", "dawn", "dawn", "day", "dusk", "dusk", "night"]
        )
        self.assertEqual(lights[3]["height"], 1)
        self.assertTrue(all(0 <= entry["height"] <= 1 for entry in lights))
        self.assertEqual(self._run("standSkyLight(600, {}).light"), "day")

    def test_every_weather_has_its_words_and_its_layers(self) -> None:
        kinds = "[...new Set(WEATHER_CODE_KINDS.map((entry) => entry.kind))]"
        self.assertEqual(self._run(f"{kinds}.filter((kind) => !STAND_SKY_WORDS[kind])"), [])
        self.assertEqual(self._run(f"{kinds}.filter((kind) => kind !== 'clear' && !SKY_CLOUDS[kind])"), [])

    def test_a_sky_painted_again_is_the_same(self) -> None:
        rolls = "((dice) => [dice(), dice(), dice()])(skyDice(7))"
        first, second = self._run(f"[{rolls}, {rolls}]")
        self.assertEqual(first, second)
        self.assertTrue(all(0 <= value < 1 for value in first))

    def test_an_appointment_past_midnight_ends_the_next_day(self) -> None:
        span = self._run("standSpan('2026-12-24', { heure: '22:00', fin: '01:30' })")
        self.assertEqual(span, {"start": "2026-12-24T21:00:00.000Z", "end": "2026-12-25T00:30:00.000Z"})

    def test_how_far_it_is(self) -> None:
        spans = [("2026-12-24", "13:30"), ("2026-12-24", "15:05"), ("2026-12-25", "09:00"), ("2026-12-26", "14:00")]
        calls = ", ".join(f"standWhen(standSpan('{day}', {{ heure: '{hour}' }}), now)" for day, hour in spans)
        said = [text.replace("\u00a0", " ") for text in self._run(f"[{calls}]")]
        self.assertEqual(said, ["Jusqu’à 14 h 30", "Dans 1 h 05", "Demain à 9 h", "Sam. 26 déc. à 14 h"])

    def test_the_task_leaves_health_and_exercise_out(self) -> None:
        brief = {
            "journee": {"priorites": [{"titre": "Traitement", "cat": "pacing"}, {"titre": "Séance", "cat": "muscu"}]},
            "taches_semaine": {"items": [{"libelle": "Courses", "fait": True}, {"libelle": "Lessive", "fait": False}]},
        }
        self.assertEqual(
            self._run(f"standNextTask({json.dumps(brief)})"), {"title": "Lessive", "note": "Cette semaine"}
        )
        brief["journee"]["priorites"].append({"titre": "Facture", "cat": "mail"})
        self.assertEqual(self._run(f"standNextTask({json.dumps(brief)})"), {"title": "Facture", "note": ""})
        self.assertIsNone(self._run("standNextTask({})"))

    def test_the_screen_goes_dark_at_sunset_and_fades_when_the_room_does(self) -> None:
        sun = "{ lever: '08:20', coucher: '17:22' }"
        calls = ", ".join(
            f"standLight({hour} * 60, {sun}, '{face}')"
            for hour, face in ((14, "voiture"), (18, "voiture"), (18, "bureau"), (23, "bureau"), (6, "bureau"))
        )
        said = [(light["isDark"], light["isFaded"]) for light in self._run(f"[{calls}]")]
        self.assertEqual(said, [(False, False), (True, True), (True, False), (True, True), (True, True)])
        self.assertFalse(self._run("standLight(0, {}, 'voiture')")["isDark"])

    def test_the_forecast_of_the_arrival(self) -> None:
        weather = json.dumps(
            {
                "aujourdhui": {
                    "tmax": 13,
                    "libelle": "Éclaircies",
                    "heures": [{"h": "12", "t": 9}, {"h": "18", "t": 6}],
                },
                "demain": {"tmax": 11, "libelle": "Averses"},
            }
        )
        moments = ["2026-12-24T14:00", "2026-12-24T18:30", "2026-12-25T09:00", "2026-12-27T09:00"]
        calls = ", ".join(f"standForecast({weather}, new Date('{moment}'), now)?.degrees ?? null" for moment in moments)
        self.assertEqual(self._run(f"[{calls}]"), [9, 6, 11, None])

    def test_the_round_and_the_choices_survive_an_unknown_card(self) -> None:
        self.assertEqual(self._run("[standNextCard(['a', 'b'], 'b'), standNextCard(['a'], 'z')]"), ["a", "a"])
        self.assertEqual(self._run("standNextCard([], 'a')"), "a")
        known = "['jour', 'bourse', 'actu', 'musique', 'maison']"
        usual = self._run(f"standReadSettings(null, {known})")
        self.assertEqual(
            usual,
            {
                "face": "bureau",
                "cards": ["jour", "bourse", "actu", "musique"],
                "isAutomatic": True,
                "hasAlerts": True,
            },
        )
        self.assertEqual(self._run(f"standReadSettings('{{', {known})"), usual)
        self.assertEqual(self._run(f'standReadSettings(\'{{"cards":["gone"]}}\', {known})')["cards"], ["jour"])

    def test_an_alert_passes_once(self) -> None:
        alerts = json.dumps([{"id": "c", "publie": 30}, {"id": "b", "publie": 20}, {"id": "a", "publie": 5}])
        self.assertEqual(self._run(f"standNewAlerts({alerts}, new Set(['c']), 10).map((alert) => alert.id)"), ["b"])
        self.assertEqual(self._run(f"standNewAlerts({alerts}, new Set(), 10).map((alert) => alert.id)"), ["b", "c"])

    def test_the_two_ways(self) -> None:
        routes = self._run("standRoutes({ lieu: '1 rue de l’Exemple & co' })")
        self.assertTrue(routes["plans"].startswith("https://maps.apple.com/?daddr=1%20rue"))
        self.assertIn("%26%20co&navigate=yes", routes["waze"])
        route = "https://maps.apple.com/?daddr=48.1,-1.6"
        self.assertEqual(self._run(f"standRoutes({{ itineraire: '{route}' }})"), {"plans": route, "waze": None})


if __name__ == "__main__":
    unittest.main()
