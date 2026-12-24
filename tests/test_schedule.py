"""When a routine passes: rhythms, chosen hours, days, windows, clock changes, failures and missed passes."""

import unittest
from datetime import datetime, timedelta

from kit.contract import ProviderError
from kit.schedule import AT, EVERY, MAX_RETRIES, NEW, Schedule
from tests.support import ZONE


def at(day: int, clock: str, month: int = 12, year: int = 2026) -> datetime:
    """A local moment; 24/12/2026 is a Thursday."""
    hours, minutes = clock.split(":")
    return datetime(year, month, day, int(hours), int(minutes), tzinfo=ZONE)


def due(schedule: Schedule, last: datetime, now: datetime, failures: int = 0) -> bool:
    return schedule.due(last.timestamp(), failures, now)


def coming(schedule: Schedule, last: datetime, now: datetime, failures: int = 0) -> datetime | None:
    return schedule.next(last.timestamp(), failures, now)


class Every(unittest.TestCase):
    """A pass every so many minutes."""

    def test_it_waits_for_its_delay(self) -> None:
        schedule = Schedule(EVERY, minutes=30)
        self.assertFalse(due(schedule, at(24, "09:00"), at(24, "09:29")))
        self.assertTrue(due(schedule, at(24, "09:00"), at(24, "09:30")))
        self.assertEqual(coming(schedule, at(24, "09:00"), at(24, "09:10")), at(24, "09:30"))

    def test_it_stays_in_its_window(self) -> None:
        schedule = Schedule(EVERY, minutes=30, start="08:00", end="20:00")
        self.assertFalse(due(schedule, at(24, "06:00"), at(24, "07:59")))
        self.assertTrue(due(schedule, at(24, "06:00"), at(24, "08:00")))
        self.assertFalse(due(schedule, at(24, "19:00"), at(24, "20:00")))
        self.assertEqual(coming(schedule, at(24, "19:50"), at(24, "19:55")), at(25, "08:00"))

    def test_a_window_may_go_over_midnight(self) -> None:
        schedule = Schedule(EVERY, minutes=60, start="22:00", end="06:00")
        self.assertTrue(schedule.is_open(at(24, "23:00")))
        self.assertTrue(schedule.is_open(at(24, "05:59")))
        self.assertFalse(schedule.is_open(at(24, "06:00")))
        self.assertEqual(coming(schedule, at(24, "05:30"), at(24, "05:40")), at(24, "22:00"))

    def test_it_keeps_to_its_days(self) -> None:
        weekdays = Schedule(EVERY, minutes=30, days=(1, 2, 3, 4, 5))
        self.assertFalse(due(weekdays, at(25, "20:00"), at(26, "09:00")))
        self.assertEqual(coming(weekdays, at(25, "23:45"), at(25, "23:50")), at(28, "00:00"))


