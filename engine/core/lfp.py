"""Official Ligue 1 and Ligue 2 without any AI: the public API of the LFP site and the keys that match team names.

Used by collectors/football.py (calendar, logos), collectors/tv_schedule.py (TV guide), the builders of the page (match
poster, logos, agenda). The dict keys returned for clubs and matches (`nom`, `court`, `domicile`, `debut`...) are the
French wire contract shared with the page: they are never renamed here.
"""

from __future__ import annotations

import datetime
import json
import re
import unicodedata
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from core.clock import PARIS_TZ, utc_now
from core.dates_fr import date_fr  # the one date formatter (charter "Dates")

API_URL = "https://ma-api.ligue1.fr"
REQUEST_HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh) Dashboard perso", "Accept": "application/json"}
REQUEST_TIMEOUT_SECONDS = 15
LIGUE_1, LIGUE_2 = 1, 4  # the championships of the API
LEAGUE_NAMES = {LIGUE_1: "Ligue 1", LIGUE_2: "Ligue 2"}
CALENDAR_PATH = "/championship-calendar/{championship}"
GAME_WEEK_PATH = "/championship-matches/championship/{championship}/game-week/{week}"
FINISHED = "fullTime"
POINTS = {"V": 3, "N": 1, "D": 0}  # win, draw, loss ("V", "N", "D" are written into the page's form column)
CLOCK_TIME_CHARS = 5  # HH:MM
FORM_LENGTH = 5  # results shown in a team's form
# Words that carry no identity in a club name ("FC", "Stade", "de"...).
GENERIC_WORDS = {
    "fc",
    "as",
    "ac",
    "sc",
    "rc",
    "afc",
    "cf",
    "ogc",
    "aj",
    "sco",
    "club",
    "de",
    "du",
    "des",
    "la",
    "le",
    "les",
    "the",
    "olympique",
    "stade",
    "us",
    "cd",
    "ud",
    "ssc",
    "sv",
    "vfb",
    "vfl",
    "tsg",
    "bsc",
    "fk",
    "sk",
    "bk",
    "rcd",
    "ca",
    "29",
    "1",
    "04",
    "05",
    "09",
}
NAME_ALIASES = {"rennais": "rennes", "brestois": "brest", "lyonnais": "lyon", "stephanois": "etienne"}
PARIS_SG_PATTERN = re.compile(r"paris[\s-]*(saint[\s-]*germain|sg)\b|\bpsg\b")
PARIS_FC_PATTERN = re.compile(r"paris[\s-]*fc\b")


def short_date(day: datetime.date) -> str:
    """ "dim. 1er nov.", "jeu. 12 nov.": date_fr (charter "Dates")."""
    return date_fr(day)


def fetch_json(path: str, timeout: float = REQUEST_TIMEOUT_SECONDS) -> Any:
    """GET a path of the LFP API and decode the JSON answer."""
    request = urllib.request.Request(API_URL + path, headers=REQUEST_HEADERS)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def name_words(name: str | None) -> list[str]:
    """ "Stade Rennais FC" -> ["rennes"]; "Paris-SG" -> ["psg"]; "Le Havre" -> ["havre"]."""
    plain = "".join(c for c in unicodedata.normalize("NFD", (name or "").lower()) if unicodedata.category(c) != "Mn")
    plain = PARIS_SG_PATTERN.sub(" psg ", plain)
    plain = PARIS_FC_PATTERN.sub(" parisfc ", plain)
    words = re.split(r"[^a-z0-9]+", plain)
    return [NAME_ALIASES.get(word, word) for word in words if word and word not in GENERIC_WORDS]


def team_keys(name: str | None) -> list[str]:
    """Keys of a team name: the name without its generic words, then its longest word."""
    words = name_words(name)
    return [" ".join(words), max(words, key=len)] if words else []


def team_key(name: str | None) -> str:
    """The longest meaningful word of a team name ("" when there is none)."""
    words = name_words(name)
    return max(words, key=len) if words else ""


