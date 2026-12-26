#!/usr/bin/env python3
"""Football and team logos, without any AI."""

from __future__ import annotations

import datetime
import json
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ISO_MONTH_START, ISO_MONTH_END, ISO_DAY_START, ISO_DAY_END = 5, 7, 8, 10
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors.shared.incident_log import report_incident
from collectors.sports.football import seams
from collectors.sports.football.bleus_f1 import (
    fetch_bleus_results,
    fetch_bleus_upcoming,
    fetch_f1_calendar,
    fetch_f1_last_race,
    fetch_f1_standings,
)
from collectors.sports.football.logos import logo_directory
from collectors.sports.football.mma import mma_agenda
from collectors.sports.football.model import (
    FAILURE_ERROR_MAX_CHARS,
    LOGO_GROUPS,
    MATCH_LIVE_GRACE,
    SOURCE_ERRORS,
    STANDINGS_ERROR_MAX_CHARS,
    JsonDict,
)
from collectors.sports.football.seams import now_minutes, write_json, write_line
from core import clubs, lfp
from core.paths import store_path


def read_previous_agenda() -> JsonDict:
    """The sport agenda of the previous run ({} when missing or unreadable)."""
    try:
        return json.loads(store_path("sport-agenda.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def sport_agenda() -> JsonDict:
    """Bleus (ESPN, team 478), Formula 1 (Jolpica) and MMA (ESPN): nothing written by hand, all dated in UTC."""
    previous = read_previous_agenda()
    out: JsonDict = {"bleus": {"a_venir": [], "derniers": []}, "f1": {"courses": [], "dernier": None}}
    errors: list[str] = []
    try:
        out["bleus"]["a_venir"] = fetch_bleus_upcoming()
    except SOURCE_ERRORS as error:
        errors.append(f"Bleus à venir : {error}")
    out["bleus"]["derniers"] = fetch_bleus_results()
    try:
        out["f1"]["courses"] = fetch_f1_calendar()
    except SOURCE_ERRORS as error:
        errors.append(f"F1 calendrier : {error}")
    try:
        out["f1"]["dernier"] = fetch_f1_last_race()
    except SOURCE_ERRORS as error:
        errors.append(f"F1 résultat : {error}")
    try:
        out["f1"]["classement"] = fetch_f1_standings()
    except SOURCE_ERRORS as error:
        errors.append(f"F1 classement : {error}")
    try:
        out["mma"] = mma_agenda(previous, seams.utc_now())
    except SOURCE_ERRORS as error:
        errors.append(f"MMA : {error}")
        if previous.get("mma"):
            out["mma"] = previous["mma"]
    out.update(
        {
            "releve_a": now_minutes(),
            "source": "ESPN (Bleus, MMA), Jolpica / Ergast (F1)",
            "erreurs": errors,
        }
    )
    write_json(store_path("sport-agenda.json", ensure=True), out)
    return out


@dataclass(slots=True)
class FollowedTeam:
    """Next and last Ligue 1 match of a followed team (LFP matches as the builders read them)."""

    next_match: JsonDict | None
    last_match: JsonDict | None

    def to_dict(self) -> JsonDict:
        """Serialize with the wire keys read by the front."""
        return {"prochain": self.next_match, "dernier": self.last_match}


def followed_teams(matches: list[JsonDict], now: datetime.datetime) -> dict[str, FollowedTeam]:
    """Next and last match of each followed team among the matches around the current game week."""
    followed = {}
    for team in clubs.followed_teams(seams.CONFIG):
        own = [m for m in matches if lfp.is_same_team(team, m["domicile"]) or lfp.is_same_team(team, m["exterieur"])]
        upcoming = next(
            (m for m in own if m["etat"] != "fullTime" and lfp.parse_instant(m["debut"]) > now - MATCH_LIVE_GRACE),
            None,
        )
        last = next((m for m in reversed(own) if m["etat"] == "fullTime"), None)
        followed[team] = FollowedTeam(upcoming, last)
    return followed


def club_calendar() -> tuple[int, list[JsonDict], int]:
    """The league the chosen club plays in, its matches around today, and its game week: Ligue 1 unless it is not there."""
    club = clubs.chosen_club(seams.CONFIG)
    first, week = lfp.matches_around(before=1, after=1)
    if not club.town or _plays_in(first, club.town):
        return lfp.LIGUE_1, first, week
    second, second_week = lfp.matches_around(before=1, after=1, championship=lfp.LIGUE_2)
    return (lfp.LIGUE_2, second, second_week) if _plays_in(second, club.town) else (lfp.LIGUE_1, first, week)


def _plays_in(matches: list[JsonDict], team: str) -> bool:
    return any(lfp.is_same_team(team, match[side]) for match in matches for side in ("domicile", "exterieur"))


def add_standings(output: JsonDict, current_week: int, championship: int = lfp.LIGUE_1) -> None:
    """Table and number of game weeks; a failure keeps the previous run's, dated, rather than removing the box."""
    try:
        output["classement"] = lfp.standings(current_week, championship=championship)
        output["journees"] = len(lfp.game_weeks(championship))
    except SOURCE_ERRORS as error:
        try:
            previous = json.loads(store_path("foot-l1.json").read_text(encoding="utf-8"))
            if lfp.league_name(previous) == lfp.league_name(output):
                output.update({k: previous[k] for k in ("classement", "journees") if k in previous})
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as read_error:
            report_incident("foot", "previous standings (foot-l1.json)", read_error)
        write_line(f"foot : classement indisponible ({type(error).__name__} {str(error)[:STANDINGS_ERROR_MAX_CHARS]})")


def sport_agenda_summary() -> str:
    """Refresh the sport agenda and describe it for the summary line (the failure text when it fails)."""
    try:
        agenda = sport_agenda()
        today = seams.today().isoformat()
        upcoming_races = len([c for c in agenda["f1"]["courses"] if c["debut"] >= today])
        return (
            f" ; Bleus {len(agenda['bleus']['a_venir'])} à venir, F1 {upcoming_races} GP à venir"
            + f", MMA {len((agenda.get('mma') or {}).get('evenements') or [])} soirées à venir"
        )
    except SOURCE_ERRORS as error:
        return f" ; agenda sportif : échec {error}"


def upcoming_match_lines(followed: dict[str, FollowedTeam]) -> list[str]:
    """One 'Home - Away le dd/mm à hh:mm (channels)' text per followed team that has a next match."""
    lines = []
    for team in followed.values():
        match = team.next_match
        if match:
            channels = ", ".join(match["chaines"]) or "chaîne ?"
            day = match["date"][ISO_DAY_START:ISO_DAY_END]
            month = match["date"][ISO_MONTH_START:ISO_MONTH_END]
            lines.append(
                f"{match['domicile']['court']} - {match['exterieur']['court']} "
                f"le {day}/{month} à {match['heure']} ({channels})"
            )
    return lines


def main() -> int:
    """Refresh the three files and print the summary line (exit code 0; a failure of the LFP calendar propagates)."""
    agenda_summary = sport_agenda_summary()
    championship, matches, current_week = club_calendar()
    followed = followed_teams(matches, seams.utc_now())
    output: JsonDict = {
        "releve_a": now_minutes(),
        "source": "Calendrier officiel de la LFP (ligue1.com)",
        "journee": current_week,
        "matchs": matches,
        "suivies": {team: state.to_dict() for team, state in followed.items()},
    }
    if championship != lfp.LIGUE_1:
        output["ligue"] = lfp.LEAGUE_NAMES[championship]
    add_standings(output, current_week, championship)
    write_json(store_path("foot-l1.json", ensure=True), output)
    directory, logo_state = logo_directory(force="--logos" in sys.argv)
    lines = upcoming_match_lines(followed)
    write_line(
        f"foot : journée {current_week}, {len(matches)} matchs LFP ; "
        + ("; ".join(lines) or "aucun match à venir des équipes suivies")
        + agenda_summary
        + f" ; logos {logo_state} : "
        + ", ".join(f"{group} {len(directory.get(group, {}))}" for group in LOGO_GROUPS)
        + (f" ; erreurs : {len(directory.get('erreurs', []))}" if directory.get("erreurs") else "")
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SOURCE_ERRORS as error:
        write_line(f"foot : échec {type(error).__name__} {str(error)[:FAILURE_ERROR_MAX_CHARS]}")
        sys.exit(1)