class AtChosenHours(unittest.TestCase):
    """A pass at chosen hours."""

    schedule = Schedule(AT, hours=("07:30", "20:00"))

    def test_it_passes_once_at_each_hour(self) -> None:
        self.assertFalse(due(self.schedule, at(23, "20:00"), at(24, "07:29")))
        self.assertTrue(due(self.schedule, at(23, "20:00"), at(24, "07:30")))
        self.assertFalse(due(self.schedule, at(24, "07:30"), at(24, "19:59")))
        self.assertEqual(coming(self.schedule, at(24, "07:30"), at(24, "08:00")), at(24, "20:00"))
        self.assertEqual(coming(self.schedule, at(24, "20:00"), at(24, "20:05")), at(25, "07:30"))

    def test_a_pass_by_hand_does_not_replace_the_next_hour(self) -> None:
        self.assertTrue(due(self.schedule, at(24, "07:10"), at(24, "07:30")))

    def test_a_missed_pass_is_made_once_or_left(self) -> None:
        back = at(24, "11:00")
        self.assertTrue(due(self.schedule, at(20, "07:30"), back))
        self.assertFalse(due(self.schedule, back, back + timedelta(minutes=1)))
        strict = Schedule(AT, hours=("07:30",), catch_up=False)
        self.assertFalse(due(strict, at(20, "07:30"), back))
        self.assertTrue(due(strict, at(20, "07:30"), at(24, "07:35")))

    def test_a_weekly_routine(self) -> None:
        sunday = Schedule(AT, hours=("18:00",), days=(7,))
        self.assertEqual(coming(sunday, at(20, "18:00"), at(24, "09:00")), at(27, "18:00"))
        self.assertEqual(coming(sunday, at(27, "18:00"), at(27, "18:01")), at(3, "18:00", 1, 2027))

    def test_the_clock_change_moves_nothing(self) -> None:
        morning = Schedule(AT, hours=("07:30",))
        self.assertTrue(due(morning, at(27, "07:30", 3), at(28, "07:30", 3)))
        hourly = Schedule(EVERY, minutes=60)  # on 28/03/2026 the clock goes from 2:00 to 3:00
        self.assertFalse(due(hourly, at(29, "01:30", 3), at(29, "03:15", 3)))
        self.assertTrue(due(hourly, at(29, "01:30", 3), at(29, "03:30", 3)))


class Failures(unittest.TestCase):
    """Another try after a failure, a few times only."""

    def test_it_tries_again_sooner_then_gives_up(self) -> None:
        for schedule in (Schedule(EVERY, minutes=240), Schedule(AT, hours=("07:30",))):
            with self.subTest(mode=schedule.mode):
                self.assertFalse(due(schedule, at(24, "08:00"), at(24, "08:09"), 1))
                self.assertTrue(due(schedule, at(24, "08:00"), at(24, "08:10"), 1))
                self.assertFalse(due(schedule, at(24, "08:00"), at(24, "08:10"), MAX_RETRIES + 1))
                self.assertEqual(coming(schedule, at(24, "08:00"), at(24, "08:01"), 1), at(24, "08:10"))

    def test_without_another_try(self) -> None:
        self.assertFalse(due(Schedule(EVERY, minutes=60, retry=0), at(24, "08:00"), at(24, "08:30"), 1))


class Choices(unittest.TestCase):
    """What the page sends."""

    def test_an_inactive_routine_never_passes(self) -> None:
        off = Schedule(active=False)
        self.assertFalse(due(off, at(1, "08:00"), at(24, "08:00")))
        self.assertIsNone(coming(off, at(1, "08:00"), at(24, "08:00")))

    def test_what_depends_on_news_has_no_next_hour(self) -> None:
        self.assertIsNone(coming(Schedule(NEW), at(24, "08:00"), at(24, "08:01")))

    def test_the_form_is_read_and_kept(self) -> None:
        sent = {"mode": "at", "hours": ["20:00", "07:30", "20:00", ""], "days": [7, 1, 9], "end": ""}
        schedule = Schedule.from_payload(sent)
        self.assertEqual((schedule.hours, schedule.days), (("07:30", "20:00"), (1, 7)))
        self.assertEqual(Schedule.from_payload(schedule.to_dict()), schedule)

    def test_no_hour_is_fine_for_a_rhythm_that_has_none(self) -> None:
        schedule = Schedule.from_payload({"mode": "every", "hours": []})
        self.assertEqual(schedule.to_dict()["hours"], ("07:30",))

    def test_what_does_not_hold_is_refused(self) -> None:
        wrong = (
            ({"days": []}, "un jour"),
            ({"mode": "at", "hours": []}, "une et"),
            ({"mode": "at", "hours": ["25:00"]}, "07:30"),
            ({"minutes": 1}, "5 minutes"),
            ({"minutes": "30"}, "5 minutes"),
            ({"mode": "new"}, "rythme"),
            ({"start": "x"}, "07:30"),
        )
        for payload, message in wrong:
            with self.subTest(payload=payload), self.assertRaisesRegex(ProviderError, message):
                Schedule.from_payload(payload)


if __name__ == "__main__":
    unittest.main()
