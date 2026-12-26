"""Rules deciding whether an XMLTV item is a live broadcast or a replay to discard."""

from __future__ import annotations

import datetime
import re
import xml.etree.ElementTree as ET

from collectors.sports.tv_schedule.calendars import ReferenceCalendars
from collectors.sports.tv_schedule.model import (
    DAY_NAMES_FR,
    ESPN_LEAGUES,
    ESPN_LOOKAHEAD_DAYS,
    ESPN_LOOKBACK_DAYS,
    F1_NEARBY_SESSION_SECONDS,
    FIRST_WEEKEND_WEEKDAY,
    FRENCH_CITIES_EN,
    GALA_EVENING_FIRST_HOUR,
    GALA_NIGHT_LAST_HOUR,
    GALA_NIGHT_WEEKDAYS,
    GALA_START_WEEKDAYS,
    LFP_WINDOW_AFTER,
    LIVE_WINDOW_AFTER,
    LIVE_WINDOW_BEFORE,
    NEXT_MATCHDAY_GRACE,
    NOT_LIVE_DESC_RE,
    NOT_LIVE_TITLE_RE,
    REPLAY_GAP,
    SPORTS_WITHOUT_CALENDAR,
    XMLTV_DAY_END,
    ParsedProgram,
    _extract_event_dates,
    _fixture_key,
    _fold,
    _parse_matchday,
    _parse_xmltv_instant,
    _teams_match,
    _xmltv_clock,
)
from core.tv_evenings import is_night


