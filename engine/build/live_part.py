"""The « En direct » part of a tab: today's contents on one side, what the server reads live on the other.

The live block is empty on purpose: the page fills it from GET /live/… while it is on screen. It never leaves for the
published pages, which have no server behind them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.models import SimpleBlock

LIVE_BLOCK_TYPE = "en_direct"
LIVE_PART_ID = "direct"
LIVE_PART_TITLE = "En direct"


@dataclass(slots=True, frozen=True)
class LiveTab:
    """A tab that has a live part: the id and the name of its usual contents, and the live view it opens."""

    part_id: str
    part_title: str
    view: str


LIVE_TABS = {
    "actu": LiveTab("une", "À la une", "actu"),
    "finances": LiveTab("portefeuille", "Portefeuille", "bourse"),
}


def add_live_parts(themes: list[dict[str, Any]]) -> None:
    """Give each tab of `LIVE_TABS` its two parts; its usual contents open first."""
    for theme in themes:
        tab = LIVE_TABS.get(theme["id"])
        if tab is None:
            continue
        for block in theme["blocs"]:
            block["partie"] = tab.part_id
        theme["parties"] = [
            {"id": tab.part_id, "titre": tab.part_title},
            {"id": LIVE_PART_ID, "titre": LIVE_PART_TITLE},
        ]
        theme["blocs"].append(SimpleBlock(LIVE_BLOCK_TYPE, extra={"partie": LIVE_PART_ID, "vue": tab.view}).to_dict())


def without_live_part(theme: dict[str, Any]) -> dict[str, Any]:
    """The tab as it was before `add_live_parts`, for a page that has no server to read from."""
    if theme["id"] not in LIVE_TABS:
        return theme
    blocks = [
        {key: value for key, value in block.items() if key != "partie"}
        for block in theme["blocs"]
        if block["type"] != LIVE_BLOCK_TYPE
    ]
    return {**{key: value for key, value in theme.items() if key != "parties"}, "blocs": blocks}
