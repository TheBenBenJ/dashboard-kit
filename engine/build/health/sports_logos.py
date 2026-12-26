"""Team logo resolution and country, city, competition, and Grand Prix name translations."""

from __future__ import annotations

import datetime
import json
import re
import sys
from types import ModuleType
from typing import Any

from build.context import DAY_DATA, INCIDENTS, ROOT, date_fr
from build.store_incidents import report_store_failure
from core.paths import store_path

COUNTRIES_FR = {
    "italie": "italy",
    "espagne": "spain",
    "allemagne": "germany",
    "angleterre": "england",
    "pays bas": "netherlands",
    "belgique": "belgium",
    "croatie": "croatia",
    "suisse": "switzerland",
    "bresil": "brazil",
    "argentine": "argentina",
    "etats unis": "united states",
    "ecosse": "scotland",
    "pays galles": "wales",
    "irlande": "ireland",
    "autriche": "austria",
    "danemark": "denmark",
    "suede": "sweden",
    "norvege": "norway",
    "pologne": "poland",
    "turquie": "turkey",
    "grece": "greece",
    "hongrie": "hungary",
    "republique tcheque": "czechia",
    "serbie": "serbia",
    "maroc": "morocco",
    "algerie": "algeria",
    "tunisie": "tunisia",
    "senegal": "senegal",
    "cameroun": "cameroon",
    "japon": "japan",
    "coree sud": "south korea",
    "mexique": "mexico",
    "colombie": "colombia",
    "islande": "iceland",
    "finlande": "finland",
    "slovaquie": "slovakia",
    "slovenie": "slovenia",
    "roumanie": "romania",
    "bulgarie": "bulgaria",
    "albanie": "albania",
    "georgie": "georgia",
    "chypre": "cyprus",
    "ukraine": "ukraine",
    # Foreign clubs under their French names (TV guide, betting)
    "naples": "napoli",
    "parme": "parma",
    "turin": "torino",
    "genes": "genoa",
    "bologne": "bologna",
    "florence": "fiorentina",
    "venise": "venezia",
    "rome": "roma",
    "seville": "sevilla",
    "betis seville": "real betis",
    "barcelone": "barcelona",
    "atletico madrid": "atletico madrid",
    "cologne": "koln",
    "mayence": "mainz",
    "sporting lisbonne": "sporting cp",
    "bruges": "club brugge",
    "anvers": "antwerp",
    "eindhoven": "psv eindhoven",
    "psv": "psv eindhoven",
    "ajax amsterdam": "ajax",
    "glasgow rangers": "rangers",
    "milan": "ac milan",
    "inter milan": "internazionale",
    "inter": "internazionale",
    "bayern": "bayern munich",
    "munich": "bayern munich",
}

_CLUB_CITY_KEYS = {
    "naples",
    "parme",
    "turin",
    "genes",
    "bologne",
    "florence",
    "venise",
    "rome",
    "seville",
    "barcelone",
    "cologne",
    "mayence",
    "bruges",
    "anvers",
    "eindhoven",
    "milan",
    "inter",
    "bayern",
    "munich",
}

TEAM_LOGO_GROUPS: dict[str | None, str] = {
    "Football": "football",
    "Basket-ball": "basket",
    "Basket": "basket",
    "Rugby": "rugby",
    "MMA": "mma",
}
_LOGOS: dict[str | None, Any] = {}

COUNTRIES_EN_TO_FR: dict[Any, str] = {
    "Italy": "Italie",
    "Türkiye": "Turquie",
    "Turkey": "Turquie",
    "Belgium": "Belgique",
    "Spain": "Espagne",
    "Germany": "Allemagne",
    "Croatia": "Croatie",
    "Iceland": "Islande",
    "Azerbaijan": "Azerbaïdjan",
    "Morocco": "Maroc",
    "Sweden": "Suède",
    "Norway": "Norvège",
    "Senegal": "Sénégal",
    "Iraq": "Irak",
    "England": "Angleterre",
    "Netherlands": "Pays-Bas",
    "Switzerland": "Suisse",
    "Austria": "Autriche",
    "Poland": "Pologne",
    "Denmark": "Danemark",
    "Scotland": "Écosse",
    "Wales": "Pays de Galles",
    "Greece": "Grèce",
    "Israel": "Israël",
    "Brazil": "Brésil",
    "Argentina": "Argentine",
    "United States": "États-Unis",
    "USA": "États-Unis",
    "Mexico": "Mexique",
    "Japan": "Japon",
    "UAE": "Émirats arabes unis",
    "Singapore": "Singapour",
    "Australia": "Australie",
    "China": "Chine",
    "Saudi Arabia": "Arabie saoudite",
    "Bahrain": "Bahreïn",
    "Hungary": "Hongrie",
    "UK": "Royaume-Uni",
    "Great Britain": "Royaume-Uni",
    "Italy (F1)": "Italie",
    "Czechia": "Tchéquie",
    "Republic of Ireland": "Irlande",
    "Northern Ireland": "Irlande du Nord",
    "Kazakhstan": "Kazakhstan",
    "Gibraltar": "Gibraltar",
    "Cyprus": "Chypre",
    "Slovenia": "Slovénie",
    "Slovakia": "Slovaquie",
    "Romania": "Roumanie",
    "Serbia": "Serbie",
    "Albania": "Albanie",
    "Georgia": "Géorgie",
    "Finland": "Finlande",
    "Ukraine": "Ukraine",
    "Portugal": "Portugal",
    "Qatar": "Qatar",
    "Canada": "Canada",
    "Monaco": "Monaco",
    "Paraguay": "Paraguay",
    "France": "France",
}

