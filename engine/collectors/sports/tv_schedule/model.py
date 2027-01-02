"""Constants, data types, pure parsing helpers and shared state of the sports TV schedule collector."""

from __future__ import annotations

import datetime
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

TV_RULES_VERSION = 6  # Bump when live-filtering rules or channel coverage change to invalidate same-day cache.
# Secondary channels merged when their parent broadcaster is configured (production preserves routine-config.json).
EXTRA_CHANNELS_BY_PARENT: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("bein sports 1", tuple(f"beIN SPORTS MAX {i}" for i in range(4, 11))),
    ("canal+ sport", tuple(f"Canal+ Live {i}" for i in range(1, 19))),
    ("rmc sport 1", ("RMC Sport Live 3", "Sport en France")),
)

# French-to-English mapping for national teams and clubs referenced by ESPN.
ENGLISH_TEAM_NAMES = {
    "espagne": "spain",
    "angleterre": "england",
    "allemagne": "germany",
    "italie": "italy",
    "pays bas": "netherlands",
    "belgique": "belgium",
    "croatie": "croatia",
    "suisse": "switzerland",
    "ecosse": "scotland",
    "pays de galles": "wales",
    "irlande": "ireland",
    "irlande du nord": "northern ireland",
    "danemark": "denmark",
    "norvege": "norway",
    "suede": "sweden",
    "pologne": "poland",
    "autriche": "austria",
    "hongrie": "hungary",
    "tchequie": "czechia",
    "republique tcheque": "czechia",
    "turquie": "turkiye",
    "grece": "greece",
    "serbie": "serbia",
    "roumanie": "romania",
    "georgie": "georgia",
    "slovaquie": "slovakia",
    "slovenie": "slovenia",
    "islande": "iceland",
    "finlande": "finland",
    "albanie": "albania",
    "bosnie herzegovine": "bosnia herzegovina",
    "macedoine du nord": "north macedonia",
    "lituanie": "lithuania",
    "lettonie": "latvia",
    "estonie": "estonia",
    "chypre": "cyprus",
    "bielorussie": "belarus",
    "maroc": "morocco",
    "algerie": "algeria",
    "tunisie": "tunisia",
    "egypte": "egypt",
    "libye": "libya",
    "cote d ivoire": "ivory coast",
    "cameroun": "cameroon",
    "gambie": "gambia",
    "guinee": "guinea",
    "guinee bissau": "guinea bissau",
    "guinee equatoriale": "equatorial guinea",
    "afrique du sud": "south africa",
    "zambie": "zambia",
    "ethiopie": "ethiopia",
    "ouganda": "uganda",
    "tanzanie": "tanzania",
    "comores": "comoros",
    "mauritanie": "mauritania",
    "cap vert": "cape verde",
    "rd congo": "congo dr",
    "republique centrafricaine": "central african republic",
    "soudan": "sudan",
    "soudan du sud": "south sudan",
    "namibie": "namibia",
    "erythree": "eritrea",
    "somalie": "somalia",
    "bresil": "brazil",
    "argentine": "argentina",
    "colombie": "colombia",
    "mexique": "mexico",
    "etats unis": "united states",
    "perou": "peru",
    "chili": "chile",
    "equateur": "ecuador",
    "japon": "japan",
    "coree du sud": "south korea",
    "arabie saoudite": "saudi arabia",
    "australie": "australia",
    "nouvelle zelande": "new zealand",
    "fidji": "fiji",
    "naples": "napoli",
}

FRENCH_CITIES_EN = {
    "bale": "basel",
    "vienne": "vienna",
    "anvers": "antwerp",
    "pekin": "beijing",
    "londres": "london",
    "geneve": "geneva",
    "majorque": "mallorca",
    "hambourg": "hamburg",
    "barcelone": "barcelona",
    "seoul": "seoul",
    "moscou": "moscow",
    "bruxelles": "brussels",
    "dubai": "dubai",
    "athenes": "athens",
    "tachkent": "tashkent",
    "douchanbe": "dushanbe",
    "bakou": "baku",
    "oulan-bator": "ulaanbaatar",
    "tbilissi": "tbilisi",
    "abou dabi": "abu dhabi",
}

