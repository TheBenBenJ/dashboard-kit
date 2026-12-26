"""The football club this installation follows, whoever says it.

`config/owner.json` describes the owner's club in full, with the paper and the pages that announce its line-ups. Without
it, the club is the one chosen in the settings of Sport among those listed here: enough for its fixtures, its line-ups,
its stadium and its articles. The identifiers are ESPN's, which a promotion or a relegation does not change.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FRENCH_ELIDED = frozenset("aeiouyhàâéèêëîïôöùûü")  # first letters before which « de » becomes « d' »
FRENCH_ARTICLE = "Le "  # « Le Mans »: « de » and « à » merge with it
FRENCH_ENDINGS = "(?:e|s|es)?"  # « rennais » also finds « rennaises »

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class OwnerClub:
    """The football club followed, and where its line-ups are announced. Without a team id, nothing is followed."""

    name: str = ""
    town: str = ""  # how fixtures and titles name the club
    city: str = ""  # where it plays, when `town` does not say it
    adjective: str = ""
    words: tuple[str, ...] = ()  # words that name the club in a title, in lower case
    team_id: str = ""  # ESPN's
    stadium: str = ""
    site: str = ""
    press_name: str = ""  # a paper that covers the club: its name, its RSS feed
    press_feed: str = ""
    press_slug: str = ""  # how the regional daily's links name the club
    forecast_page: str = ""  # the club's page of the forecast site

    @property
    def site_name(self) -> str:
        """The club's site as a source is named: without its scheme nor « www. »."""
        return self.site.split("//")[-1].removeprefix("www.")

    @property
    def at_home(self) -> str:
        """« à domicile, au Roazhon Park », « à domicile, à l'Allianz Riviera »."""
        if not self.stadium:
            return "à domicile"
        elided = self.stadium[0].lower() in FRENCH_ELIDED
        return "à domicile, " + (f"à l'{self.stadium}" if elided else f"au {self.stadium}")

    @property
    def of_town(self) -> str:
        """« de Rennes », « d'Angers », « du Mans »."""
        if self.town.startswith(FRENCH_ARTICLE):
            return f"du {self.town.removeprefix(FRENCH_ARTICLE)}"
        return f"d'{self.town}" if self.town[:1].lower() in FRENCH_ELIDED else f"de {self.town}"

    @property
    def to_town(self) -> str:
        """« à Rennes », « au Mans »."""
        if self.town.startswith(FRENCH_ARTICLE):
            return f"au {self.town.removeprefix(FRENCH_ARTICLE)}"
        return f"à {self.town}"

    @property
    def ground(self) -> str:
        """« Roazhon Park, Rennes », or nothing when the stadium is not told."""
        return f"{self.stadium}, {self.city or self.town}" if self.stadium else ""

    @property
    def single_words(self) -> frozenset[str]:
        """The words that name the club, one by one: « le mans » gives « le » and « mans »."""
        return frozenset(part for word in self.words for part in re.split(r"[^\w]+", word) if part)

    def is_named_in(self, text: str | None) -> bool:
        """Whether a title or a team's name is about the club: one of its words, whole."""
        title = _plain(text or "")
        return any(re.search(rf"\b{_plain(word)}{FRENCH_ENDINGS}\b", title) for word in self.words)