CITIES_EN_TO_FR: dict[Any, str] = {
    "Milano": "Milan",
    "Roma": "Rome",
    "Torino": "Turin",
    "Napoli": "Naples",
    "München": "Munich",
    "Köln": "Cologne",
    "Wien": "Vienne",
    "Lisboa": "Lisbonne",
    "Mexico City": "Mexico",
    "São Paulo": "São Paulo",
    "Abu Dhabi": "Abou Dabi",
    "Marina Bay": "Singapour",
    "Austin": "Austin",
    "Lusail": "Lusail",
    "Riyadh": "Riyad",
    "Kuala Lumpur": "Kuala Lumpur",
}

COMPETITIONS_EN: dict[Any, str] = {
    "UEFA Nations League": "Ligue des nations",
    "FIFA World Cup Qualifying - UEFA": "Qualifications Coupe du monde",
    "FIFA World Cup": "Coupe du monde",
    "International Friendly": "Match amical",
    "UEFA European Championship Qualifying": "Qualifications Euro",
    "UEFA European Championship": "Euro",
}

GP_FR = [
    ("United States", "des États-Unis"),
    ("Mexico City", "de Mexico"),
    ("Brazil", "du Brésil"),
    ("São Paulo", "de São Paulo"),
    ("Las Vegas", "de Las Vegas"),
    ("Qatar", "du Qatar"),
    ("Abu Dhabi", "d'Abou Dabi"),
    ("Singapore", "de Singapour"),
    ("Japan", "du Japon"),
    ("Azerbaijan", "d'Azerbaïdjan"),
    ("Ital", "d'Italie"),
    ("Dutch", "des Pays-Bas"),
    ("Hungar", "de Hongrie"),
    ("Belgian", "de Belgique"),
    ("British", "de Grande-Bretagne"),
    ("Austria", "d'Autriche"),
    ("Spanish", "d'Espagne"),
    ("Barcelona", "de Barcelone"),
    ("Madrid", "de Madrid"),
    ("Canad", "du Canada"),
    ("Monaco", "de Monaco"),
    ("Miami", "de Miami"),
    ("Emilia", "d'Émilie-Romagne"),
    ("Saudi", "d'Arabie saoudite"),
    ("Bahrain", "de Bahreïn"),
    ("Chinese", "de Chine"),
    ("Australian", "d'Australie"),
]


def _ligue1_data() -> ModuleType:
    """Import and return the root `lfp` module."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from core import lfp

    return lfp


def team_logo(sport: str | None, name: str) -> Any:
    """Look up a team crest or national flag URL in logos-equipes.json."""
    if not _LOGOS:
        try:
            _LOGOS.update(json.loads(store_path("logos-equipes.json").read_text(encoding="utf-8")))
        except FileNotFoundError:
            _LOGOS["vide"] = True
        except (OSError, ValueError) as error:
            report_store_failure(INCIDENTS, "foot", "logos-equipes.json", "Logos des équipes", error)
            _LOGOS["vide"] = True
    lfp = _ligue1_data()
    group = _LOGOS.get(TEAM_LOGO_GROUPS.get(sport, sport), {})
    for candidate in (name, COUNTRIES_FR.get(" ".join(lfp.name_words(name)), "")):
        for key in lfp.team_keys(candidate):
            if key in group:
                return group[key]
    selections = _LOGOS.get("selections", {})
    for key in lfp.team_keys(name):
        if key in selections:
            return selections[key]
    country = " ".join(lfp.name_words(name))
    if country == "france" or (country in COUNTRIES_FR and country not in _CLUB_CITY_KEYS):
        flags = _LOGOS.get("football", {})
        for key in lfp.team_keys(COUNTRIES_FR.get(country, country)):
            if key in flags and "countries" in flags[key]:
                return flags[key]
    return None


def teams_in_title(title: str | None) -> list[str] | None:
    """Extract two team names from a match title like 'Rennes / Lyon' or 'France - Italie'."""
    match = re.match(r"^(.{2,40}?)\s+[/\-–]\s+(.{2,40})$", (title or "").strip())
    if not match or re.search(r"multiplex", title or "", re.I):
        return None
    return [match.group(1).strip(), match.group(2).strip()]


def apply_logos(items: list[dict[str, Any]], sport: str | None = None, title_key: str = "titre") -> None:
    """Populate `logos` on TV or betting items from their title team names."""
    for item in items:
        if item.get("logos"):
            continue
        teams = teams_in_title(str(item.get(title_key, "")).split(" : ")[0])
        if teams:
            logos = [team_logo(sport or item.get("sport"), team) for team in teams]
            if any(logos):
                item["logos"] = logos


def grand_prix_name(name: str | None) -> str:
    """Translate an English Grand Prix name to French."""
    return next((f"Grand Prix {fr}" for en, fr in GP_FR if en.lower() in (name or "").lower()), name or "Grand Prix")


def relative_day(day: datetime.date, hhmm: str = "") -> str:
    """Format a near future date as 'Aujourd'hui', 'Ce soir', 'Demain', or 'Dim. 22 nov.'."""
    delta = (day - max(datetime.date.fromisoformat(DAY_DATA["date"]), datetime.date.today())).days
    if delta == 0:
        return "Ce soir" if hhmm >= "18:00" else "Aujourd'hui"
    if delta == 1:
        return "Demain"
    txt = date_fr(day)
    return txt[:1].upper() + txt[1:]
