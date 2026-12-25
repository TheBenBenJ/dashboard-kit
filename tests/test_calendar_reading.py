"""Reading iCalendar texts: time zones, whole days, repetitions, exceptions."""

import unittest
from datetime import UTC, date, datetime, timedelta
from itertools import islice

from kit.ics import Window, read_events, written_event
from kit.recurrence import occurrences, parse_rule
from kit.shapes import Event
from tests.support import NOW, ZONE

START = NOW.replace(hour=0, minute=0)


def read(*lines: str, days: int = 60) -> list[Event]:
    """The events of one VEVENT, or of several separated by `---`."""
    body = "\r\n".join(lines).replace("---", "END:VEVENT\r\nBEGIN:VEVENT")
    text = f"BEGIN:VCALENDAR\r\nX-WR-CALNAME:Perso\r\nBEGIN:VEVENT\r\n{body}\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
    return read_events(text, Window(START, START + timedelta(days=days), ZONE))


class Writing(unittest.TestCase):
    """The event a chore writes, read back."""

    def test_what_is_written_is_read_back(self) -> None:
        title = "Train, Nantes → Paris ; voiture 12, " + "à l'étage " * 12
        for event in (
            Event(title.strip(), "2027-01-15T08:12:00+01:00", "2027-01-15T10:20:00+01:00", False, "Quai 2; voie A"),
            Event("Auberge", "2027-01-15", "2027-01-18", True, "Brest"),
        ):
            text = written_event(event, "kit1", "Une ligne\nUne autre", NOW)
            with self.subTest(event=event.title):
                self.assertTrue(all(len(line.encode()) <= 75 for line in text.split("\r\n")))
                self.assertEqual(read_events(text, Window(START, START + timedelta(days=60), ZONE)), [event])


class SimpleEvents(unittest.TestCase):
    """One event as each service writes it."""

    def test_the_time_is_given_where_the_person_is(self) -> None:
        for line in (
            "DTSTART:20261225T090000Z",
            "DTSTART;TZID=Europe/Paris:20261225T100000",
            "DTSTART;TZID=Romance Standard Time:20261225T100000",
            'DTSTART;TZID="/freeassociation.sourceforge.net/Europe/Paris":20261225T100000',
            "DTSTART;TZID=America/New_York:20261225T040000",
            "DTSTART:20261225T100000",
        ):
            with self.subTest(line=line):
                self.assertEqual(read(line, "SUMMARY:Test")[0].start, "2026-12-25T10:00:00+01:00")

    def test_a_whole_day_keeps_its_date(self) -> None:
        event = read("DTSTART;VALUE=DATE:20261225", "DTEND;VALUE=DATE:20261227", "SUMMARY:Noël")[0]
        self.assertEqual((event.start, event.end, event.all_day), ("2026-12-25", "2026-12-27", True))

    def test_text_is_unfolded_and_unescaped(self) -> None:
        event = read("DTSTART:20261225T090000Z", "SUMMARY:Repas\\, chez\r\n  Paul", "LOCATION:12\\; rue A")[0]
        self.assertEqual((event.title, event.place, event.calendar), ("Repas, chez Paul", "12; rue A", "Perso"))

    def test_the_end_comes_from_the_duration(self) -> None:
        event = read("DTSTART:20261225T090000Z", "DURATION:PT1H30M")[0]
        self.assertEqual(event.end, "2026-12-25T11:30:00+01:00")

    def test_only_what_touches_the_period_is_kept(self) -> None:
        self.assertEqual(read("DTSTART:20261220T090000Z", "DTEND:20261220T100000Z"), [])
        self.assertEqual(read("DTSTART;VALUE=DATE:20261223", "DTEND;VALUE=DATE:20261224"), [])
        self.assertEqual(len(read("DTSTART;VALUE=DATE:20261220", "DTEND;VALUE=DATE:20261225")), 1)

    def test_a_cancelled_or_damaged_event_is_left_out(self) -> None:
        self.assertEqual(read("DTSTART:20261225T090000Z", "STATUS:CANCELLED"), [])
        self.assertEqual(read("DTSTART:demain", "SUMMARY:Test"), [])

    def test_the_alarm_inside_an_event_changes_nothing(self) -> None:
        alarm = ("BEGIN:VALARM", "TRIGGER:-PT15M", "SUMMARY:Rappel", "END:VALARM")
        self.assertEqual(read("DTSTART:20261225T090000Z", "SUMMARY:Test", *alarm)[0].title, "Test")


