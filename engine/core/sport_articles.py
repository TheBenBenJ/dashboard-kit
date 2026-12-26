"""Which sport articles are worth a photo tile, and under which name (pure rules, no network, no clock).

The page of Sport opens on a wall of photos : what the owner follows comes first, what is recent next, and two tiles
never tell the same story.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from core.models import LinkItem
from core.owner import owner

FeedEntry = tuple[float, LinkItem]  # UNIX timestamp of publication, article

SECONDS_PER_HOUR = 3600
HEADLINE_MAX_AGE_HOURS = 72
HEADLINES_MAX = 14
LEAD_MAX_AGE_HOURS = 36  # the large photo at the top is of today or yesterday
# What a tile costs to the next ones of the same tab, so that football does not cover the wall on its own.
SAME_TAB_COST_HOURS = 6

# Hours of freshness an article gains or loses: a story on the club stands above a brief of this morning.
FOLLOWED_CREDIT_HOURS = 48
STAR_CREDIT_HOURS = 12
OWN_TAB_CREDIT_HOURS = 6  # football, Formula 1 and MMA have a tab because the owner follows them
CRIME_CREDIT_HOURS = -36
VIDEO_CREDIT_HOURS = -12
LONG_TITLE_CREDIT_HOURS = -8
LONG_TITLE_CHARS = 90  # beyond, a tile cuts the title: it is shortened when it holds two sentences
SHORT_TITLE_MIN_CHARS = 35  # half a title shorter than this no longer says what happened

# RMC Sport's feeds mix in the standing page of a club or a player, whose title is only its name (« Liverpool »).
_TOPIC_PAGE = re.compile(r"_DN-\d+\.html")
# « à quelle heure et sur quelle chaîne regarder… »: a page written for search engines, stale after the match.
_LISTING_TITLE = re.compile(r"à quelle heure|sur quelle chaîne|diffusion TV|suivez en live", re.I)
_VIDEO_PAGE = re.compile(r"_VN-\d+\.html")
_CRIME_TITLE = re.compile(
    r"\b(viols?|violée?s?|agressions?|inculpée?|cambriolages?|meurtre|assassin\w*|condamn\w+|garde à vue|procès"
    r"|arrêt cardiaque|coma|est mort|mort de|décès|morte?s? à)\b",
    re.I,
)
_QUOTE_FIRST = re.compile(r"^[\"«“][^\"»”]+[\"»”]\s*[,:]?\s*(?=\S)")
_PROPER_NOUN = re.compile(r"\b[A-Z][a-z]{3,}")
# Capitalised words that many unrelated titles share: competitions, clubs named by a city, first words, one's club.
_COMMON_WORDS = owner().club.single_words | frozenset(
    "ligue coupe france premier league monde grand prix formule equipe champions euroligue mercato transferts stade"
    " paris saint club manchester united city video avec dans pour face apres selon deja cette".split()
)
# Sport names of the tiles, by the first folders of an address (RMC Sport, L'Équipe, Motorsport).
_SPORT_BY_FOLDER = {
    "football/ligue-1": "Ligue 1",
    "football/premier-league": "Premier League",
    "football/ligue-des-champions": "Ligue des champions",
    "football/equipe-de-france": "Équipe de France",
    "football": "Football",
    "f1": "Formule 1",
    "formule-1": "Formule 1",
    "sports-de-combat/mma": "MMA",
    "mma": "MMA",
    "rugby": "Rugby",
    "basket": "Basket",
    "tennis": "Tennis",
}


@dataclass(slots=True, frozen=True)
class FeedSection:
    """What a feed of `web-data.json` brings to Sport: the tab it belongs to ("" without one), its usual names."""

    part: str
    sport: str
    source: str


# MMA keeps the id `omnisports` of its tab, see assign_sport_parts
FEED_SECTIONS = {
    "foot": FeedSection(part="foot", sport="Football", source="L'Équipe"),
    "foot_monde": FeedSection(part="foot", sport="Football", source="RMC Sport"),
    "f1": FeedSection(part="f1", sport="Formule 1", source="Motorsport.com"),
    "mma": FeedSection(part="omnisports", sport="MMA", source="RMC Sport"),
    "sport": FeedSection(part="", sport="Sport", source="RMC Sport"),
}


@dataclass(slots=True, frozen=True)
class Interests:
    """What the owner follows: the club, then the clubs and competitions marked in the TV guide."""

    followed: tuple[str, ...] = ()
    stars: tuple[str, ...] = ()


def is_article(title: str, link: str) -> bool:
    """Whether a feed entry is something to read: neither the standing page of a club nor the TV time of a match."""
    return not _TOPIC_PAGE.search(link or "") and not _LISTING_TITLE.search(title or "")


def sport_name(link: str, default: str) -> str:
    """Name of the sport or competition of an article, from the folders of its address."""
    path = re.sub(r"^https?://[^/]+/", "", link or "").lower()
    for depth in (2, 1):
        name = _SPORT_BY_FOLDER.get("/".join(path.split("/")[:depth]))
        if name:
            return name
    return default


def _capitalised(text: str) -> str:
    """The text with its first letter in upper case, the others untouched."""
    return text[:1].upper() + text[1:]


def _clean_typography(title: str) -> str:
    """French spacing and quotation marks: the feeds of RMC Sport write « Euroligue: » and "straight" quotes."""
    text = re.sub(r"\"([^\"]+)\"", "«\u00a0\\1\u00a0»", title)
    text = re.sub(r"«\s*", "«\u00a0", re.sub(r"\s*»", "\u00a0»", text))
    return re.sub(r"\s*([:?!;])(?=\s|$)", "\u00a0\\1", text).strip()


def short_title(title: str) -> str:
    """The title for a tile: a long one keeps its sentence and drops the quotation or the label beside it.

    « Luis Enrique ne se voit pas entraîner un autre club : « Le PSG est… » » keeps its first half,
    « Transferts : Le Havre cible… » its second one. The whole title stays on the article itself.
    """
    if len(title) <= LONG_TITLE_CHARS:
        return _clean_typography(title)
    halves = [_QUOTE_FIRST.sub("", half) for half in re.split(r"\s*:\s+", title)]
    sentences = [half for half in halves if len(half) >= SHORT_TITLE_MIN_CHARS and half[0] not in '"«“']
    kept = max(sentences, key=len, default=title)
    return _clean_typography(_capitalised(kept))


def proper_nouns(title: str) -> set[str]:
    """The names in a title, without accents: two titles sharing one (« Ekitike », « Ekitiké ») tell the same story."""
    plain = unicodedata.normalize("NFD", title)
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return {word.lower() for word in _PROPER_NOUN.findall(plain)} - _COMMON_WORDS


def _names_any(title: str, names: Iterable[str]) -> bool:
    """Whether the title holds one of the names as whole words (« Inter » is not in « international »)."""
    return any(re.search(rf"\b{re.escape(name)}\b", title, re.I) for name in names)


def interest_hours(item: LinkItem, interests: Interests) -> int:
    """Hours of freshness the article gains (or loses) for what it is about."""
    hours = OWN_TAB_CREDIT_HOURS if item.part else 0
    if _names_any(item.title, interests.followed):
        hours += FOLLOWED_CREDIT_HOURS
    elif _names_any(item.title, interests.stars):
        hours += STAR_CREDIT_HOURS
    if _CRIME_TITLE.search(item.title):
        hours += CRIME_CREDIT_HOURS
    if _VIDEO_PAGE.search(item.url):
        hours += VIDEO_CREDIT_HOURS
    if len(short_title(item.title)) > LONG_TITLE_CHARS:
        hours += LONG_TITLE_CREDIT_HOURS
    return hours


def pick_headlines(entries: Iterable[FeedEntry], *, now: float, interests: Interests) -> list[LinkItem]:
    """The articles of the wall of Général, the one to open first: illustrated, recent, each on its own subject."""
    left = {
        index: (item, (now - published) / SECONDS_PER_HOUR)
        for index, (published, item) in enumerate(entries)
        if item.image and now - published <= HEADLINE_MAX_AGE_HOURS * SECONDS_PER_HOUR
    }
    picked: list[LinkItem] = []
    told: set[str] = set()
    per_tab: Counter[str] = Counter()

    def rank(index: int) -> float:
        """Age in hours, less what the subject is worth, plus what its tab already took: the lowest comes next."""
        item, age = left[index]
        return age - interest_hours(item, interests) + SAME_TAB_COST_HOURS * per_tab[item.part or ""]

    while left and len(picked) < HEADLINES_MAX:
        fit = [index for index, (item, age) in left.items() if _can_open_the_wall(item, age)] if not picked else []
        item, _ = left.pop(min(fit or left, key=rank))
        if proper_nouns(item.title) & told:
            continue
        picked.append(item)
        told |= proper_nouns(item.title)
        per_tab[item.part or ""] += 1
    return picked


def _can_open_the_wall(item: LinkItem, age_hours: float) -> bool:
    """Whether the article fits the large photo: a sport with a tab, of today or yesterday, a title in one piece."""
    return bool(item.part) and age_hours <= LEAD_MAX_AGE_HOURS and len(short_title(item.title)) <= LONG_TITLE_CHARS
