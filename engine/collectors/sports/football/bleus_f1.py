"""The Bleus (ESPN) and the Formula 1 calendar, last race and standings (Jolpica)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from collectors.sports.football.model import (
    BLEUS_RESULT_LEAGUES,
    COUNTRY_FLAG_CODES,
    DEFAULT_RACE_TIME,
    ESPN,
    F1_SESSIONS,
    FRANCE_TEAM_ID,
    JOLPICA,
    LAST_RESULTS_SHOWN,
    NATIONALITY_FLAG_CODES,
    PODIUM_SIZE,
    SOURCE_ERRORS,
    JsonDict,
    flag_url,
)
from collectors.sports.football.seams import read_json


@dataclass(slots=True)
class EspnMatch:
    """A match of the Bleus' ESPN schedule."""

    start: str | None
    home: str
    away: str
    competition: str
    venue: str
    city: str
    finished: bool
    score: list[Any]
    logos: list[str | None]

    def to_dict(self) -> JsonDict:
        """Serialize with the wire keys read by the front."""
        return {
            "debut": self.start,
            "domicile": self.home,
            "exterieur": self.away,
            "competition": self.competition,
            "lieu": self.venue,
            "ville": self.city,
            "termine": self.finished,
            "score": self.score,
            "logos": self.logos,
        }


@dataclass(slots=True)
class F1Driver:
    """A driver of Jolpica (result or standing): name, flag of his nationality, team."""

    name: str
    short_name: str
    flag: str | None
    is_french: bool
    team: str

    def to_dict(self) -> JsonDict:
        """Serialize with the wire keys read by the front."""
        return {
            "nom": self.name,
            "court": self.short_name,
            "drapeau": self.flag,
            "francais": self.is_french,
            "ecurie": self.team,
        }


@dataclass(slots=True)
class F1Race:
    """A Grand Prix of the calendar, or the last one (with `podium`) when `sessions` is None."""

    start: str
    name: str | None
    circuit: str | None
    city: str | None
    country: str | None
    round_number: int
    flag: str | None
    sessions: list[JsonDict]

    def calendar_dict(self) -> JsonDict:
        """Serialize the calendar entry with its wire keys."""
        return {
            "debut": self.start,
            "nom": self.name,
            "circuit": self.circuit,
            "ville": self.city,
            "pays": self.country,
            "manche": self.round_number,
            "drapeau": self.flag,
            "seances": self.sessions,
        }

    def last_race_dict(self, podium: list[F1Driver]) -> JsonDict:
        """Serialize the last race with its podium and wire keys."""
        return {
            "debut": self.start,
            "nom": self.name,
            "ville": self.city,
            "pays": self.country,
            "manche": self.round_number,
            "drapeau": self.flag,
            "podium": [d.name for d in podium],
            "resultats": [d.to_dict() for d in podium],
        }


@dataclass(slots=True)
class F1Session:
    """A session of a race weekend (practice, qualifying, race), start in UTC."""

    name: str
    start: str

    def to_dict(self) -> JsonDict:
        """Serialize with the wire keys read by the front."""
        return {"nom": self.name, "debut": self.start}


@dataclass(slots=True)
class F1Standing:
    """A driver's line of the championship: the driver's fields, then rank, points and wins."""

    driver: F1Driver
    rank: int | None
    points: float
    wins: int

    def to_dict(self) -> JsonDict:
        """Serialize as the driver's wire keys followed by `rang`, `points` and `victoires`."""
        wire = self.driver.to_dict()
        wire["rang"] = self.rank
        wire["points"] = self.points
        wire["victoires"] = self.wins
        return wire


@dataclass(slots=True)
class F1Standings:
    """The drivers' standings after a round."""

    round_number: int
    drivers: list[F1Standing]

    def to_dict(self) -> JsonDict:
        """Serialize with the wire keys read by the front."""
        return {"manche": self.round_number, "pilotes": [driver.to_dict() for driver in self.drivers]}


def parse_f1_driver(entry: JsonDict, key: str = "Driver") -> F1Driver:
    """A driver of a Jolpica result or standing: name, family name, flag of his nationality and team."""
    driver = entry.get(key) or {}
    teams = [entry["Constructor"]] if entry.get("Constructor") else entry.get("Constructors") or []
    return F1Driver(
        name=f"{driver.get('givenName', '')} {driver.get('familyName', '')}".strip(),
        short_name=driver.get("familyName") or "",
        flag=flag_url(NATIONALITY_FLAG_CODES.get(driver.get("nationality"))),
        is_french=driver.get("nationality") == "French",
        team=(teams[0] if teams else {}).get("name") or "",
    )


