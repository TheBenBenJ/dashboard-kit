"""The calendar providers: a link, a CalDAV account, a Google account."""

import json
import unittest
import urllib.request

from kit.contract import Context, ProviderError
from kit.http import HttpFailure
from kit.shapes import Event
from tests.support import NOW, ZONE, KitTest, context, provider

EVENT = (
    "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:1\r\nDTSTART:20261225T090000Z\r\n"
    "DTEND:20261225T100000Z\r\nSUMMARY:Repas &amp; jeux\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
)
HOME = "https://p42-caldav.example.org/123/calendars/"
TRIP = Event("Train, Nantes → Paris", "2027-01-15T08:12:00+01:00", "2027-01-15T10:20:00+01:00", False, "Quai 2; voie A")


def multistatus(content: str) -> str:
    """A CalDAV answer."""
    return f'<multistatus xmlns="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">{content}</multistatus>'


def collection(href: str, name: str, kind: str = "VEVENT", calendar: bool = True, right: str = "") -> str:
    """One folder of the account; `right` is the only thing the person may do in it, when the server says it."""
    rights = (
        f"<current-user-privilege-set><privilege><{right}/></privilege></current-user-privilege-set>" if right else ""
    )
    mark = "<c:calendar/>" if calendar else ""
    return (
        f"<response><href>{href}</href><propstat><prop><displayname>{name}</displayname>"
        f"<resourcetype><collection/>{mark}</resourcetype><c:supported-calendar-component-set>"
        f'<c:comp name="{kind}"/></c:supported-calendar-component-set>{rights}</prop></propstat></response>'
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

    def write(self, request: urllib.request.Request) -> str | tuple[int, str]:
        """The account, with a calendar the person only reads and events it keeps."""
        method, address = request.get_method(), request.full_url
        if method == "PROPFIND" and b"resourcetype" in (request.data or b""):  # type: ignore[operator]
            shared = collection("/123/calendars/shared/", "Partagé", right="read")
            return multistatus(shared + collection("/123/calendars/home/", "Maison", right="write"))
        if method == "PUT":
            self.kept[address] = request.data.decode()  # type: ignore[union-attr]
        if method in ("GET", "DELETE") and address not in self.kept:
            return 404, ""
        if method == "DELETE":
            del self.kept[address]
        return self.answer(request) if method == "PROPFIND" else ""

    def test_a_chore_writes_finds_and_erases_its_event(self) -> None:
        self.home, self.kept = HOME, {}
        self.web(self.write)
        known = (self.read(), "maison", "kit1")
        self.assertFalse(self.module.has_event(*known))
        self.module.write_event(self.read(), "", "kit1", TRIP, "Réservation AB12")
        self.assertEqual(list(self.kept), [f"{HOME}home/kit1.ics"])  # the first one that can be changed
        self.assertIn("UID:kit1\r\n", self.kept[f"{HOME}home/kit1.ics"])
        self.assertTrue(self.module.has_event(*known))
        self.module.erase_event(*known)
        self.assertEqual(self.kept, {})

    def test_a_calendar_that_cannot_be_changed_is_named(self) -> None:
        self.home, self.kept = HOME, {}
        self.web(self.write)
        with self.assertRaisesRegex(ProviderError, "« Partagé » ne se laisse modifier"):
            self.module.write_event(self.read(), "Partagé", "kit1", TRIP, "")
        self.web(lambda request: (500, "") if request.get_method() == "GET" else self.write(request))
        with self.assertRaises(HttpFailure):  # a server that fails does not say that the event is gone
            self.module.has_event(self.read(), "", "kit1")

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

    def write(self, request: urllib.request.Request) -> str | tuple[int, str]:
        """An account whose events answer by their name."""
        method, (events, _, ident) = request.get_method(), request.full_url.rpartition("/")
        if "calendarList" in request.full_url:
            roles = (("holidays", "Fériés", "reader"), ("team@x", "Équipe", "writer"))
            return json.dumps({"items": [{"id": i, "summary": n, "accessRole": role} for i, n, role in roles]})
        self.places.add(events)
        if method == "POST":
            sent = json.loads(request.data)  # type: ignore[arg-type]
            self.kept[sent["id"]] = sent
        elif ident not in self.kept:
            return 404, ""
        elif method == "PUT":
            self.kept[ident] = json.loads(request.data)  # type: ignore[arg-type]
        elif method == "DELETE":
            self.kept[ident] = {"status": "cancelled"}  # Google keeps the name of what was deleted
            return ""
        return json.dumps(self.kept[ident]) if method == "GET" else "{}"

    def test_a_chore_writes_finds_and_erases_its_event(self) -> None:
        self.kept, self.places = {}, set()
        self.web(self.write)
        self.assertFalse(self.module.has_event(self.authorised, "", "kit1"))
        self.module.write_event(self.authorised, "", "kit1", TRIP, "Réservation AB12")
        self.assertEqual(self.kept["kit1"]["start"], {"dateTime": TRIP.start})
        self.module.write_event(self.authorised, "", "kit1", Event("Hôtel", "2027-01-15", "2027-01-17", True), "")
        self.assertEqual((self.kept["kit1"]["summary"], self.kept["kit1"]["end"]), ("Hôtel", {"date": "2027-01-17"}))
        self.assertTrue(self.module.has_event(self.authorised, "", "kit1"))
        self.module.erase_event(self.authorised, "", "kit1")
        self.assertFalse(self.module.has_event(self.authorised, "", "kit1"))
        self.assertEqual(
            {place.rpartition("/v3/")[2] for place in self.places} - {"calendars/primary"}, {"calendars/primary/events"}
        )

    def test_another_calendar_is_found_by_its_name(self) -> None:
        self.kept, self.places = {}, set()
        self.web(self.write)
        self.assertFalse(self.module.has_event(self.authorised, "équipe", "kit1"))
        self.assertTrue(all("/calendars/team%40x/events" in place for place in self.places))
        with self.assertRaisesRegex(ProviderError, "« Fériés » ne se laisse modifier"):
            self.module.write_event(self.authorised, "Fériés", "kit1", TRIP, "")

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
