"""Constants, URLs, vocabulary tables and data shapes of the lineups collector."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any

from core.local_ai import SERVER_URL
from core.owner import owner

UA = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/130 Safari/537.36"
    )
}
ESPN = "https://site.api.espn.com/apis/site/v2/sports/soccer"
CLUB = owner().club
CLUB_TEAM_ID = CLUB.team_id
# The club's page can list none of its matches: the Ligue 1 and football indexes are read next.
RDJ_PAGES = [
    *([CLUB.forecast_page] if CLUB.forecast_page else []),
    "https://www.ruedesjoueurs.com/",
    "https://www.ruedesjoueurs.com/pronostics/ligue-1-937873.html",
    "https://www.ruedesjoueurs.com/pronostics/foot.html",
]
# Ouest-France blocks article scraping (anti-bot), but its sport RSS feed is open.
OF_RSS = "https://www.ouest-france.fr/rss/sport"
LOCAL_MODEL_URL = SERVER_URL + "/v1"
HTTP_TIMEOUT_S = 15
SECONDS_PER_HOUR = 3600
MATCH_OVER_AFTER_HOURS = 4  # a fixture stays "next" until this long after kickoff
OFFICIAL_SHEET_LEAD_HOURS = 100 / 60  # official lineups are polled from 100 minutes before kickoff
OFFICIAL_SHEET_STOP_HOURS = 0.25  # ... until 15 minutes after, once an official sheet is known
PROBABLE_WINDOW_HOURS = 36  # probable lineups are looked up this long before kickoff
ARTICLE_WINDOW_HOURS = 36
ARTICLE_LOOKBACK_HOURS = 36  # matchday articles: published up to 36 h before kickoff
ARTICLE_LOOKAHEAD_HOURS = 3  # ... and up to 3 h after
SQUAD_LOOKAHEAD_HOURS = 36  # the club publishes its squad the day of the match, or the day before an early one
SQUAD_LINES = 4  # goalkeepers, defenders, midfielders, forwards: the blocks of the club's squad article
SQUAD_MAX_AGE_DAYS = 1  # a squad article without the match date is published the day of the match or the day before
SCHEDULE_REFRESH_MINUTES = 360
SQUAD_REFRESH_MINUTES = 60  # rosters and Rue des joueurs are read at most once an hour
STARTING_ELEVEN = 11
ISO_DATE_CHARS = 10  # YYYY-MM-DD
RECENT_ARTICLES_KEPT = 3
SOURCE_REFRESH_MINUTES = 30
MAX_PRESS_READ_ATTEMPTS = 3  # a doubtful press reading is retried this many times
PRESS_READING_BUDGET_SECONDS = 30  # `refresh.py` enforces a 60 s timeout on the collector
SQUAD_LINKS_READ = 4
SQUAD_NAME_MAX_CHARS = 40
SQUAD_MIN_PLAYERS = 14
SQUAD_MAX_PLAYERS = 30
RDJ_TEXT_CHARS = 80_000
SRO_SEARCH_CHARS = 20_000
SRO_BODY_CHARS = 6000
ARTICLE_SUMMARY_CHARS = 400
PRESS_MODEL_TIMEOUT_S = 25
PRESS_MODEL_MAX_TOKENS = 700
PRESS_ARTICLE_MIN_CHARS = 300  # shorter pages are paywall stubs, not lineups
OUTFIELD_PLAYERS = 10
ROSTER_MATCH_MIN_KEY_CHARS = 3  # a press name shorter than this is never matched against the roster
ROSTER_ALL_WORDS_SCORE = 0.97  # score of a press name whose words all belong to a roster name
ROSTER_MATCH_MIN_SCORE = 0.86  # best fuzzy ratio still accepted as the same player
SIMILAR_NAME_MIN_CHARS = 6  # spellings such as Olympiacos/Olympiakos are compared from this length
SIMILAR_NAME_PREFIX_CHARS = 3  # ... when they share this many first letters
SIMILAR_NAME_MIN_RATIO = 0.85  # ... and this difflib ratio
UNKNOWN_POSITION_DEPTH = 2.5  # unknown ESPN position: treated as a midfielder
DEFENDER_MAX_DEPTH = 1.5  # depth up to which a player counts as a defender when the formation is unusable
ATTACKER_MIN_DEPTH = 3.5  # depth from which a player counts as an attacker
DEFENCE_RANK, MIDFIELD_RANK, ATTACK_RANK = 1, 2, 3  # line of a player from his ESPN position (D, M, F)
BACK_FIVE = 5  # defenders of a five-at-the-back line, wingbacks included
WINGBACKS = 2
PRESS_MIN_RDJ_PLAYERS = 9  # a Rue des joueurs line-up with fewer outfield names is discarded
PLAUSIBLE_MIN_LINES, PLAUSIBLE_MAX_LINES = 2, 4  # a press eleven is read in two to four lines
PLAUSIBLE_MAX_PLAYERS_PER_LINE = 6
RDJ_SIDE_MIN_ROSTER_HITS = 6  # names found in a squad for Rue des joueurs to be assigned to that side
SQUAD_CHECK_MAX_UNKNOWN = 3  # more press names missing from the official squad than this voids the squad check
PRESS_SOURCES_KEPT = 3
LFP_DEFAULT_POSITION = 3  # LFP position (1 goalkeeper .. 4 forward) assumed when missing
LFP_DEPTH_PER_POSITION = 10
OPTA_UNKNOWN_PLACE = 5
UNKNOWN_BENCH_POSITION = 9
UNKNOWN_JERSEY_NUMBER = 99


@dataclass(slots=True)
class ScheduledMatch:
    """The club's next fixture of the ESPN schedule, as stored under `match` in compos.json."""

    id: str
    league: str
    competition: str
    kickoff: str
    home: dict[str, Any] | None
    away: dict[str, Any] | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of compos.json."""
        return {
            "id": self.id,
            "ligue": self.league,
            "competition": self.competition,
            "coup_envoi": self.kickoff,
            "domicile": self.home,
            "exterieur": self.away,
        }


@dataclass(slots=True)
class EspnSheet:
    """Official line-ups read from the ESPN summary of a match."""

    link: str
    read_at: str
    home: Any
    away: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of compos.json."""
        return {
            "source": "ESPN",
            "lien": self.link,
            "releve_a": self.read_at,
            "domicile": self.home,
            "exterieur": self.away,
        }


