"""Sport stage: TV guide, sports RSS feeds, official fixtures, evening bets, missions and stadium backdrops."""

from __future__ import annotations

import datetime
import email.utils
import random
import re
from collections import Counter
from dataclasses import replace
from typing import Any

from build.context import CONFIG, DAY_DATA, TITLES, WEB_DATA
from build.formatters import article_date, bare_link
from build.freelance import missions_direct
from build.health.sports_logos import team_logo
from build.health_fitness import (
    align_official_match,
    apply_lineups,
    apply_logos,
    betting_block,
    is_ligue1,
    ligue1_block,
    official_sport_agenda,
    order_sport_blocks,
)
from core import lfp
from core.clock import paris_now
from core.models import AnalysisPoint, LinkItem, LinksBlock, Theme, TvBlock, TvDay
from core.owner import owner
from core.paths import store_path
from core.sport_articles import (
    FEED_SECTIONS,
    FeedEntry,
    FeedSection,
    Interests,
    is_article,
    pick_headlines,
    short_title,
    sport_name,
)
from core.stadiums import DEFAULT_CLUB_CRESTS, DEFAULT_STADIUMS
from core.tv_evenings import group_by_evening

from .news import MIN_ILLUSTRATED_ITEMS
from .shapes import Block, ThemeDict

MAX_EXTRA_BLOCK_ITEMS = 12
FOLLOWED_CITY = owner().club.town  # how the titles name the followed club, besides its full name in the configuration
TIME_OF_DAY_SLICE = slice(11, 16)  # "HH:MM" inside an ISO timestamp
DAY_NAMES = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
TEAM_NAME_PREFIX = r"^(stade|ofi|fc|as|sc|rc|olympique) "
TEAM_KEY_LENGTH = 4
LOGO_SLOTS = 2
FOOTBALL = "Football"  # the sport name of the TV guide (wire value)
FOOTBALL_READING_TITLE = "À lire · Football"


def parse_rfc2822_timestamp(text: str) -> float:
    """Parse an RSS pubDate string to a UNIX timestamp (0 on error)."""
    try:
        return email.utils.parsedate_to_datetime(text).timestamp()
    except (TypeError, ValueError, OverflowError):
        return 0


# ---------- TV guide


def _team_keys(block: Block) -> list[str]:
    """Short lowercase keys of both teams, used to find the match in TV listings."""
    names = [str(block.get(k, "")).lower() for k in ("domicile", "exterieur")]
    return [re.sub(TEAM_NAME_PREFIX, "", n).split()[0][:TEAM_KEY_LENGTH] for n in names if n]


def _find_tv_listing(block: Block) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """First football listing whose title contains every team key, with its TV day.

    A block that already carries a (non ISO) date is only looked up in the first guide day.
    """
    keys = _team_keys(block)
    for tv_day in WEB_DATA["tv"]["jours"]:
        for item in tv_day["items"]:
            if item.get("sport") == "Football" and all(k in item["titre"].lower() for k in keys):
                return tv_day, item
        if block.get("date"):
            return None
    return None


def _fill_kickoff_times(foot: ThemeDict) -> None:
    """Fill missing match kickoff times and channels from the XMLTV guide."""
    for block in foot["blocs"]:
        if block["type"] != "match" or re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(block.get("date", ""))):
            continue
        found = _find_tv_listing(block)
        if found:
            tv_day, item = found
            block.update(
                {
                    "date": tv_day["date"],
                    "heure": item["heure"],
                    "chaine": item["chaine"],
                    "source_horaire": "guide TV",
                }
            )


def _tv_day_label(day: datetime.date, start_day: datetime.date) -> str:
    """'Cette nuit' (the evening before), 'Aujourd'hui', 'Demain' or the weekday and day number."""
    if day < start_day:
        return "Cette nuit"
    if day == start_day:
        return "Aujourd'hui"
    if day == start_day + datetime.timedelta(days=1):
        return "Demain"
    return f"{DAY_NAMES[day.weekday()].capitalize()} {day.day}"


