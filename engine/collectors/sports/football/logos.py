"""Directory of team logos and flags by sport (logos-equipes.json)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from collectors.sports.football import seams
from collectors.sports.football.model import (
    ESPN,
    FOOTBALL_LEAGUES,
    LFP_CHAMPIONSHIPS,
    LOGO_GROUPS,
    LOGOS_MAX_AGE_SECONDS,
    NATIONAL_TEAM_LEAGUES,
    RUGBY_LEAGUES,
    SOURCE_ERRORS,
    JsonDict,
)
from collectors.sports.football.seams import now_minutes, read_json, write_json
from core import lfp
from core.paths import store_path


@dataclass(slots=True)
class LogoRegistry:
    """Logos by group, keyed by team keys; a key shared by two teams is dropped at the end.

    Why: "Manchester" alone designates two clubs, so the short key of a name that another team already owns under a
    different identity is worthless and must not point to the wrong badge.
    """

    logos: dict[str, dict[str, str]] = field(default_factory=lambda: {g: {} for g in LOGO_GROUPS})
    owners: dict[str, dict[str, str]] = field(default_factory=lambda: {g: {} for g in LOGO_GROUPS})
    ambiguous: dict[str, set[str]] = field(default_factory=lambda: {g: set() for g in LOGO_GROUPS})

    def add(self, group: str, names: list[str | None], url: str | None) -> None:
        """File the logo under every key of every name (first logo of a key wins)."""
        known = [n for n in names if n]
        if not url or not known:
            return
        first_keys = lfp.team_keys(known[0])
        identity = first_keys[0] if first_keys else known[0].lower()
        for name in known:
            for position, key in enumerate(lfp.team_keys(name)):
                if key in self.logos[group]:
                    if position == 1 and self.owners[group].get(key) != identity:
                        self.ambiguous[group].add(key)
                    continue
                self.logos[group][key] = url
                self.owners[group][key] = identity

    def drop_ambiguous(self) -> None:
        """Remove every key claimed by two different teams."""
        for group, keys in self.ambiguous.items():
            for key in keys:
                self.logos[group].pop(key, None)


def espn_logo(team: JsonDict) -> str | None:
    """First logo of an ESPN team."""
    return ((team.get("logos") or [{}])[0]).get("href")


def espn_team_names(team: JsonDict) -> list[str | None]:
    """The four names under which ESPN knows a team."""
    return [team.get("displayName"), team.get("shortDisplayName"), team.get("name"), team.get("location")]


def espn_teams(sport: str, league: str) -> list[JsonDict]:
    """Teams of an ESPN league."""
    data = read_json(f"{ESPN}{sport}/{league}/teams")
    return [t["team"] for t in (data.get("sports") or [{}])[0].get("leagues", [{}])[0].get("teams", [])]


def collect_lfp_logos(registry: LogoRegistry, errors: list[str]) -> None:
    """Official LFP logos of Ligue 1 then Ligue 2, which take priority over ESPN's."""
    for championship in LFP_CHAMPIONSHIPS:
        try:
            standings = lfp.fetch_json(f"/championship-standings/{championship}/general")["standings"]
            for raw_club in standings.values():
                club = lfp.club_summary(raw_club)
                registry.add("football", [club["nom"]] + club["noms"], club["logo"])
        except SOURCE_ERRORS as error:
            errors.append(f"LFP {championship} : {error}")


def collect_espn_logos(registry: LogoRegistry, errors: list[str]) -> None:
    """ESPN logos of the big football championships and cups, the NBA and the rugby competitions."""
    sports = (
        ("football", "soccer", FOOTBALL_LEAGUES),
        ("basket", "basketball", ["nba"]),
        ("rugby", "rugby", RUGBY_LEAGUES),
    )
    for group, sport, leagues in sports:
        for league in leagues:
            try:
                for team in espn_teams(sport, league):
                    registry.add(group, espn_team_names(team), espn_logo(team))
            except SOURCE_ERRORS as error:
                errors.append(f"ESPN {league} : {error}")


def collect_national_flags(registry: LogoRegistry, errors: list[str], previous: JsonDict) -> None:
    """Flag of each national team under its English (ESPN) and French (lfp.NATIONAL_TEAMS_FR) names.

    Read by the builders for every sport. Only the whole name is used, never the longest word: "united" of United
    States would catch Leeds United. When ESPN is unreachable, last week's flags are kept.
    """
    flags = registry.logos["selections"]
    for league in NATIONAL_TEAM_LEAGUES:
        try:
            for team in espn_teams("soccer", league):
                url = espn_logo(team)
                for name in espn_team_names(team) + lfp.national_team_names(team.get("displayName")):
                    if url and lfp.team_keys(name):
                        flags.setdefault(lfp.team_keys(name)[0], url)
        except SOURCE_ERRORS as error:
            errors.append(f"ESPN {league} : {error}")
    if not flags:
        registry.logos["selections"] = previous.get("selections") or {}


def collect_fighter_flags(registry: LogoRegistry, errors: list[str]) -> None:
    """Flag of each fighter of the next UFC night (ESPN has no portraits)."""
    try:
        for event in read_json(ESPN + "mma/ufc/scoreboard").get("events", []):
            for competition in event.get("competitions", []):
                for competitor in competition.get("competitors", []):
                    athlete = competitor.get("athlete") or {}
                    names = [athlete.get("displayName"), athlete.get("fullName"), athlete.get("shortName")]
                    registry.add("mma", names, (athlete.get("flag") or {}).get("href"))
    except SOURCE_ERRORS as error:
        errors.append(f"ESPN UFC : {error}")


def logo_directory(force: bool = False) -> tuple[JsonDict, str]:
    """Logo directory, rebuilt at most weekly (at once when it has no national teams): (directory, 'gardé'|'refait')."""
    path = store_path("logos-equipes.json", ensure=True)
    try:
        previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError:
        previous = {}
    if (
        not force
        and previous.get("selections")
        and seams.epoch_seconds() - path.stat().st_mtime < LOGOS_MAX_AGE_SECONDS
    ):
        return previous, "gardé"
    registry = LogoRegistry()
    errors: list[str] = []
    collect_lfp_logos(registry, errors)
    collect_espn_logos(registry, errors)
    collect_national_flags(registry, errors, previous)
    collect_fighter_flags(registry, errors)
    registry.drop_ambiguous()
    directory = {
        "releve_a": now_minutes(),
        "source": "LFP (ligue1.com), ESPN",
        "erreurs": errors,
        **registry.logos,
    }
    write_json(path, directory)
    return directory, "refait"