def parse_instant(iso: str) -> datetime.datetime:
    """An ISO instant ending in Z, as an aware datetime."""
    return datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))


def to_paris_time(iso: str) -> datetime.datetime:
    """An ISO instant as Paris time (UTC when the time zone database is missing)."""
    instant = parse_instant(iso)
    return instant.astimezone(PARIS_TZ) if PARIS_TZ else instant


def french_hour(hhmm: str) -> str:
    """ "17:15" -> "17 h 15", "17:00" -> "17 h"."""
    return date_fr(hhmm[:CLOCK_TIME_CHARS])


def french_when(iso: str) -> str:
    """ "Dim. 25 oct., 17 h 15", at Paris time (date_fr, charter "Dates")."""
    text = date_fr(to_paris_time(iso).replace(tzinfo=None))
    return text[:1].upper() + text[1:]


@dataclass(slots=True)
class ClubSummary:
    """One side of a Ligue 1 match in foot-l1.json: display name, short name, every known name, logo and score."""

    name: str | None
    short: str
    names: list[str]
    logo: str | None
    score: int | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of foot-l1.json."""
        return {"nom": self.name, "court": self.short, "noms": self.names, "logo": self.logo, "score": self.score}


@dataclass(slots=True)
class LeagueMatch:
    """A Ligue 1 match as the builders and foot-l1.json read it; `start` is the API's UTC instant, `date` and `time`
    are at Paris time."""

    match_id: str | None
    game_week: int | None
    start: str
    date: str
    time: str
    period: str | None
    live: bool
    minute: Any
    home: ClubSummary
    away: ClubSummary
    channels: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of foot-l1.json."""
        return {
            "id": self.match_id,
            "journee": self.game_week,
            "debut": self.start,
            "date": self.date,
            "heure": self.time,
            "etat": self.period,
            "en_direct": self.live,
            "minute": self.minute,
            "domicile": self.home.to_dict(),
            "exterieur": self.away.to_dict(),
            "chaines": self.channels,
        }


def _club(club: dict[str, Any]) -> ClubSummary:
    """A club of the API reduced to what the page needs: names, short name, logo, score."""
    identity = club.get("clubIdentity") or {}
    short = identity.get("officialName") or identity.get("shortName") or identity.get("name") or ""
    names = {
        identity.get("displayName"),
        identity.get("name"),
        identity.get("shortName"),
        identity.get("officialName"),
        identity.get("businessName"),
    }
    return ClubSummary(
        name=identity.get("displayName") or identity.get("name"),
        short="Paris-SG" if short == "Paris Saint-Germain" else short,
        names=[name for name in names if name],
        logo=((identity.get("assets") or {}).get("logo") or {}).get("small"),
        score=club.get("score"),
    )


def club_summary(club: dict[str, Any]) -> dict[str, Any]:
    """A club of the API reduced to what the page needs: names, short name, logo, score."""
    return _club(club).to_dict()


def normalize_match(match: dict[str, Any]) -> dict[str, Any]:
    """A match of the API as the dict the builders read."""
    start = to_paris_time(match["date"])
    channels = [
        ((b.get("name") or {}).get("fr-FR") or b.get("code"))
        for b in ((match.get("broadcasters") or {}).get("local") or [])
    ]
    return LeagueMatch(
        match_id=match.get("matchId"),
        game_week=match.get("gameWeekNumber"),
        start=match["date"],
        date=start.date().isoformat(),
        time=start.strftime("%H:%M"),
        period=match.get("period"),
        live=bool(match.get("isLive")),
        minute=match.get("matchTime"),
        home=_club(match.get("home") or {}),
        away=_club(match.get("away") or {}),
        channels=[c for c in channels if c],
    ).to_dict()


def _game_week_matches(week: int, championship: int) -> list[dict[str, Any]]:
    return fetch_json(GAME_WEEK_PATH.format(week=week, championship=championship)).get("matches", [])


