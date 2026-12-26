"""What each capability hands to the page, whatever the provider: a new service only has to produce these shapes."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Event:
    """One appointment. `start` and `end` are ISO moments, or ISO days when `all_day` (end excluded)."""

    title: str
    start: str
    end: str
    all_day: bool = False
    place: str = ""
    calendar: str = ""


@dataclass(frozen=True, slots=True)
class CalendarData:
    """The appointments of the coming weeks."""

    events: list[Event] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class DayForecast:
    """The weather of one day: the WMO code says the sky."""

    day: str
    code: int
    low: float
    high: float
    rain_chance: int | None = None
    rain_mm: float | None = None
    sunrise: str = ""
    sunset: str = ""


@dataclass(frozen=True, slots=True)
class HourForecast:
    """The weather of one hour; `moment` is an ISO moment of the place, without its zone."""

    moment: str
    temperature: float
    code: int
    rain_chance: int | None = None


@dataclass(frozen=True, slots=True)
class WeatherData:
    """The weather now and over the coming days, for one place."""

    place: str
    temperature: float
    code: int
    days: list[DayForecast] = field(default_factory=list)
    hours: list[HourForecast] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Article:
    """One article of a news feed; `published` is an ISO moment, empty when the feed gives none.

    `section` is the list it belongs to: « À la une », « Sport »…
    """

    title: str
    url: str
    source: str
    published: str = ""
    summary: str = ""
    image: str = ""
    section: str = ""


@dataclass(frozen=True, slots=True)
class NewsData:
    """The latest articles; `failed` names the feeds that did not answer."""

    articles: list[Article] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Mail:
    """One unread mail, headers only; `link` opens it in the mailbox when the service has a page for it."""

    sender: str
    subject: str
    received: str
    address: str = ""
    link: str = ""


@dataclass(frozen=True, slots=True)
class MailData:
    """The unread mails; `unread` counts them all, `mails` holds the latest."""

    unread: int = 0
    mails: list[Mail] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Letter:
    """One mail of the inbox, headers only, for a chore: never collected nor kept.

    `id` holds as long as the mail stays in the inbox, `mark` wherever it goes: it tells a mail that was filed, then put
    back by the person.
    """

    id: str
    mark: str
    sender: str
    address: str
    subject: str
    received: str = ""
    is_read: bool = False
    is_starred: bool = False


@dataclass(frozen=True, slots=True)
class Booking:
    """One thing booked, as a mail says it. Without an event, it only tells that a booking was cancelled."""

    event: Event | None
    reference: str = ""
    is_cancelled: bool = False


@dataclass(frozen=True, slots=True)
class OpenedLetter:
    """What a mail says, for a chore: never collected nor kept. `bookings`: those written for programs (schema.org)."""

    text: str
    bookings: tuple[Booking, ...] = ()


@dataclass(frozen=True, slots=True)
class Attachment:
    """One file attached to a mail, for a chore: never collected nor kept.

    `id` opens it, `mark` tells it from the others wherever its mail goes. `size` is an estimate, in bytes; `is_shown`
    says a picture of the mail's own text, that nobody attached.
    """

    id: str
    mark: str
    name: str
    size: int
    sender: str
    subject: str
    received: str = ""
    is_shown: bool = False


@dataclass(frozen=True, slots=True)
class Account:
    """The balance of one bank account; `kind` is current, savings or debt."""

    bank: str
    name: str
    balance: float
    kind: str = "current"


@dataclass(frozen=True, slots=True)
class Transaction:
    """One bank operation; a negative amount is an expense."""

    id: str
    day: str
    label: str
    amount: float
    account: str = ""
    category: str = ""


@dataclass(frozen=True, slots=True)
class BankData:
    """The balances (with the day they were read) and the latest operations."""

    accounts: list[Account] = field(default_factory=list)
    transactions: list[Transaction] = field(default_factory=list)
    balances_day: str = ""


@dataclass(frozen=True, slots=True)
class Track:
    """One track, or one album for a service that only knows those; `played` is an ISO moment, empty for a favourite."""

    title: str
    artist: str
    album: str = ""
    played: str = ""
    link: str = ""
    source: str = ""
    image: str = ""


@dataclass(frozen=True, slots=True)
class Song:
    """One liked title, for a chore: never collected nor kept. `id` is the one its service knows it by.

    `liked` is an ISO moment, `released` a date that may stop at the year, `genres` what the service says of it.
    """

    id: str
    title: str
    artist: str
    liked: str = ""
    released: str = ""
    genres: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Artist:
    """One artist the person listens to."""

    name: str
    link: str = ""
    source: str = ""
    image: str = ""


@dataclass(frozen=True, slots=True)
class Playlist:
    """One playlist; `tracks` counts them, None when the service does not say."""

    name: str
    tracks: int | None = None
    link: str = ""
    source: str = ""
    image: str = ""


@dataclass(frozen=True, slots=True)
class MusicData:
    """What the person listens to. Each service fills what it knows; `playing` is what was on at that moment."""

    playing: Track | None = None
    recent: list[Track] = field(default_factory=list)
    top: list[Track] = field(default_factory=list)
    artists: list[Artist] = field(default_factory=list)
    playlists: list[Playlist] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class HealthDay:
    """What was measured on one day, None for what nothing measures. A night counts for the day it ends."""

    day: str
    steps: int | None = None
    distance_km: float | None = None
    active_kcal: int | None = None
    resting_bpm: int | None = None
    hrv_ms: float | None = None
    sleep_minutes: int | None = None
    weight_kg: float | None = None


@dataclass(frozen=True, slots=True)
class Workout:
    """One session. `kind` comes from `kit/sport.py`; `start` is an ISO moment with its zone."""

    id: str
    name: str
    kind: str
    start: str
    minutes: int
    km: float | None = None
    bpm: int | None = None
    kcal: int | None = None
    source: str = ""


@dataclass(frozen=True, slots=True)
class HealthData:
    """The measures of the last weeks and the sessions."""

    days: list[HealthDay] = field(default_factory=list)
    workouts: list[Workout] = field(default_factory=list)


USUAL_UNIT = "comprimé"


@dataclass(frozen=True, slots=True)
class Medicine:
    """One medicine: `amount` units every `period` days (None: as needed), and what was left when it was counted."""

    id: str
    name: str
    usage: str = ""  # in the words of the person: « 1 le matin »
    unit: str = USUAL_UNIT
    amount: float | None = None
    period: int = 1
    left: float | None = None
    left_day: str = ""
    box: int | None = None  # units in a new box
    prescriber: str = ""
    until: str = ""  # last day of the prescription
    stops: str = ""  # last day of the treatment, when it has one
    who: str = ""
    paper: str = ""  # the document it was read in


@dataclass(frozen=True, slots=True)
class TreatmentData:
    """The medicines, the pharmacy, and how many days before the end of a box or of a prescription to say so."""

    medicines: list[Medicine] = field(default_factory=list)
    pharmacy: str = ""
    phone: str = ""
    refill_days: int = 10
    renewal_days: int = 21


@dataclass(frozen=True, slots=True)
class File:
    """One file. `folder` is its place from the top, « / » between the folders; `link` is where it opens.

    `modified` comes from `kit.files.stamp`; `product` is the site that edits it (docs.google.com), for its logo.
    """

    id: str
    name: str
    modified: str
    folder: str = ""
    size: int | None = None
    link: str = ""
    product: str = ""
    starred: bool = False


@dataclass(frozen=True, slots=True)
class FilesData:
    """The files of one service changed last; `is_complete` is false when it holds older ones."""

    name: str = ""
    files: list[File] = field(default_factory=list)
    is_complete: bool = True


@dataclass(frozen=True, slots=True)
class CheckItem:
    """One box of a note."""

    text: str
    done: bool = False


@dataclass(frozen=True, slots=True)
class NoteLink:
    """An address a note gives under a name."""

    title: str
    url: str


@dataclass(frozen=True, slots=True)
class Note:
    """One note. `kit.notes.notes_data` fills the last lines; `modified` and `created` come from `kit.notes.moment`."""

    id: str
    title: str
    modified: str
    text: str = ""
    items: list[CheckItem] = field(default_factory=list)
    links: list[NoteLink] = field(default_factory=list)
    created: str = ""
    folder: str = ""
    link: str = ""  # where its service opens it
    pinned: bool = False
    archived: bool = False
    source: str = ""
    secret: bool = False  # it seems to hold a code
    typed: str | None = None  # as the person typed it, when it is written in the page


@dataclass(frozen=True, slots=True)
class NotesData:
    """The notes of one service; `writable` when the person writes them in the page."""

    notes: list[Note] = field(default_factory=list)
    writable: bool = False
    is_complete: bool = True


@dataclass(frozen=True, slots=True)
class Device:
    """One thing of the home that turns on and off. A lock is « on » when it is locked.

    `kind` is one of `DEVICE_KINDS`; `is_on` is None when it does not answer.
    """

    id: str
    name: str
    kind: str
    room: str = ""
    is_on: bool | None = None


DEVICE_KINDS = ("light", "plug", "switch", "fan", "tv", "lock")


@dataclass(frozen=True, slots=True)
class Scene:
    """Several gestures at once, prepared in the service of the home."""

    id: str
    name: str


@dataclass(frozen=True, slots=True)
class HomeData:
    """What can be driven at home. `kit.home.home_data` fills it."""

    devices: list[Device] = field(default_factory=list)
    scenes: list[Scene] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class OrderMail:
    """The confirmation or the receipt of a shop, whole: `text` is what one reads of it, without its layout."""

    sender: str
    subject: str
    received: str
    id: str
    text: str
    link: str = ""


@dataclass(frozen=True, slots=True)
class GroceriesData:
    """The mails of the shops where one orders food. The program of the page reads the orders in them."""

    mails: list[OrderMail] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class CarData:
    """One car, as last read. Levels in percent, distances in kilometres; None for what its service does not say."""

    name: str = ""
    battery: int | None = None
    electric_range: int | None = None
    fuel: int | None = None
    fuel_range: int | None = None
    mileage: int | None = None
    plugged: bool | None = None
    charging: bool | None = None
    charge_minutes: int | None = None
    locked: bool | None = None
    climate: bool | None = None
    temperature: int | None = None
    battery_health: int | None = None
    lat: float | None = None
    lon: float | None = None
    read_at: str = ""


@dataclass(frozen=True, slots=True)
class Record:
    """One record (« fiche ») of a part made of them; `kind` and the keys of `values` are those of its manifest.

    `said` is the same with the names a person gives to the fields: what an AI reads.
    """

    id: str
    kind: str
    values: dict[str, Any]
    said: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class RecordsData:
    """What a person wrote or imported for a part of the dashboard; `about` is what they say of it in their words.

    `settings` are those of the list itself, for what its screen needs besides the records.
    """

    records: list[Record] = field(default_factory=list)
    about: str = ""
    settings: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Paper:
    """A document the person imports: `kind` is its media type."""

    name: str
    kind: str
    content: bytes


CapabilityData = (
    CalendarData
    | WeatherData
    | NewsData
    | MailData
    | BankData
    | MusicData
    | HealthData
    | HomeData
    | GroceriesData
    | CarData
    | TreatmentData
    | FilesData
    | NotesData
    | RecordsData
)


@dataclass(frozen=True, slots=True)
class Question:
    """What an AI provider answers: the instruction and the data are apart, since the data is never an instruction.

    `schema` is the JSON schema the answer must follow, when there is one. The instruction says it too: a provider only
    needs it when its service can enforce it. `papers` are to be looked at (a photo, a scan): only the providers whose
    `sees` names their media type receive some.
    """

    instruction: str
    data: str
    schema: dict[str, Any] | None = None
    papers: tuple[Paper, ...] = ()


@dataclass(frozen=True, slots=True)
class Message:
    """What a notification provider sends."""

    title: str
    text: str


def to_wire(data: CapabilityData) -> dict[str, Any]:
    """The JSON form kept in the cache and sent to the page."""
    return asdict(data)