class LiveFilter(ReferenceCalendars):
    """Applies the calendar, time-of-day and dated-broadcast rules to one parsed program."""

    def _is_mma_selected(self, start_raw: str, title: str, sub: str, desc: str) -> bool:
        text = " ".join((title, sub, desc)).lower()
        if re.search(
            r"pesée|conférence|countdown|classique|format mma|contender|préliminaire|prelim|"
            r"face à face|best of|résumé|temps forts|meilleurs moments|magazine|avant-match|"
            r"soirée spéciale|rediff",
            text,
        ):
            return False
        if re.search(r"hexagone|\bares\b", text):
            return True
        dt = _parse_xmltv_instant(start_raw)
        for org, cal in self.mma_calendars.items():
            if org in text:
                for d0, d1, label in cal:
                    if dt and d0 - datetime.timedelta(hours=1) <= dt <= d1 + datetime.timedelta(hours=1):
                        return (
                            any(n in (label + " " + text).lower() for n in self.mma_followed)
                            or bool(
                                re.search(r"\b(?:paris|lyon|marseille|nice|bordeaux|lille|france)\b", label.lower())
                            )
                            or (org == "ufc" and bool(re.match(r"UFC \d+", label)))
                            or not self.mma_agenda
                        )
                return False
        return any(n in text for n in self.mma_followed)

    def _match_ligue1_kickoff(self, title: str, start_raw: str) -> str | None:
        if not self.l1_schedule:
            return _xmltv_clock(start_raw)
        dt = _parse_xmltv_instant(start_raw)
        if not dt:
            return None
        multiplex = "multiplex" in title.lower()
        sides = [set(self.lfp.team_keys(x)) for x in re.split(r"\s+[/\-–]\s+", title)] if not multiplex else []
        for ko, home, away in self.l1_schedule:
            same = multiplex or (
                len(sides) == 2 and ((sides[0] & home and sides[1] & away) or (sides[0] & away and sides[1] & home))
            )
            if same and ko - LIVE_WINDOW_BEFORE <= dt <= ko + LFP_WINDOW_AFTER:
                return (ko.astimezone(self.paris_tz) if self.paris_tz else ko).strftime("%H:%M")
        return None

    def _check_official_calendar(
        self, sport: str, title: str, sub: str, dt: datetime.datetime
    ) -> tuple[str | None, bool]:
        text = (sub + " " + title).lower()
        if sport == "Formule 1" and self.f1_sessions:
            return self._check_f1_calendar(text, dt)

        rule = next((r for r in ESPN_LEAGUES if r.sport == sport and re.search(r.pattern, text)), None)
        if not rule or (
            re.search(r"f[ée]minin|women|\bu ?\d\d\b|espoirs", text) and not re.search(r"wchampions|u\d\d", rule.slug)
        ):
            return None, False

        evs = {
            k: self._fetch_espn_events(rule.slug, (dt + datetime.timedelta(days=k)).date())
            for k in range(-ESPN_LOOKBACK_DAYS, ESPN_LOOKAHEAD_DAYS)
        }
        all_evs = [x for v in evs.values() for x in (v or [])]
        on_time = [ko for ko, _ in all_evs if ko - LIVE_WINDOW_BEFORE <= dt <= ko + LIVE_WINDOW_AFTER]
        season = self.espn_seasons.get(rule.slug)
        covered = (
            rule.full_coverage
            and all(evs[k] is not None for k in (-1, 0, 1))
            and season is not None
            and bool(season)
            and season[0] <= dt <= season[1]
        )

        sides = [self._team_keys_from_guide(x) for x in re.split(r"\s+[/\-–]\s+", title)]
        if "multiplex" not in title.lower() and len(sides) == 2 and all(sides):
            found = None
            for ko, teams in all_evs:
                if len(teams) == 2 and (
                    (_teams_match(sides[0], teams[0]) and _teams_match(sides[1], teams[1]))
                    or (_teams_match(sides[0], teams[1]) and _teams_match(sides[1], teams[0]))
                ):
                    if found is None or abs((ko - dt).total_seconds()) < abs((found - dt).total_seconds()):
                        found = ko
            if found:
                if found - LIVE_WINDOW_BEFORE <= dt <= found + LIVE_WINDOW_AFTER:
                    return None, True
                return f"rencontre jouée le {self._fmt_local(found)} (ESPN)", False
        elif on_time:
            return None, True
        if covered and not on_time:
            return "aucun match de la compétition à cette heure (ESPN)", False
        return None, False

    def _check_f1_calendar(self, text: str, dt: datetime.datetime) -> tuple[str | None, bool]:
        session_type = (
            "course"
            if re.search(r"\bcourse\b", text) and "sprint" not in text
            else "sprint qualifications"
            if "sprint" in text and re.search(r"qualif|shootout", text)
            else "sprint"
            if "sprint" in text
            else "qualifications"
            if re.search(r"qualif", text)
            else next(
                (f"essais libres {n}" for n in "123" if re.search(rf"essais libres {n}|\bel{n}\b|\bfp{n}\b", text)),
                None,
            )
        )
        nearby = [
            i
            for ty, i in self.f1_sessions
            if ty == session_type and abs((i - dt).total_seconds()) <= F1_NEARBY_SESSION_SECONDS
        ]
        if session_type and any(i - LIVE_WINDOW_BEFORE <= dt <= i + LIVE_WINDOW_AFTER for i in nearby):
            return None, True
        if session_type and nearby:
            closest = min(nearby, key=lambda i: abs(i - dt))
            return f"F1, {session_type} disputée le {self._fmt_local(closest)} (Jolpica)", False
        if any(i - LIVE_WINDOW_BEFORE <= dt <= i + LIVE_WINDOW_AFTER for _, i in self.f1_sessions):
            return None, False
        return "F1 : aucune séance à cette heure (Jolpica)", False

    def _is_tennis_out_of_week(self, title: str, sub: str) -> bool:
        folded = _fold(title + " | " + sub)
        finals = re.search(r"\b(atp|wta) finals\b", folded)
        if finals:
            return bool(self.tennis_tournaments.get(finals.group(1))) and not any(
                "finals" in x for x in self.tennis_tournaments[finals.group(1)]
            )
        m = re.search(
            r"(?:tournoi (atp|wta) (?:de |d')|(atp|wta) \d+ (?:de |d')?)([a-z' -]+?)(?:\s*[|:(.,]|\s+\d|$)", folded
        )
        if not m:
            return False
        named_circuit, numbered_circuit, city_text = m.groups()
        circuit = named_circuit or numbered_circuit
        if not self.tennis_tournaments.get(circuit):
            return False
        city = FRENCH_CITIES_EN.get(city_text.strip(), city_text.strip())
        return not any(city in t for t in self.tennis_tournaments[circuit])

    def _is_judo_out_of_dates(self, title: str, sub: str, day_iso: str) -> bool:
        folded = _fold(title + " " + sub)
        for fr, en in FRENCH_CITIES_EN.items():
            folded = re.sub(r"\b" + re.escape(fr) + r"\b", en, folded)
        dates = [
            (d0, d1) for city, d0, d1 in self.judo_competitions if re.search(r"\b" + re.escape(city) + r"\b", folded)
        ]
        return bool(dates) and not any(d0 <= day_iso <= d1 for d0, d1 in dates)

    def _impossible_time_reason(
        self,
        parsed: ParsedProgram,
        time_str: str,
        dt: datetime.datetime | None,
        wd: int,
        confirmed: bool,
    ) -> str | None:
        sport, title, sub = parsed.sport, parsed.title, parsed.subtitle
        w0, w1 = self.cfg.get("fenetres_sport", {}).get(sport, self.cfg.get("fenetre", ["11:00", "23:30"]))
        in_window = (w0 <= time_str <= w1) if w0 <= w1 else (time_str >= w0 or time_str <= w1)
        if not in_window:
            return f"{time_str} : en dehors des heures d'un direct ({w0}-{w1})"
        if confirmed:
            return None
        if wd < FIRST_WEEKEND_WEEKDAY and time_str < self.cfg.get("heure_min_semaine", {}).get(sport, "00:00"):
            return f"en semaine, pas de direct avant {self.cfg['heure_min_semaine'][sport]}"
        if sport in self.days_ok and wd not in self.days_ok[sport]:
            return f"jamais en direct le {DAY_NAMES_FR[wd]}"
        if sport in ("MMA", "Boxe") and dt and not re.search(r"\bufc\b|\bpfl\b", (title + " " + sub).lower()):
            local_dt = dt.astimezone(self.paris_tz) if self.paris_tz else dt
            if not (
                (local_dt.weekday() in GALA_START_WEEKDAYS and local_dt.hour >= GALA_EVENING_FIRST_HOUR)
                or (local_dt.weekday() in GALA_NIGHT_WEEKDAYS and local_dt.hour <= GALA_NIGHT_LAST_HOUR)
            ):
                return "un gala se tient du jeudi au samedi soir"
        return None

    def _sport_calendar_reason(self, parsed: ParsedProgram, desc: str, start_raw: str, day_iso: str) -> str | None:
        if parsed.sport == "MMA" and not self._is_mma_selected(start_raw, parsed.title, parsed.subtitle, desc):
            return (
                "MMA : hors des soirées suivies en direct "
                "(calendriers ESPN de l'UFC et du PFL, combattants suivis, organisations françaises)"
            )
        if parsed.sport == "Tennis" and self._is_tennis_out_of_week(parsed.title, parsed.subtitle):
            return "tournoi de tennis pas en cours (ESPN)"
        if parsed.sport == "Judo" and self._is_judo_out_of_dates(parsed.title, parsed.subtitle, day_iso):
            return "compétition de judo pas en cours (calendrier IJF)"
        return None

    def _dated_broadcast_reason(
        self, parsed: ParsedProgram, desc: str, dt: datetime.datetime
    ) -> tuple[str | None, bool]:
        reason, ok = self._check_official_calendar(parsed.sport, parsed.title, parsed.subtitle, dt)
        if reason:
            return reason, False
        first = self.first_airing.get(_fixture_key(parsed.title))
        if first and dt - first[0] > REPLAY_GAP:
            return f"déjà diffusé le {self._fmt_local(first[0])} sur {first[1]}", False
        comp, num = _parse_matchday(parsed.subtitle, desc)
        if (
            comp
            and num is not None
            and any(
                j > num and hj <= dt + NEXT_MATCHDAY_GRACE for j, hj in self.matchdays.get((parsed.sport, comp), [])
            )
        ):
            return f"{num}e journée : la suivante a commencé", False
        return None, ok

    def _not_live_reason(
        self, pr: ET.Element, parsed: ParsedProgram, desc: str, start_raw: str, time_str: str, day_iso: str
    ) -> tuple[str | None, bool]:
        dt, day_date = _parse_xmltv_instant(start_raw), datetime.date.fromisoformat(day_iso)
        if pr.find("previously-shown") is not None:
            return "marqué rediffusion par le guide (previously-shown)", False
        m = NOT_LIVE_TITLE_RE.search((parsed.title + " | " + parsed.subtitle).lower()) or NOT_LIVE_DESC_RE.search(
            desc.lower()
        )
        if m:
            return f"pas un direct : « {m.group(0)} »", False

        confirmed = False
        for ev_date, kind in _extract_event_dates(desc, day_date):
            overnight = time_str < "08:00" and ev_date == day_date - datetime.timedelta(days=1)
            if ev_date < day_date and not overnight:
                return f"événement terminé le {ev_date:%d/%m} (description)", False
            confirmed = confirmed or (kind == "jour" and (ev_date == day_date or overnight))

        sport_reason = self._sport_calendar_reason(parsed, desc, start_raw, day_iso)
        if sport_reason:
            return sport_reason, False

        if dt:
            dated_reason, ok = self._dated_broadcast_reason(parsed, desc, dt)
            if dated_reason:
                return dated_reason, False
            if ok and is_night(time_str):
                return None, True  # its calendar says it is live now: the usual hours of a broadcast do not matter
            confirmed = confirmed or ok

        if (
            parsed.sport.lower() in SPORTS_WITHOUT_CALENDAR
            and not re.search(r"\S\s+/\s+\S", parsed.title)
            and (self.channel_names.get(pr.get("channel")), start_raw[:XMLTV_DAY_END], self._source_list_kind(pr))
            not in self.replay_marking_sources
        ):
            return "épreuve sans calendrier, dans une liste du guide qui ne marque pas ses rediffusions", False

        time_reason = self._impossible_time_reason(parsed, time_str, dt, day_date.weekday(), confirmed)
        return (time_reason, False) if time_reason else (None, confirmed)

    @staticmethod
    def _is_ligue1_program(parsed: ParsedProgram) -> bool:
        """Whether a program is a Ligue 1 match (Ligue 2 is excluded by its `Ligue 1 2` spelling)."""
        label = (parsed.subtitle + " " + parsed.title).lower()
        return parsed.sport == "Football" and "ligue 1" in label and "ligue 1 2" not in label
