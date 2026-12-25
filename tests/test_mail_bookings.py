"""The bookings: what a mail carries for programs, what an AI reads, and what the calendar receives."""

import json
from typing import Any
from unittest import mock

from kit.connections import Draft
from kit.dashboard import Dashboard, Install
from kit.mail_text import read_mail
from kit.shapes import Booking, Event, Question
from tests.imap_server import PASSWORD, ImapServer, written
from tests.support import ZONE, KitTest

RAIL, INN = "Trains de l'Ouest <billets@rail.example>", "Auberge du Port <contact@inn.example>"
RIDE = {
    "@context": "http://schema.org",
    "@type": "TrainReservation",
    "reservationNumber": "QX7LMN",
    "reservationStatus": "http://schema.org/ReservationConfirmed",
    "reservationFor": {
        "@type": "TrainTrip",
        "departureStation": {"@type": "TrainStation", "name": "Nantes"},
        "arrivalStation": {"@type": "TrainStation", "name": "Paris Montparnasse"},
        "departureTime": "2027-01-15T08:12:00+01:00",
        "arrivalTime": "2027-01-15T10:20:00+01:00",
    },
}
MORNING = ("2027-01-15T08:12:00+01:00", "2027-01-15T10:20:00+01:00")
TITLE = "Train Nantes → Paris Montparnasse"


def page(*items: dict[str, Any], text: str = "Bon voyage") -> str:
    """A mail that says its bookings to programs."""
    scripts = "".join(f'<script type="application/ld+json">{json.dumps(item)}</script>' for item in items)
    return f"<html><head><title>x</title>{scripts}</head><body><p>{text}</p></body></html>"


def moved(day: str = "15", hour: str = "08", **changes: Any) -> dict[str, Any]:
    """The same trip, at another moment or in another state."""
    trip = RIDE["reservationFor"]
    times = {"departureTime": f"2027-01-{day}T{hour}:12:00+01:00", "arrivalTime": f"2027-01-{day}T23:20:00+01:00"}
    return {**RIDE, "reservationFor": {**trip, **times}, **changes}  # type: ignore[dict-item]


class Reading(KitTest):
    """What a mail says."""

    def said(self, *items: dict[str, Any]) -> list[Booking]:
        return list(read_mail(written("x", RAIL, page=page(*items)), ZONE).bookings)

    def test_a_trip_is_named_by_its_way(self) -> None:
        (booking,) = self.said(RIDE)
        self.assertEqual(booking, Booking(Event(TITLE, *MORNING, False, "Nantes"), "QX7LMN"))

    def test_a_stay_covers_whole_days(self) -> None:
        address = {"streetAddress": "2 quai Bleu", "addressLocality": "Brest"}
        (booking,) = self.said(
            {
                "@type": "https://schema.org/LodgingReservation",
                "reservationId": 42,
                "checkinTime": "2027-02-05T15:00",
                "checkoutDate": "2027-02-07",
                "reservationFor": [{"name": "Auberge du Port", "address": address}],
            }
        )
        stay = Event("Auberge du Port", "2027-02-05", "2027-02-08", True, "Auberge du Port, 2 quai Bleu, Brest")
        self.assertEqual(booking, Booking(stay, "42"))

    def test_a_rented_car_is_taken_then_given_back(self) -> None:
        found = self.said(
            {
                "@type": "RentalCarReservation",
                "pickupTime": "2027-02-05T09:00",
                "dropoffTime": "2027-02-07T18:00",
                "pickupLocation": {"name": "Gare de Brest"},
            }
        )
        self.assertEqual(
            [item.event.start[:16] for item in found if item.event], ["2027-02-05T09:00", "2027-02-07T18:00"]
        )

    def test_an_unreadable_day_or_a_nameless_thing_says_nothing(self) -> None:
        self.assertEqual(self.said({"@type": "EventReservation", "reservationFor": {"name": "Bal"}}), [])
        self.assertEqual(self.said({"@type": "EventReservation", "reservationFor": {"startDate": "2027-02-05"}}), [])
        self.assertEqual(self.said({"@type": "Order", "orderNumber": "4"}), [])

    def test_bookings_written_in_the_tags_are_read_too(self) -> None:
        tags = """<div itemscope itemtype="http://schema.org/FoodEstablishmentReservation">
          <meta itemprop="reservationNumber" content="R1">
          <meta itemprop="startTime" content="2027-01-20T20:00:00+01:00">
          <div itemprop="reservationFor" itemscope itemtype="http://schema.org/FoodEstablishment">
          <span itemprop="name">Chez Lulu</span></div></div>"""
        opened = read_mail(written("x", INN, page=f"<body>{tags}<br><p>À bientôt</p></body>"), ZONE)
        table = Event(
            "Restaurant Chez Lulu", "2027-01-20T20:00:00+01:00", "2027-01-20T22:00:00+01:00", False, "Chez Lulu"
        )
        self.assertEqual(opened.bookings, (Booking(table, "R1"),))

    def test_the_text_of_a_page_is_told_from_its_code(self) -> None:
        text = "<style>p{color:red}</style><p>Train&nbsp;8412</p><table><tr><td>Départ<td>8&#8239;h</table>\u200b"
        opened = read_mail(written("x", RAIL, page=f"<html><head><style>a{{}}</style><body>{text}</body></html>"), ZONE)
        self.assertEqual(opened.text, "Train 8412\nDépart | 8 h")
        self.assertEqual(read_mail(written("x", RAIL), ZONE).text, "text")


