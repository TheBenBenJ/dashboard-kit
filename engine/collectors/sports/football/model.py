"""Constants, league tables, flag codes and small pure helpers of the football collector."""

from __future__ import annotations

import datetime
import http.client
import re
import unicodedata
from typing import Any

JsonDict = dict[str, Any]


SOURCE_ERRORS = (OSError, ValueError, http.client.HTTPException, KeyError, IndexError, TypeError, AttributeError)

ESPN = "https://site.api.espn.com/apis/site/v2/sports/"
FIGHT_CENTER_URL = "https://site.web.api.espn.com/apis/common/v3/sports/mma/{}/fightcenter/{}?region=us&lang=en"
JOLPICA = "https://api.jolpi.ca/ergast/f1/"
FLAG_URL = "https://a.espncdn.com/i/teamlogos/countries/500/{}.png"
SOURCE_TIMEOUT_SECONDS = 20
FRANCE_TEAM_ID = 478

SECONDS_PER_HOUR = 3600
SECONDS_PER_DAY = 24 * SECONDS_PER_HOUR
LOGOS_MAX_AGE_SECONDS = 6 * SECONDS_PER_DAY
MMA_REFRESH_SECONDS = 2 * SECONDS_PER_HOUR
MMA_NIGHT_STARTED_SECONDS = 2 * SECONDS_PER_HOUR
MMA_NIGHT_RUNNING_SECONDS = 14 * SECONDS_PER_HOUR
MMA_LOOKBACK_DAYS = 21
MMA_LOOKAHEAD_DAYS = 62
MMA_UPCOMING_NIGHTS = 4
MMA_PAST_NIGHTS = 3
UNKNOWN_AGE_SECONDS = 1e9
MATCH_LIVE_GRACE = datetime.timedelta(hours=3)
LAST_RESULTS_SHOWN = 3
PODIUM_SIZE = 3
DEFAULT_RACE_TIME = "12:00:00Z"
STANDINGS_ERROR_MAX_CHARS = 80
FAILURE_ERROR_MAX_CHARS = 160
LFP_CHAMPIONSHIPS = (1, 4)

LOGO_GROUPS = ("football", "basket", "rugby", "mma", "selections")
FOOTBALL_LEAGUES = [
    "eng.1",
    "esp.1",
    "ita.1",
    "ger.1",
    "por.1",
    "ned.1",
    "bel.1",
    "sco.1",
    "tur.1",
    "uefa.champions",
    "uefa.europa",
    "uefa.europa.conf",
    "fifa.world",
]
RUGBY_LEAGUES = [
    "270559",
    "267979",
    "270557",
    "271937",
    "270563",
    "242041",
]
NATIONAL_TEAM_LEAGUES = [
    "fifa.friendly",
    "uefa.nations",
    "fifa.worldq.caf",
    "fifa.worldq.afc",
    "fifa.worldq.concacaf",
    "fifa.worldq.ofc",
    "concacaf.nations.league",
]
BLEUS_RESULT_LEAGUES = ("uefa.nations", "fifa.friendly", "fifa.worldq.uefa", "uefa.euroq", "fifa.world", "uefa.euro")

COUNTRY_FLAG_CODES: dict[str | None, str] = {
    "Australia": "aus",
    "China": "chn",
    "Japan": "jpn",
    "USA": "usa",
    "United States": "usa",
    "Canada": "can",
    "Monaco": "mon",
    "Spain": "esp",
    "Austria": "aut",
    "UK": "gbr",
    "United Kingdom": "gbr",
    "Great Britain": "gbr",
    "Belgium": "bel",
    "Hungary": "hun",
    "Netherlands": "ned",
    "Italy": "ita",
    "Azerbaijan": "aze",
    "Malaysia": "mas",
    "Singapore": "sgp",
    "Mexico": "mex",
    "Brazil": "bra",
    "Qatar": "qat",
    "UAE": "uae",
    "United Arab Emirates": "uae",
    "Bahrain": "bhr",
    "Saudi Arabia": "ksa",
    "France": "fra",
    "Germany": "ger",
    "Portugal": "por",
}
NATIONALITY_FLAG_CODES: dict[str | None, str] = {
    "British": "gbr",
    "English": "eng",
    "Dutch": "ned",
    "French": "fra",
    "Italian": "ita",
    "Monegasque": "mon",
    "Spanish": "esp",
    "Australian": "aus",
    "German": "ger",
    "Mexican": "mex",
    "Canadian": "can",
    "Thai": "tha",
    "Japanese": "jpn",
    "Chinese": "chn",
    "Finnish": "fin",
    "Danish": "den",
    "American": "usa",
    "Brazilian": "bra",
    "Argentine": "arg",
    "Argentinian": "arg",
    "New Zealander": "nzl",
    "Swiss": "sui",
    "Polish": "pol",
    "Russian": "rus",
    "Swedish": "swe",
    "Colombian": "col",
    "Venezuelan": "ven",
    "Indian": "ind",
    "Belgian": "bel",
    "Austrian": "aut",
    "Portuguese": "por",
    "Irish": "irl",
    "Czech": "cze",
    "Hungarian": "hun",
}
F1_SESSIONS = [
    ("FirstPractice", "Essais 1"),
    ("SecondPractice", "Essais 2"),
    ("ThirdPractice", "Essais 3"),
    ("SprintQualifying", "Qualifications sprint"),
    ("SprintShootout", "Qualifications sprint"),
    ("Sprint", "Sprint"),
    ("Qualifying", "Qualifications"),
]

MMA_ORGANISATIONS = [
    ("ufc", "UFC"),
    ("pfl", "PFL"),
]
DEFAULT_FOLLOWED_FIGHTERS = [
    "Ciryl Gane",
    "Benoît Saint-Denis",
    "Manon Fiorot",
    "Nassourdine Imavov",
    "Cédric Doumbè",
    "Jon Jones",
    "Conor McGregor",
    "Alex Pereira",
    "Islam Makhachev",
    "Ilia Topuria",
    "Israel Adesanya",
    "Khamzat Chimaev",
    "Tom Aspinall",
    "Alexander Volkanovski",
    "Max Holloway",
    "Charles Oliveira",
    "Sean O'Malley",
    "Merab Dvalishvili",
    "Valentina Shevchenko",
    "Zhang Weili",
    "Kayla Harrison",
    "Amanda Nunes",
    "Francis Ngannou",
    "Jiří Procházka",
    "Dricus du Plessis",
]


def flag_url(code: str | None) -> str | None:
    """URL of an ESPN flag, None when the country is unknown."""
    return FLAG_URL.format(code) if code else None


def strip_accents(text: str | None) -> str:
    """Lower-cased text without accents: the key to compare fighter names across sources."""
    decomposed = unicodedata.normalize("NFD", (text or "").lower())
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn").strip()


def to_utc_minutes(iso: Any) -> str | None:

    try:
        instant = datetime.datetime.fromisoformat(re.sub(r"\.\d+", "", str(iso)).replace("Z", "+00:00"))
        return instant.astimezone(datetime.UTC).strftime("%Y-%m-%dT%H:%MZ")
    except ValueError:
        return None