class RepeatedEvents(unittest.TestCase):
    """Repetitions and their exceptions."""

    def test_the_hour_stays_the_same_when_the_clocks_change(self) -> None:
        events = read("DTSTART;TZID=Europe/Paris:20261001T090000", "RRULE:FREQ=WEEKLY", days=120)
        self.assertEqual({event.start[11:16] for event in events}, {"09:00"})
        self.assertEqual({event.start[-6:] for event in events}, {"+01:00", "+02:00"})

    def test_a_removed_date_and_a_moved_one(self) -> None:
        events = read(
            "UID:1",
            "DTSTART;TZID=Europe/Paris:20261221T090000",
            "RRULE:FREQ=DAILY;COUNT=8",
            "EXDATE;TZID=Europe/Paris:20261225T090000",
            "SUMMARY:Point",
            "---",
            "UID:1",
            "RECURRENCE-ID;TZID=Europe/Paris:20261226T090000",
            "DTSTART;TZID=Europe/Paris:20261226T150000",
            "SUMMARY:Point déplacé",
        )
        found = [(event.start[8:16], event.title) for event in events]
        expected = [("24T09:00", "Point"), ("26T15:00", "Point déplacé"), ("27T09:00", "Point"), ("28T09:00", "Point")]
        self.assertEqual(found, expected)

    def test_a_birthday_comes_back_every_year(self) -> None:
        self.assertEqual(read("DTSTART;VALUE=DATE:19880102", "RRULE:FREQ=YEARLY")[0].start, "2027-01-02")

    def days(self, rule: str, start: date, count: int = 5) -> list[str]:
        parsed = parse_rule(rule)
        assert parsed is not None
        end = datetime.combine(start + timedelta(days=1500), datetime.min.time(), UTC)
        return [found.isoformat() for found in islice(occurrences(start, parsed, end), count)]

    def test_the_rules_calendars_write(self) -> None:
        start = date(2026, 1, 1)  # a Thursday
        cases = {
            "FREQ=WEEKLY;INTERVAL=2;BYDAY=TH": ["2026-01-01", "2026-01-15", "2026-01-29"],
            "FREQ=WEEKLY;BYDAY=MO,TH": ["2026-01-01", "2026-01-05", "2026-01-08"],
            "FREQ=MONTHLY;BYDAY=-1FR": ["2026-01-01", "2026-01-30", "2026-02-27"],
            "FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1": ["2026-01-01", "2026-01-30", "2026-02-27"],
            "FREQ=MONTHLY;BYMONTHDAY=-1": ["2026-01-01", "2026-01-31", "2026-02-28"],
            "FREQ=YEARLY;BYMONTH=5;BYDAY=2SU": ["2026-01-01", "2026-05-10", "2027-05-09"],
            "FREQ=DAILY;UNTIL=20260102": ["2026-01-01", "2026-01-02"],
        }
        for rule, expected in cases.items():
            with self.subTest(rule=rule):
                self.assertEqual(self.days(rule, start, 3), expected)

    def test_the_31st_skips_the_short_months(self) -> None:
        self.assertEqual(self.days("FREQ=MONTHLY", date(2026, 1, 31), 3), ["2026-01-31", "2026-03-31", "2026-05-31"])

    def test_a_rule_that_matches_nothing_ends(self) -> None:
        self.assertEqual(self.days("FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=30", date(2026, 1, 1)), ["2026-01-01"])


if __name__ == "__main__":
    unittest.main()
