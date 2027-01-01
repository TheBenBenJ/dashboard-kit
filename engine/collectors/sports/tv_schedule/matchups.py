"""Whether two titles name the same match, whatever each channel calls its teams.

Pure comparisons, word by word: « Leeds » and « Leeds United » are one club, the two Manchester clubs are not, although
they share their longest word and often play at the same hour. A looser comparison (`_teams_match` of `model.py`) is
enough to find the date of a match, not to put two programmes on one row.
"""

from __future__ import annotations

import re

from collectors.sports.tv_schedule.model import ScoreboardMatch, ScoreboardTeam, _close_words, _english_name
from core.lfp import name_words

TEAMS_OF_A_MATCH = 2


def match_sides(title: str) -> list[str]:
    """The two teams of an `A / B` or `A - B` title; nothing for a competition, a tournament or a multiplex."""
    sides = [side.strip() for side in re.split(r"\s+[/\-–]\s+", title) if side.strip()]
    return sides if len(sides) == TEAMS_OF_A_MATCH and "multiplex" not in title.lower() else []


def _spellings(name: str) -> list[set[str]]:
    """The words that identify a team, as written, then as the scoreboards write it in English."""
    return [words for spelling in (name, _english_name(name)) if (words := set(name_words(spelling)))]


def _holds(longer: set[str], shorter: set[str]) -> bool:
    """Whether a name has every word of another one, in one form or another (« Toulouse », « Toulousain »)."""
    return all(word in longer or any(_close_words(word, other) for other in longer) for word in shorter)


def same_team(one: str, other: str) -> bool:
    """Whether two names can be those of one team: the shorter says nothing that the longer does not."""
    return any(
        _holds(first, second) or _holds(second, first) for first in _spellings(one) for second in _spellings(other)
    )


def same_match(one: str, other: str) -> bool:
    """Whether two titles name the same two teams, in either order."""
    first, second = match_sides(one), match_sides(other)
    return any(
        bool(first) and all(same_team(team, rival) for team, rival in zip(first, order))
        for order in (second, second[::-1])
        if order
    )


def _is_told(team: ScoreboardTeam, words: set[str]) -> bool:
    """Whether a text names a team, by its full name or its short one."""
    return any(bool(name) and name <= words for name in (set(name_words(spelling)) for spelling in team.names))


def teams_told(match: ScoreboardMatch, words: set[str]) -> int:
    """How many teams of a match a text names, from the words of the text."""
    return sum(_is_told(team, words) for team in match.teams)
