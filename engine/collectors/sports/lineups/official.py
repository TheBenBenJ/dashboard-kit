"""Schedule, rosters and official match sheets (ESPN and LFP) for the lineups collector."""

from __future__ import annotations

import datetime
import json
from typing import cast

from collectors.sports.lineups import seams
from collectors.sports.lineups.model import (
    CLUB_TEAM_ID,
    ESPN,
    ISO_DATE_CHARS,
    LFP_DEFAULT_POSITION,
    LFP_DEPTH_PER_POSITION,
    LFP_POSITION_DEPTH,
    MATCH_OVER_AFTER_HOURS,
    OPTA_FORMATION_LINES,
    OPTA_OUTFIELD_PLACES,
    OPTA_PLACE_ORDER,
    OPTA_UNKNOWN_PLACE,
    STARTING_ELEVEN,
    UNKNOWN_BENCH_POSITION,
    UNKNOWN_JERSEY_NUMBER,
    EspnSheet,
    Match,
    Player,
    ScheduledMatch,
)
from collectors.sports.lineups.text import display_name, espn_display_name, find_player, order_lineup
from core.paths import store_path

LFP_LEAGUES = ("fra.1", "fra.2")  # ESPN's names of the leagues whose sheets the LFP gives


def next_match() -> Match | None:
    """Return the club's next fixture from the ESPN schedule (kept until 4 h after kickoff), or None."""
    if not CLUB_TEAM_ID:
        return None
    d = json.loads(seams.http_get(f"{ESPN}/all/teams/{CLUB_TEAM_ID}/schedule?fixture=true"))
    for e in d.get("events", []):
        kickoff = datetime.datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone()
        if kickoff + datetime.timedelta(hours=MATCH_OVER_AFTER_HOURS) < seams.current_time():
            continue
        teams = {
            c["homeAway"]: {"id": c["team"]["id"], "nom": c["team"]["displayName"]}
            for c in e["competitions"][0]["competitors"]
        }
        return ScheduledMatch(
            id=e["id"],
            league=(e.get("league") or {}).get("slug", "all"),
            competition=(e.get("league") or {}).get("name", ""),
            kickoff=kickoff.isoformat(timespec="minutes"),
            home=teams.get("home"),
            away=teams.get("away"),
        ).to_dict()
    return None


def fetch_roster(league: str, team_data: str) -> list[Player]:
    """Return a team's ESPN roster as `{complet, famille, numero, poste}` players."""
    d = json.loads(seams.http_get(f"{ESPN}/{league}/teams/{team_data}/roster"))
    return [
        {
            "complet": a.get("displayName") or "",
            "famille": a.get("lastName") or (a.get("displayName") or "").split()[-1],
            "numero": a.get("jersey") or "",
            "poste": (a.get("position") or {}).get("abbreviation", ""),
        }
        for a in d.get("athletes", [])
        if a.get("displayName")
    ]


def espn_match_sheet(m: Match) -> dict | None:
    """Return both official elevens, or None until they are published (the sheet is empty before)."""
    d = json.loads(seams.http_get(f"{ESPN}/{m['ligue']}/summary?event={m['id']}"))
    sides = {}
    for r in d.get("rosters", []):
        starters = [p for p in r.get("roster", []) if p.get("starter")]
        if len(starters) != STARTING_ELEVEN:
            return None
        system, players = order_lineup(starters, r.get("formation"))
        sides[r.get("homeAway")] = {
            "systeme": system,
            "joueurs": players,
            "remplacants": [espn_display_name(p) for p in r["roster"] if not p.get("starter")],
        }
    if set(sides) != {"home", "away"}:
        return None
    return EspnSheet(
        link=f"https://www.espn.com/soccer/lineups/_/gameId/{m['id']}",
        read_at=seams.current_time().isoformat(timespec="minutes"),
        home=sides["home"],
        away=sides["away"],
    ).to_dict()


def lfp_match_id(m: Match) -> str | None:
    """Return the LFP id of an ESPN match (same day, same clubs) from `foot-l1.json` (football collector)."""
    path = store_path("foot-l1.json")
    if not path.exists():
        return None
    from core import lfp

    match_day = m["coup_envoi"][:ISO_DATE_CHARS]
    for x in json.loads(path.read_text(encoding="utf-8")).get("matchs", []):
        if (
            x.get("date") == match_day
            and lfp.is_same_team(m["domicile"]["nom"], x["domicile"])
            and lfp.is_same_team(m["exterieur"]["nom"], x["exterieur"])
        ):
            return x["id"]
    return None


def _lfp_player_label(player: dict, squad: list[Player]) -> str:
    """Format one LFP player with the roster family name when the roster knows him."""
    identity = player.get("playerIdentity") or {}
    name = f"{identity.get('firstName', '')} {identity.get('lastName', '')}".strip()
    known = find_player(name, squad) if squad else None
    return display_name(
        identity.get("jerseyNumber") or player.get("shirtNumber") or "",
        (known or {}).get("famille") or identity.get("lastName") or name,
    )


