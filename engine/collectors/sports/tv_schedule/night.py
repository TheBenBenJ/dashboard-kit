"""Every match of the night, whatever the competition, from the ESPN scoreboards.

The TV guide only lists the channels it knows; most night matches (NBA, NHL, American football, American and Asian
football) are on none of them. They are added from 22:00 to 08:00, with the channel when the guide has the match.
"""

from __future__ import annotations

import datetime
import json
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from collectors.shared.incident_log import report_incident
from collectors.sports.tv_schedule.grid import BroadcastGrid, LeagueMatchItem
from collectors.sports.tv_schedule.model import (
    FETCH_ERRORS,
    LIVE_WINDOW_AFTER,
    LIVE_WINDOW_BEFORE,
    UNKNOWN_TEAM,
    _parse_xmltv_instant,
    _teams_match,
)
from core.tv_evenings import is_night

NIGHT_FETCH_TIMEOUT_S = 6  # nine scoreboards a day: a dead ESPN must leave the step time to finish
NIGHT_FETCH_WORKERS = 4  # leagues read at the same time: one by one took half a minute
NO_CHANNEL_RANK = 999  # after every channel of the list at the same time
CANCELLED_STATUSES = frozenset({"STATUS_POSTPONED", "STATUS_CANCELED", "STATUS_ABANDONED"})


@dataclass(frozen=True, slots=True)
class NightLeague:
    """One ESPN scoreboard read for the night: its sport on the page, its label and the length of a match."""

    slug: str
    sport: str
    label: str
    minutes: int


NIGHT_LEAGUES = (
    NightLeague("soccer/all", "Football", "", 115),  # every football competition: each match names its own
    NightLeague("rugby/all", "Rugby", "", 110),
    NightLeague("basketball/nba", "Basket-ball", "NBA", 150),
    NightLeague("basketball/wnba", "Basket-ball", "WNBA", 135),
    NightLeague("basketball/mens-college-basketball", "Basket-ball", "NCAA", 135),
    NightLeague("hockey/nhl", "Hockey sur glace", "NHL", 165),
    NightLeague("football/nfl", "Football américain", "NFL", 200),
    NightLeague("football/college-football", "Football américain", "NCAA", 210),
    NightLeague("baseball/mlb", "Baseball", "MLB", 180),
)


# French wording of the ESPN competition notes; a name left out is shown as ESPN writes it.
COMPETITION_WORDS_FR = (
    (r"^Japanese (.+)", r"\1 (Japon)"),
    (r"^A-League Men", "A-League (Australie)"),
    (r"^A-League Women", "A-League féminine (Australie)"),
    (r"^Argentine Trofeo de Campeones", "Trophée des champions d'Argentine"),
    (r"^Argentine (.+)", r"\1 (Argentine)"),
    (r"^Brazilian (.+)", r"\1 (Brésil)"),
    (r"^Honduran (.+?)(?= ·|$)", r"\1 (Honduras)"),
    (r"^Guatemalan (.+?)(?= ·|$)", r"\1 (Guatemala)"),
    (r"^Salvadoran Primera", "Primera División (Salvador)"),
    (r"^Liga FPD", "Championnat du Costa Rica"),
    (r"^Copa Colombia", "Coupe de Colombie"),
    (r"Femenil", "féminine"),
    (r"Semifinals?", "demi-finale"),
    (r"Quarterfinals?", "quart de finale"),
    (r"Grand Final\b|\bFinals?\b", "finale"),
)


def competition_label(note: str) -> str:
    """The competition of a football or rugby match, from the note ESPN puts on it."""
    label = note.replace(", ", " · ")
    for pattern, french in COMPETITION_WORDS_FR:
        label = re.sub(pattern, french, label)
    return label


@dataclass(slots=True)
class NightMatch:
    """One match of the night, at its Paris kickoff."""

    league: NightLeague
    kickoff: datetime.datetime
    home: dict
    away: dict
    competition: str
    channels: list[str] = field(default_factory=list)

    def to_item(self) -> dict:
        """The grid entry of the match, with both crests."""
        names = [re.sub(r"\s+", " ", team.get("displayName") or "").strip() for team in (self.home, self.away)]
        return LeagueMatchItem(
            start=self.kickoff.strftime("%H:%M"),
            end=(self.kickoff + datetime.timedelta(minutes=self.league.minutes)).strftime("%H:%M"),
            channel=", ".join(self.channels),
            title=" / ".join(names),
            subtitle=self.competition,
            sport=self.league.sport,
            description="",
            featured=False,
            channel_rank=NO_CHANNEL_RANK,
            logos=[self.home.get("logo"), self.away.get("logo")],
            score=None,
        ).to_dict()


