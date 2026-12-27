"""Every calendar of a CalDAV account (RFC 4791): iCloud, Nextcloud, Fastmail and others."""

import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, timedelta
from pathlib import Path

from kit.contract import Context, Lead, ProviderError
from kit.desktop import calendars
from kit.http import HttpFailure, Request, basic_auth, host_of, send
from kit.ics import Window, read_events, written_event
from kit.shapes import CalendarData, Event

DAYS_AHEAD = 60
GOOGLE_HOSTS = ("google.com", "googleusercontent.com")  # Google takes no password over CalDAV
REFUSED = (401, 403)  # iCloud answers 403 to a wrong password
DAV, CAL = "{DAV:}", "{urn:ietf:params:xml:ns:caldav}"
PRINCIPAL = '<propfind xmlns="DAV:"><prop><current-user-principal/></prop></propfind>'
HOME = '<propfind xmlns="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><prop><c:calendar-home-set/></prop></propfind>'
CALENDARS = (
    '<propfind xmlns="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><prop><displayname/><resourcetype/>'
    "<c:supported-calendar-component-set/><current-user-privilege-set/></prop></propfind>"
)
WRITING = {f"{DAV}all", f"{DAV}write", f"{DAV}write-content", f"{DAV}bind"}  # any of these rights lets add an event
MISSING = 404
EVENTS = (
    '<c:calendar-query xmlns="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><prop><c:calendar-data/></prop><c:filter>'
    '<c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT"><c:time-range start="{start}" end="{end}"/>'
    "</c:comp-filter></c:comp-filter></c:filter></c:calendar-query>"
)


def _same_service(address: str, base: str) -> bool:
    """Whether an address given by the server stays on its own domain: the password never goes elsewhere."""
    found, known = (urllib.parse.urlsplit(url) for url in (address, base))
    domain = ".".join((known.hostname or "").split(".")[-2:])
    same_host = found.hostname == known.hostname or (found.hostname or "").endswith("." + domain)
    return same_host and (found.scheme == "https" or found.scheme == known.scheme)


@dataclass(frozen=True, slots=True)
class _Calendar:
    """One calendar of the account. A server that says nothing of the rights is believed to give them."""

    name: str
    address: str
    may_write: bool


class _Account:
    """The few CalDAV requests needed, with the account's credentials."""

    def __init__(self, context: Context) -> None:
        self._base = context.text("url")
        self._authorization = basic_auth(context.text("user"), context.text("password").replace(" ", ""))

    def do(self, method: str, url: str, body: str = "", **headers: str) -> bytes:
        """Send one request."""
        if not _same_service(url, self._base):
            raise ProviderError("le serveur renvoie vers une autre adresse : vérifie l'adresse CalDAV")
        known = {"Authorization": self._authorization, **{name.replace("_", "-"): headers[name] for name in headers}}
        return send(Request(url, method, known, body.encode() if body else None))

    def query(self, method: str, url: str, body: str, depth: int) -> ET.Element:
        """Ask something and read the XML answer."""
        try:
            answer = self.do(method, url, body, Content_Type="application/xml; charset=utf-8", Depth=str(depth))
            return ET.fromstring(answer)
        except HttpFailure as error:
            if error.status not in REFUSED:
                raise
            text = f"{host_of(url)} refuse l'identifiant ou le mot de passe (mot de passe d'application ?)"
            raise ProviderError(text) from error
        except ET.ParseError as error:
            raise ProviderError("cette adresse ne répond pas comme un serveur CalDAV") from error

    def follow(self, url: str, body: str, tag: str) -> str:
        """The address held by one property, relative to the page that gave it."""
        found = self.query("PROPFIND", url, body, 0).find(f".//{tag}/{DAV}href")
        if found is None or not found.text:
            raise ProviderError("le serveur ne donne pas les agendas de ce compte : vérifie l'adresse CalDAV")
        return urllib.parse.urljoin(url, found.text.strip())

    def calendars(self) -> list[_Calendar]:
        """Every calendar that holds appointments."""
        principal = self.follow(self._base, PRINCIPAL, f"{DAV}current-user-principal")
        home = self.follow(principal, HOME, f"{CAL}calendar-home-set")
        found = []
        for item in self.query("PROPFIND", home, CALENDARS, 1).iter(f"{DAV}response"):
            kinds = {component.get("name") for component in item.iter(f"{CAL}comp")}
            href = item.findtext(f"{DAV}href")
            if (
                href
                and item.find(f".//{DAV}resourcetype/{CAL}calendar") is not None
                and (not kinds or "VEVENT" in kinds)
            ):
                name = item.findtext(f".//{DAV}displayname") or "Agenda"
                rights = {right.tag for given in item.iter(f"{DAV}privilege") for right in given}
                may_write = not rights or bool(rights & WRITING)
                found.append(_Calendar(name.strip(), urllib.parse.urljoin(home, href.strip()), may_write))
        return found

    def place(self, name: str, ident: str) -> str:
        """The address of an event in the calendar of this name, else in the first one that can be changed."""
        found = [item for item in self.calendars() if item.may_write]
        chosen = next((item for item in found if item.name.lower() == name.strip().lower()), None)
        if name and chosen is None:
            raise ProviderError(f"aucun agenda « {name} » ne se laisse modifier : vérifie son nom")
        if not found:
            raise ProviderError("aucun agenda de ce compte ne se laisse modifier")
        return urllib.parse.urljoin((chosen or found[0]).address.rstrip("/") + "/", f"{ident}.ics")


