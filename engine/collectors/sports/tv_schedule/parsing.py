"""Reading of XMLTV `<programme>` elements: sport, title, subtitle, and the guide-list metadata index."""

from __future__ import annotations

import datetime
import re
import xml.etree.ElementTree as ET

from collectors.sports.tv_schedule.matchups import match_sides
from collectors.sports.tv_schedule.model import (
    TEAM_SPORTS,
    XMLTV_DAY_END,
    NamedMatch,
    ParsedProgram,
    TvScheduleState,
    _fixture_key,
    _parse_matchday,
    _parse_xmltv_instant,
)


class ProgramParsing(TvScheduleState):
    """Turns raw XMLTV programmes into `ParsedProgram` values and indexes replay-marking lists."""

    def _source_list_kind(self, pr: ET.Element) -> str:
        return "sport" if [c.text for c in pr.findall("category")] == ["Sport"] else "autre"

    def _sport_from_description(self, desc: str) -> str | None:
        if not desc:
            return None
        lowered = desc.lower()
        for sport in self.cfg.get("sports", []):
            if sport.lower() == "multisports":
                continue
            if re.search(r"\b" + re.escape(sport.lower()) + r"\b", lowered):
                return sport
        return None

    def _parse_raw_program(self, pr: ET.Element) -> ParsedProgram | None:
        cats = [c.text or "" for c in pr.findall("category")]
        title, sub = (pr.findtext("title") or "").strip(), (pr.findtext("sub-title") or "").strip()
        if not cats or cats[0].startswith(self.exclude_cats) or cats[0] in ("Magazine sportif", "Emission sportive"):
            return None
        if cats[0] == "Sport" and len(cats) >= 2:
            return ParsedProgram(cats[1], title, sub) if not cats[1].startswith(self.exclude_cats) else None
        if cats[0] == "Sport":
            m = re.match(r"^([^:|]{2,30}?)\s*:\s*([^|]+)$", title)
            if m and m.group(1).strip().lower() in self.sports:
                sport, title2 = m.group(1).strip(), m.group(2).strip()
                # « Football. Premier League. 15e journée. »: with the sport in front, the matchday had no competition
                said_twice = rf"^(?:{re.escape(title2)}|{re.escape(sport)})\s*[.:]\s*"
                sub2 = re.sub(said_twice, "", sub, flags=re.I).strip().rstrip(".")
                r = re.match(r"^(.+?\S\s+/\s+\S.*?)\.\s*(.*)$", sub2)
                return (
                    ParsedProgram(sport, r.group(1).strip(), r.group(2).strip(" ."))
                    if r
                    else ParsedProgram(sport, title2, sub2)
                )
            m = re.match(r"^([^.]{2,30})\.\s*(.*)$", sub)
            if m and m.group(1).strip().lower() in self.sports and re.search(r"\S\s+/\s+\S", title):
                return ParsedProgram(m.group(1).strip(), title, m.group(2).strip().rstrip("."))
            if re.search(r"\S\s+[/\-–]\s+\S", title):
                inferred = self._sport_from_description(pr.findtext("desc") or "")
                if inferred:
                    return ParsedProgram(inferred, re.sub(r"\s+[-–]\s+", " / ", title), sub)
            return None
        if cats[0].lower() in self.sports and ":" not in title:
            if not re.search(r"\S\s+/\s+\S", title) or re.search(
                r"interview|making of|[ée]pisode|features|inside|best moments|"
                r"road trip|clubland|regardez|magazine|r[ée]sum[ée]",
                (title + " " + sub).lower(),
            ):
                return None
            sub2 = re.sub(r"^\s*" + re.escape(cats[0]) + r"\s*[.:]\s*", "", sub, flags=re.I).strip().rstrip(".")
            return ParsedProgram(cats[0], title, sub2)
        m = re.match(r"^([^:|]{2,30}?)\s*:\s*(?:(.+?)\s*\|\s*)?(.+)$", title)
        if not m:
            return None
        sport_text, middle, rest = m.groups()
        sport, title2 = sport_text.strip(), rest.strip()
        if sport == "MMA":
            title2 = re.sub(r"\s+et\s+(poids|la carte|carte).*$", "", title2, flags=re.I)
        return ParsedProgram(sport, title2, (middle or sub).strip())

    def parse_program(self, pr: ET.Element) -> ParsedProgram | None:
        """Extract normalized `(sport, title, subtitle)`, promoting fixture matchups into title."""
        parsed = self._parse_raw_program(pr)
        if not parsed:
            return None
        m = (
            None
            if re.search(r"\S\s+[/\-–]\s+\S", parsed.title)
            else re.match(r"^(.{2,60}?)\s*:\s*(\S.*?\S\s+[/\-–]\s+\S.*)$", parsed.subtitle)
        )
        if m:
            return ParsedProgram(
                parsed.sport,
                re.sub(r"\s+[-–]\s+", " / ", m.group(2).strip()),
                " · ".join(x for x in (parsed.title, m.group(1).strip()) if x),
            )
        m = re.match(r"^([^:/]{3,40}?)\s*:\s*(\S.*?\S\s+[/\-–]\s+\S.*)$", parsed.title)
        if m:
            return ParsedProgram(
                parsed.sport,
                re.sub(r"\s+[-–]\s+", " / ", m.group(2).strip()),
                " · ".join(x for x in (parsed.subtitle, m.group(1).strip()) if x),
            )
        # « Premier League - Leeds / Everton »: some days the guide puts the competition in front of the teams
        m = re.match(r"^([^/]{2,40}?)\s+-\s+(\S.*?\s/\s.*)$", parsed.title) if parsed.sport in TEAM_SPORTS else None
        if m:
            label = " · ".join(x for x in (parsed.subtitle, m.group(1)) if x)
            return ParsedProgram(parsed.sport, m.group(2).strip(), label)
        return parsed

    def _index_xmltv_metadata(self, xml_root: ET.Element) -> None:
        for pr in xml_root.iter("programme"):
            ch_id = pr.get("channel")
            if pr.find("previously-shown") is not None and ch_id in self.channel_names:
                self.replay_marking_sources.add(
                    (self.channel_names[ch_id], pr.get("start", "")[:XMLTV_DAY_END], self._source_list_kind(pr))
                )
            parsed, start_dt = self.parse_program(pr), _parse_xmltv_instant(pr.get("start", ""))
            if not parsed or not start_dt:
                continue
            if parsed.sport in TEAM_SPORTS and match_sides(parsed.title):
                self.named_matches.append(NamedMatch(start_dt, parsed.sport, parsed.title))
            key = _fixture_key(parsed.title)
            if key and (key not in self.first_airing or start_dt < self.first_airing[key][0]):
                self.first_airing[key] = (start_dt, self.channel_names.get(ch_id) or "une autre chaîne")
            comp, num = _parse_matchday(parsed.subtitle, pr.findtext("desc") or "")
            if comp and num is not None:
                self.matchdays.setdefault((parsed.sport, comp), []).append((num, start_dt))

    def _fmt_local(self, dt: datetime.datetime) -> str:
        return (dt.astimezone(self.paris_tz) if self.paris_tz else dt).strftime("%d/%m %H:%M")
