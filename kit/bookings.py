"""Bookings as events: those a mail carries for programs (schema.org), and the moments and days they are made of."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from kit.shapes import Booking, Event

HOUR, SHOW = timedelta(hours=1), timedelta(hours=2)
DAY_CHARS = len("2027-01-31")
RIDES = {"TrainReservation": "Train", "BusReservation": "Car", "FlightReservation": "Vol", "BoatReservation": "Bateau"}
ENDS = ("Station", "Airport", "BusStop", "BoatTerminal")
Item = dict[str, Any]
Moment = datetime | date


def kind_of(item: Any) -> str:
    """The type of a thing, without its address: « TrainReservation »."""
    return str(_get(item, "@type") or "").rpartition("/")[2]


def _first(value: Any) -> Any:
    return (value[0] if value else None) if isinstance(value, list) else value


def _get(item: Any, *path: str) -> Any:
    """What is at the end of a path; schema.org allows a list wherever one thing is expected."""
    for key in path:
        item = _first(item)
        item = item.get(key) if isinstance(item, dict) else None
    return _first(item)


def _name(item: Any) -> str:
    found = _first(item)
    if isinstance(found, dict):
        found = _get(found, "name") or _get(found, "iataCode")
    return " ".join(str(found or "").split())


def _place(item: Any) -> str:
    """A name and an address, each said once."""
    address = _get(item, "address")
    parts = [_get(address, key) for key in ("streetAddress", "addressLocality")]
    lines = (_name(item), address if isinstance(address, str) else "", *parts)
    return ", ".join(dict.fromkeys(str(line).strip() for line in lines if line))


def read_moment(value: Any, zone: ZoneInfo) -> Moment | None:
    """A moment, in the person's zone when it names none, or a day; None when it says neither."""
    text = str(value or "").strip()
    try:
        if len(text) <= DAY_CHARS:
            return date.fromisoformat(text)
        found = datetime.fromisoformat(text)
    except ValueError:
        return None
    return found if found.tzinfo else found.replace(tzinfo=zone)


def _day(value: Moment) -> date:
    return value.date() if isinstance(value, datetime) else value


def as_event(
    title: str, start: Moment | None, end: Moment | None, place: str, length: timedelta = HOUR
) -> Event | None:
    """An event, over whole days when the hour is not known; None without a title or a day."""
    if start is None or not title.strip():
        return None
    first, last = _day(start), _day(end) if end else _day(start)
    if not isinstance(start, datetime) or (not isinstance(end, datetime) and last > first):  # a stay, from an hour on
        return Event(title.strip(), f"{first}", f"{max(first, last) + timedelta(days=1)}", True, place)
    is_after = isinstance(end, datetime) and end > start
    return Event(title.strip(), start.isoformat(), (end if is_after else start + length).isoformat(), False, place)


def _ride(kind: str, what: Any, zone: ZoneInfo) -> Event | None:
    """A trip: how it goes, from where, to where."""
    end = next((end for end in ENDS if _get(what, f"departure{end}")), ENDS[0])
    leaves, arrives = _get(what, f"departure{end}"), _get(what, f"arrival{end}")
    way = " → ".join(filter(None, (_name(leaves), _name(arrives))))
    start, stop = (read_moment(_get(what, f"{word}Time"), zone) for word in ("departure", "arrival"))
    return as_event(f"{RIDES[kind]} {way}", start, stop, _place(leaves))


def _events(item: Item, zone: ZoneInfo) -> Iterator[Event | None]:
    """The events of one booking; a rented car has two."""
    kind, what = kind_of(item), _get(item, "reservationFor")

    def at(*names: str) -> Moment | None:
        found = (read_moment(_get(item, name) or _get(what, name), zone) for name in names)
        return next((moment for moment in found if moment), None)

    if kind in RIDES:
        yield _ride(kind, what, zone)
    elif kind == "LodgingReservation":
        first, last = at("checkinTime", "checkinDate"), at("checkoutTime", "checkoutDate")
        yield as_event(_name(what), first and _day(first), last and _day(last), _place(what))
    elif kind == "RentalCarReservation":
        for verb, name in (("Retirer", "pickup"), ("Rendre", "dropoff")):
            where = _place(_get(item, f"{name}Location"))
            yield as_event(f"{verb} la voiture de location", at(f"{name}Time"), None, where)
    elif kind == "FoodEstablishmentReservation":
        yield as_event(f"Restaurant {_name(what)}", at("startTime"), at("endTime"), _place(what), SHOW)
    else:
        where = _place(_get(what, "location"))
        yield as_event(_name(what), at("startDate", "startTime"), at("endDate", "endTime"), where, SHOW)


def read_bookings(items: Iterable[Item], zone: ZoneInfo) -> list[Booking]:
    """The bookings of these things; one that was cancelled is kept even when it no longer says of what."""
    found = []
    for item in items:
        reference = str(_get(item, "reservationNumber") or _get(item, "reservationId") or "").strip()
        is_cancelled = "cancel" in str(_get(item, "reservationStatus")).lower()
        events = [event for event in _events(item, zone) if event]
        found += [Booking(event, reference, is_cancelled) for event in events]
        if is_cancelled and not events:
            found.append(Booking(None, reference, is_cancelled))
    return found