class NightMatches(BroadcastGrid):
    """Adds the matches of the night to the grid, and the guide's channels to them."""

    def _read_night_match(self, event: dict, league: NightLeague) -> NightMatch | None:
        """One scoreboard event as a night match, or None (daytime, cancelled, or without two known teams)."""
        kickoff = datetime.datetime.fromisoformat(event["date"].replace("Z", "+00:00")).astimezone(self.paris_tz)
        status = ((event.get("status") or {}).get("type") or {}).get("name")
        if not is_night(kickoff.strftime("%H:%M")) or status in CANCELLED_STATUSES:
            return None
        game = event["competitions"][0]
        sides = {side.get("homeAway"): side.get("team") or {} for side in game.get("competitors") or []}
        names = [(sides.get(side) or {}).get("displayName") for side in ("home", "away")]
        if not all(names) or UNKNOWN_TEAM in names:
            return None
        competition = league.label or competition_label(game.get("altGameNote") or "")
        return NightMatch(league, kickoff, sides["home"], sides["away"], competition)

    def _fetch_league_night(self, league: NightLeague, days: list[datetime.date]) -> dict[str, NightMatch]:
        """The night matches of one league, by event: the scoreboard refuses date ranges, so one request per day."""
        matches: dict[str, NightMatch] = {}
        for day in days:
            url = f"https://site.api.espn.com/apis/site/v2/sports/{league.slug}/scoreboard"
            raw = self.fetch_url(f"{url}?dates={day:%Y%m%d}&limit=500", timeout_s=NIGHT_FETCH_TIMEOUT_S)
            for event in json.loads(raw).get("events", []):
                match = self._read_night_match(event, league)
                if match:
                    matches[event.get("id") or match.to_item()["titre"]] = match
        return matches

    def _fetch_night_matches(self, days: list[datetime.date]) -> list[NightMatch]:
        """The night matches of every league; a league that fails is journaled and left out, the others carry on."""
        matches: list[NightMatch] = []
        with ThreadPoolExecutor(max_workers=NIGHT_FETCH_WORKERS) as pool:
            pending = [(league, pool.submit(self._fetch_league_night, league, days)) for league in NIGHT_LEAGUES]
            for league, fetched in pending:
                try:
                    matches.extend(fetched.result().values())
                except FETCH_ERRORS as error:
                    report_incident("tv", f"night matches ({league.slug})", error)
        return matches

    def _is_same_night_match(self, title: str, match: NightMatch) -> bool:
        """Whether a guide title names both teams of the match, in either order."""
        sides = [self._team_keys_from_guide(side) for side in re.split(r"\s+[/\-–]\s+", title.split("|")[-1])]
        if len(sides) != 2 or not all(sides):
            return False
        home, away = self._team_keys_from_espn(match.home), self._team_keys_from_espn(match.away)
        return (_teams_match(sides[0], home) and _teams_match(sides[1], away)) or (
            _teams_match(sides[0], away) and _teams_match(sides[1], home)
        )

    def _guide_row(self, days_grid: dict[str, list[dict]], match: NightMatch) -> dict | None:
        """The row the guide already gave a night match: its channel goes on air a little before the kick-off.

        That can be before the night, or before midnight and so on the day before.
        """
        kickoff = match.kickoff.replace(tzinfo=None)
        for day, items in days_grid.items():
            for item in items:
                start = datetime.datetime.fromisoformat(f"{day}T{item['heure']}")
                on_time = kickoff - LIVE_WINDOW_BEFORE <= start <= kickoff + LIVE_WINDOW_AFTER
                same_sport = item["sport"].startswith(match.league.sport.split("-")[0])
                if on_time and same_sport and self._is_same_night_match(item["titre"], match):
                    return item
        return None

    def _attach_night_channels(self, xml_root: ET.Element, matches: list[NightMatch]) -> None:
        """Give each match the followed channels whose programme names it around its kickoff."""
        for programme in xml_root.iter("programme"):
            channel = self.channel_names.get(programme.get("channel"))
            start = _parse_xmltv_instant(programme.get("start", "")) if channel else None
            if not channel or not start:
                continue
            for match in matches:
                on_time = match.kickoff - LIVE_WINDOW_BEFORE <= start <= match.kickoff + LIVE_WINDOW_AFTER
                if (
                    on_time
                    and channel not in match.channels
                    and self._is_same_night_match(programme.findtext("title") or "", match)
                ):
                    match.channels.append(channel)

    def _add_night_matches(self, xml_root: ET.Element, days_grid: dict[str, list[dict]]) -> None:
        """Add to the grid the night matches the guide did not already give, and the crests to those it did."""
        first, last = (datetime.date.fromisoformat(day) for day in (min(days_grid), max(days_grid)))
        # ESPN files a match under its American day: a 2 a.m. match in Paris is under the day before
        span = range(-1, (last - first).days + 1)
        matches = self._fetch_night_matches([first + datetime.timedelta(days=offset) for offset in span])
        matches = [match for match in matches if match.kickoff.date().isoformat() in days_grid]
        self._attach_night_channels(xml_root, matches)
        for match in matches:
            listed = self._guide_row(days_grid, match)
            if listed:
                listed.setdefault("logos", [match.home.get("logo"), match.away.get("logo")])
                listed.setdefault("score", None)
            else:
                days_grid[match.kickoff.date().isoformat()].append(match.to_item())
        for items in days_grid.values():
            items.sort(key=lambda item: (item["heure"], item["rang"]))