def _tv_days() -> list[TvDay]:
    """The evenings of the TV guide from the night in progress on, with team logos applied."""
    start_day = max(datetime.date.fromisoformat(DAY_DATA["date"]), datetime.date.today())
    tv_days = []
    for evening, items in group_by_evening(WEB_DATA["tv"]["jours"], start_day):
        apply_logos(items)
        tv_days.append(TvDay(date_iso=evening.isoformat(), label=_tv_day_label(evening, start_day), items=items))
    return tv_days


def attach_tv_schedule(foot: ThemeDict) -> None:
    """Add the TV guide to its « Télé » part of Sport, and its football to the Football part."""
    tv_days = _tv_days()
    if not tv_days:
        return
    tv_block = TvBlock(
        title="Sport à la télé",
        subtitle="Les directs du jour et de demain, et tous les matchs de la nuit",
        days=tv_days,
        note="Guide TV xmltvfr.fr et matchs de nuit ESPN, relevé "
        + WEB_DATA["tv"].get("releve_a", "")[TIME_OF_DAY_SLICE]
        + ". Magazines et rediffusions écartés ; les affiches qui te concernent sont marquées.",
    )
    foot["blocs"].append(tv_block.to_dict())
    football_days = [
        replace(day, items=items)
        for day in tv_days
        if (items := [item for item in day.items if item.get("sport") == FOOTBALL])
    ]
    if football_days:
        football_block = replace(tv_block, title="Programme TV", days=football_days, sport=FOOTBALL)
        foot["blocs"].append(football_block.to_dict())


# ---------- sports RSS feeds


def _to_entry(article: dict[str, Any], section: FeedSection) -> FeedEntry:
    """Pair an RSS article with its timestamp as a ready-to-render link item."""
    published = parse_rfc2822_timestamp(article.get("date", ""))
    moment = datetime.datetime.fromtimestamp(published).isoformat(timespec="minutes") if published else None
    return (
        published,
        LinkItem(
            title=article["titre"],
            summary=article.get("resume"),
            source=article.get("flux") or section.source,
            date=article_date(article.get("date", "")),
            url=article["lien"],
            image=article.get("image"),
            short_title=short_title(article["titre"]),
            sport=sport_name(article["lien"], section.sport),
            part=section.part,
            published_at=moment,
        ),
    )


def _collect_feed_entries() -> dict[str, list[FeedEntry]]:
    """The sport articles by feed, each once; only Formula 1 keeps an article without a picture of its own."""
    pictures = {
        (article["image"], bare_link(article["lien"]))
        for articles in WEB_DATA["flux"].values()
        for article in articles
        if article.get("image")
    }
    shared_images = {image for image, uses in Counter(image for image, _ in pictures).items() if uses > 1}
    seen: set[str] = set()
    entries: dict[str, list[FeedEntry]] = {}
    for key, section in FEED_SECTIONS.items():
        entries[key] = []
        for article in WEB_DATA["flux"].get(key, []):
            link = bare_link(article["lien"])
            has_picture = bool(article.get("image")) and article["image"] not in shared_images
            if link in seen or not is_article(article["titre"], link) or not (has_picture or key == "f1"):
                continue
            seen.add(link)
            entries[key].append(_to_entry(article, section))
    return entries


def shuffled_for_day(items: list[Any], day: datetime.date) -> list[Any]:
    """Copy of `items` in a random order fixed for the day: a rebuild keeps the order, the next day changes it."""
    ordered = list(items)
    random.Random(day.toordinal()).shuffle(ordered)
    return ordered


