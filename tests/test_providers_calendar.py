"""The calendar providers: a link, a CalDAV account, a Google account."""

import json
import unittest
import urllib.request

from kit.contract import Context, ProviderError
from tests.support import NOW, ZONE, KitTest, context, provider

EVENT = (
    "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:1\r\nDTSTART:20261225T090000Z\r\n"
    "DTEND:20261225T100000Z\r\nSUMMARY:Repas &amp; jeux\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
)
HOME = "https://p42-caldav.example.org/123/calendars/"


def multistatus(content: str) -> str:
    """A CalDAV answer."""
    return f'<multistatus xmlns="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">{content}</multistatus>'


def collection(href: str, name: str, kind: str = "VEVENT", calendar: bool = True) -> str:
    """One folder of the account."""
    mark = "<c:calendar/>" if calendar else ""
    return (
        f"<response><href>{href}</href><propstat><prop><displayname>{name}</displayname>"
        f"<resourcetype><collection/>{mark}</resourcetype><c:supported-calendar-component-set>"
        f'<c:comp name="{kind}"/></c:supported-calendar-component-set></prop></propstat></response>'
    )


class Link(KitTest):
    """`calendar-link`."""

    module = provider("calendar-link")

    def test_a_webcal_link_is_read(self) -> None:
        fake = self.web(lambda _: EVENT)
        events = self.module.collect(context(link="webcal://example.org/a.ics", name="Perso")).events
        self.assertEqual((events[0].start, events[0].calendar), ("2026-12-25T10:00:00+01:00", "Perso"))
        self.assertEqual(fake.requests[0].full_url, "https://example.org/a.ics")

    def test_a_web_page_is_not_a_calendar(self) -> None:
        self.web(lambda _: "<html>")
        with self.assertRaisesRegex(ProviderError, "lien iCal"):
            self.module.collect(context(link="https://example.org/"))


class CalDav(KitTest):
    """`calendar-caldav`, on the path iCloud takes: account, home on another host, calendars, appointments."""

    module = provider("calendar-caldav")

    def answer(self, request: urllib.request.Request) -> str:
        body = request.data.decode() if isinstance(request.data, bytes) else ""
        if "current-user-principal" in body:
            href = "<current-user-principal><href>/123/principal/</href></current-user-principal>"
            return multistatus(f"<response><propstat><prop>{href}</prop></propstat></response>")
        if "calendar-home-set" in body:
            href = f"<c:calendar-home-set><href>{self.home}</href></c:calendar-home-set>"
            return multistatus(f"<response><propstat><prop>{href}</prop></propstat></response>")
        if request.get_method() == "PROPFIND":
            folders = [collection("/123/calendars/home/", "Maison"), collection("/123/calendars/work/", "Travail")]
            folders.append(collection("/123/calendars/tasks/", "Rappels", "VTODO"))
            folders.append(collection("/123/calendars/", "Racine", calendar=False))
            return multistatus("".join(folders))
        data = f"<c:calendar-data>{EVENT}</c:calendar-data>"
        return multistatus(f"<response><propstat><prop>{data}</prop></propstat></response>")

    def read(self, **settings: str) -> Context:
        base = {"url": "https://caldav.example.org", "user": "alice", "password": "abcd-efgh"}
        return context(**base, **settings)

    def test_every_calendar_of_the_account_is_read(self) -> None:
        self.home = HOME
        fake = self.web(self.answer)
        events = self.module.collect(self.read(excluded="travail")).events
        self.assertEqual([(event.title, event.calendar) for event in events], [("Repas & jeux", "Maison")])
        reports = [request.full_url for request in fake.requests if request.get_method() == "REPORT"]
        self.assertEqual(reports, [f"{HOME}home/"])

    def test_a_wrong_password_is_explained(self) -> None:
        for status in (401, 403):
            self.web(lambda _, status=status: (status, ""))
            with self.subTest(status=status), self.assertRaisesRegex(ProviderError, "mot de passe d'application"):
                self.module.collect(self.read())

    def test_the_password_never_goes_to_another_domain(self) -> None:
        self.home = "https://elsewhere.example.net/"
        fake = self.web(self.answer)
        with self.assertRaisesRegex(ProviderError, "autre adresse"):
            self.module.collect(self.read())
        self.assertTrue(all("example.org" in request.full_url for request in fake.requests))