def game_weeks(championship: int) -> dict[str, dict[str, Any]]:
    """The game weeks of the season, by number."""
    weeks: dict[str, dict[str, Any]] = fetch_json(CALENDAR_PATH.format(championship=championship))["gameWeeks"]
    return weeks


def league_name(calendar: Mapping[str, Any]) -> str:
    """The league of a stored calendar (foot-l1.json), which names it only when it is not Ligue 1."""
    return str(calendar.get("ligue") or LEAGUE_NAMES[LIGUE_1])


def matches_around(
    before: int = 1, after: int = 1, now: datetime.datetime | None = None, championship: int = LIGUE_1
) -> tuple[list[dict[str, Any]], int]:
    """Matches of a league in its current game week, the `before` previous ones and the `after` next ones.

    Returns (matches sorted by start, number of the current game week).
    """
    now = now or utc_now()
    weeks = game_weeks(championship)
    numbers = sorted(int(key) for key in weeks)
    marker = now.strftime("%Y-%m-%dT%H:%M")
    current = next(
        (n for n in numbers if (weeks[str(n)].get("displayEndDate") or weeks[str(n)].get("endDate") or "") >= marker),
        numbers[-1],
    )
    found: list[dict[str, Any]] = []
    for week in range(max(numbers[0], current - before), min(numbers[-1], current + after) + 1):
        found += [normalize_match(m) for m in _game_week_matches(week, championship) if m.get("date")]
    return sorted(found, key=lambda match: match["debut"]), current


@dataclass(slots=True)
class _TeamRecord:
    club: dict[str, Any]
    points: int = 0
    played: int = 0
    goals_for: int = 0
    goals_against: int = 0
    wins: int = 0
    draws: int = 0
    losses: int = 0
    form: list[str] = field(default_factory=list)


def _record_result(record: _TeamRecord, scored: int, conceded: int) -> None:
    result = "V" if scored > conceded else "D" if scored < conceded else "N"
    record.played += 1
    record.goals_for += scored
    record.goals_against += conceded
    record.points += POINTS[result]
    if result == "V":
        record.wins += 1
    elif result == "D":
        record.losses += 1
    else:
        record.draws += 1
    record.form.append(result)


def standings(
    up_to_week: int, raw_weeks: dict[int, list[dict[str, Any]]] | None = None, championship: int = LIGUE_1
) -> list[dict[str, Any]]:
    """The table of a league recomputed from the official scores of finished matches (game weeks 1 to `up_to_week`).

    Points, then goal difference, then goals scored. The public API has no standings route; the computation is checked
    against `gameWeekStartingRank` (official rank before the game week). `raw_weeks`: {number: raw matches}.
    Each row: rank, club, points, played, wins, draws, losses, difference, goals for and against, and the form
    (last five results, V / N / D, the most recent last).
    """
    records: dict[Any, _TeamRecord] = {}
    for week in range(1, up_to_week + 1):
        raw = (raw_weeks or {}).get(week)
        if raw is None:
            raw = _game_week_matches(week, championship)
        for match in sorted(raw, key=lambda m: m.get("date") or ""):
            home, away = match.get("home") or {}, match.get("away") or {}
            if (
                match.get("period") != FINISHED
                or not isinstance(home.get("score"), int)
                or not isinstance(away.get("score"), int)
            ):
                continue
            for team, other in ((home, away), (away, home)):
                record = records.setdefault(team.get("clubId"), _TeamRecord(club_summary(team)))
                _record_result(record, team["score"], other["score"])
    ranked = sorted(
        records.values(),
        key=lambda r: (-r.points, -(r.goals_for - r.goals_against), -r.goals_for, r.club["court"]),
    )
    return [
        {
            "rang": rank,
            "club": r.club,
            "points": r.points,
            "joues": r.played,
            "diff": r.goals_for - r.goals_against,
            "buts": r.goals_for,
            "encaisses": r.goals_against,
            "v": r.wins,
            "n": r.draws,
            "d": r.losses,
            "forme": r.form[-FORM_LENGTH:],
        }
        for rank, r in enumerate(ranked, start=1)
    ]


