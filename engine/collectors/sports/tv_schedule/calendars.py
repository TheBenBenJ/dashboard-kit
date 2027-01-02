"""Official sports calendars (MMA, Ligue 1, F1, tennis, judo) and the ESPN scoreboard lookups."""

from __future__ import annotations

import datetime
import json
import re
import urllib.parse

from collectors.shared.incident_log import report_incident
from collectors.sports.tv_schedule.model import (
    CACHE_ERRORS,
    DEFAULT_DISPLAY_DAYS,
    ESPN_LEAGUES,
    ESPN_LOOKAHEAD_DAYS,
    ESPN_LOOKBACK_DAYS,
    FETCH_ERRORS,
    FETCH_TIMEOUT_S,
    FOLLOWED_NAME_MIN_CHARS,
    FOLLOWED_SURNAME_MIN_CHARS,
    SHORT_FETCH_TIMEOUT_S,
    UNKNOWN_TEAM,
    EspnLeagueRule,
    ScoreboardMatch,
    ScoreboardTeam,
    _english_name,
    _extract_followed_names,
    _fold,
)
from collectors.sports.tv_schedule.parsing import ProgramParsing
from core.paths import store_path


def _known_names(team: dict) -> tuple[str, ...]:
    """The full name then the short one of a scoreboard team; nothing for a team that is not known yet."""
    names = (team.get("displayName"), team.get("shortDisplayName"))
    return tuple(name for name in names if name and name != UNKNOWN_TEAM)