class Google(KitTest):
    """`calendar-google`, once authorised."""

    module = provider("calendar-google")
    authorised = Context({"excluded": "Fériés"}, NOW, ZONE, access_token=lambda: "token")

    def answer(self, request: urllib.request.Request) -> str:
        if "calendarList" in request.full_url:
            names = (("me@x", "Perso", True), ("holidays", "Fériés", True), ("old", "Vieux", False))
            return json.dumps({"items": [{"id": i, "summary": n, "selected": s} for i, n, s in names]})
        if "pageToken" not in request.full_url:
            whole = {"summary": "Noël", "start": {"date": "2026-12-25"}, "end": {"date": "2026-12-26"}}
            return json.dumps({"items": [whole, {"status": "cancelled"}], "nextPageToken": "2"})
        moment = {"dateTime": "2026-12-24T14:00:00+01:00"}
        return json.dumps({"items": [{"start": moment, "end": moment}]})

    def test_every_page_of_the_ticked_calendars_is_read(self) -> None:
        fake = self.web(self.answer)
        events = self.module.collect(self.authorised).events
        found = [(event.title, event.start, event.all_day) for event in events]
        self.assertEqual(found, [("Sans titre", "2026-12-24T14:00:00+01:00", False), ("Noël", "2026-12-25", True)])
        self.assertIn("/calendars/me%40x/events", fake.requests[1].full_url)

    def test_the_forgotten_step_is_named(self) -> None:
        self.web(lambda _: (403, '{"error": {"errors": [{"reason": "accessNotConfigured"}]}}'))
        with self.assertRaisesRegex(ProviderError, "activer « Google Calendar API »"):
            self.module.collect(self.authorised)
        with self.assertRaisesRegex(ProviderError, "Autoriser"):
            self.module.collect(context())


class Holidays(KitTest):
    """`calendar-holidays`."""

    module = provider("calendar-holidays")

    def answer(self, request: urllib.request.Request) -> str:
        if "date.nager.at" in request.full_url:
            days = [
                {"date": "2026-01-01", "name": "New Year's Day", "localName": "Jour de l'an", "global": True},
                {"date": "2026-12-25", "name": "Christmas Day", "localName": "Weihnachten", "global": True},
                {"date": "2026-12-26", "name": "Fête locale", "localName": "Fête locale", "global": False},
                {"date": "2026-12-31", "name": "Unknown Day", "localName": "Fête du pays", "global": True},
            ]
            return json.dumps(days) if "/2026/" in request.full_url else ""  # the service has nothing yet
        self.assertIn("Zone+B", request.full_url)
        term = {"description": "Vacances de Noël", "population": "-"}
        # The ministry writes the midnight of Paris in universal time.
        dates = {"start_date": "2026-12-24T23:00:00+00:00", "end_date": "2027-01-03T23:00:00+00:00"}
        return json.dumps({"results": [{**term, **dates}, {**term, **dates, "population": "Enseignants"}]})

    def read(self, **settings: str) -> list[tuple[str, str, str]]:
        self.web(self.answer)
        events = self.module.collect(context(**settings)).events
        self.assertTrue(all(event.all_day for event in events))
        return [(event.start, event.title, event.calendar) for event in events]

    def test_the_days_off_of_the_whole_country_are_named_in_french(self) -> None:
        expected = [("2026-12-25", "Noël", "Jours fériés"), ("2026-12-31", "Fête du pays", "Jours fériés")]
        self.assertEqual(self.read(country="DE", school="Zone B"), expected)

    def test_a_school_break_is_its_first_day_and_the_way_back(self) -> None:
        found = [line for line in self.read(country="FR", school="Zone B") if line[2] == "Vacances scolaires"]
        expected = [("2026-12-25", "Vacances de Noël"), ("2027-01-04", "Reprise de l'école")]
        self.assertEqual([line[:2] for line in found], expected)

    def test_the_trial_says_the_next_date(self) -> None:
        self.web(self.answer)
        self.assertEqual(self.module.test(context(country="DE")), "Prochaine date : Noël, le 25/12/2026.")


if __name__ == "__main__":
    unittest.main()
