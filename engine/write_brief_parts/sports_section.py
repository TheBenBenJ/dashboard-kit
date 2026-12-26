"""Sport theme of `jour.json`: KPIs, match blocks and the one-line summary, computed from collected data."""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Any

from core.models import KpiBlock, KpiItem, SimpleBlock

from .fallbacks import plural_suffix
from .shapes import JsonDict

MATCH_HORIZON_DAYS = 7


def kpi_items(club_data: JsonDict, evening: list[JsonDict]) -> list[JsonDict]:
    """KPI cards: the followed team's next match and the number of evening matches."""
    kpis: list[JsonDict] = (
        [
            KpiItem(
                label="Prochain match",
                value=club_data["prochain"]["affiche"],
                note=club_data["prochain"]["quand"],
            ).to_dict()
        ]
        if club_data.get("prochain")
        else []
    )
    if evening:
        competitions = sorted({x["competition"] for x in evening if x.get("competition")})
        kpis.append(
            KpiItem(
                label="Ce soir",
                value=f"{len(evening)} match{plural_suffix(len(evening))}",
                note=f"{', '.join(competitions)}, dès {min(x['heure'] for x in evening)}",
            ).to_dict()
        )
    return kpis


@dataclass(slots=True)
class MatchBlock:
    """The `match` block of the Sport tab for a followed-team fixture; `followed_side` is `domicile` or `exterieur`."""

    date: str
    time: str
    when: str
    home: str
    away: str
    followed_side: str
    competition: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys the front reads for a `match` block."""
        return {
            "type": "match",
            "date": self.date,
            "heure": self.time,
            "quand": self.when,
            "domicile": self.home,
            "exterieur": self.away,
            "suivie": self.followed_side,
            "competition": self.competition,
        }


def _match_block(match: JsonDict) -> JsonDict:
    """Match block of a followed-team fixture."""
    return MatchBlock(
        date=match["date"],
        time=match["heure"],
        when=match["quand"],
        home=match["domicile"],
        away=match["exterieur"],
        followed_side="domicile" if match["suivie_domicile"] else "exterieur",
        competition=match["competition"],
    ).to_dict()


def match_blocks(club_data: JsonDict, analysis: JsonDict | None, today: datetime.date) -> list[JsonDict]:
    """Match blocks for the cup and league fixtures within a week, carrying the lineup analysis once.

    `analysis` is the match analysis; its `_match` entry is consumed (popped) here.
    """
    match_info = analysis.pop("_match") if analysis else None
    blocks: list[JsonDict] = []
    analysis_placed = False
    for key in ("coupe", "prochain"):
        fixture = club_data.get(key)
        if not fixture or not 0 <= (datetime.date.fromisoformat(fixture["date"]) - today).days <= MATCH_HORIZON_DAYS:
            continue
        block = _match_block(fixture)
        if match_info and fixture["date"] == match_info["date"] and not analysis_placed:
            block["compos"], analysis_placed = analysis, True
        elif key == "prochain":
            continue
        blocks.append(block)
    if analysis and not analysis_placed:
        blocks.append({"type": "match", **(match_info or {}), "compos": analysis})
    return blocks


def summary_line(club_data: JsonDict, evening: list[JsonDict]) -> str:
    """One-line summary of the Sport theme (next match day and evening matches)."""
    text = (
        f"{club_data['prochain']['affiche']} {club_data['prochain']['quand'].split(',')[0]}"
        if club_data.get("prochain")
        else ""
    ) + (f" ; {len(evening)} match{plural_suffix(len(evening))} ce soir" if evening else "")
    return text.strip(" ;") + "."


def football_blocks(
    club_data: JsonDict,
    evening: list[JsonDict],
    reading: Any,
    analysis: JsonDict | None,
    articles: list[JsonDict],
    today: datetime.date,
) -> list[JsonDict]:
    """All blocks of the Foot theme in display order."""
    blocks = [KpiBlock(kpi_items(club_data, evening)).to_dict(), reading]
    blocks.extend(match_blocks(club_data, analysis, today))
    if articles:
        blocks.append(SimpleBlock("liens", title="À lire", extra={"items": articles}).to_dict())
    return blocks