def _lfp_outfield_by_depth(starters: list[dict]) -> tuple[dict, list[dict]]:
    """Split the starters into the goalkeeper and the outfield players ordered defence to attack."""
    goalkeeper = next((p for p in starters if p.get("formationPlace") == 1 or p.get("position") == 1), starters[0])
    outfield = sorted(
        (p for p in starters if p is not goalkeeper),
        key=lambda p: (
            LFP_POSITION_DEPTH.get(
                cast("int", p.get("realUltraPosition")),
                p.get("position", LFP_DEFAULT_POSITION) * LFP_DEPTH_PER_POSITION,
            ),
            p.get("formationPlace", 0),
        ),
    )
    return goalkeeper, outfield


def _opta_formation_lines(outfield: list[dict], formation: str) -> list[list[dict]] | None:
    """Lay the outfield out by the meaning of each Opta place in this formation, or None when the table cannot."""
    lines = OPTA_FORMATION_LINES.get(formation)
    by_place = {p.get("formationPlace"): p for p in outfield}
    if lines is None or set(by_place) != OPTA_OUTFIELD_PLACES:
        return None
    return [[by_place[place] for place in line] for line in lines]


def _lfp_split_lines(outfield: list[dict], formation: str) -> list[list[dict]] | None:
    """Cut the outfield into the lines of the formation (`442` -> 4, 4, 2), or None if the counts differ.

    The Opta table of the formation decides first; the depth heuristic only covers a formation it does not know.
    """
    if len(outfield) == sum(int(digit) for digit in formation):
        laid_out = _opta_formation_lines(outfield, formation)
        if laid_out is not None:
            return laid_out
    lines, start = [], 0
    for size in [int(digit) for digit in formation]:
        line = outfield[start : start + size]
        lines.append(
            sorted(line, key=lambda p: OPTA_PLACE_ORDER.get(cast("int", p.get("formationPlace")), OPTA_UNKNOWN_PLACE))
        )
        start += size
    return lines if start == len(outfield) else None


def _lfp_bench(players: list[dict]) -> list[dict]:
    """Return the players without a formation place, by position then jersey number."""
    return sorted(
        (p for p in players if not p.get("formationPlace")),
        key=lambda p: (
            p.get("position") or UNKNOWN_BENCH_POSITION,
            (p.get("playerIdentity") or {}).get("jerseyNumber") or UNKNOWN_JERSEY_NUMBER,
        ),
    )


def _lfp_side_sheet(team: dict, squad: list[Player]) -> dict | None:
    """Return one side's `{systeme, joueurs, remplacants}`, or None while its lineup is unusable."""
    players = list((team.get("players") or {}).values())
    starters = [p for p in players if p.get("formationPlace")]
    formation = str(team.get("formation") or "")
    if len(starters) != STARTING_ELEVEN or not formation.isdigit():
        return None
    goalkeeper, outfield = _lfp_outfield_by_depth(starters)
    lines = _lfp_split_lines(outfield, formation)
    if lines is None:
        return None
    bench = _lfp_bench(players)
    return {
        "systeme": "-".join(formation),
        "joueurs": [_lfp_player_label(goalkeeper, squad)] + [_lfp_player_label(p, squad) for row in lines for p in row],
        "remplacants": [_lfp_player_label(p, squad) for p in bench],
    }


def lfp_match_sheet(m: Match, squads: dict[str, list[Player]] | None = None) -> dict | None:
    """Fetch both official lineups from LFP, ordering lines by announced formation and Opta places."""
    from core import lfp

    identifier = lfp_match_id(m)
    if not identifier:
        return None
    d = lfp.fetch_json(f"/championship-match/{identifier}")
    sides = {}
    for side, entry_key in (("domicile", "home"), ("exterieur", "away")):
        sheet = _lfp_side_sheet(d.get(entry_key) or {}, (squads or {}).get(m[side]["id"], []))
        if sheet is None:
            return None
        sides[side] = sheet
    referee = next((o.get("name") for o in d.get("officials") or [] if o.get("type") == 1), None)
    return {
        "source": "LFP (ligue1.com)",
        "lien": "https://www.ligue1.com/ligue1/calendrier-resultats",
        "releve_a": seams.current_time().isoformat(timespec="minutes"),
        "arbitre": referee,
        **sides,
    }


def match_sheet(m: Match, squads: dict[str, list[Player]] | None = None) -> dict | None:
    """The French leagues: LFP; other competitions (European cups): ESPN, for lack of a readable French source."""
    if m.get("ligue") in LFP_LEAGUES:
        return lfp_match_sheet(m, squads)
    return espn_match_sheet(m)
