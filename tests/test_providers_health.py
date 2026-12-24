"""The health services: what a phone sends, whatever its application, then Strava and Intervals.icu."""

import json
import unittest
import urllib.parse
import urllib.request
from dataclasses import replace
from typing import Any

from kit.contract import Context, ProviderError
from kit.shapes import HealthDay
from tests.support import NOW, Answer, KitTest, context, provider

PHONE, WATCH = "com.phone", "com.watch"


def metric(name: str, units: str, *entries: dict[str, Any]) -> dict[str, Any]:
    """A measure as the iPhone application sends it."""
    return {"name": name, "units": units, "data": list(entries)}


def on(day: int, qty: float, source: str = "Montre") -> dict[str, Any]:
    """The value of a day of December 2026."""
    return {"date": f"2026-12-{day:02d} 00:00:00 +0100", "qty": qty, "source": source}


def record(ident: str, origin: str, **values: Any) -> dict[str, Any]:
    """A record of Health Connect."""
    return {"metadata": {"id": ident, "data_origin": origin}, **values}


class Phone(KitTest):
    """`health-phone`: what is sent is kept, then read."""

    module = provider("health-phone")

    def setUp(self) -> None:
        super().setUp()
        self.kept: dict[str, Any] = {}

    def send(self, sent: dict[str, Any]) -> None:
        """What the server does with a sending; what is kept goes through a file."""
        self.kept = json.loads(json.dumps(self.module.receive(context(), self.kept, sent)))

    def data(self) -> Any:
        return self.module.collect(replace(context(), received=self.kept))

    def day(self, day: str = "2026-12-24") -> HealthDay:
        found: HealthDay = next(item for item in self.data().days if item.day == day)
        return found

    def iphone(self, *metrics: dict[str, Any], workouts: list[dict[str, Any]] | None = None) -> None:
        self.send({"data": {"metrics": list(metrics), "workouts": workouts or []}})

    def test_the_measures_of_an_iphone(self) -> None:
        night = {"date": "2026-12-24 00:00:00 +0100", "sleepEnd": "2026-12-24 07:10:00 +0100", "totalSleep": 7.5}
        self.iphone(
            metric("step_count", "count", on(24, 5210.4)),
            metric("walking_running_distance", "mi", on(24, 2)),
            metric("active_energy", "kJ", on(24, 1000)),
            metric("resting_heart_rate", "count/min", on(24, 58)),
            metric("heart_rate_variability", "ms", on(24, 41.234)),
            metric("weight_body_mass", "kg", on(24, 70.25)),
            metric("sleep_analysis", "hr", night),
            metric("headphone_audio_exposure", "dBASPL", on(24, 60)),
        )
        self.assertEqual(self.day(), HealthDay("2026-12-24", 5210, 3.22, 239, 58, 41.23, 450, 70.25))

    def test_a_day_sent_again_takes_its_new_value(self) -> None:
        for steps in (1000, 4000):
            self.iphone(metric("step_count", "count", on(24, steps)))
        self.assertEqual(self.day().steps, 4000)

    def test_the_segments_of_a_night_make_one_night(self) -> None:
        def slept(start: str, end: str, hours: float, value: str) -> dict[str, Any]:
            return {
                "start": f"2026-12-{start}:00 +0100",
                "end": f"2026-12-{end}:00 +0100",
                "qty": hours,
                "value": value,
            }

        self.iphone(
            metric(
                "sleep_analysis",
                "hr",
                slept("23 22:30", "23 23:30", 1, "Core"),
                slept("23 23:30", "24 00:00", 0.5, "Awake"),
                slept("24 00:00", "24 06:00", 6, "Deep"),
            )
        )
        self.assertEqual([(day.day, day.sleep_minutes) for day in self.data().days], [("2026-12-24", 420)])

    def test_the_session_of_an_iphone(self) -> None:
        sent = {
            "id": "A1",
            "name": "Outdoor Cycling",
            "start": "2026-12-24 08:00:00 +0100",
            "duration": 1800,
            "distance": {"qty": 5000, "units": "m"},
            "activeEnergyBurned": {"qty": 120, "units": "kcal"},
            "avgHeartRate": {"qty": 101.6, "units": "bpm"},
        }
        self.iphone(workouts=[sent])
        self.iphone(workouts=[sent])
        (session,) = self.data().workouts
        self.assertEqual((session.kind, session.minutes, session.km, session.bpm), ("ride", 30, 5, 102))

    def test_a_phone_and_a_watch_are_not_added_up(self) -> None:
        times = {"start_time": "2026-12-24T07:00:00Z", "end_time": "2026-12-24T08:00:00Z"}
        for sent in (
            [record("1", PHONE, count=900, **times), record("2", WATCH, count=1000, **times)],
            [record("2", WATCH, count=1000, **times), record("3", WATCH, count=500, **times)],
        ):
            self.send({"timestamp": "2026-12-24T08:00:00Z", "steps": sent})
        self.assertEqual(self.day().steps, 1500)

    def test_the_measures_of_an_android_phone(self) -> None:
        moment = {"time": "2026-12-23T23:30:00Z"}  # already the 24th in Paris
        stages = [{"stage": "5", "duration_seconds": 20000}, {"stage": "1", "duration_seconds": 1200}]  # deep, awake
        night = {"session_end_time": "2026-12-24T06:00:00Z", "duration_seconds": 28800, "stages": stages}
        self.send(
            {
                "resting_heart_rate": [record("1", WATCH, bpm=57, **moment)],
                "heart_rate_variability": [record("2", WATCH, rmssd_millis=39.5, **moment)],
                "weight": [record("3", WATCH, kilograms=70.5, **moment)],
                "distance": [record("4", WATCH, meters=3200, start_time="2026-12-24T10:00:00Z")],
                "sleep": [record("5", WATCH, **night)],
            }
        )
        expected = HealthDay("2026-12-24", None, 3.2, None, 57, 39.5, 460, 70.5)
        self.assertEqual(self.data().days, [expected])

    def test_the_session_of_an_android_phone_until_it_is_deleted(self) -> None:
        session = record("9", WATCH, type="56", start_time="2026-12-24T07:00:00Z", duration_seconds=1500)
        self.send({"exercise": [{**session, "distance_meters": 3000.0}]})
        (found,) = self.data().workouts
        self.assertEqual((found.name, found.start, found.km), ("Course", "2026-12-24T08:00:00+01:00", 3))
        self.send({"deleted": [{"id": "9"}]})
        self.assertEqual(self.data().workouts, [])

    def test_a_session_has_the_name_of_its_title_or_of_its_kind(self) -> None:
        def session(ident: str, kind: str, **known: Any) -> dict[str, Any]:
            return record(
                ident, WATCH, type=kind, start_time=f"2026-12-2{ident}T07:00:00Z", duration_seconds=900, **known
            )

        self.send({"exercise": [session("1", "83"), session("2", "79", title="Au parc"), session("3", "80")]})
        names = [(item.name, item.kind) for item in self.data().workouts]
        self.assertEqual(names, [("Séance", "other"), ("Au parc", "walk"), ("Yoga", "other")])

    def test_a_night_or_a_session_written_again_counts_once(self) -> None:
        """An application may write the same night with another id; a phone also counts the walk of the watch."""
        night = {"session_end_time": "2026-12-24T06:00:00Z", "duration_seconds": 28800, "stages": []}
        nap = {"session_end_time": "2026-12-24T08:00:00Z", "duration_seconds": 1800}
        self.send({"sleep": [record("1", WATCH, **night), record("2", WATCH, **night), record("3", WATCH, **nap)]})
        walk = {"type": "79", "start_time": "2026-12-24T07:00:00Z", "duration_seconds": 1800}
        told = {**walk, "start_time": "2026-12-24T07:02:00Z", "duration_seconds": 1500}
        self.send({"exercise": [record("4", WATCH, **walk), record("5", PHONE, **told)]})
        self.assertEqual((self.day().sleep_minutes, len(self.data().workouts)), (510, 1))

    def test_a_part_of_a_day_already_counted_is_not_added(self) -> None:
        """A day read whole, then the same one cut by the start of a longer range: neither has an id."""
        whole = {"count": 5000, "start_time": "2026-12-22T23:00:00Z", "end_time": "2026-12-23T23:00:00Z"}
        cut = {**whole, "count": 1200, "start_time": "2026-12-23T15:51:04.123456789Z"}
        for sent in ([whole], [cut]):
            self.send({"steps": sent})
        self.assertEqual(self.day("2026-12-23").steps, 5000)
        hours = [
            {"count": 100, "start_time": f"2026-12-24T0{hour}:00:00Z", "end_time": f"2026-12-24T0{hour + 1}:00:00Z"}
            for hour in range(3)
        ]
        self.send({"steps": hours})
        self.assertEqual(self.day().steps, 300)

    def test_the_trial_of_the_application_leaves_no_invented_measure(self) -> None:
        self.send({"test": True, "steps": [record("1", PHONE, count=8000, start_time="2026-12-24T07:00:00Z")]})
        self.assertEqual(self.data().days, [])
        self.assertIn("joint bien", self.module.test(replace(context(), received=self.kept)))

    def test_an_iphone_without_the_24_hour_time(self) -> None:
        for written in ("2026-12-24 11:30:00\u202fPM +0100", "2026-12-24 11:30:00 p.m. +0100"):
            with self.subTest(written=written):
                self.iphone(metric("step_count", "count", {**on(24, 700), "date": written}))
                self.assertEqual(self.day().steps, 700)

    def test_the_former_shapes_of_the_iphone_application(self) -> None:
        segment = {"qty": 6, "value": "Asleep", "source": "Montre"}
        dates = {"startDate": "2026-12-24 00:00:00 +0100", "endDate": "2026-12-24 06:00:00 +0100"}
        session = {"name": "Walking", "start": "2026-12-24 08:00:00 +0100", "end": "2026-12-24 08:20:00 +0100"}
        self.iphone(metric("sleep_analysis", "hr", {**segment, **dates}), workouts=[session])
        self.assertEqual((self.day().sleep_minutes, self.data().workouts[0].minutes), (360, 20))

    def test_two_months_are_kept(self) -> None:
        self.iphone(metric("step_count", "count", {**on(1, 100), "date": "2026-09-01 00:00:00 +0200"}, on(24, 5)))
        self.assertEqual([day.day for day in self.data().days], ["2026-12-24"])

    def test_what_is_not_understood_is_refused(self) -> None:
        odd: tuple[dict[str, Any], ...] = (
            {"data": {"metrics": [{"units": "count"}]}},
            {"data": {"metrics": [metric("step_count", "count", {"date": "hier", "qty": 1})]}},
            {"steps": [{"count": 5}]},
            {"steps": "beaucoup"},
            {"deleted": ["9"]},
        )
        for sent in odd:
            with self.subTest(sent=sent), self.assertRaisesRegex(ProviderError, "réglages de l'app"):
                self.send(sent)

    def test_the_trial_says_what_has_arrived(self) -> None:
        self.assertIn("adresse est prête", self.module.test(context()))
        self.iphone(metric("step_count", "count", on(23, 10), on(24, 5)))
        said = self.module.test(replace(context(), received=self.kept))
        self.assertIn("2\u00a0jours", said)