def _top_up_football_block(blocks: list[Block], football_links: list[LinkItem], day: datetime.date) -> None:
    """Fill the 'À lire' block with unseen illustrated football articles, shuffled for the day, and retitle it.

    The block shows only articles with a photo, as soon as one has one: a brief written before the feed
    dropped imageless items may still carry some. Without any photo, the block keeps its own items.
    """
    for block in blocks:
        if block["type"] != "liens" or block.get("titre") != "À lire":
            continue
        for item in block["items"]:
            item["date"] = article_date(item.get("date", ""), item.get("lien"))
        photos = [i for i in block["items"] if i.get("image")]
        seen = {bare_link(i.get("lien")) for i in photos}
        for article in shuffled_for_day(football_links, day):
            if len(photos) >= MIN_ILLUSTRATED_ITEMS:
                break
            if bare_link(article.url) not in seen:
                photos.append(article.to_dict())
                seen.add(bare_link(article.url))
        block["items"] = shuffled_for_day(photos or block["items"], day)
        block["titre"] = FOOTBALL_READING_TITLE


def _refresh_reading(blocks: list[Block], entries: list[FeedEntry], taken: set[str]) -> None:
    """Give the articles the brief chose for « À lire » what their feed says today, without those of « À la une »."""
    known = {bare_link(item.url): item.to_dict() for _, item in entries}
    shown = {bare_link(url) for url in taken}
    for block in blocks:
        if block["type"] == "liens" and block.get("titre") == "À lire":
            links = [(bare_link(item.get("lien")), item) for item in block["items"]]
            block["items"] = [known.get(link, item) for link, item in links if link not in shown]


def _news_block(title: str, subtitle: str, items: list[LinkItem]) -> Block:
    """The articles of one feed that « À la une » and « À lire » did not take, as a list."""
    block: Block = LinksBlock(
        title=title, subtitle=subtitle, items=items[:MAX_EXTRA_BLOCK_ITEMS], empty_text=""
    ).to_dict()
    return block


def _append_extra_blocks(blocks: list[Block], entries: dict[str, list[LinkItem]]) -> None:
    """Append the news of international football, of the other sports, of Formula 1 and of MMA."""
    seen = {bare_link(i.get("lien")) for b in blocks if b["type"] == "liens" for i in b.get("items", [])}
    for key, title, subtitle in (
        ("foot_monde", "Football international", "Ligue des champions et Premier League, par RMC Sport"),
        ("sport", "Sport, toutes disciplines", "Rugby, basket, tennis et le reste, par RMC Sport et Le Monde"),
        ("f1", "Actu Formule 1", "Par Motorsport.com"),
        ("mma", "Actu MMA", "Par RMC Sport"),
    ):
        items = [item for item in entries.get(key, []) if bare_link(item.url) not in seen]
        if items:
            blocks.append(_news_block(title, subtitle, items))


def attach_sports_feeds(foot: ThemeDict) -> None:
    """Build the 'À la une' wall, top up 'À lire', and append the news of each sport."""
    if not WEB_DATA.get("flux"):
        return
    blocks = foot["blocs"]
    by_feed = _collect_feed_entries()
    featured = pick_headlines(
        [entry for entries in by_feed.values() for entry in entries],
        now=paris_now().timestamp(),
        interests=Interests(
            followed=(FOLLOWED_CITY, *CONFIG.get("foot", {}).get("equipes", ())),
            stars=tuple(CONFIG.get("tv", {}).get("vedettes", ())),
        ),
    )
    taken = {item.url for item in featured}
    left = {key: [item for _, item in entries if item.url not in taken] for key, entries in by_feed.items()}
    if featured:
        pos = next((i for i, b in enumerate(blocks) if b["type"] == "analyse"), 0)
        blocks.insert(pos, LinksBlock(title="À la une", layout_format="hero", items=featured, empty_text="").to_dict())
    _refresh_reading(blocks, by_feed["foot"], taken)
    _top_up_football_block(blocks, left["foot"], datetime.date.fromisoformat(DAY_DATA["date"]))
    _append_extra_blocks(blocks, left)


# ---------- evening bets


