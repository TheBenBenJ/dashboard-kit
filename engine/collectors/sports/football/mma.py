"""UFC and PFL nights: ESPN fight-center parsing, followed fighters and the MMA agenda block."""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from typing import Any

from collectors.sports.football import seams
from collectors.sports.football.model import (
    COUNTRY_FLAG_CODES,
    DEFAULT_FOLLOWED_FIGHTERS,
    ESPN,
    FIGHT_CENTER_URL,
    MMA_LOOKAHEAD_DAYS,
    MMA_LOOKBACK_DAYS,
    MMA_NIGHT_RUNNING_SECONDS,
    MMA_NIGHT_STARTED_SECONDS,
    MMA_ORGANISATIONS,
    MMA_PAST_NIGHTS,
    MMA_REFRESH_SECONDS,
    MMA_UPCOMING_NIGHTS,
    SOURCE_ERRORS,
    UNKNOWN_AGE_SECONDS,
    JsonDict,
    flag_url,
    strip_accents,
    to_utc_minutes,
)
from collectors.sports.football.seams import now_minutes, read_json

UNNUMBERED_BOUT_RANK = 99  # a bout without an ESPN match number goes after the numbered ones


@dataclass(slots=True)
class Fighter:
    """A fighter of a bout; `to_dict` writes the French wire keys of sport-agenda.json."""

    name: str
    short_name: str
    country: str
    flag: str | None
    is_french: bool
    record: str | None
    is_winner: bool

    def to_dict(self) -> JsonDict:
        """Serialize with the wire keys read by the front."""
        return {
            "nom": self.name,
            "court": self.short_name,
            "pays": self.country,
            "drapeau": self.flag,
            "francais": self.is_french,
            "bilan": self.record,
            "vainqueur": self.is_winner,
        }


@dataclass(slots=True)
class BoutResult:
    """How a finished bout ended."""

    method: str
    detail: str
    round_number: Any
    clock: Any

    def to_dict(self) -> JsonDict:
        """Serialize with the wire keys read by the front."""
        return {"methode": self.method, "detail": self.detail, "reprise": self.round_number, "temps": self.clock}


@dataclass(slots=True)
class Bout:
    """A retained bout of a night: why it is shown, who fights, how it ended."""

    start: str | None
    category: str
    number: Any
    card: str
    is_title_fight: bool
    is_main_event: bool
    fighters: list[Fighter]
    reasons: list[str] = field(default_factory=list)
    result: BoutResult | None = None

    def to_dict(self) -> JsonDict:
        """Serialize with the wire keys read by the front."""
        data = {
            "debut": self.start,
            "categorie": self.category,
            "numero": self.number,
            "carte": self.card,
            "titre": self.is_title_fight,
            "principal": self.is_main_event,
            "raisons": self.reasons,
            "combattants": [f.to_dict() for f in self.fighters],
        }
        if self.result:
            data["resultat"] = self.result.to_dict()
        return data


@dataclass(slots=True)
class FightNight:
    """An ESPN night (event of the scoreboard) of one organisation."""

    slug: str
    organisation: str
    event: JsonDict

    @property
    def is_finished(self) -> bool:
        """Whether ESPN reports the event as finished."""
        return ((self.event.get("status") or {}).get("type") or {}).get("state") == "post"


@dataclass(slots=True)
class MmaEvent:
    """A night with at least one retained bout."""

    organisation: str
    name: str
    start: str | None
    venue: str
    city: str
    country: str
    flag: str | None
    bouts: list[Bout]

    def to_dict(self) -> JsonDict:
        """Serialize with the wire keys read by the front."""
        return {
            "org": self.organisation,
            "nom": self.name,
            "debut": self.start,
            "lieu": self.venue,
            "ville": self.city,
            "pays": self.country,
            "drapeau": self.flag,
            "combats": [b.to_dict() for b in sorted(self.bouts, key=lambda b: b.number or UNNUMBERED_BOUT_RANK)],
        }