def _read(context: Context, days: int = DAYS_AHEAD) -> tuple[list[str], list[Event]]:
    """The names of the calendars read, and their appointments."""
    account = _Account(context)
    ignored = {name.strip().lower() for name in context.text("excluded").splitlines()}
    today = context.now.replace(hour=0, minute=0, second=0, microsecond=0)
    window = Window(today, today + timedelta(days=days), context.timezone)
    bounds = {
        "start": window.start.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ"),
        "end": window.end.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ"),
    }
    names, events = [], []
    for calendar in account.calendars():
        if calendar.name.lower() in ignored:
            continue
        names.append(calendar.name)
        for data in account.query("REPORT", calendar.address, EVENTS.format(**bounds), 1).iter(f"{CAL}calendar-data"):
            events += read_events(data.text or "", window, calendar.name)
    return names, sorted(events, key=lambda event: (event.start, event.title))


def collect(context: Context) -> CalendarData:
    """The appointments of every calendar, from today on."""
    return CalendarData(_read(context)[1])


def agenda(context: Context, days: int) -> list[Event]:
    """The appointments of the coming days."""
    return _read(context, days)[1]


def has_event(context: Context, calendar: str, ident: str) -> bool:
    """Whether an event a chore wrote is still there: the person may have deleted it."""
    account = _Account(context)
    try:
        account.do("GET", account.place(calendar, ident))
    except HttpFailure as error:
        if error.status != MISSING:
            raise
        return False
    return True


def write_event(context: Context, calendar: str, ident: str, event: Event, notes: str) -> None:
    """Add an event, or correct the one of this name."""
    account = _Account(context)
    text = written_event(event, ident, notes, context.now)
    account.do("PUT", account.place(calendar, ident), text, Content_Type="text/calendar; charset=utf-8")


def erase_event(context: Context, calendar: str, ident: str) -> None:
    """Take out an event a chore wrote."""
    account = _Account(context)
    account.do("DELETE", account.place(calendar, ident))


def search(home: Path) -> list[Lead]:
    """The accounts the calendar programs read; one lead per account, whatever its number of calendars."""
    accounts: dict[tuple[str, str], Lead] = {}
    for item in calendars(home):
        host = host_of(item.address)
        if item.kind == "caldav" and not host.endswith(GOOGLE_HOSTS):
            settings = {**_service(host, item.address), "user": item.user}
            accounts.setdefault((host, item.user), Lead(settings, item.source, item.user or host))
    return list(accounts.values())


def _service(host: str, address: str) -> dict[str, str]:
    """The choice of the form; the address of iCloud and Fastmail comes with it."""
    for domain, service in (("icloud.com", "icloud"), ("fastmail.com", "fastmail")):
        if host.endswith(domain):
            return {"service": service}
    return {"service": "nextcloud" if "/remote.php/" in address else "other", "url": address}


def test(context: Context) -> str:
    """Name the calendars found."""
    names, events = _read(context)
    if not names:
        raise ProviderError("le compte s'ouvre, mais il ne contient aucun agenda")
    return f"{len(events)} rendez-vous dans : {', '.join(names)}."