FRENCH_MONTHS = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]
RX_FRENCH_MONTHS = "|".join(FRENCH_MONTHS)
DAY_NAMES_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
SPORTS_WITHOUT_CALENDAR = {"ski alpin", "cyclisme", "biathlon", "athlétisme", "natation", "multisports"}
TEAM_MIN_GAP_HOURS = {"Rugby": 96, "Football": 40, "Handball": 40, "Volley-ball": 40, "Basket-ball": 20, "Basket": 20}
TEAM_SPORTS = frozenset(TEAM_MIN_GAP_HOURS)  # the sports where `A / B` is two teams, not a race and its round
UNKNOWN_TEAM = "TBD"  # a team of a final round, on the scoreboards, until the round before is played

NOT_LIVE_TITLE_RE = re.compile(
    r"meilleurs moments|temps forts|best of|\br[ée]sum[ée]s?\b|retour sur|r[ée]trospective|vintage|"
    r"\bclassiques\b|highlights|\breplay\b|les plus beaux|en diff[ée]r[ée]|rediff|\(r\)|magazine|"
    r"\ble mag\b|avant-match|apr[èe]s-match|making of|documentaire"
)
NOT_LIVE_DESC_RE = re.compile(r"rediff|en diff[ée]r[ée]|\brevivez\b")
FETCH_ERRORS = (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError)
CACHE_ERRORS = (OSError, ValueError, TypeError, AttributeError)
ZONE_ERRORS = (KeyError, ValueError, OSError)


MINUTES_PER_HOUR = 60
MINUTES_PER_DAY = 24 * MINUTES_PER_HOUR
# A live broadcast is kept when it starts within this window around a kickoff (the match then lasts about 100 minutes).
LIVE_WINDOW_BEFORE = datetime.timedelta(minutes=100)
LIVE_WINDOW_AFTER = datetime.timedelta(minutes=25)
LFP_WINDOW_AFTER = datetime.timedelta(minutes=20)  # the LFP schedule is stricter than the ESPN one
F1_NEARBY_SESSION_SECONDS = 4 * 86400
FETCH_TIMEOUT_S = 20
SHORT_FETCH_TIMEOUT_S = 15
XMLTV_FETCH_TIMEOUT_S = 90  # the full guide is a large gzip file
XMLTV_MINUTE_CHARS = 12  # YYYYMMDDHHMM: an XMLTV instant cut after the minutes
XMLTV_YEAR_END, XMLTV_MONTH_END, XMLTV_DAY_END, XMLTV_HOUR_END = 4, 6, 8, 10  # end offsets of YYYYMMDDHH in an instant
XMLTV_SECONDS_END = 14  # YYYYMMDDHHMMSS
XMLTV_OFFSET_START, XMLTV_OFFSET_END = 15, 20  # the ` +ZZZZ` UTC offset after the seconds
UTC_OFFSET_HOURS, UTC_OFFSET_MINUTES = slice(1, 3), slice(3, 5)  # inside `+HHMM`, after the sign
CLOCK_MINUTES_START = 3  # HH:MM: the minutes start after the colon
ISO_DAY_START, ISO_MONTH_START, ISO_MONTH_END = 8, 5, 7  # offsets inside YYYY-MM-DD
ISO_DATE_CHARS = 10  # YYYY-MM-DD
FOLLOWED_NAMES_MAX_DEPTH = 4  # nesting of the `mma` block of sport-agenda.json that is searched for fighter names
TEAM_KEY_MIN_CHARS = 5  # shorter single-word team keys are never compared by prefix
TEAM_KEY_PREFIX_MIN_CHARS = 6  # two keys sharing this many first letters ...
TEAM_KEY_PREFIX_MIN_SHARE = 0.8  # ... and this share of the shorter key are the same team
RUGBY_WEEKDAYS = (2, 3, 4, 5, 6)  # Python weekdays (Monday 0): Wednesday to Sunday, the days a rugby match is live
DEFAULT_DISPLAY_DAYS = 3
DEFAULT_MAX_ITEMS_PER_DAY = 14
FIRST_WEEKEND_WEEKDAY = 5  # Saturday: before it, `heure_min_semaine` applies
GALA_START_WEEKDAYS = (3, 4, 5)  # a UFC/PFL gala starts Thursday to Saturday evening (Paris time) ...
GALA_NIGHT_WEEKDAYS = (4, 5, 6)  # ... and runs past midnight on Friday to Sunday
GALA_EVENING_FIRST_HOUR = 17
GALA_NIGHT_LAST_HOUR = 1
REPLAY_GAP = datetime.timedelta(minutes=30)  # a fixture first aired more than this earlier is a replay
NEXT_MATCHDAY_GRACE = datetime.timedelta(hours=12)  # a later matchday started before this: the earlier one is over
ESPN_LOOKBACK_DAYS, ESPN_LOOKAHEAD_DAYS = 4, 2  # days read around a broadcast: range(-4, 2)
LFP_SLOT_MINUTES = 115  # length of a Ligue 1 match slot in the guide
GUIDE_DESC_CHARS = 160
FOLLOWED_NAME_MIN_CHARS = 4  # a followed fighter name shorter than this is ignored
FOLLOWED_SURNAME_MIN_CHARS = 5  # ... and so is a surname shorter than this
SIMULCAST_WINDOW_MINUTES = 15  # the same affiche on two channels within this gap is one broadcast
SIMULCAST_WINDOW = datetime.timedelta(minutes=SIMULCAST_WINDOW_MINUTES)