def _reconcile_analysis_blocks(blocks: list[Block], point: dict[str, Any]) -> None:
    """Drop 'no odds' wording from analysis titles and replace 'no bet' points with the bets point."""
    for block in blocks:
        if block["type"] != "analyse":
            continue
        block["titre"] = re.sub(
            r",?\s*\b(sans|ni|aucune?)\b[^,]*\bcotes?\b[^,]*$", "", block.get("titre") or ""
        ).strip() or block.get("titre")
        for i, pt in enumerate(block.get("points", [])):
            if re.fullmatch(r"(pas de )?paris?( du soir| ce soir)?\.?", (pt.get("titre") or "").strip().lower()):
                block["points"][i] = point


def attach_evening_bets(foot: ThemeDict) -> None:
    """Insert the deterministic 'Paris du soir' block from paris.json and reconcile editorial copy."""
    bets = betting_block(DAY_DATA["date"])
    if not bets:
        return
    apply_logos(bets.get("items", []), "Football")
    blocks = [b for b in foot["blocs"] if not (b["type"] == "liens" and b.get("titre") == "Paris du soir")]
    pos = next((i + 1 for i, b in enumerate(blocks) if b["type"] == "analyse"), len(blocks))
    blocks.insert(pos, bets)
    foot["blocs"] = blocks
    point = AnalysisPoint(tone="info", title="Paris du soir.", text=bets.pop("_point")).to_dict()
    _reconcile_analysis_blocks(blocks, point)
    sentences = re.split(r"(?<=\.)\s+", foot.get("resume") or "")
    kept = [x for x in sentences if not re.search(r"\b(pas de|aucun|aucune|sans)\b.*\bparis du soir\b", x, re.I)]
    if kept and len(kept) < len(sentences):
        foot["resume"] = " ".join(kept)


def enrich_sport_theme(free_themes: dict[str, ThemeDict]) -> None:
    """Attach kickoff times from the TV guide, sports RSS feeds, official LFP fixtures, standings, lineups, and odds."""
    if "foot" not in free_themes:
        return
    foot = free_themes["foot"]
    if WEB_DATA.get("tv", {}).get("jours"):
        _fill_kickoff_times(foot)
        attach_tv_schedule(foot)
    attach_sports_feeds(foot)
    align_official_match(foot)
    official_sport_agenda(foot)
    ligue1 = ligue1_block()
    foot["blocs"] = [b for b in foot["blocs"] if not is_ligue1(b)] + ([ligue1] if ligue1 else [])
    apply_lineups(foot)
    attach_evening_bets(foot)


# ---------- missions and stadium backdrops


def _stadium_name(block: Block, stadiums: dict[str, dict[str, Any]]) -> str | None:
    """Name of the stadium of a match block: its own when known, else the home club's ground."""
    if block.get("stade") in stadiums:
        name: str = block["stade"]
        return name
    home_key = lfp.team_key(block.get("domicile"))
    return next((n for n, s in stadiums.items() if s.get("club") and lfp.team_key(s["club"]) == home_key), None)


