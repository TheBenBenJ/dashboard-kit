"""Per-day broadcast grid: duplicates, LFP injection, team clashes, caps and followed-team matches."""

from __future__ import annotations

import datetime
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any

from collectors.sports.tv_schedule.filters import LiveFilter
from collectors.sports.tv_schedule.matchups import match_sides, same_match
from collectors.sports.tv_schedule.model import (
    DEFAULT_MAX_ITEMS_PER_DAY,
    GUIDE_DESC_CHARS,
    ISO_DAY_START,
    ISO_MONTH_END,
    ISO_MONTH_START,
    LFP_SLOT_MINUTES,
    SIMULCAST_WINDOW_MINUTES,
    TEAM_MIN_GAP_HOURS,
    TEAM_SPORTS,
    XMLTV_DAY_END,
    XMLTV_MINUTE_CHARS,
    DiscardedProgram,
    ParsedProgram,
    _clock_minutes,
    _last_end,
    _normalized_title,
    _xmltv_clock,
    _xmltv_day,
)
from collectors.sports.tv_schedule.naming import is_match_without_teams
from core.owner import owner


@dataclass(slots=True)
class GridItem:
    """One live broadcast of a day of the grid (`items` of programme-tv.json): times are local HH:MM."""

    start: str
    end: str
    channel: str
    title: str
    subtitle: str
    sport: str
    description: str
    featured: bool
    channel_rank: Any

    def to_dict(self) -> dict:
        """Serialize with the wire keys read by the page; later steps may add `logos` and `score`."""
        return {
            "heure": self.start,
            "fin": self.end,
            "chaine": self.channel,
            "titre": self.title,
            "sous_titre": self.subtitle,
            "sport": self.sport,
            "desc": self.description,
            "vedette": self.featured,
            "rang": self.channel_rank,
        }


@dataclass(slots=True)
class LeagueMatchItem(GridItem):
    """A Ligue 1 match injected from the LFP calendar: the grid item plus both clubs' logos and the final score."""

    logos: list[Any]
    score: list[Any] | None

    def to_dict(self) -> dict:
        """Serialize as a grid item followed by `logos` and `score` (None until the match is over)."""
        wire = GridItem.to_dict(self)
        wire["logos"] = self.logos
        wire["score"] = self.score
        return wire


@dataclass(slots=True)
class FollowedTeamMatch:
    """A match of a followed team, from the TV guide or the LFP calendar."""

    date: str
    time: str
    title: str
    subtitle: str
    channel: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "date": self.date,
            "heure": self.time,
            "titre": self.title,
            "sous_titre": self.subtitle,
            "chaine": self.channel,
        }


def _end_clock(programme: ET.Element) -> str:
    """The end (HH:MM) of a programme, "" when the guide leaves it out."""
    stop = programme.get("stop", "")
    return _xmltv_clock(stop) if len(stop) >= XMLTV_MINUTE_CHARS else ""


def _is_talk_show(programme: ET.Element, parsed: ParsedProgram) -> bool:
    """Whether a programme talks about a team sport: it names no teams, and its title is not that of a match."""
    nameless = parsed.sport in TEAM_SPORTS and not match_sides(parsed.title)
    return nameless and not is_match_without_teams(programme, parsed)