@dataclass(slots=True)
class MmaAgenda:
    """The `mma` section of sport-agenda.json: coming nights, past results, followed fighters, source failures."""

    read_at: str
    source: str
    followed: list[str]
    events: list[JsonDict]
    results: list[JsonDict]
    errors: list[str]

    def to_dict(self) -> JsonDict:
        """Serialize with the wire keys read by the front and by the TV guide (`suivis`)."""
        return {
            "releve_a": self.read_at,
            "source": self.source,
            "suivis": self.followed,
            "evenements": self.events,
            "resultats": self.results,
            "erreurs": self.errors,
        }


def parse_fighter(competitor: JsonDict) -> Fighter:
    """A competitor of a fight-center bout."""
    athlete = competitor.get("athlete") or {}
    country = (athlete.get("flag") or {}).get("alt") or athlete.get("country") or ""
    return Fighter(
        name=athlete.get("displayName") or athlete.get("fullName") or "",
        short_name=athlete.get("lastName") or (athlete.get("displayName") or "?").split()[-1],
        country=country,
        flag=(athlete.get("flag") or {}).get("href"),
        is_french=country == "France",
        record=competitor.get("displayRecord"),
        is_winner=bool(competitor.get("winner")),
    )


def bout_reasons(bout: Bout, numbered_event: bool, followed_keys: set[str]) -> list[str]:
    """Why a bout is worth showing: a title, the (co-)main event of a numbered UFC, a Frenchman, a followed fighter."""
    checks = (
        ("titre", bout.is_title_fight),
        ("principal", bout.is_main_event and numbered_event),
        ("co-principal", bout.number == 2 and numbered_event and bout.card == "main"),
        ("francais", any(f.is_french for f in bout.fighters)),
        ("suivi", any(strip_accents(f.name) in followed_keys for f in bout.fighters)),
    )
    return [reason for reason, applies in checks if applies]


def parse_bout(
    card: str, competition: JsonDict, event: JsonDict, *, numbered_event: bool, followed_keys: set[str]
) -> Bout | None:
    """A bout of a card, None when it is not a duel between two named fighters or is not worth showing."""
    note = (competition.get("note") or "").lower()
    competitors = sorted(competition.get("competitors") or [], key=lambda x: x.get("order") or 0)
    fighters = [parse_fighter(x) for x in competitors]
    if len(fighters) != 2 or not all(f.name for f in fighters):
        return None
    number = competition.get("matchNumber")
    bout = Bout(
        start=to_utc_minutes(competition.get("date")) or to_utc_minutes(event["date"]),
        category=(competition.get("type") or {}).get("text") or "",
        number=number,
        card=card,
        is_title_fight="title fight" in note,
        is_main_event=number == 1 or "main event" in note,
        fighters=fighters,
    )
    bout.reasons = bout_reasons(bout, numbered_event, followed_keys)
    if not bout.reasons:
        return None
    status = competition.get("status") or {}
    if (status.get("type") or {}).get("completed"):
        result = status.get("result") or {}
        bout.result = BoutResult(
            method=result.get("displayName") or "",
            detail=result.get("displayDescription") or result.get("description") or "",
            round_number=status.get("period"),
            clock=status.get("displayClock"),
        )
    return bout


def parse_fight_night(night: FightNight, fight_center: JsonDict, followed_keys: set[str]) -> MmaEvent | None:
    """A night and its card; None when no bout is retained (such a night does not appear)."""
    numbered = bool(re.match(r"UFC \d+", night.event.get("name") or ""))
    bouts = []
    for card, content in (fight_center.get("cards") or {}).items():
        for competition in (content or {}).get("competitions") or []:
            bout = parse_bout(card, competition, night.event, numbered_event=numbered, followed_keys=followed_keys)
            if bout:
                bouts.append(bout)
    if not bouts:
        return None
    venue = fight_center.get("venue") or {}
    address = venue.get("address") or {}
    return MmaEvent(
        organisation=night.organisation,
        name=night.event.get("name") or "",
        start=to_utc_minutes(night.event["date"]),
        venue=venue.get("fullName") or "",
        city=address.get("city") or "",
        country=address.get("country") or "",
        flag=flag_url(COUNTRY_FLAG_CODES.get(address.get("country"))),
        bouts=bouts,
    )