@dataclass(frozen=True, slots=True)
class EspnLeagueRule:
    """Mapping from XMLTV sport/title pattern to an ESPN scoreboard endpoint."""

    sport: str
    pattern: str
    slug: str
    full_coverage: bool


@dataclass(frozen=True, slots=True)
class ScoreboardTeam:
    """A team of an official scoreboard: its full name, then its short one, and the keys that find it in a title."""

    names: tuple[str, ...]
    keys: set[str]


@dataclass(frozen=True, slots=True)
class ScoreboardMatch:
    """A match of an official scoreboard, the home team first."""

    kickoff: datetime.datetime
    teams: tuple[ScoreboardTeam, ...]

    @property
    def title(self) -> str:
        """`Home / Away` as the scoreboard names them; a single name or none while it does not know them both."""
        return " / ".join(team.names[0] for team in self.teams if team.names)


@dataclass(frozen=True, slots=True)
class NamedMatch:
    """A programme of the guide, on any channel, whose title names two teams."""

    start: datetime.datetime
    sport: str
    title: str


@dataclass(frozen=True, slots=True)
class ParsedProgram:
    """Normalized `(sport, title, subtitle)` extracted from a raw XMLTV `<programme>` element."""

    sport: str
    title: str
    subtitle: str


@dataclass(slots=True)
class DiscardedProgram:
    """Trace entry explaining why an XMLTV item was filtered out as non-live."""

    day: str
    time: str
    channel: str
    sport: str
    title: str
    reason: str

    def to_dict(self) -> dict[str, str]:
        """Serialize with the wire keys of the discard report."""
        return {
            "jour": self.day,
            "heure": self.time,
            "chaine": self.channel,
            "sport": self.sport,
            "titre": self.title,
            "raison": self.reason,
        }