class Strava(KitTest):
    """`health-strava`."""

    module = provider("health-strava")
    activity: dict[str, Any] = {
        "id": 7,
        "name": "Balade du matin",
        "sport_type": "Hike",
        "start_date": "2026-12-23T08:00:00Z",
        "moving_time": 3000,
        "distance": 4210.5,
        "average_heartrate": 98.4,
    }

    def signed_in(self) -> Context:
        return replace(context(), access_token=lambda: "abc")

    def test_the_sessions_come_the_latest_first(self) -> None:
        indoors = {
            **self.activity,
            "id": 8,
            "start_date": "2026-12-24T07:00:00Z",
            "distance": 0.0,
            "sport_type": "Yoga",
        }
        del indoors["average_heartrate"]
        fake = self.web(lambda _: json.dumps([self.activity, indoors]))
        last, first = self.module.collect(self.signed_in()).workouts
        self.assertEqual((last.kind, last.km, last.bpm), ("other", None, None))
        self.assertEqual((first.kind, first.km, first.bpm, first.minutes), ("walk", 4.21, 98, 50))
        self.assertEqual(first.start, "2026-12-23T09:00:00+01:00")
        self.assertEqual(fake.requests[0].get_header("Authorization"), "Bearer abc")
        self.assertIn("2\u00a0séances", self.module.test(self.signed_in()))

    def test_every_page_is_read_up_to_a_limit(self) -> None:
        asked: list[str] = []

        def answer(request: urllib.request.Request) -> Answer:
            asked.append(dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(request.full_url).query))["page"])
            return json.dumps([self.activity] * 100)

        self.web(answer)
        self.module.collect(self.signed_in())
        self.assertEqual(asked, ["1", "2", "3"])

    def test_a_refusal_names_the_subscription(self) -> None:
        for status in (402, 403):
            self.web(lambda _, status=status: (status, "{}"))  # type: ignore[misc]
            with self.subTest(status=status), self.assertRaisesRegex(ProviderError, "abonnement"):
                self.module.collect(self.signed_in())

    def test_without_an_access_it_says_what_to_press(self) -> None:
        with self.assertRaisesRegex(ProviderError, "Autoriser"):
            self.module.collect(context())


