"""Sports TV live-broadcast collector and replay filter (`xmltvfr.fr` + LFP/ESPN/Jolpica/IJF).

Layout: this file runs the collection (cache, XMLTV fetch, assembly of the result); the work is split by stage into
`collectors/sports/tv_schedule/`: `model` (constants, data types, pure helpers, shared state), `matchups` (whether two
titles name the same match), `parsing` (XMLTV programmes), `calendars` (official calendars, ESPN), `naming` (the teams
of a match titled by its competition), `filters` (live or replay rules), `grid` (per-day grid) and `night` (every match
of the night, with or without a channel). Each stage is a class extending the previous one, so `TvScheduleCollector`
keeps the same methods as before the split.
"""

from __future__ import annotations

import datetime
import gzip
import io
import json
import sys
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors.shared.incident_log import report_incident  # noqa: E402
from collectors.sports.tv_schedule.model import (  # noqa: E402,F401  (re-exported: tests and collectors/web.py import them)
    CACHE_ERRORS,
    DEFAULT_DISPLAY_DAYS,
    ENGLISH_TEAM_NAMES,
    ISO_DATE_CHARS,
    TV_RULES_VERSION,
    XMLTV_FETCH_TIMEOUT_S,
    DiscardedProgram,
    _extract_event_dates,
    _fixture_key,
    _parse_matchday,
    _parse_xmltv_instant,
    _teams_match,
)
from collectors.sports.tv_schedule.night import NightMatches  # noqa: E402
from core.paths import store_path  # noqa: E402
from core.tv_evenings import NIGHT_END  # noqa: E402


class TvScheduleCollector(NightMatches):
    """Collects and filters live sports broadcasts from XMLTV against official sports calendars."""

    def __init__(self, cfg: dict, fetch_url: Callable[..., bytes], root: Path, config: dict) -> None:
        super().__init__(cfg, fetch_url, root, config, today=datetime.date.today())

    def collect(self) -> dict:
        """Return today's cached TV schedule or fetch, filter, and cache a fresh one."""
        cache_path = store_path("programme-tv.json", root=self.root, ensure=True)
        cached = self._load_cache(cache_path)
        if cached is not None:
            return cached

        xml_root = self._fetch_xml_root()
        self.channel_names = self._map_channels(xml_root)
        self._load_reference_calendars()
        self._index_xmltv_metadata(xml_root)

        num_days = self.cfg.get("jours", DEFAULT_DISPLAY_DAYS)
        display_days = [(self.today + datetime.timedelta(days=i)).isoformat() for i in range(num_days)]
        days_grid, confirmed = self._build_broadcast_grid(xml_root, num_days)
        self._inject_lfp_ligue1(days_grid, confirmed)
        morning_after = (self.today + datetime.timedelta(days=num_days)).isoformat()
        days_grid = self._drop_team_clashes(days_grid, confirmed, [*display_days, morning_after])
        self._sort_and_cap_days(days_grid)
        self._add_night_matches(xml_root, days_grid)
        # The last evening goes on after midnight: only that night is kept of the day after it.
        days_grid[morning_after] = [item for item in days_grid[morning_after] if item["heure"] < NIGHT_END]
        if not days_grid[morning_after]:
            del days_grid[morning_after]
        team_matches = self._collect_followed_team_matches(xml_root)

        result = {
            "releve_a": datetime.datetime.now().isoformat(timespec="minutes"),
            "source": "xmltvfr.fr",
            "regles": TV_RULES_VERSION,
            "jours": [{"date": d, "items": items} for d, items in days_grid.items()],
            "matchs_equipes": team_matches,
            "ecartes": [d.to_dict() for d in self.discarded if d.day in display_days],
        }
        cache_path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        return result

    def _load_cache(self, cache_path: Path) -> dict | None:
        if not cache_path.exists():
            return None
        try:
            old = json.loads(cache_path.read_text(encoding="utf-8"))
            if (
                old.get("releve_a", "")[:ISO_DATE_CHARS] == self.today.isoformat()
                and old.get("jours")
                and "matchs_equipes" in old
                and old.get("regles") == TV_RULES_VERSION
            ):
                return old
        except CACHE_ERRORS as error:
            # The cache exists (checked above) but cannot be read: journaled, then refetched as if absent.
            report_incident("tv", "schedule cache (programme-tv.json)", error)
            return None
        return None

    def _fetch_xml_root(self) -> ET.Element:
        raw = self.fetch_url(self.cfg["url"], timeout_s=XMLTV_FETCH_TIMEOUT_S)
        payload = gzip.GzipFile(fileobj=io.BytesIO(raw)).read() if self.cfg["url"].endswith(".gz") else raw
        return ET.fromstring(payload)

    def _map_channels(self, xml_root: ET.Element) -> dict[str | None, str]:
        names: dict[str | None, str] = {}
        for ch in xml_root.iter("channel"):
            display = ch.findtext("display-name") or ""
            if display.lower() in self.wanted_channels:
                names[ch.get("id")] = display
        return names


def collect_tv_schedule(cfg: dict, fetch_url: Callable[..., bytes], root: Path, config: dict) -> dict:
    """Entry point delegating XMLTV live sports schedule collection to `TvScheduleCollector`."""
    return TvScheduleCollector(cfg, fetch_url=fetch_url, root=root, config=config).collect()