def parse_espn_match(event: JsonDict) -> EspnMatch:
    """A match of an ESPN schedule, home team first."""
    competition = (event.get("competitions") or [{}])[0]
    teams = sorted(competition.get("competitors", []), key=lambda x: x.get("homeAway") != "home")
    venue = competition.get("venue") or {}
    scores = [
        ((x.get("score") or {}).get("displayValue") if isinstance(x.get("score"), dict) else x.get("score"))
        for x in teams
    ]
    return EspnMatch(
        start=event.get("date"),
        home=teams[0]["team"]["displayName"] if teams else "",
        away=teams[1]["team"]["displayName"] if len(teams) > 1 else "",
        competition=(event.get("league") or {}).get("name") or ((event.get("seasonType") or {}).get("name")) or "",
        venue=venue.get("fullName") or "",
        city=(venue.get("address") or {}).get("city") or "",
        finished=((competition.get("status") or {}).get("type") or {}).get("completed", False),
        score=scores,
        logos=[(x["team"].get("logos") or [{}])[0].get("href") for x in teams],
    )


def fetch_bleus_upcoming() -> list[JsonDict]:
    """Next matches of the Bleus, all competitions."""
    url = f"{ESPN}soccer/all/teams/{FRANCE_TEAM_ID}/schedule?fixture=true"
    return [parse_espn_match(e).to_dict() for e in read_json(url).get("events", [])]


def fetch_bleus_results() -> list[JsonDict]:
    """Last finished matches of the Bleus, newest first, one per kick-off.

    A competition that has no schedule for the team answers with an error: it is skipped without a trace (most of
    them do at any time), only the competitions that answer count.
    """
    matches: list[EspnMatch] = []
    for league in BLEUS_RESULT_LEAGUES:
        try:
            events = read_json(f"{ESPN}soccer/{league}/teams/{FRANCE_TEAM_ID}/schedule").get("events", [])
            matches += [parse_espn_match(e) for e in events]
        except SOURCE_ERRORS:
            continue
    seen: set[str | None] = set()
    results = []
    for match in sorted(matches, key=lambda m: m.start or "", reverse=True):
        if not match.finished or match.start in seen:
            continue
        seen.add(match.start)
        results.append(match.to_dict())
    return results[:LAST_RESULTS_SHOWN]


def f1_race_of(race: JsonDict) -> F1Race:
    """Header of a Jolpica race (date, circuit, country flag), shared by the calendar and the last result."""
    location = race["Circuit"]["Location"]
    return F1Race(
        start=f"{race['date']}T{(race.get('time') or DEFAULT_RACE_TIME)}",
        name=race.get("raceName"),
        circuit=race["Circuit"].get("circuitName"),
        city=location.get("locality"),
        country=location.get("country"),
        round_number=int(race.get("round") or 0),
        flag=flag_url(COUNTRY_FLAG_CODES.get(location.get("country"))),
        sessions=[],
    )


def f1_sessions(race: JsonDict) -> list[JsonDict]:
    """Sessions of a race weekend (UTC), in chronological order."""
    sessions = [
        F1Session(name=label, start=f"{race[key]['date']}T{race[key]['time']}").to_dict()
        for key, label in F1_SESSIONS
        if (race.get(key) or {}).get("date") and (race.get(key) or {}).get("time")
    ]
    return sorted(sessions, key=lambda s: s["debut"])


def fetch_f1_calendar() -> list[JsonDict]:
    """The season's calendar with the time of each session (UTC) and the flag of the circuit's country."""
    races = read_json(f"{JOLPICA}current.json")["MRData"]["RaceTable"]["Races"]
    calendar = []
    for race in races:
        entry = f1_race_of(race)
        entry.sessions = f1_sessions(race)
        calendar.append(entry.calendar_dict())
    return calendar


def fetch_f1_last_race() -> JsonDict:
    """The last Grand Prix: its podium, with driver, flag and team."""
    race = read_json(f"{JOLPICA}current/last/results.json")["MRData"]["RaceTable"]["Races"][0]
    podium = [parse_f1_driver(x) for x in race.get("Results", [])[:PODIUM_SIZE]]
    return f1_race_of(race).last_race_dict(podium)


def fetch_f1_standings() -> JsonDict:
    """The drivers' standings after the last race run."""
    standings_lists = read_json(f"{JOLPICA}current/driverStandings.json")["MRData"]["StandingsTable"]["StandingsLists"]
    standing = (standings_lists or [{}])[0]
    return F1Standings(
        round_number=int(standing.get("round") or 0),
        drivers=[
            F1Standing(
                driver=parse_f1_driver(x),
                rank=int(x["position"]) if str(x.get("position", "")).isdigit() else None,
                points=float(x.get("points") or 0),
                wins=int(x.get("wins") or 0),
            )
            for x in standing.get("DriverStandings", [])
        ],
    ).to_dict()