def _plain(text: str) -> str:
    """Lower case, without accents nor hyphens: titles write « Saint-Étienne » and « Paris-SG » in several ways."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c)).replace("-", " ")


def _club(name: str, town: str, team_id: str, words: str, stadium: str = "", *, city: str = "") -> OwnerClub:
    """One line of the list; `words` are separated by commas and start with the adjective of the club."""
    adjective, *others = words.split(",")
    return OwnerClub(
        name=name,
        town=town,
        city=city,
        adjective=adjective,
        words=(*others, adjective),
        team_id=team_id,
        stadium=stadium,
    )


# The clubs of the two French leagues of the 2026-2027 season. A word is searched whole in a title: none is left out
# that a title would use, none is a common word (« Le Mans » is not « mans », which its 24 hours also say). The
# stadiums are those `core/stadiums.py` has a picture of, under the same names.
CLUBS: tuple[OwnerClub, ...] = (
    _club("Angers SCO", "Angers", "7868", "angevin,angers", "Stade Raymond-Kopa"),
    _club("AJ Auxerre", "Auxerre", "172", "auxerrois,auxerre", "Stade de l'Abbé-Deschamps"),
    _club("AS Monaco", "Monaco", "174", "monégasque,monaco", "Stade Louis-II"),
    _club("AS Nancy-Lorraine", "Nancy", "3267", "nancéien,nancy,asnl"),
    _club("AS Saint-Étienne", "Saint-Étienne", "178", "stéphanois,saint-étienne,saint-etienne,asse"),
    _club("Clermont Foot", "Clermont", "3171", "clermontois,clermont"),
    _club("Dijon FCO", "Dijon", "3170", "dijonnais,dijon,dfco"),
    _club("En Avant Guingamp", "Guingamp", "171", "guingampais,guingamp"),
    _club("ESTAC Troyes", "Troyes", "170", "troyen,troyes,estac", "Stade de l'Aube"),
    _club("FC Annecy", "Annecy", "18066", "annécien,annecy"),
    _club("FC Lorient", "Lorient", "273", "lorientais,lorient,merlus", "Stade du Moustoir"),
    _club("FC Metz", "Metz", "177", "messin,metz"),
    _club("FC Nantes", "Nantes", "165", "nantais,nantes,canaris"),
    _club("FC Sochaux", "Sochaux", "272", "sochalien,sochaux"),
    _club("Grenoble Foot 38", "Grenoble", "6994", "grenoblois,grenoble,gf38"),
    _club("Le Havre AC", "Le Havre", "3236", "havrais,le havre,du havre,hac", "Stade Océane"),
    _club("Le Mans FC", "Le Mans", "2697", "manceau,le mans", "MMArena"),
    _club("LOSC Lille", "Lille", "166", "lillois,lille,losc", "Stade Pierre-Mauroy"),
    _club("Montpellier HSC", "Montpellier", "274", "montpelliérain,montpellier,mhsc"),
    _club("OGC Nice", "Nice", "2502", "niçois,nice,ogcn", "Allianz Riviera"),
    _club("Olympique de Marseille", "Marseille", "176", "marseillais,marseille,om", "Stade Vélodrome"),
    _club("Olympique Lyonnais", "Lyon", "167", "lyonnais,lyon,ol", "Groupama Stadium"),
    _club("Paris FC", "Paris FC", "6851", "parisien,paris fc,pfc", "Stade Charléty", city="Paris"),
    _club(
        "Paris Saint-Germain",
        "Paris-SG",
        "160",
        "parisien,paris-sg,psg,paris saint-germain",
        "Parc des Princes",
        city="Paris",
    ),
    _club("Pau FC", "Pau", "10678", "palois,pau"),
    _club("RC Lens", "Lens", "175", "lensois,lens", "Stade Bollaert-Delelis"),
    _club("RC Strasbourg", "Strasbourg", "180", "strasbourgeois,strasbourg", "Stade de la Meinau"),
    _club("Red Star FC", "Red Star", "11884", "audonien,red star"),
    _club("Rodez AF", "Rodez", "7719", "ruthénois,rodez"),
    _club("Stade Brestois", "Brest", "6997", "brestois,brest,sb29", "Stade Francis-Le Blé"),
    _club("Stade de Reims", "Reims", "3243", "rémois,reims"),
    _club("Stade Lavallois", "Laval", "3266", "lavallois,laval"),
    _club("Stade Rennais", "Rennes", "169", "rennais,rennes,srfc", "Roazhon Park"),
    _club("Toulouse FC", "Toulouse", "179", "toulousain,toulouse,tfc", "Stadium de Toulouse"),
    _club("US Boulogne", "Boulogne", "7869", "boulonnais,boulogne"),
    _club("USL Dunkerque", "Dunkerque", "7732", "dunkerquois,dunkerque"),
)


def club_choices() -> list[list[str]]:
    """What the settings offer: the identifier of each club and the name everyone gives it, in alphabetical order."""
    return sorted(([club.team_id, club.town] for club in CLUBS), key=lambda choice: _plain(choice[1]))


def chosen_club(settings: Mapping[str, Any]) -> OwnerClub:
    """The club chosen in the settings of Sport, or none."""
    team_id = str((settings.get("foot") or {}).get("club") or "")
    return next((club for club in CLUBS if club.team_id == team_id), OwnerClub())


def read_chosen_club(path: Path) -> OwnerClub:
    """The club chosen in the settings file of `path`; none, with a word in the log, when it cannot be read."""
    try:
        return chosen_club(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:
        logger.warning("followed club unread (%s): %s", path, error)
        return OwnerClub()


def followed_teams(settings: Mapping[str, Any]) -> list[str]:
    """The teams followed in the calendar, the TV guide and the bets: the club chosen, then those typed.

    The routine reads the first one as the club (`write_brief_parts/sports_pipeline.py`).
    """
    club = chosen_club(settings)
    typed = [str(team) for team in (settings.get("foot") or {}).get("equipes") or []]
    return [club.town, *(team for team in typed if team not in (club.name, club.town))] if club.town else typed
