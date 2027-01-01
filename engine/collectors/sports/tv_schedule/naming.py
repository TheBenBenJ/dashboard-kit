"""The teams of a programme that the guide titles by its competition alone (« Football : Premier League »).

The same day, the guide can name the match on one channel and not on another: the page then showed it twice, and took
every later match of the competition for a repeat of the first. The match comes from the official scoreboard, never
from a guess: when nothing tells which one is on, the programme keeps the name of its competition.
"""

from __future__ import annotations

import datetime
import re
import xml.etree.ElementTree as ET

from collectors.sports.tv_schedule.calendars import ReferenceCalendars
from collectors.sports.tv_schedule.matchups import TEAMS_OF_A_MATCH, match_sides, same_match, teams_told
from collectors.sports.tv_schedule.model import (
    ENGLISH_TEAM_NAMES,
    SIMULCAST_WINDOW,
    EspnLeagueRule,
    ParsedProgram,
    ScoreboardMatch,
    _fold,
    _parse_xmltv_instant,
)
from core.lfp import name_words

SPORT_AND_COMPETITION_RE = re.compile(r"^([^:|]{2,30}?)\s*:\s*[^:|/]+$")
# One text for every match of a competition: the famous teams it quotes are not those on air.
STOCK_DESCRIPTION_RE = re.compile(r"^(?:re)?(?:transmission|diffusion) d['’]une? ", re.IGNORECASE)
NATIONS_IN_ENGLISH = frozenset(ENGLISH_TEAM_NAMES.values())


def is_match_without_teams(programme: ET.Element, parsed: ParsedProgram) -> bool:
    """Whether the guide titles a match by its competition: « Rugby : Top 14 ».

    A talk show about a competition (« L'odyssée du Top 14 », « NBA Extra ») never has its sport in front.
    """
    titled = SPORT_AND_COMPETITION_RE.match(programme.findtext("title") or "")
    return titled is not None and titled.group(1).lower() == parsed.sport.lower() and not match_sides(parsed.title)


def _with_competition(parsed: ParsedProgram) -> str:
    """The subtitle once the match takes the title: the competition, then what the guide said beside it."""
    if parsed.title.lower() in parsed.subtitle.lower():
        return parsed.subtitle
    return " · ".join(text for text in (parsed.title, parsed.subtitle) if text)


class MatchNaming(ReferenceCalendars):
    """Finds the match of a programme that only says its competition."""

    def _with_its_teams(self, programme: ET.Element, parsed: ParsedProgram, desc: str) -> ParsedProgram:
        """The programme titled by its match, its competition as subtitle; unchanged when its match is not known."""
        start = _parse_xmltv_instant(programme.get("start", ""))
        label = f"{parsed.subtitle} {parsed.title}".lower()
        several = "multiplex" in label or "multiplex" in desc.lower()
        nameless = is_match_without_teams(programme, parsed) and not several
        rule = self._scoreboard_rule(parsed.sport, label) if nameless else None
        match = self._match_on_air(rule, start, desc) if rule and start else None
        title = self._title_of(match, parsed.sport) if match else None
        return ParsedProgram(parsed.sport, title, _with_competition(parsed)) if title else parsed

    def _match_on_air(self, rule: EspnLeagueRule, start: datetime.datetime, desc: str) -> ScoreboardMatch | None:
        """The match that starts with the programme, None when nothing tells which one.

        Several start together: the one whose two teams the description names. A single one: that one, unless the
        description names other teams of the competition and none of its own (the channel shows another match again).
        """
        matches = [match for day in self._scoreboard_days(rule, start).values() for match in day or []]
        words = set() if STOCK_DESCRIPTION_RE.match(desc) else set(name_words(desc))
        on_air: list[ScoreboardMatch] = []
        for match in matches:  # a scoreboard can list one match twice, under two names of a team
            known = any(same_match(match.title, other.title) for other in on_air)
            if abs(match.kickoff - start) <= SIMULCAST_WINDOW and not known:
                on_air.append(match)
        told = [match for match in on_air if teams_told(match, words) == TEAMS_OF_A_MATCH]
        if len(told) == 1:
            return told[0]
        if len(on_air) != 1 or not rule.full_coverage:
            return None
        about_another = not teams_told(on_air[0], words) and any(teams_told(match, words) for match in matches)
        return None if about_another else on_air[0]

    def _title_of(self, match: ScoreboardMatch, sport: str) -> str | None:
        """The match as another channel writes it at that hour, else with the club names of the scoreboard.

        A national team has its French name or none: the scoreboard writes it in English.
        """
        for named in self.named_matches:
            if named.sport == sport and abs(named.start - match.kickoff) <= SIMULCAST_WINDOW:
                if same_match(named.title, match.title):
                    return named.title
        sides = match_sides(match.title)
        return match.title if sides and not any(_fold(team) in NATIONS_IN_ENGLISH for team in sides) else None