ESPN_LEAGUES: list[EspnLeagueRule] = [
    EspnLeagueRule("Football", r"premier league", "soccer/eng.1", True),
    EspnLeagueRule("Football", r"\bliga\b(?! portugal)|laliga", "soccer/esp.1", True),
    EspnLeagueRule("Football", r"serie a", "soccer/ita.1", True),
    EspnLeagueRule("Football", r"bundesliga", "soccer/ger.1", True),
    EspnLeagueRule("Football", r"ligue 2", "soccer/fra.2", True),
    EspnLeagueRule("Football", r"s[üu]per lig", "soccer/tur.1", True),
    EspnLeagueRule("Football", r"eredivisie", "soccer/ned.1", True),
    EspnLeagueRule("Football", r"liga portugal|primeira|championnat du portugal", "soccer/por.1", True),
    EspnLeagueRule("Football", r"jupiler|pro league", "soccer/bel.1", True),
    EspnLeagueRule(
        "Football", r"ligue des champions f[ée]minine|women'?s champions league", "soccer/uefa.wchampions", True
    ),
    EspnLeagueRule("Football", r"ligue des champions|champions league", "soccer/uefa.champions", True),
    EspnLeagueRule("Football", r"ligue europa|europa league", "soccer/uefa.europa", True),
    EspnLeagueRule("Football", r"conf[ée]rence", "soccer/uefa.europa.conf", True),
    EspnLeagueRule("Football", r"\bmls\b", "soccer/usa.1", True),
    EspnLeagueRule("Football", r"saudi|saoudien", "soccer/ksa.1", True),
    EspnLeagueRule("Football", r"coupe de france", "soccer/fra.coupe_de_france", False),
    EspnLeagueRule("Football", r"fa cup", "soccer/eng.fa", False),
    EspnLeagueRule("Football", r"carabao|league cup|efl cup|coupe de la ligue anglaise", "soccer/eng.league_cup", True),
    EspnLeagueRule("Football", r"copa del rey|coupe du roi", "soccer/esp.copa_del_rey", False),
    EspnLeagueRule("Football", r"coppa italia|coupe d'italie", "soccer/ita.coppa_italia", False),
    EspnLeagueRule("Football", r"\bdfb\b|coupe d'allemagne", "soccer/ger.dfb_pokal", False),
    EspnLeagueRule("Football", r"ligue des nations|nations league", "soccer/uefa.nations", True),
    EspnLeagueRule("Football", r"qualifications? (?:de|à|pour) la can\b|\bcan 20\d\d", "soccer/caf.nations_qual", True),
    EspnLeagueRule("Football", r"coupe du monde u ?17|mondial u ?17|u-?17 world cup", "soccer/fifa.world.u17", True),
    EspnLeagueRule("Football", r"premiership", "soccer/sco.1", True),
    EspnLeagueRule("Rugby", r"top 14", "rugby/270559", True),
    EspnLeagueRule("Rugby", r"premiership", "rugby/267979", True),
    EspnLeagueRule("Rugby", r"\burc\b|united rugby", "rugby/270557", True),
    EspnLeagueRule("Rugby", r"champions cup", "rugby/271937", True),
    EspnLeagueRule("Rugby", r"challenge cup|challenge europ", "rugby/272073", True),
    EspnLeagueRule("Rugby", r"\bnpc\b|provinces", "rugby/270563", True),
    EspnLeagueRule("Rugby", r"super rugby", "rugby/242041", True),
    EspnLeagueRule(
        "Rugby", r"bledisloe|test[- ]match|tourn[ée]e d'automne|autumn nations|nations series", "rugby/289234", True
    ),
    EspnLeagueRule("Basket-ball", r"\bnba\b", "basketball/nba", True),
]


def _fold(text: str | None) -> str:
    """Lowercase and strip diacritics."""
    return "".join(c for c in unicodedata.normalize("NFD", (text or "").lower()) if unicodedata.category(c) != "Mn")


def _english_name(name: str) -> str:
    """How the scoreboards write a team that has a name of its own in French (« Espagne »: `spain`), else ""."""
    return ENGLISH_TEAM_NAMES.get(re.sub(r"[-'’\s]+", " ", _fold(name)).strip(), "")


def _xmltv_clock(raw: str) -> str:
    """HH:MM of an XMLTV instant (YYYYMMDDHHMMSS +ZZZZ), without converting it."""
    return raw[XMLTV_DAY_END:XMLTV_HOUR_END] + ":" + raw[XMLTV_HOUR_END:XMLTV_MINUTE_CHARS]


def _clock_minutes(clock: str) -> int:
    """Minutes since midnight of an HH:MM time."""
    return int(clock[:2]) * MINUTES_PER_HOUR + int(clock[CLOCK_MINUTES_START:])


def _last_end(start_minute: int, *ends: str) -> str:
    """The latest end (HH:MM) of a broadcast started at that minute, even past midnight; "" when none is given."""
    return max(
        (end for end in ends if end),
        key=lambda end: (_clock_minutes(end) - start_minute) % MINUTES_PER_DAY,
        default="",
    )