class Agenda:
    """A calendar in memory, with the four abilities of a provider."""

    def __init__(self) -> None:
        self.events: dict[str, tuple[Event, str]] = {}
        self.notes = ""
        self.written = 0

    def agenda(self, _: Any, _days: int) -> list[Event]:
        return [event for event, _ in self.events.values()]

    def has_event(self, _: Any, _calendar: str, ident: str) -> bool:
        return ident in self.events

    def write_event(self, _: Any, calendar: str, ident: str, event: Event, notes: str) -> None:
        self.events[ident] = (event, calendar)
        self.notes = notes
        self.written += 1

    def erase_event(self, _: Any, _calendar: str, ident: str) -> None:
        del self.events[ident]

    @property
    def said(self) -> list[tuple[str, str]]:
        """The title and the start of what it holds."""
        return [(event.title, event.start) for event, _ in self.events.values()]


class BookingTest(KitTest):
    """A dashboard with a mailbox, a calendar and an AI."""

    def setUp(self) -> None:
        super().setUp()
        self.box, self.agenda = ImapServer(), Agenda()
        self.box.serve(self.addCleanup)
        self.asked: list[str] = []
        self.answer: list[dict[str, Any]] = []
        self.dashboard = Dashboard(self.store, Install("native", 8787))
        connections = self.dashboard.connections
        module = connections.provider("calendar-caldav").module
        fakes = {name: getattr(self.agenda, name) for name in ("agenda", "has_event", "write_event", "erase_event")}
        for target, found in ((module, fakes), (connections.provider("ai-openai-url").module, {"ask": self.ask})):
            patch = mock.patch.multiple(target, **found)
            patch.start()
            self.addCleanup(patch.stop)
        settings = {"service": "other", "host": "imap.example.org", "user": "alice@example.org", "password": PASSWORD}
        connections.save(Draft("mail-imap", settings=settings))
        connections.save(
            Draft(
                "calendar-caldav",
                settings={"service": "other", "url": "https://dav.example", "user": "a", "password": "b"},
            )
        )
        self.ident = ""
        self.links: dict[str, str] = {}

    def ask(self, _: Any, question: Question) -> str:
        self.asked.append(question.data)
        return json.dumps({"reservations": self.answer})

    def plug_ai(self) -> None:
        """Add the AI, which the routine can do without."""
        self.links["ai"] = self.dashboard.connections.save(
            Draft("ai-openai-url", settings={"url": "http://ai.example/v1"})
        ).id

    def receive(self, subject: str, *items: dict[str, Any], sender: str = RAIL, text: str = "") -> None:
        """One more mail."""
        self.box.put("INBOX", written(subject, sender, page=page(*items, text=text)))

    def run_once(self) -> dict[str, Any]:
        """One pass; what the journal keeps of it."""
        self.ident = self.ident or self.dashboard.save_chore(self.form())
        self.dashboard.run(self.ident)
        return next(item for item in self.dashboard.state()["installed"] if item["id"] == self.ident)

    def form(self) -> dict[str, Any]:
        return {"chore": "mail-bookings", "links": self.links, "settings": {"days": 3650}}