@dataclass(slots=True)
class PressEleven:
    """What one press article announces: `onze` with its outfield lines and cited media, or `aucun` / `douteux`."""

    status: str
    lines: list[list[str]] | None = None
    cited: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the keys compos.json keeps per article; `lignes` and `cite` only for an announced eleven."""
        if self.lines is None:
            return {"statut": self.status}
        return {"statut": self.status, "lignes": self.lines, "cite": self.cited}


@dataclass(slots=True)
class PressArticle:
    """An article about the match, as compos.json keeps it."""

    title: str
    link: str
    source: str
    date: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "titre": self.title,
            "lien": self.link,
            "source": self.source,
            "date": self.date,
        }


@dataclass(slots=True)
class OuestFranceArticle(PressArticle):
    """An Ouest-France article: the press article plus what its text announces."""

    summary: str
    has_lineup: bool
    formation: str | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize as a press article followed by `resume`, `compos` and `systeme` (None is written)."""
        wire = PressArticle.to_dict(self)
        wire["resume"] = self.summary
        wire["compos"] = self.has_lineup
        wire["systeme"] = self.formation
        return wire


@dataclass(slots=True)
class RdjTeam:
    """A team block parsed from a Rue des joueurs page."""

    ranks: list[Any]
    absent: list[str]
    doubtful: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "rangs": self.ranks,
            "absents": self.absent,
            "incertains": self.doubtful,
        }


@dataclass(slots=True)
class RdjPlayer:
    """A starter of a probable eleven, as the press writes it and as the page shows it."""

    press_name: str
    display_name: str
    alternative: str | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "presse": self.press_name,
            "affiche": self.display_name,
            "alternative": self.alternative,
        }


@dataclass(slots=True)
class RdjSide:
    """One side of the Rue des joueurs probable elevens."""

    formation: str
    players: list[dict[str, Any]]
    alternatives: list[str]
    absent: list[str]
    doubtful: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "systeme": self.formation,
            "joueurs": self.players,
            "alternatives": self.alternatives,
            "absents": self.absent,
            "incertains": self.doubtful,
        }