class ReferenceCalendars(ProgramParsing):
    """Loads the reference calendars and fetches ESPN events used to confirm a broadcast is live."""

    def _load_reference_calendars(self) -> None:
        self._load_mma_calendars()
        self._load_ligue1_schedule()
        self._load_f1_sessions()
        self._load_tennis_tournaments()
        self._load_judo_competitions()

    def _load_mma_calendars(self) -> None:
        try:
            agenda = (
                json.loads(store_path("sport-agenda.json", root=self.root).read_text(encoding="utf-8")).get("mma") or {}
            )
            self.mma_agenda = [
                n.strip().lower() for n in _extract_followed_names(agenda) if len(n.strip()) >= FOLLOWED_NAME_MIN_CHARS
            ]
        except CACHE_ERRORS:
            self.mma_agenda = []
        self.mma_followed = (
            [n.lower() for n in self.cfg.get("mma_francais", [])]
            + self.mma_agenda
            + [
                n.split()[-1]
                for n in self.mma_agenda
                if len(n.split()) > 1 and len(n.split()[-1]) >= FOLLOWED_SURNAME_MIN_CHARS
            ]
        )

        for league in ("ufc", "pfl"):
            try:
                cal = (
                    json.loads(
                        self.fetch_url(
                            f"https://site.api.espn.com/apis/site/v2/sports/mma/{league}/scoreboard",
                            timeout_s=FETCH_TIMEOUT_S,
                        )
                    ).get("leagues")
                    or [{}]
                )[0].get("calendar", [])
                self.mma_calendars[league] = [
                    (
                        datetime.datetime.fromisoformat(x["startDate"].replace("Z", "+00:00")),
                        # A null endDate raises AttributeError, which FETCH_ERRORS below turns into an empty calendar.
                        datetime.datetime.fromisoformat(
                            x.get("endDate", x["startDate"]).replace("Z", "+00:00")  # type: ignore[union-attr]
                        ),
                        x.get("label", ""),
                    )
                    for x in cal
                    if isinstance(x, dict) and x.get("startDate")
                ]
            except FETCH_ERRORS:
                self.mma_calendars[league] = []

    def _load_ligue1_schedule(self) -> None:
        try:
            self.lfp_matches = self.lfp.matches_around(before=1, after=1)[0]
            for m in self.lfp_matches:
                self.l1_schedule.append(
                    (
                        self.lfp.parse_instant(m["debut"]),
                        {c for n in m["domicile"]["noms"] for c in self.lfp.team_keys(n)},
                        {c for n in m["exterieur"]["noms"] for c in self.lfp.team_keys(n)},
                    )
                )
        except FETCH_ERRORS:
            for i in range(-1, self.cfg.get("jours", DEFAULT_DISPLAY_DAYS) + 1):
                try:
                    d = (self.today + datetime.timedelta(days=i)).strftime("%Y%m%d")
                    events = json.loads(
                        self.fetch_url(
                            f"https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/scoreboard?dates={d}",
                            timeout_s=SHORT_FETCH_TIMEOUT_S,
                        )
                    ).get("events", [])
                    for ev in events:
                        teams = [
                            set(self.lfp.team_keys(x["team"]["displayName"]))
                            for x in sorted(
                                ev["competitions"][0]["competitors"], key=lambda x: x.get("homeAway") != "home"
                            )
                        ]
                        self.l1_schedule.append(
                            (datetime.datetime.fromisoformat(ev["date"].replace("Z", "+00:00")), teams[0], teams[1])
                        )
                except FETCH_ERRORS as error:
                    report_incident("tv", "Ligue 1 schedule", error)

    def _load_f1_sessions(self) -> None:
        session_map = (
            ("Qualifying", "qualifications"),
            ("Sprint", "sprint"),
            ("SprintQualifying", "sprint qualifications"),
            ("SprintShootout", "sprint qualifications"),
            ("FirstPractice", "essais libres 1"),
            ("SecondPractice", "essais libres 2"),
            ("ThirdPractice", "essais libres 3"),
        )
        try:
            races = json.loads(
                self.fetch_url("https://api.jolpi.ca/ergast/f1/current.json", timeout_s=SHORT_FETCH_TIMEOUT_S)
            )["MRData"]["RaceTable"]["Races"]
            for race in races:
                for key, label in session_map:
                    entry = race.get(key) or {}
                    if entry.get("date") and entry.get("time"):
                        self.f1_sessions.append(
                            (
                                label,
                                datetime.datetime.fromisoformat(
                                    f"{entry['date']}T{entry['time']}".replace("Z", "+00:00")
                                ),
                            )
                        )
                if race.get("date") and race.get("time"):
                    self.f1_sessions.append(
                        (
                            "course",
                            datetime.datetime.fromisoformat(f"{race['date']}T{race['time']}".replace("Z", "+00:00")),
                        )
                    )
        except FETCH_ERRORS as error:
            report_incident("tv", "F1 sessions", error)

    def _load_tennis_tournaments(self) -> None:
        for circuit in ("atp", "wta"):
            try:
                events = json.loads(
                    self.fetch_url(
                        f"https://site.api.espn.com/apis/site/v2/sports/tennis/{circuit}/scoreboard",
                        timeout_s=SHORT_FETCH_TIMEOUT_S,
                    )
                ).get("events", [])
                self.tennis_tournaments[circuit] = [
                    _fold((e.get("name") or "") + " " + ((e.get("venue") or {}).get("displayName") or ""))
                    for e in events
                ]
            except FETCH_ERRORS as error:
                report_incident("tv", "tennis tournaments", error)

    def _load_judo_competitions(self) -> None:
        if "judo" not in self.sports:
            return
        years = sorted(
            {
                self.today.year,
                (self.today + datetime.timedelta(days=self.cfg.get("jours", DEFAULT_DISPLAY_DAYS) + 1)).year,
            }
        )
        for year in years:
            try:
                url = "https://data.ijf.org/api/get_json?" + urllib.parse.urlencode(
                    {"params[action]": "competition.get_list", "params[year]": year}
                )
                for comp in json.loads(self.fetch_url(url, timeout_s=FETCH_TIMEOUT_S)):
                    if isinstance(comp, dict) and comp.get("city") and comp.get("date_from") and comp.get("date_to"):
                        self.judo_competitions.append(
                            (
                                _fold(comp["city"]),
                                comp["date_from"].replace("/", "-"),
                                comp["date_to"].replace("/", "-"),
                            )
                        )
            except FETCH_ERRORS as error:
                report_incident("tv", "judo competitions", error)

    def _team_keys_from_espn(self, team: dict) -> set[str]:
        out: set[str] = set()
        for name in (team.get("displayName"), team.get("shortDisplayName"), team.get("name"), team.get("location")):
            out |= set(self.lfp.team_keys(name or ""))
        return out

    def _team_keys_from_guide(self, name: str) -> set[str]:
        return set(self.lfp.team_keys(name)) | set(self.lfp.team_keys(_english_name(name)))

    def _scoreboard_rule(self, sport: str, text: str) -> EspnLeagueRule | None:
        """The scoreboard of the competition named by a programme, None for the women's and youth ones it leaves out."""
        rule = next((r for r in ESPN_LEAGUES if r.sport == sport and re.search(r.pattern, text)), None)
        other_teams = re.search(r"f[ée]minin|women|\bu ?\d\d\b|espoirs", text)
        return None if rule and other_teams and not re.search(r"wchampions|u\d\d", rule.slug) else rule

    def _scoreboard_days(
        self, rule: EspnLeagueRule, moment: datetime.datetime
    ) -> dict[int, list[ScoreboardMatch] | None]:
        """The matches of a competition around a broadcast, by offset in days; None for a day that cannot be read."""
        return {
            k: self._fetch_espn_events(rule.slug, (moment + datetime.timedelta(days=k)).date())
            for k in range(-ESPN_LOOKBACK_DAYS, ESPN_LOOKAHEAD_DAYS)
        }

    def _read_scoreboard_match(self, event: dict) -> ScoreboardMatch:
        """One scoreboard event, with the names a text or a title can give its teams."""
        sides = sorted(
            (side for side in event["competitions"][0]["competitors"] if side.get("team")),
            key=lambda side: side.get("homeAway") != "home",
        )
        return ScoreboardMatch(
            kickoff=datetime.datetime.fromisoformat(event["date"].replace("Z", "+00:00")),
            teams=tuple(
                ScoreboardTeam(names=_known_names(side["team"]), keys=self._team_keys_from_espn(side["team"]))
                for side in sides
            ),
        )

    def _fetch_espn_events(self, slug: str, day: datetime.date) -> list[ScoreboardMatch] | None:
        key = (slug, day)
        if key not in self.espn_cache:
            try:
                data = json.loads(
                    self.fetch_url(
                        f"https://site.api.espn.com/apis/site/v2/sports/{slug}/scoreboard?dates={day:%Y%m%d}",
                        timeout_s=SHORT_FETCH_TIMEOUT_S,
                    )
                )
                lg = (data.get("leagues") or [{}])[0]
                if lg.get("calendarStartDate") and lg.get("calendarEndDate"):
                    self.espn_seasons[slug] = (
                        datetime.datetime.fromisoformat(lg["calendarStartDate"].replace("Z", "+00:00")),
                        datetime.datetime.fromisoformat(lg["calendarEndDate"].replace("Z", "+00:00")),
                    )
                self.espn_cache[key] = [
                    self._read_scoreboard_match(e)
                    for e in data.get("events", [])
                    if e.get("date") and e.get("competitions")
                ]
            except FETCH_ERRORS:
                self.espn_cache[key] = None
        return self.espn_cache[key]