class Intervals(KitTest):
    """`health-intervals`."""

    module = provider("health-intervals")
    session: dict[str, Any] = {
        "id": "i1",
        "type": "Ride",
        "start_date_local": "2026-12-23T17:00:00",
        "moving_time": 1810,
        "distance": 9000,
        "average_heartrate": 110,
    }

    def answer(self, request: urllib.request.Request) -> Answer:
        self.assertEqual(request.get_header("Authorization"), "Basic QVBJX0tFWTphYmM=")  # API_KEY:abc
        parts = urllib.parse.urlsplit(request.full_url)
        self.assertEqual(dict(urllib.parse.parse_qsl(parts.query))["newest"], f"{NOW:%Y-%m-%d}")
        if parts.path.endswith("/wellness"):
            nights = {"id": "2026-12-24", "sleepSecs": 27000, "restingHR": 55, "hrv": 44.0, "steps": 3100}
            return json.dumps([{"id": "2026-12-23", "sleepSecs": None}, nights])
        from_strava = {"id": "9", "start_date_local": "2026-12-22T17:00:00", "source": "STRAVA", "_note": "hidden"}
        return json.dumps([from_strava, self.session])

    def test_the_days_and_the_sessions(self) -> None:
        self.web(self.answer)
        data = self.module.collect(context(key="abc"))
        self.assertEqual(data.days, [HealthDay("2026-12-24", 3100, None, None, 55, 44.0, 450, None)])
        (session,) = data.workouts
        self.assertEqual((session.name, session.minutes, session.start), ("Vélo", 30, "2026-12-23T17:00:00+01:00"))
        self.assertIn("1\u00a0jour mesuré", self.module.test(context(key="abc")))

    def test_a_wrong_key_is_explained(self) -> None:
        self.web(lambda _: (403, "{}"))
        with self.assertRaisesRegex(ProviderError, "refuse cette clé"):
            self.module.collect(context(key="wrong"))


if __name__ == "__main__":
    unittest.main()