def is_same_team(name: str, club: dict[str, Any]) -> bool:
    """Whether the name (TV guide, routine) designates this LFP club."""
    keys = set(team_keys(name))
    return bool(keys) and any(keys & set(team_keys(n)) for n in club.get("noms") or [club.get("nom", "")])


# National teams, all sports: ESPN name -> French name. collectors/football.py files each team's flag under its English
# name, its French name and the other forms below (logos-equipes.json, "selections" part), so that Winamax ("Pays de
# Galles"), the press or Pinnacle ("Wales") find it. The 217 national teams of ESPN.
NATIONAL_TEAMS_FR = {
    "Afghanistan": "Afghanistan",
    "Albania": "Albanie",
    "Algeria": "Algérie",
    "American Samoa": "Samoa américaines",
    "Andorra": "Andorre",
    "Angola": "Angola",
    "Anguilla": "Anguilla",
    "Antigua and Barbuda": "Antigua-et-Barbuda",
    "Argentina": "Argentine",
    "Armenia": "Arménie",
    "Aruba": "Aruba",
    "Australia": "Australie",
    "Austria": "Autriche",
    "Azerbaijan": "Azerbaïdjan",
    "Bahamas": "Bahamas",
    "Bahrain": "Bahreïn",
    "Bangladesh": "Bangladesh",
    "Barbados": "Barbade",
    "Belarus": "Biélorussie",
    "Belgium": "Belgique",
    "Belize": "Belize",
    "Benin": "Bénin",
    "Bermuda": "Bermudes",
    "Bhutan": "Bhoutan",
    "Bolivia": "Bolivie",
    "Bonaire": "Bonaire",
    "Bosnia-Herzegovina": "Bosnie-Herzégovine",
    "Botswana": "Botswana",
    "Brazil": "Brésil",
    "British Virgin Islands": "Îles Vierges britanniques",
    "Brunei Darussalam": "Brunei",
    "Bulgaria": "Bulgarie",
    "Burkina Faso": "Burkina Faso",
    "Burundi": "Burundi",
    "Cambodia": "Cambodge",
    "Cameroon": "Cameroun",
    "Canada": "Canada",
    "Cape Verde": "Cap-Vert",
    "Cayman Islands": "Îles Caïmans",
    "Central African Republic": "Centrafrique",
    "Chad": "Tchad",
    "Chile": "Chili",
    "China": "Chine",
    "Chinese Taipei": "Taipei chinois",
    "Colombia": "Colombie",
    "Comoros": "Comores",
    "Congo": "Congo",
    "Congo DR": "RD Congo",
    "Cook Islands": "Îles Cook",
    "Costa Rica": "Costa Rica",
    "Croatia": "Croatie",
    "Cuba": "Cuba",
    "Curaçao": "Curaçao",
    "Cyprus": "Chypre",
    "Czechia": "Tchéquie",
    "Denmark": "Danemark",
    "Djibouti": "Djibouti",
    "Dominica": "Dominique",
    "Dominican Republic": "République dominicaine",
    "Ecuador": "Équateur",
    "Egypt": "Égypte",
    "El Salvador": "Salvador",
    "England": "Angleterre",
    "Equatorial Guinea": "Guinée équatoriale",
    "Eritrea": "Érythrée",
    "Estonia": "Estonie",
    "Eswatini": "Eswatini",
    "Ethiopia": "Éthiopie",
    "Faroe Islands": "Îles Féroé",
    "Fiji": "Fidji",
    "Finland": "Finlande",
    "France": "France",
    "French Guiana": "Guyane",
    "Gabon": "Gabon",
    "Gambia": "Gambie",
    "Georgia": "Géorgie",
    "Germany": "Allemagne",
    "Ghana": "Ghana",
    "Gibraltar": "Gibraltar",
    "Greece": "Grèce",
    "Grenada": "Grenade",
    "Guadeloupe": "Guadeloupe",
    "Guam": "Guam",
    "Guatemala": "Guatemala",
    "Guinea": "Guinée",
    "Guinea-Bissau": "Guinée-Bissau",
    "Guyana": "Guyana",
    "Haiti": "Haïti",
    "Honduras": "Honduras",
    "Hong Kong": "Hong Kong",
    "Hungary": "Hongrie",
    "Iceland": "Islande",
    "India": "Inde",
    "Indonesia": "Indonésie",
    "Iran": "Iran",
    "Iraq": "Irak",
    "Israel": "Israël",
    "Italy": "Italie",
    "Ivory Coast": "Côte d'Ivoire",
    "Jamaica": "Jamaïque",
    "Japan": "Japon",
    "Jordan": "Jordanie",
    "Kazakhstan": "Kazakhstan",
    "Kenya": "Kenya",
    "Kosovo": "Kosovo",
    "Kuwait": "Koweït",
    "Kyrgyz Republic": "Kirghizistan",
    "Laos": "Laos",
    "Latvia": "Lettonie",
    "Lebanon": "Liban",
    "Lesotho": "Lesotho",
    "Liberia": "Liberia",
    "Libya": "Libye",
    "Liechtenstein": "Liechtenstein",
    "Lithuania": "Lituanie",
    "Luxembourg": "Luxembourg",
    "Macau": "Macao",
    "Madagascar": "Madagascar",
    "Malawi": "Malawi",
    "Malaysia": "Malaisie",
    "Maldives": "Maldives",
    "Mali": "Mali",
    "Malta": "Malte",
    "Martinique": "Martinique",
    "Mauritania": "Mauritanie",
    "Mauritius": "Maurice",
    "Mexico": "Mexique",
    "Moldova": "Moldavie",
    "Mongolia": "Mongolie",
    "Montenegro": "Monténégro",
    "Montserrat": "Montserrat",
    "Morocco": "Maroc",
    "Mozambique": "Mozambique",
    "Myanmar": "Birmanie",
    "Namibia": "Namibie",
    "Nepal": "Népal",
    "Netherlands": "Pays-Bas",
    "New Caledonia": "Nouvelle-Calédonie",
    "New Zealand": "Nouvelle-Zélande",
    "Nicaragua": "Nicaragua",
    "Niger": "Niger",
    "Nigeria": "Nigeria",
    "North Korea": "Corée du Nord",
    "North Macedonia": "Macédoine du Nord",
    "Northern Ireland": "Irlande du Nord",
    "Norway": "Norvège",
    "Oman": "Oman",
    "Pakistan": "Pakistan",
    "Palestine": "Palestine",
    "Panama": "Panama",
    "Papua New Guinea": "Papouasie-Nouvelle-Guinée",
    "Paraguay": "Paraguay",
    "Peru": "Pérou",
    "Philippines": "Philippines",
    "Poland": "Pologne",
    "Portugal": "Portugal",
    "Puerto Rico": "Porto Rico",
    "Qatar": "Qatar",
    "Republic of Ireland": "Irlande",
    "Romania": "Roumanie",
    "Russia": "Russie",
    "Rwanda": "Rwanda",
    "Samoa": "Samoa",
    "San Marino": "Saint-Marin",
    "Sao Tome and Principe": "Sao Tomé-et-Principe",
    "Saudi Arabia": "Arabie saoudite",
    "Scotland": "Écosse",
    "Senegal": "Sénégal",
    "Serbia": "Serbie",
    "Seychelles": "Seychelles",
    "Sierra Leone": "Sierra Leone",
    "Singapore": "Singapour",
    "Sint Maarten": "Saint-Martin néerlandais",
    "Slovakia": "Slovaquie",
    "Slovenia": "Slovénie",
    "Solomon Islands": "Îles Salomon",
    "Somalia": "Somalie",
    "South Africa": "Afrique du Sud",
    "South Korea": "Corée du Sud",
    "South Sudan": "Soudan du Sud",
    "Spain": "Espagne",
    "Sri Lanka": "Sri Lanka",
    "St. Kitts and Nevis": "Saint-Christophe-et-Niévès",
    "St. Lucia": "Sainte-Lucie",
    "St. Martin": "Saint-Martin",
    "St. Vincent and the Grenadines": "Saint-Vincent-et-les-Grenadines",
    "Sudan": "Soudan",
    "Suriname": "Suriname",
    "Sweden": "Suède",
    "Switzerland": "Suisse",
    "Syria": "Syrie",
    "Tahiti": "Tahiti",
    "Tajikistan": "Tadjikistan",
    "Tanzania": "Tanzanie",
    "Thailand": "Thaïlande",
    "Timor-Leste": "Timor oriental",
    "Togo": "Togo",
    "Tonga": "Tonga",
    "Trinidad and Tobago": "Trinité-et-Tobago",
    "Tunisia": "Tunisie",
    "Turkmenistan": "Turkménistan",
    "Turks and Caicos Islands": "Îles Turques-et-Caïques",
    "Türkiye": "Turquie",
    "US Virgin Islands": "Îles Vierges des États-Unis",
    "Uganda": "Ouganda",
    "Ukraine": "Ukraine",
    "United Arab Emirates": "Émirats arabes unis",
    "United States": "États-Unis",
    "Uruguay": "Uruguay",
    "Uzbekistan": "Ouzbékistan",
    "Vanuatu": "Vanuatu",
    "Venezuela": "Venezuela",
    "Vietnam": "Viêt Nam",
    "Wales": "Pays de Galles",
    "Yemen": "Yémen",
    "Zambia": "Zambie",
    "Zimbabwe": "Zimbabwe",
}
NATIONAL_TEAM_ALIASES = {  # other forms of the same name, in French or English
    "Bosnia-Herzegovina": ["Bosnie", "Bosnia and Herzegovina"],
    "Czechia": ["République tchèque", "Czech Republic"],
    "Türkiye": ["Turkey"],
    "Netherlands": ["Hollande", "Holland"],
    "Republic of Ireland": ["République d'Irlande", "Ireland"],
    "North Macedonia": ["Macédoine", "Macedonia"],
    "United States": ["USA"],
    "Ivory Coast": ["Côte-d'Ivoire", "Cote d'Ivoire"],
    "Congo DR": ["République démocratique du Congo", "DR Congo", "Congo RD"],
    "Congo": ["République du Congo"],
    "Central African Republic": ["République centrafricaine"],
    "Eswatini": ["Swaziland"],
    "Kyrgyz Republic": ["Kirghizstan", "Kyrgyzstan"],
    "Chinese Taipei": ["Taïwan"],
    "Cape Verde": ["Cabo Verde"],
    "Belarus": ["Bélarus"],
    "South Korea": ["Korea Republic"],
    "North Korea": ["Korea DPR"],
    "Vietnam": ["Vietnam"],
    "Brunei Darussalam": ["Brunei"],
    "St. Kitts and Nevis": ["Saint-Kitts-et-Nevis"],
    "Sao Tome and Principe": ["São Tomé-et-Príncipe"],
    "Moldova": ["Moldova"],
    "Myanmar": ["Myanmar"],
    "Timor-Leste": ["Timor-Leste"],
    "Kosovo": ["Kosova"],
}


def national_team_names(name: str | None) -> list[str]:
    """French name and other forms of a national team from its ESPN name ("Wales" -> "Pays de Galles"), or []."""
    if not name:
        return []
    candidates = [NATIONAL_TEAMS_FR.get(name), *NATIONAL_TEAM_ALIASES.get(name, [])]
    return [x for x in candidates if x]
