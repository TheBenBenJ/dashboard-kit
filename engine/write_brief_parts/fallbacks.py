"""Deterministic readings used when the local model is silent or its text does not pass validation."""

from __future__ import annotations

import re
from typing import Any

from core.models import AnalysisPoint

from .shapes import JsonDict, reading_block
from .text import split_words

MAX_ACTION_POINTS = 3
MAX_READING_POINTS = 4
MAX_READING_SECTIONS = 2  # the news reading names the first headline of this many sections
POINT_TITLE_MAX_CHARS = 30
POINT_TEXT_MAX_WORDS = 20
MIN_FORM_RESULTS = 3


def _point(tone: str, title: str, text: str) -> JsonDict:
    """A reading point in its wire form (`ton`, `titre`, `texte`), as `reading_block` expects it."""
    return AnalysisPoint(tone=tone, title=title, text=text).to_dict()


def plural_suffix(count: int) -> str:
    """French plural suffix: 's' when `count` is above one."""
    return "s" * (count > 1)


def format_rank(position: Any) -> str | None:
    """Ordinal label of a league position ('1er', '2e'), None when unknown."""
    if not isinstance(position, int) or position <= 0:
        return None
    return "1er" if position == 1 else f"{position}e"


def summarize_form(results: Any) -> str | None:
    """Wins, draws and losses of a W/D/L string such as 'WWDLW', None when it is not a form string."""
    results = str(results or "").upper()
    if not re.fullmatch(rf"[WDL]{{{MIN_FORM_RESULTS},}}", results):
        return None
    wins, draws, losses = results.count("W"), results.count("D"), results.count("L")
    return (
        f"{wins} victoire{plural_suffix(wins)}, {draws} nul{plural_suffix(draws)}, "
        f"{losses} défaite{plural_suffix(losses)}"
    )


def fallback_action_summary(items: list[JsonDict]) -> JsonDict:
    """Reading of the 'À traiter' tab computed from the kept mails."""
    actionable_count = sum(item["priorite"] != "basse" for item in items)
    urgent_count = sum(item["priorite"] == "haute" for item in items)
    unread_count = sum(not item["action"] for item in items)  # `mail_rules.unread_triage`
    title = (
        (
            f"{actionable_count} mail{plural_suffix(actionable_count)} demande{'nt' * (actionable_count > 1)} un geste"
            + (f", dont {urgent_count} urgent{plural_suffix(urgent_count)}" if urgent_count else "")
        )
        if actionable_count
        else f"{unread_count} mail{plural_suffix(unread_count)} à lire"
        if unread_count
        else "Boîte à jour : rien ne demande de geste"
    )
    points = [
        _point(
            "alerte" if item["priorite"] == "haute" else "info",
            item["expediteur"][:POINT_TITLE_MAX_CHARS] + ".",
            " ".join(split_words(item["action"] or item["titre"])[:POINT_TEXT_MAX_WORDS]),
        )
        for item in items[:MAX_ACTION_POINTS]
    ]
    return reading_block(
        title,
        points or [_point("bon", "Rien en attente.", "Aucun mail ne demande de geste aujourd'hui.")],
    )


def fallback_sports_summary(club_data: JsonDict, evening_matches: list[JsonDict]) -> JsonDict:
    """Reading of the Sport tab computed from the followed team's matches and tonight's bets."""
    points: list[JsonDict] = []
    if club_data.get("prochain"):
        upcoming = club_data["prochain"]
        points.append(
            _point(
                "info",
                "Prochain match.",
                f"{upcoming['affiche']}, {upcoming['quand']}"
                + (f", sur {upcoming['chaine']}" if upcoming["chaine"] else "")
                + ".",
            )
        )
    if club_data.get("dernier"):
        last = club_data["dernier"]
        points.append(_point("info", "Dernier match.", f"{last['affiche']} {last['score']}, le {last['date']}."))
    if evening_matches:
        count = len(evening_matches)
        points.append(
            _point("info", "Ce soir.", f"{count} match{plural_suffix(count)} au programme des paris du soir.")
        )
    title = (
        f"{club_data['prochain']['affiche']} {club_data['prochain']['quand'].split(',')[0]}"
        if club_data.get("prochain")
        else "Le sport du jour"
    )
    return reading_block(
        title,
        points[:MAX_READING_POINTS] or [_point("info", "Calme.", "Pas de match de l'équipe suivie cette semaine.")],
    )


def fallback_news_summary(sections: dict[str, list[JsonDict]]) -> JsonDict:
    """Reading of the Actu tab: the first headline of France and of the world, or of the first sections chosen."""
    points = [
        _point("info", section_name + ".", " ".join(split_words(article["titre"])[:POINT_TEXT_MAX_WORDS]))
        for section_name, articles in list(sections.items())[:MAX_READING_SECTIONS]
        for article in articles[:1]
    ]
    return reading_block(
        "Ce que disent les titres du jour",
        points or [_point("info", "Calme.", "Peu de titres ce matin.")],
    )