class BroadcastGrid(LiveFilter):
    """Builds the per-day list of live broadcasts from the filtered XMLTV programs."""

    def _discard(self, day_iso: str, time_str: str, channel: str, parsed: ParsedProgram, reason: str) -> None:
        """Record a program left out of the grid, with the reason shown in the discard report."""
        self.discarded.append(DiscardedProgram(day_iso, time_str, channel, parsed.sport, parsed.title, reason))

    def _merge_or_discard_duplicate(
        self,
        previous: dict,
        pr: ET.Element,
        parsed: ParsedProgram,
        day_iso: str,
        time_str: str,
        channel: str,
    ) -> bool:
        """Handle a program already kept under the same affiche: True when it must not be added to the grid.

        A simulcast on another channel within 15 minutes is merged into the kept item's channel list; a second
        showing is a duplicate unless the guide marks its replays and it starts after the first one ended.
        """
        start_raw = pr.get("start", "")
        norm_title = _normalized_title(parsed)
        item = previous["item"]
        if (
            previous["jour"] == day_iso
            and abs(_clock_minutes(time_str) - previous["min"]) <= SIMULCAST_WINDOW_MINUTES
            and channel not in item["chaine"].split(", ")  # whole names: « Canal+ » is not « Canal+ Foot »
        ):
            item["chaine"] += ", " + channel
            item["fin"] = _last_end(previous["min"], item["fin"], _end_clock(pr))
            if item["sous_titre"].lower() in parsed.subtitle.lower():  # the matchday, when only one channel gives it
                item["sous_titre"] = parsed.subtitle
            return True
        is_second_session = (
            " / " not in norm_title
            and previous["jour"] == day_iso
            and previous["item"]["chaine"] == channel
            and (channel, start_raw[:XMLTV_DAY_END], self._source_list_kind(pr)) in self.replay_marking_sources
            and time_str >= previous["item"]["fin"]
        )
        if is_second_session:
            return False
        self._discard(
            day_iso,
            time_str,
            channel,
            parsed,
            f"même affiche déjà retenue le {previous['jour'][ISO_DAY_START:]}/"
            f"{previous['jour'][ISO_MONTH_START:ISO_MONTH_END]} "
            f"à {previous['item']['heure']}",
        )
        return True

    def _same_match_on_air(
        self, seen: dict[str, dict], parsed: ParsedProgram, day_iso: str, time_str: str
    ) -> dict | None:
        """The kept programme of this match at this hour, when its channel writes the teams in another way."""
        if parsed.sport not in TEAM_SPORTS:
            return None
        minute = _clock_minutes(time_str)
        for kept in seen.values():
            together = kept["jour"] == day_iso and abs(minute - kept["min"]) <= SIMULCAST_WINDOW_MINUTES
            if together and kept["item"]["sport"] == parsed.sport and same_match(kept["item"]["titre"], parsed.title):
                return kept
        return None

    def _grid_item(
        self, pr: ET.Element, parsed: ParsedProgram, channel: str, time_str: str, desc: str, featured_terms: list[str]
    ) -> dict:
        """Build one grid entry (wire keys read by the front) from a programme element."""
        full_text = (parsed.title + " " + parsed.subtitle + " " + desc).lower()
        return GridItem(
            start=time_str,
            end=_end_clock(pr),
            channel=channel,
            title=parsed.title,
            subtitle=parsed.subtitle,
            sport=parsed.sport,
            description=desc[:GUIDE_DESC_CHARS],
            featured=parsed.sport == "MMA" or any(v in full_text for v in featured_terms),
            channel_rank=self.wanted_channels[channel.lower()],
        ).to_dict()

    def _build_broadcast_grid(self, xml_root: ET.Element, num_days: int) -> tuple[dict[str, list[dict]], set[int]]:
        """Group the live programs of the next days into a grid by day, with the ids of items confirmed as live."""
        featured_terms = [v.lower() for v in self.cfg.get("vedettes", [])]
        days_grid: dict[str, list[dict]] = {
            (self.today + datetime.timedelta(days=i)).isoformat(): [] for i in range(num_days + 1)
        }
        seen: dict[str, dict] = {}
        confirmed: set[int] = set()

        for pr in sorted(xml_root.iter("programme"), key=lambda x: x.get("start", "")):
            channel = self.channel_names.get(pr.get("channel"))
            if not channel:
                continue
            parsed = self.parse_program(pr)
            if not parsed or (self.sports and parsed.sport.lower() not in self.sports):
                continue
            start_raw = pr.get("start", "")
            day_iso = _xmltv_day(start_raw)
            if day_iso not in days_grid:
                continue
            time_str, desc = _xmltv_clock(start_raw), (pr.findtext("desc") or "").strip()
            parsed = self._with_its_teams(pr, parsed, desc)
            is_l1 = self._is_ligue1_program(parsed)
            if is_l1:
                time_str = self._match_ligue1_kickoff(parsed.title, start_raw) or ""
            reason, is_conf = (
                ("Ligue 1 : aucun match du calendrier de la LFP à cette heure", False)
                if is_l1 and not time_str
                else self._not_live_reason(pr, parsed, desc, start_raw, time_str, day_iso)
            )
            if reason:
                self._discard(day_iso, _xmltv_clock(start_raw), channel, parsed, reason)
                continue

            norm_title = _normalized_title(parsed)
            dedup_key = norm_title + ("" if " / " in norm_title else "|" + parsed.subtitle.lower())
            previous = self._same_match_on_air(seen, parsed, day_iso, time_str) or seen.get(dedup_key)
            if previous and self._merge_or_discard_duplicate(previous, pr, parsed, day_iso, time_str, channel):
                seen.setdefault(dedup_key, previous)  # its replays can carry this spelling
                continue

            item = self._grid_item(pr, parsed, channel, time_str, desc, featured_terms)
            if _is_talk_show(pr, parsed):
                self.talk_shows.append(item)
            seen[dedup_key] = {"jour": day_iso, "min": _clock_minutes(time_str), "item": item}
            days_grid[day_iso].append(item)
            if is_conf or is_l1:
                confirmed.add(id(item))
        return days_grid, confirmed

    def _inject_lfp_ligue1(self, days_grid: dict[str, list[dict]], confirmed: set[int]) -> None:
        if not self.lfp_matches:
            return
        for day_iso in days_grid:
            days_grid[day_iso] = [
                x
                for x in days_grid[day_iso]
                if not (
                    x["sport"] == "Football"
                    and re.search(r"ligue 1(?! ?2)", (x["sous_titre"] + " " + x["titre"]).lower())
                    and "multiplex" not in x["titre"].lower()
                )
            ]
        for m in self.lfp_matches:
            if m["date"] not in days_grid:
                continue
            ko = self.lfp.to_paris_time(m["debut"])
            channel = ", ".join(m["chaines"]) or "Ligue 1+"
            item = LeagueMatchItem(
                start=m["heure"],
                end=(ko + datetime.timedelta(minutes=LFP_SLOT_MINUTES)).strftime("%H:%M"),
                channel=channel,
                title=f"{m['domicile']['court']} / {m['exterieur']['court']}",
                subtitle=f"Ligue 1 · {m['journee']}e journée",
                sport="Football",
                description="",
                featured=True,
                channel_rank=self.wanted_channels.get(channel.lower(), 0),
                logos=[m["domicile"].get("logo"), m["exterieur"].get("logo")],
                score=[m["domicile"].get("score"), m["exterieur"].get("score")] if m["etat"] == "fullTime" else None,
            ).to_dict()
            days_grid[m["date"]].append(item)
            confirmed.add(id(item))

    def _drop_team_clashes(
        self, days_grid: dict[str, list[dict]], confirmed: set[int], display_days: list[str]
    ) -> dict[str, list[dict]]:
        def teams_of(title: str) -> set[str]:
            """Team keys of both sides of a `A - B` title."""
            sides = [c for c in re.split(r"\s+[/\-–]\s+", title) if c.strip()]
            return (
                {k for c in sides for k in self.lfp.team_keys(c)[:1]}
                if len(sides) == 2 and "multiplex" not in title.lower()
                else set()
            )

        def comp_of(it: dict) -> str:
            """Competition label of an item without its matchday suffix."""
            return re.sub(r"[\s·.\-–]*\d+\s*(?:e|ème|re)\s+journée.*$", "", it["sous_titre"].lower()).strip(" ·.-–")

        fixtures = sorted(
            (
                (datetime.datetime.fromisoformat(f"{d}T{it['heure']}"), d, it)
                for d, items in days_grid.items()
                for it in items
                if it["sport"] in TEAM_MIN_GAP_HOURS and teams_of(it["titre"]) and comp_of(it)
            ),
            key=lambda x: x[0],
        )
        dropped: set[int] = set()
        for i, (ha, da, a) in enumerate(fixtures):
            for hb, db, b in fixtures[i + 1 :]:
                if id(a) in dropped or hb - ha > datetime.timedelta(hours=TEAM_MIN_GAP_HOURS[a["sport"]]):
                    break
                shared = teams_of(a["titre"]) & teams_of(b["titre"])
                if b["sport"] != a["sport"] or comp_of(b) != comp_of(a) or id(b) in dropped or not shared:
                    continue
                loser, other, other_dt = (
                    (b, a, ha)
                    if id(a) in confirmed and id(b) not in confirmed
                    else (a, b, hb)
                    if id(a) not in confirmed
                    else (None, None, None)
                )
                if loser and other and other_dt:
                    dropped.add(id(loser))
                    self.discarded.append(
                        DiscardedProgram(
                            db if loser is b else da,
                            loser["heure"],
                            loser["chaine"],
                            loser["sport"],
                            loser["titre"],
                            f"{next(iter(shared))} joue aussi {other['titre']} le {other_dt:%d/%m à %H:%M} : "
                            "une des deux est une rediffusion",
                        )
                    )
        return {d: [x for x in days_grid[d] if id(x) not in dropped] for d in display_days}

    def _sort_and_cap_days(self, days_grid: dict[str, list[dict]]) -> None:
        """Sort each day; over the daily limit, a talk show leaves before a match, then what is not featured.

        On a full Saturday, the talk shows of the afternoon took the place of the matches of the evening.
        """
        cap = self.cfg.get("max_par_jour", DEFAULT_MAX_ITEMS_PER_DAY)
        talk_shows = {id(item) for item in self.talk_shows}
        for items in days_grid.values():
            items.sort(key=lambda x: (x["heure"], x["rang"]))
            if len(items) > cap:
                kept = sorted(items, key=lambda x: (id(x) in talk_shows, not x["vedette"]))[:cap]
                items[:] = sorted(kept, key=lambda x: x["heure"])

    def _collect_followed_team_matches(self, xml_root: ET.Element) -> list[dict]:
        club = owner().club
        typed = [team.lower() for team in self.config.get("foot", {}).get("equipes", [])]
        teams = [*typed, club.town.lower()] if club.town else typed
        matches: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for pr in sorted(xml_root.iter("programme"), key=lambda x: x.get("start", "")):
            channel = self.channel_names.get(pr.get("channel"))
            parsed = self.parse_program(pr) if channel else None
            if not parsed or parsed.sport != "Football":
                continue
            start_raw = pr.get("start", "")
            day_iso = _xmltv_day(start_raw)
            named = club.is_named_in(parsed.title) or any(team in parsed.title.lower() for team in typed)
            if day_iso < self.today.isoformat() or not named:
                continue
            time_str = _xmltv_clock(start_raw)
            if "ligue 1" in (parsed.subtitle + " " + parsed.title).lower():
                time_str = self._match_ligue1_kickoff(parsed.title, start_raw) or ""
                if not time_str:
                    continue
            if self._not_live_reason(pr, parsed, (pr.findtext("desc") or "").strip(), start_raw, time_str, day_iso)[0]:
                continue
            key = (day_iso, re.sub(r"\s*[-/]\s*", " / ", parsed.title.lower()))
            if key in seen or any(x["date"] == day_iso and same_match(x["titre"], parsed.title) for x in matches):
                continue
            seen.add(key)
            matches.append(
                FollowedTeamMatch(
                    date=day_iso,
                    time=time_str,
                    title=parsed.title,
                    subtitle=parsed.subtitle,
                    channel=channel,
                ).to_dict()
            )

        if self.lfp_matches:
            matches = [x for x in matches if "ligue 1" not in (x["sous_titre"] + " " + x["titre"]).lower()]
            for m in self.lfp_matches:
                if (
                    m["date"] >= self.today.isoformat()
                    and m["etat"] != "fullTime"
                    and any(
                        self.lfp.is_same_team(t, m["domicile"]) or self.lfp.is_same_team(t, m["exterieur"])
                        for t in teams
                    )
                ):
                    matches.append(
                        FollowedTeamMatch(
                            date=m["date"],
                            time=m["heure"],
                            title=f"{m['domicile']['court']} / {m['exterieur']['court']}",
                            subtitle=f"Ligue 1 · {m['journee']}e journée",
                            channel=", ".join(m["chaines"]) or "Ligue 1+",
                        ).to_dict()
                    )
            matches.sort(key=lambda x: (x["date"], x["heure"]))
        return matches
