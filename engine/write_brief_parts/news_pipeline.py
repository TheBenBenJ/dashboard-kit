"""News headlines and their reading."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from write_brief_parts.context import RunContext
from write_brief_parts.fallbacks import (
    fallback_news_summary,
)
from write_brief_parts.generated_text import daily_text
from write_brief_parts.news_constants import (
    CHOSEN_FEED,
    CHOSEN_SECTIONS,
    FRANCE_SECTIONS,
    USUAL_NEWSPAPER,
    WORLD_SECTIONS,
    news_category_from_url,
)
from write_brief_parts.shapes import JsonDict
from write_brief_parts.text import (
    slugify,
)
from write_brief_parts.tunables import (
    ARTICLE_SUMMARY_CHARS,
    MAX_HEADLINES_DEFAULT,
    NEWS_REFRESH_MIN,
    NEWS_TITLE_SLUG_CHARS,
    NEWS_TOPIC_MIN_WORD_CHARS,
)


@dataclass(slots=True)
class Headline:
    """One headline of the Actu section of jour.json."""

    title: str
    summary: str
    date: str
    link: str
    image: str | None
    source: str = USUAL_NEWSPAPER

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of jour.json."""
        return {
            "titre": self.title,
            "resume": self.summary,
            "source": self.source,
            "date": self.date,
            "lien": self.link,
            "image": self.image,
        }


def _headline(article: JsonDict) -> JsonDict:
    """Display fields of a headline, its summary cut at a word boundary."""
    summary = article.get("resume", "")
    if len(summary) > ARTICLE_SUMMARY_CHARS:
        summary = summary[:ARTICLE_SUMMARY_CHARS].rsplit(" ", 1)[0] + "…"
    return Headline(
        title=article["titre"],
        summary=summary,
        date=article.get("date", ""),
        link=article["lien"],
        image=article.get("image"),
        source=article.get("source") or USUAL_NEWSPAPER,
    ).to_dict()


def _chosen_headlines(ctx: RunContext, articles: list[JsonDict]) -> dict[str, list[JsonDict]]:
    """The latest articles of the newspapers the person chose, in the sections they chose, the front page first."""
    cap = ctx.config.get("actu", {}).get("plafond_france", MAX_HEADLINES_DEFAULT)
    sections: dict[str, list[JsonDict]] = {}
    for article in articles:
        section = sections.setdefault(article.get("rubrique") or CHOSEN_SECTIONS[0], [])
        if len(section) < cap:
            section.append(_headline(article))
    ctx.sources.extend(dict.fromkeys(article["source"] for article in articles if article.get("source")))
    known = {name: rank for rank, name in enumerate(CHOSEN_SECTIONS)}
    return dict(sorted(sections.items(), key=lambda item: (known.get(item[0], len(known)), item[0].lower())))


def news_headlines(ctx: RunContext) -> dict[str, list[JsonDict]]:
    """Select varied France and world headlines, excluding opinion, culture, sports, and duplicates."""
    feeds = (ctx.read_json("web-data.json", {}) or {}).get("flux") or {}
    if feeds.get(CHOSEN_FEED) is not None:
        return _chosen_headlines(ctx, feeds[CHOSEN_FEED])
    config = ctx.config.get("actu", {})
    opinion = re.compile(r"tribune|chronique|éditorial|editorial|point de vue", re.I)
    taken: set[str] = set()
    topics: list[set[str]] = []
    selected: dict[str, list[JsonDict]] = {}

    def covers_known_topic(title: str) -> tuple[bool, set[str]]:
        """Whether a title shares two significant words with an already kept topic; also return its words."""
        words = {w for w in slugify(title, NEWS_TITLE_SLUG_CHARS).split("-") if len(w) > NEWS_TOPIC_MIN_WORD_CHARS}
        return any(len(words & topic) >= 2 for topic in topics), words

    candidates = feeds.get("actu_une", []) + feeds.get("actu_monde", [])
    caps = (
        ("France", config.get("plafond_france", MAX_HEADLINES_DEFAULT)),
        ("Monde", config.get("plafond_monde", MAX_HEADLINES_DEFAULT)),
    )
    for name, cap in caps:
        picked: list[JsonDict] = []
        for article in candidates:
            section = news_category_from_url(article["lien"])
            if (
                section not in (WORLD_SECTIONS if name == "Monde" else FRANCE_SECTIONS)
                or article["lien"] in taken
                or opinion.search(article["titre"])
            ):
                continue
            duplicate, words = covers_known_topic(article["titre"])
            if duplicate:
                continue
            taken.add(article["lien"])
            topics.append(words)
            picked.append(_headline(article))
            if len(picked) == cap:
                break
        selected[name] = picked
    if selected.get("France") or selected.get("Monde"):
        ctx.sources.append(USUAL_NEWSPAPER)
    return selected


def _build_news_summary(ctx: RunContext, sections: dict[str, list[JsonDict]]) -> JsonDict:
    """The reading of the Actu tab (model text, cache or fallback)."""
    data = {
        name.lower(): [{"titre": x["titre"], "resume": x["resume"]} for x in articles]
        for name, articles in sections.items()
    }
    names = " et ".join(filter(None, (", ".join(list(sections)[:-1]), *list(sections)[-1:])))
    return daily_text(
        ctx,
        "actu",
        data,
        "Tu écris la lecture du jour de la rubrique Actu : une synthèse neutre "
        f"de ce que disent les titres {names}, "
        "sans aucune opinion ni commentaire. Un point par grand sujet.",
        fallback=lambda: fallback_news_summary(sections),
        min_interval_min=NEWS_REFRESH_MIN,
    )