class Passes(BookingTest):
    """What the calendar receives."""

    def test_a_trip_is_added_once_corrected_then_taken_out(self) -> None:
        self.receive("Vos billets", RIDE)
        done = self.run_once()
        self.assertEqual((self.agenda.said, done["error"]), ([(TITLE, MORNING[0])], ""))
        self.assertIn("Réservation QX7LMN. D'après le mail « Vos billets » de Trains de l'Ouest.", self.agenda.notes)
        self.receive("Rappel de votre réservation", RIDE)
        self.run_once()
        self.assertEqual(self.agenda.written, 1)
        self.receive("Votre trajet change d'heure", moved(hour="09"))
        self.run_once()
        self.assertEqual(self.agenda.said, [(TITLE, "2027-01-15T09:12:00+01:00")])
        self.receive("Annulation", {**RIDE, "reservationFor": {}, "reservationStatus": "ReservationCancelled"})
        (change,) = self.run_once()["changes"]
        self.assertEqual((change["target"], self.agenda.said), ("Annulation", []))

    def test_an_event_the_person_deleted_never_comes_back(self) -> None:
        self.receive("Vos billets", RIDE)
        self.run_once()
        self.agenda.events.clear()
        self.receive("Votre trajet change d'heure", moved(hour="09"))
        self.run_once()
        self.assertEqual(self.agenda.said, [])

    def test_what_is_in_the_calendar_or_over_is_left_alone(self) -> None:
        self.agenda.events["mine"] = (Event("Paris !", MORNING[0], MORNING[1], False), "")
        old = {**RIDE["reservationFor"], "departureTime": "2024-01-15T08:12:00+01:00", "arrivalTime": ""}  # type: ignore[dict-item]
        self.receive("Vos billets", RIDE, {**RIDE, "reservationNumber": "OLD", "reservationFor": old})
        self.assertEqual(self.run_once()["changes"], [])

    def test_a_ticket_for_two_evenings_makes_two_events(self) -> None:
        self.receive("Vos billets", moved("15"), moved("16"), moved("15"))
        self.run_once()
        self.assertEqual([start[8:10] for _, start in self.agenda.said], ["15", "16"])
        day = moved("16", reservationStatus="ReservationCancelled")
        self.receive("Annulation", {**day, "reservationFor": {**day["reservationFor"], "arrivalStation": None}})
        self.run_once()
        self.assertEqual([start[8:10] for _, start in self.agenda.said], ["15"])

    def test_a_trial_writes_nothing(self) -> None:
        self.receive("Vos billets", RIDE)
        (change,) = self.dashboard.try_chore(self.form())
        self.assertEqual(change["label"], "ajouté, vendredi 15 janvier à 8\u00a0h\u00a012")
        self.assertEqual((change["items"], self.agenda.said), (["Nantes", "Réservation QX7LMN"], []))


class ReadByAnAi(BookingTest):
    """The mails without anything for programs."""

    TEXT = "Bonjour, votre chambre est réservée du vendredi 5 février au 7/02/2027, dossier AB12."
    STAY = {
        "titre": "Auberge du Port",
        "debut": "2027-02-05",
        "fin": "2027-02-07",
        "lieu": "Brest",
        "reference": "AB12",
    }

    def test_the_mails_about_a_booking_only_are_read(self) -> None:
        self.plug_ai()
        self.answer = [{**self.STAY, "debut": "2027-02-05T15:00", "annulee": False}]
        self.receive("Votre réservation", sender=INN, text=self.TEXT)
        self.receive("Des nouvelles de Camille", sender="Camille <c@example.org>", text="secret")
        self.run_once()
        self.assertEqual(self.agenda.said, [("Auberge du Port", "2027-02-05")])
        self.assertEqual(len(self.asked), 1)
        self.run_once()
        self.assertEqual(len(self.asked), 1)  # a mail is read once

    def test_a_day_the_mail_does_not_name_is_refused(self) -> None:
        self.plug_ai()
        invented = {**self.STAY, "debut": "2027-02-06"}
        self.answer = [{**invented, "annulee": False}, {**invented, "debut": "bientôt", "annulee": False}]
        self.receive("Votre réservation", sender=INN, text=self.TEXT)
        self.assertEqual((self.run_once()["error"], self.agenda.said), ("", []))

    def test_a_reminder_that_says_less_corrects_nothing(self) -> None:
        self.plug_ai()
        self.receive("Vos billets", RIDE)
        self.run_once()
        self.answer = [{"titre": TITLE, "debut": "2027-01-15", "reference": "QX7LMN"}]
        self.receive("Votre voyage approche", text="Départ le 15 janvier, dossier QX7LMN")
        self.run_once()
        self.assertEqual((len(self.asked), self.agenda.written), (1, 1))
        self.answer = [{"titre": "Voyage annulé", "debut": "2027-01-15", "reference": "QX7LMN", "annulee": True}]
        self.receive("Annulation", text="Votre voyage du 15 janvier est annulé, dossier QX7LMN")
        self.run_once()
        self.assertEqual(self.agenda.said, [])

    def test_without_an_ai_the_other_mails_are_passed_over(self) -> None:
        self.receive("Votre réservation", sender=INN, text=self.TEXT)
        self.assertEqual((self.run_once()["error"], self.agenda.said), ("", []))