def previous_mma_is_fresh(previous: JsonDict, now: datetime.datetime) -> bool:
    """Whether the previous MMA reading can be kept: under 2 h old and no night running or about to start."""
    try:
        read_at = datetime.datetime.fromisoformat(previous.get("releve_a", "2000-01-01T00:00"))
        age = (seams.local_now() - read_at).total_seconds()
    except ValueError:
        age = UNKNOWN_AGE_SECONDS
    starts = [e["debut"] for e in (previous.get("evenements") or []) if e.get("debut")]
    night_running = any(
        -MMA_NIGHT_STARTED_SECONDS
        <= (now - datetime.datetime.fromisoformat(start.replace("Z", "+00:00"))).total_seconds()
        <= MMA_NIGHT_RUNNING_SECONDS
        for start in starts
    )
    return previous.get("evenements") is not None and age < MMA_REFRESH_SECONDS and not night_running


def followed_fighters() -> list[str]:
    """Default followed fighters plus the names of the config (foot.mma_suivis)."""
    extra = (seams.CONFIG.get("foot") or {}).get("mma_suivis", [])
    return DEFAULT_FOLLOWED_FIGHTERS + [n for n in extra if isinstance(n, str) and n.strip()]


def fetch_fight_nights(now: datetime.datetime, errors: list[str]) -> list[FightNight]:
    """Nights of every organisation from three weeks ago to two months ahead (one failing source is skipped)."""
    first = (now - datetime.timedelta(days=MMA_LOOKBACK_DAYS)).strftime("%Y%m%d")
    last = (now + datetime.timedelta(days=MMA_LOOKAHEAD_DAYS)).strftime("%Y%m%d")
    nights: list[FightNight] = []
    for slug, organisation in MMA_ORGANISATIONS:
        try:
            events = read_json(f"{ESPN}mma/{slug}/scoreboard?dates={first}-{last}").get("events", [])
            nights += [FightNight(slug, organisation, ev) for ev in events if ev.get("id") and ev.get("date")]
        except SOURCE_ERRORS as error:
            errors.append(f"MMA {organisation} : {error}")
    return nights


def pick_nights(nights: list[FightNight]) -> list[FightNight]:
    """The next nights (soonest first) then the last past ones (most recent first)."""
    upcoming = sorted((n for n in nights if not n.is_finished), key=lambda n: n.event["date"])
    past = sorted((n for n in nights if n.is_finished), key=lambda n: n.event["date"], reverse=True)
    return upcoming[:MMA_UPCOMING_NIGHTS] + past[:MMA_PAST_NIGHTS]


def mma_agenda(previous_agenda: JsonDict | None, now: datetime.datetime) -> JsonDict:
    """MMA: UFC and PFL nights.

    From ESPN, three weeks back to two months ahead, with their card (fight center: category, main event, title at
    stake, fighters and their country, result). A bout is kept for a Frenchman, a followed fighter, a title, or the
    main or co-main event of a numbered UFC; a night without a kept bout does not appear. Re-read every two hours,
    at every run during a night. "suivis": the followed list and the Frenchmen on the bill, which the TV guide
    (collecte-web.py) reads to keep the live broadcasts.
    """
    previous = (previous_agenda or {}).get("mma") or {}
    if previous_mma_is_fresh(previous, now):
        return previous
    followed = followed_fighters()
    followed_keys = {strip_accents(n) for n in followed}
    errors: list[str] = []
    events: list[JsonDict] = []
    results: list[JsonDict] = []
    french_names: set[str] = set()
    for night in pick_nights(fetch_fight_nights(now, errors)):
        try:
            fight_center = read_json(FIGHT_CENTER_URL.format(night.slug, night.event["id"]))
        except SOURCE_ERRORS as error:
            errors.append(f"MMA {night.event.get('name')} : {error}")
            continue
        event = parse_fight_night(night, fight_center, followed_keys)
        if event is None:
            continue
        french_names.update(f.name for bout in event.bouts for f in bout.fighters if f.is_french)
        (results if night.is_finished else events).append(event.to_dict())
    return MmaAgenda(
        read_at=now_minutes(),
        source="ESPN (UFC, PFL)",
        followed=sorted(set(followed) | french_names, key=strip_accents),
        events=events,
        results=results,
        errors=errors,
    ).to_dict()
