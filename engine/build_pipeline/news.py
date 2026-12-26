"""News stage: top up the Actu link blocks with recent illustrated Le Monde articles."""

from __future__ import annotations

from build.context import WEB_DATA
from build.formatters import article_date, bare_link
from core.models import LinkItem

from .shapes import Block, ThemeDict

MIN_ILLUSTRATED_ITEMS = 6
CHOSEN_FEED = "choisis"  # `news_pipeline.py` made the blocks from it


def illustrated_first(items: list[Block]) -> list[Block]:
    """Stable partition: items with an image come before the others."""
    return [i for i in items if i.get("image")] + [i for i in items if not i.get("image")]


def _top_up_block(block: Block) -> None:
    """Fill one Actu link block with unseen illustrated articles of the matching RSS feed."""
    for item in block["items"]:
        item["date"] = article_date(item.get("date", ""), item.get("lien"))
    if CHOSEN_FEED in WEB_DATA["flux"]:  # the newspapers the person chose: nothing to add from another one
        return
    feed_key = "actu_monde" if "monde" in (block.get("titre") or "").lower() else "actu_une"
    feed = WEB_DATA["flux"].get(feed_key, [])
    seen = {bare_link(i.get("lien")) for i in block["items"]}
    for article in feed:
        if len([i for i in block["items"] if i.get("image")]) >= MIN_ILLUSTRATED_ITEMS:
            break
        # An image shared by several articles is a generic picture, not the article's own.
        is_own_image = article.get("image") and sum(1 for y in feed if y.get("image") == article["image"]) == 1
        if is_own_image and bare_link(article["lien"]) not in seen:
            block["items"].append(
                LinkItem(
                    title=article["titre"],
                    summary=article.get("resume"),
                    source="Le Monde",
                    date=article_date(article.get("date", "")),
                    url=article["lien"],
                    image=article["image"],
                ).to_dict()
            )
            seen.add(bare_link(article["lien"]))
    block["items"] = illustrated_first(block["items"])


def enrich_news_theme(free_themes: dict[str, ThemeDict]) -> None:
    """Top up Actu link blocks with recent illustrated articles from Le Monde RSS."""
    if "actu" not in free_themes or not WEB_DATA.get("flux"):
        return
    for block in free_themes["actu"]["blocs"]:
        if block["type"] == "liens":
            _top_up_block(block)