def merged_stadiums(configured: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Every known stadium, each configured entry completing its version-controlled default.

    The live server keeps its own `routine-config.json` across deploys: an entry written there before `club` existed
    must not erase the default's club, which finds the home ground of a card that names no stadium.
    """
    names = list(DEFAULT_STADIUMS) + [name for name in configured if name not in DEFAULT_STADIUMS]
    return {name: {**DEFAULT_STADIUMS.get(name, {}), **configured.get(name, {})} for name in names}


def _match_logos(block: Block) -> list[str | None]:
    """Both team logos of a match block, filling the missing ones from the registry or default crests."""
    logos = list(block.get("logos") or [None, None])
    while len(logos) < LOGO_SLOTS:
        logos.append(None)
    for idx, team in enumerate((block.get("domicile"), block.get("exterieur"))):
        if not logos[idx] and team:
            logos[idx] = team_logo("Football", team) or DEFAULT_CLUB_CRESTS.get(lfp.team_key(team))
    return logos


def _is_followed_club(block: Block) -> bool:
    """Whether the match involves the followed club (home or away)."""
    followed = lfp.team_key(owner().club.town)
    return bool(followed) and any(lfp.team_key(block.get(side)) == followed for side in ("domicile", "exterieur"))


def _decorate_match(block: Block, stadiums: dict[str, dict[str, Any]]) -> None:
    """Attach the stadium backdrop (or the club's own, blurred, as a placeholder) and team logos."""
    name = _stadium_name(block, stadiums)
    if name:
        block["stade"] = block.get("stade") or name
        block.setdefault("lieu", name)
        block["image"], block["credit"] = stadiums[name]["image"], stadiums[name].get("credit")
    elif _is_followed_club(block) and owner().club.stadium in stadiums:
        ground = stadiums[owner().club.stadium]
        block["image"], block["credit"] = ground["image"], ground.get("credit")
        block["stade_repli"] = True
    logos = _match_logos(block)
    if any(logos):
        block["logos"] = logos


def _sport_part(block: Block) -> str:
    """The tab of a Sport block; what belongs to no single sport goes to Général."""
    btype = str(block.get("type", ""))
    title = str(block.get("titre") or "")
    if btype == "tv":
        return "foot" if block.get("sport") else "tv"
    if btype == "kpis" or "paris" in title.lower() or title == "À la une":
        return "accueil"
    if btype == "f1" or re.search(r"formule|\bf1\b|grand prix", title, re.I):
        return "f1"
    if btype == "mma" or re.search(r"\bmma\b", title, re.I):
        return "omnisports"
    is_football = btype in ("match", "ligue1", "bleus", "analyse") or "compo" in btype or is_ligue1(block)
    return (
        "foot" if is_football or re.search(r"football", title, re.I) or owner().club.is_named_in(title) else "accueil"
    )


def assign_sport_parts(foot: ThemeDict) -> None:
    """Give each Sport block its tab: Général, Football, Formule 1, then MMA and Télé when they have a block.

    The ids are a contract (links of Home, the tab kept on a device): MMA keeps `omnisports`, the tab it has to itself
    now that the articles of the other sports are in Général.
    """
    blocks = foot.get("blocs", [])
    for block in blocks:
        part = _sport_part(block)
        for item in [block, *block.get("blocs", [])]:
            item["partie"] = part
    foot["parties"] = [
        {"id": "accueil", "titre": "Général"},
        {"id": "foot", "titre": "Football"},
        {"id": "f1", "titre": "Formule 1"},
    ]
    used = {block["partie"] for block in blocks}
    optional = ({"id": "omnisports", "titre": "MMA"}, {"id": "tv", "titre": "Télé"})
    foot["parties"] += [part for part in optional if part["id"] in used]


def enrich_missions_and_stadiums(free_themes: dict[str, ThemeDict]) -> None:
    """Populate direct Free-Work missions, attach stadium backdrops, and order Sport blocks."""
    wants_missions = CONFIG.get("missions", {}).get("mots_cles") != []  # emptied by hand: nothing is looked for
    if wants_missions and "missions" in CONFIG["themes"]["ordre"] and store_path("missions.json").exists():
        free_themes.setdefault(
            "missions", Theme(id="missions", title=TITLES.get("missions", "Missions"), summary="").to_dict()
        )
        missions_direct(free_themes["missions"])

    stadiums = merged_stadiums(CONFIG["foot"].get("stades", {}))
    for theme in free_themes.values():
        for block in theme["blocs"]:
            if block["type"] == "match":
                _decorate_match(block, stadiums)
    if "foot" in free_themes:
        free_themes["foot"]["blocs"] = order_sport_blocks(free_themes["foot"]["blocs"])
        assign_sport_parts(free_themes["foot"])