def _xmltv_day(raw: str) -> str:
    """YYYY-MM-DD of an XMLTV instant."""
    return f"{raw[:XMLTV_YEAR_END]}-{raw[XMLTV_YEAR_END:XMLTV_MONTH_END]}-{raw[XMLTV_MONTH_END:XMLTV_DAY_END]}"


def _parse_xmltv_instant(xmltv: str) -> datetime.datetime | None:
    """Convert an XMLTV timestamp (`20261024203000 +0200`) to a UTC `datetime`."""
    try:
        dt = datetime.datetime.strptime(xmltv[:XMLTV_SECONDS_END], "%Y%m%d%H%M%S")
        offset = xmltv[XMLTV_OFFSET_START:XMLTV_OFFSET_END]
        delta = datetime.timedelta(hours=int(offset[UTC_OFFSET_HOURS]), minutes=int(offset[UTC_OFFSET_MINUTES]))
        return (dt - delta * (1 if offset[0] == "+" else -1)).replace(tzinfo=datetime.UTC)
    except (ValueError, IndexError, TypeError):
        return None


def _extract_followed_names(obj: Any, depth: int = 0) -> list[str]:
    """Recursively extract fighter names from the `mma` block of `sport-agenda.json`."""
    if depth > FOLLOWED_NAMES_MAX_DEPTH:
        return []
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, list):
        return [n for item in obj for n in _extract_followed_names(item, depth + 1)]
    if isinstance(obj, dict):
        key = next((k for k in ("suivis", "combattants_suivis", "combattants") if obj.get(k)), None)
        if key:
            return _extract_followed_names(obj[key], depth + 1)
        return [obj[k] for k in ("nom", "name") if isinstance(obj.get(k), str)]
    return []


def _fixture_key(title: str) -> str | None:
    """Canonical `home / away` key for two-team fixtures (returns None for tournaments)."""
    sides = [c.strip() for c in re.split(r"\s+[/\-–]\s+", title.lower()) if c.strip()]
    return " / ".join(sides) if len(sides) == 2 else None


def _parse_matchday(subtitle: str, desc: str = "") -> tuple[str | None, int | None]:
    """Extract `(competition_key, matchday_number)` from subtitle or description."""
    match = re.search(r"(\d+)\s*(?:e|ème|re)\s+journée", subtitle.lower())
    if match:
        comp = re.sub(r"[\s\-–·.]*\d+\s*(?:e|ème|re)\s+journée.*$", "", subtitle.lower()).strip(" -–·.")
        return comp, int(match.group(1))
    match = re.search(r"\bjournée (\d+)\b", desc.lower())
    return (subtitle.lower().strip(" -–·."), int(match.group(1))) if match and subtitle.strip() else (None, None)


def _parse_french_date(day_str: str, month_name: str, year_str: str | None, ref: datetime.date) -> datetime.date | None:
    """Resolve `15 novembre [2026]` to the date closest to `ref` when year is omitted."""
    try:
        month_idx = FRENCH_MONTHS.index(month_name) + 1
        if year_str:
            return datetime.date(int(year_str), month_idx, int(day_str))
        return min(
            (datetime.date(ref.year + k, month_idx, int(day_str)) for k in (-1, 0, 1)),
            key=lambda d: abs((d - ref).days),
        )
    except ValueError:
        return None