Match = dict[str, Any]  # `{id, ligue, competition, coup_envoi, domicile, exterieur}` from the ESPN schedule
Player = dict[str, str]  # `{complet, famille, numero, poste}` from the ESPN roster
FETCH_ERRORS = (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError)
PRESS_SYSTEM_PROMPT = (
    f"Tu lis un article de presse sur le club suivi ({CLUB.name}). "
    "S'il annonce le onze de départ probable du prochain match, "
    "tu le recopies, sans rien inventer ni compléter. "
    "onze_annonce : vrai seulement si l'article dit qui devrait être titulaire, poste par poste. "
    "lignes : les dix joueurs de champ seulement, jamais le gardien, une liste par ligne de la défense vers "
    "l'attaque ; "
    "dans chaque ligne, de droite à gauche : le latéral ou piston droit en premier, le gauche en dernier. Un piston "
    "va avec les milieux si l'article parle d'une défense à trois. "
    "Un joueur annoncé au conditionnel (« pourrait », « devrait », « serait associé à ») compte comme titulaire "
    "annoncé : la presse écrit toujours ainsi avant les compositions officielles. "
    "Uniquement des noms du groupe officiel ; un joueur que l'article dit absent, blessé ou remplaçant au coup "
    "d'envoi de ce match n'y est pas. "
    "sources : les médias que l'article cite pour ce onze (L'Équipe, Ouest-France, Le Parisien…), liste vide sinon."
)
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
GENERIC_WORDS = {
    "fc",
    "sc",
    "ac",
    "as",
    "rc",
    "ogc",
    "aj",
    "ssc",
    "afc",
    "cf",
    "sv",
    "fk",
    "nk",
    "sk",
    "if",
    "bk",
    "stade",
    "olympique",
    "club",
    "de",
    "la",
    "le",
    "les",
    "du",
    "real",
    "sporting",
    "athletic",
    "atletico",
    "union",
    "city",
    "united",
    "saint",
    "st",
    *CLUB.single_words,
}
CLUB_ALIASES = {"marseille": "om", "germain": "psg", "lyon": "ol"}
POSITION_DEPTH = {
    "G": 0,
    "GK": 0,
    "SW": 1,
    "CD": 1,
    "CB": 1,
    "LB": 1,
    "RB": 1,
    "LWB": 1.5,
    "RWB": 1.5,
    "DM": 2,
    "CM": 2.5,
    "LM": 2.5,
    "RM": 2.5,
    "AM": 3,
    "LW": 3.5,
    "RW": 3.5,
    "SS": 3.8,
    "F": 4,
    "CF": 4,
    "ST": 4,
    "LF": 4,
    "RF": 4,
}
POSITION_WIDTH = {"LB": -2, "LWB": -2, "LM": -2, "LW": -2, "LF": -2, "RB": 2, "RWB": 2, "RM": 2, "RW": 2, "RF": 2}


# ---- official match sheet from LFP (ligue1.com): French source ----

# What an Opta formation place means depends on the formation (in a 4-3-3 the 9 is the centre-forward and the 10 the
# right winger, in a 4-4-2 the 10 is the right striker): for each LFP formation, its outfield lines from defence to
# attack, each line right-to-left from the team's perspective. Source: the Opta column of mplsoccer's formation table.
OPTA_FORMATION_LINES: dict[str, tuple[tuple[int, ...], ...]] = {
    "442": ((2, 5, 6, 3), (7, 4, 8, 11), (10, 9)),
    "41212": ((2, 5, 6, 3), (4,), (7, 11), (8,), (10, 9)),
    "433": ((2, 5, 6, 3), (7, 4, 8), (10, 9, 11)),
    "451": ((2, 5, 6, 3), (7, 4, 10, 8, 11), (9,)),
    "4411": ((2, 5, 6, 3), (7, 4, 8, 11), (10,), (9,)),
    "4141": ((2, 5, 6, 3), (4,), (7, 8, 10, 11), (9,)),
    "4231": ((2, 5, 6, 3), (8, 4), (7, 10, 11), (9,)),
    "4321": ((2, 5, 6, 3), (8, 4, 7), (10, 11), (9,)),
    "532": ((2, 6, 5, 4, 3), (7, 8, 11), (10, 9)),
    "541": ((2, 6, 5, 4, 3), (7, 8, 10, 11), (9,)),
    "352": ((6, 5, 4), (2, 7, 11, 8, 3), (10, 9)),
    "343": ((6, 5, 4), (2, 7, 8, 3), (10, 9, 11)),
    "31312": ((6, 5, 4), (7,), (2, 8, 3), (9,), (10, 11)),
    "4222": ((2, 5, 6, 3), (4, 8), (7, 11), (10, 9)),
    "3511": ((5, 6, 4), (2, 7, 11, 8, 3), (10,), (9,)),
    "3421": ((6, 5, 4), (2, 7, 8, 3), (10, 11), (9,)),
    "3412": ((6, 5, 4), (2, 7, 8, 3), (9,), (10, 11)),
    "3142": ((5, 4, 6), (8,), (2, 7, 11, 3), (9, 10)),
    "31213": ((6, 5, 4), (8,), (2, 3), (7,), (10, 9, 11)),
    "4132": ((2, 5, 6, 3), (4,), (7, 8, 11), (9, 10)),
    "424": ((2, 5, 6, 3), (4, 8), (7, 9, 10, 11)),
    "4312": ((2, 5, 6, 3), (7, 4, 11), (8,), (9, 10)),
    "3241": ((6, 5, 4), (2, 3), (10, 7, 8, 11), (9,)),
    "3331": ((6, 5, 4), (2, 8, 3), (10, 7, 11), (9,)),
}
OPTA_OUTFIELD_PLACES = frozenset(range(2, 12))
# Fallback for a formation missing above: Opta formation places ordered right-to-left from the team's perspective.
OPTA_PLACE_ORDER = {
    2: 0,
    7: 1,
    4: 2,
    5: 3,
    9: 4,
    10: 5,
    8: 6,
    6: 7,
    11: 8,
    3: 9,
}
# realUltraPosition: goalkeeper, centre-back, fullback/wingback, holding mid, wide/attacking mid, forward.
LFP_POSITION_DEPTH = {
    10: 0,
    20: 1,
    21: 2,
    30: 3,
    31: 4,
    40: 5,
}