def _extract_event_dates(desc: str, ref: datetime.date) -> list[tuple[datetime.date, str]]:
    """Extract present/future event dates mentioned in a French program description."""
    lower = desc.lower()
    found: list[tuple[datetime.date | None, str]] = []
    period_re = (
        rf"\bdu (\d{{1,2}})(?:er)?(?: (?:{RX_FRENCH_MONTHS}))?(?: \d{{4}})? "
        rf"au (\d{{1,2}})(?:er)? ({RX_FRENCH_MONTHS})(?: (\d{{4}}))?"
    )
    for m in re.finditer(period_re, lower):
        _first_day, last_day, month, year = m.groups()
        found.append((_parse_french_date(last_day, month, year, ref), "periode"))
    day_re = (
        r"(?:^le|se d[ée]roul(?:e|era|ent|eront)|(?:a|aura|ont|auront) lieu|"
        r"se tien(?:t|dra|nent|dront)|(?:est|sera) disput[ée]e?)(?: le)? "
        rf"(\d{{1,2}})(?:er)? ({RX_FRENCH_MONTHS})(?: (\d{{4}}))?"
    )
    for m in re.finditer(day_re, lower):
        day, month, year = m.groups()
        found.append((_parse_french_date(day, month, year, ref), "jour"))
    return [(d, kind) for d, kind in found if d is not None]


def _close_words(x: str, y: str) -> bool:
    """Whether two single words are one name in two forms (prefix or near-prefix of a long enough word)."""
    if " " in x or " " in y or len(x) < TEAM_KEY_MIN_CHARS or len(y) < TEAM_KEY_MIN_CHARS:
        return False
    prefix = next((i for i, (u, v) in enumerate(zip(x, y)) if u != v), min(len(x), len(y)))
    return (
        x.startswith(y)
        or y.startswith(x)
        or (prefix >= TEAM_KEY_PREFIX_MIN_CHARS and prefix >= TEAM_KEY_PREFIX_MIN_SHARE * min(len(x), len(y)))
    )


def _teams_match(keys_a: set[str], keys_b: set[str]) -> bool:
    """Return True if two normalized team-key sets refer to the same team."""
    return bool(keys_a & keys_b) or any(_close_words(x, y) for x in keys_a for y in keys_b)


def _normalized_title(parsed: ParsedProgram) -> str:
    """Lowercase title with every `-` or `/` separator unified as ` / ` (duplicate detection key)."""
    return re.sub(r"\s*[-/]\s*", " / ", parsed.title.lower())


class TvScheduleState:
    """Settings, reference-calendar state and discard trace shared by the collector stages."""

    def __init__(
        self, cfg: dict, fetch_url: Callable[..., bytes], root: Path, config: dict, today: datetime.date
    ) -> None:
        self.cfg = cfg
        self.fetch_url = fetch_url
        self.root = root
        self.config = config
        self.today = today
        self.sports = {x.lower() for x in cfg.get("sports", [])}
        self.exclude_cats = tuple(cfg.get("exclure_categories", []))
        self.wanted_channels = {n.lower(): i for i, n in enumerate(cfg["chaines"])}
        for parent, extras in EXTRA_CHANNELS_BY_PARENT:
            if parent in self.wanted_channels:
                for name in extras:
                    self.wanted_channels.setdefault(name.lower(), len(self.wanted_channels))
        self.days_ok = {"Rugby": list(RUGBY_WEEKDAYS), **cfg.get("jours_ok", {})}
        try:
            self.paris_tz: ZoneInfo | None = ZoneInfo("Europe/Paris")
        except ZONE_ERRORS:
            self.paris_tz = None

        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        from core import lfp

        self.lfp = lfp
        self.channel_names: dict[str | None, str] = {}
        self.espn_cache: dict[tuple[str, datetime.date], list[ScoreboardMatch] | None] = {}
        self.espn_seasons: dict[str, tuple[datetime.datetime, datetime.datetime]] = {}
        self.mma_agenda: list[str] = []
        self.mma_followed: list[str] = []
        self.mma_calendars: dict[str, list] = {}
        self.l1_schedule: list = []
        self.lfp_matches: list = []
        self.f1_sessions: list = []
        self.tennis_tournaments: dict[str, list[str]] = {}
        self.judo_competitions: list[tuple[str, str, str]] = []
        self.first_airing: dict[str | None, tuple[datetime.datetime, str]] = {}
        self.named_matches: list[NamedMatch] = []
        self.talk_shows: list[dict] = []  # the rows that talk about a team sport instead of showing it
        self.matchdays: dict[tuple[str, str], list[tuple[int, datetime.datetime]]] = {}
        self.replay_marking_sources: set[tuple[str | None, str, str]] = set()
        self.discarded: list[DiscardedProgram] = []
