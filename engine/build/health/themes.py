"""Santé / Forme tab split (`split_fitness`) and Fitness filtering constants."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from build.calendar import run_projection, run_slot
from build.context import TITLES
from core.models import AnalysisBlock, AnalysisPoint, KpiBlock, KpiItem, NoteBlock, Theme, TwoColumnBlock

FITNESS_POINTS = {"Course.", "Allure.", "Cette semaine."}
FITNESS_KPIS = {"Séance du jour", "Course, 4 semaines", "Entraînement, 7 jours"}
FITNESS_CHARTS = {
    "Progression de ton allure",
    "Distance de chaque sortie",
    "Distance courue par jour",
    "Distance courue par semaine",
    "Kilomètres courus par semaine",
    "Charge d'entraînement par semaine",
    "Tes séances des 4 dernières semaines",
}

FITNESS_BLOCK_TYPES = (
    "programme",
    "coeur_facile",
    "sortie",
    "activite",
    "sortie_lecture",
    "pacing_recup",
    "records",
    "indice",
    "muscu",
    "calendrier",
)
MAX_INLINE_LABEL_LEN = 18
MAX_READING_POINTS = 4


@dataclass(slots=True)
class _PartitionedBlocks:
    """Blocks, charts, KPIs, and trailing note split between Santé and Forme tabs."""

    health_blocks: list[dict[str, Any]] = field(default_factory=list)
    fitness_blocks: list[dict[str, Any]] = field(default_factory=list)
    health_charts: list[dict[str, Any]] = field(default_factory=list)
    fitness_charts: list[dict[str, Any]] = field(default_factory=list)
    health_kpis: list[dict[str, Any]] = field(default_factory=list)
    fitness_kpis: list[dict[str, Any]] = field(default_factory=list)
    note: dict[str, Any] | None = None


def _pair_charts(charts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group chart blocks two by two into side-by-side `deux` containers."""
    return [TwoColumnBlock(blocks=charts[i : i + 2]).to_dict() for i in range(0, len(charts), 2)]


def _partition_blocks(blocks: list[dict[str, Any]]) -> _PartitionedBlocks:
    """Route Santé body blocks into Santé vs Forme buckets."""
    part = _PartitionedBlocks()
    for block in blocks:
        block_type = block["type"]
        if block_type in FITNESS_BLOCK_TYPES:
            part.fitness_blocks.append(block)
        elif block_type == "deux":
            for chart in block["blocs"]:
                target = part.fitness_charts if chart.get("titre") in FITNESS_CHARTS else part.health_charts
                target.append(chart)
        elif block_type == "kpis":
            part.health_kpis = [kpi for kpi in block["items"] if kpi["libelle"] not in FITNESS_KPIS]
            part.fitness_kpis = [kpi for kpi in block["items"] if kpi["libelle"] in FITNESS_KPIS]
        elif block_type == "note":
            part.note = block
        else:
            part.health_blocks.append(block)
    return part


def _inject_run_projection(fitness_kpis: list[dict[str, Any]], fitness_points: list[dict[str, Any]]) -> None:
    """Insert race time projection into Forme KPIs and reading points when available."""
    proj = run_projection()
    if not proj:
        return
    fitness_kpis.insert(
        1,
        KpiItem(
            label=f"Projection {proj['distance_km']} km",
            value=proj["temps"],
            note=f"{proj['allure']}/km arrêts compris",
        ).to_dict(),
    )
    fitness_points.append(
        AnalysisPoint(
            tone="bon" if proj["ecart_s"] <= 0 else "info",
            title=f"{proj['distance_km']} km.",
            value=proj["temps"],
            subtitle=f"estimés à {proj['allure']}/km, arrêts compris",
            text=proj["texte"],
        ).to_dict()
    )


def _inject_weather_slot(fitness_points: list[dict[str, Any]]) -> None:
    """Insert best running weather window into the Forme reading points when available."""
    slot = run_slot()
    if not slot:
        return
    fitness_points.insert(
        1,
        AnalysisPoint(
            tone=slot["ton"],
            title="Météo.",
            value=f"{slot['de']} h – {slot['a']} h",
            subtitle=f"meilleur créneau pour courir, {slot['t']}°, pluie {slot['pluie']} %",
            text="Meilleur créneau pour courir aujourd'hui : " + slot["texte"] + ".",
        ).to_dict(),
    )


def _other_sport_icon(session: dict[str, Any]) -> dict[str, str]:
    """Pictogram of a cardio session that is not a run (same rule as `rkSportIcon` on the page), else nothing."""
    if session["cat"] != "cardio":
        return {}
    if re.search(r"foot|soccer", session["libelle"], re.IGNORECASE):
        return {"ico": "ballon"}
    if re.search(r"\bv[ée]lo|cyclis|\bvtt\b", session["libelle"], re.IGNORECASE):
        return {"ico": "velo"}
    if re.search(r"tennis|padel", session["libelle"], re.IGNORECASE):
        return {"ico": "tennis"}
    walks_instead = (session.get("adapte") or {}).get("forme") == "marche"
    if walks_instead or re.search(r"marche|randonn", session["libelle"], re.IGNORECASE):
        return {"ico": "rk-pas"}
    return {}


def _build_today_session_point(today_session: dict[str, Any]) -> dict[str, Any]:
    """Build the leading 'Aujourd'hui.' reading point from today's scheduled workout and adaptation."""
    first_sentence = today_session["texte"].split(".")[0]
    lower_sentence = first_sentence[0].lower() + first_sentence[1:] if first_sentence else ""
    short_label = len(today_session["libelle"]) <= MAX_INLINE_LABEL_LEN
    has_detail_state = today_session["etat"] in ("rattrapage", "fait")
    tone = "alerte" if today_session["etat"] == "rattrapage" else "bon" if today_session["etat"] == "fait" else "info"
    point: dict[str, Any] = {
        "ton": tone,
        "titre": "Aujourd'hui.",
        "valeur": today_session["libelle"] if short_label else None,
        "sous": (lower_sentence if has_detail_state else "") if short_label else today_session["libelle"],
        "texte": today_session["libelle"]
        + (f", {lower_sentence}." if has_detail_state else f". {today_session['texte']}".rstrip()),
    }
    adapted = today_session.get("adapte")
    if adapted:
        point.update(
            {
                "ton": "mauvais" if adapted["ton"] == "rouge" else "alerte",
                "valeur": adapted["valeur"],
                "sous": adapted["sous"],
                "detail": True,
                "texte": f"Prévu : {today_session['libelle']}. {adapted['texte']}",
            }
        )
    return point


def _build_fitness_title(fitness_kpis: list[dict[str, Any]], today_session: dict[str, Any]) -> str:
    """Build the Forme reading block headline from 4-week mileage and today's session status."""
    km_val = next((kpi["valeur"] for kpi in fitness_kpis if kpi["libelle"] == "Course, 4 semaines"), None)
    suffix = {
        "rattrapage": f", {today_session.get('libelle', '').replace('Rattrapage : ', '')} à rattraper aujourd'hui",
        "a_faire": f", {today_session.get('libelle')} au programme aujourd'hui",
        "fait": f", {today_session.get('libelle')} faite aujourd'hui",
    }.get(today_session["etat"], ", repos aujourd'hui")
    if today_session.get("adapte"):
        suffix = {
            "marche": ", de la marche à la place de la course aujourd'hui",
            "prudent": ", marche ou kilomètre test prudent aujourd'hui",
        }.get(today_session["adapte"]["forme"], ", course raccourcie aujourd'hui")
    return (f"{km_val} courus en 4 semaines" if km_val else "Ton entraînement") + suffix


def _build_health_title(health_kpis: list[dict[str, Any]]) -> str:
    """Build the Santé reading block headline from 7-day average steps and active calories."""
    steps_val = next((kpi["valeur"] for kpi in health_kpis if kpi["libelle"] == "Pas, moyenne 7 jours"), None)
    kcal_val = next((kpi["valeur"] for kpi in health_kpis if kpi["libelle"] == "Calories actives, 7 jours"), None)
    if not (steps_val or kcal_val):
        return "Relevés de santé"
    parts = [
        part
        for part in (f"{steps_val} pas" if steps_val else None, f"{kcal_val} actives" if kcal_val else None)
        if part
    ]
    return " et ".join(parts) + " par jour cette semaine"


def _build_health_tab(
    health: dict[str, Any], reading: dict[str, Any], part: _PartitionedBlocks, health_points: list[dict[str, Any]]
) -> dict[str, Any]:
    """The Santé tab: reading, KPIs, daily blocks, paired charts, stale daily blocks, source note."""
    fresh_blocks = [block for block in part.health_blocks if not (block["type"] == "journee" and block.get("note"))]
    stale_blocks = [block for block in part.health_blocks if block["type"] == "journee" and block.get("note")]
    return {
        **health,
        "blocs": [
            {
                **reading,
                "sur_titre": "Lecture de la santé",
                "titre": _build_health_title(part.health_kpis),
                "points": health_points[:MAX_READING_POINTS],
            },
            KpiBlock(items=part.health_kpis).to_dict(),
        ]
        + fresh_blocks
        + _pair_charts(part.health_charts)
        + stale_blocks
        + ([part.note] if part.note else []),
    }


def _build_fitness_tab(
    part: _PartitionedBlocks, fitness_points: list[dict[str, Any]], today_session: dict[str, Any]
) -> dict[str, Any]:
    """The Forme tab: KPIs, training reading, program blocks, paired charts, source note."""
    return Theme(
        id="forme",
        title=TITLES.get("forme", "Forme"),
        blocks=[
            KpiBlock(items=part.fitness_kpis),
            AnalysisBlock(
                eyebrow="Lecture de l'entraînement",
                title=_build_fitness_title(part.fitness_kpis, today_session),
                points=fitness_points[:MAX_READING_POINTS],
            ),
        ]
        + part.fitness_blocks
        + _pair_charts(part.fitness_charts)
        + [
            NoteBlock(
                text=(
                    "Séances relevées sur Strava à chaque passage de la routine, "
                    "programme tiré de ton agenda (programme-sport.json). "
                    "Lecture descriptive, pas un avis médical."
                )
            )
        ],
    ).to_dict()


def split_fitness(health: dict[str, Any] | None) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Split combined Santé theme into two tabs: Santé (daily metrics) and Forme (training & running)."""
    if not health:
        return None, None
    reading = health["blocs"][0]
    part = _partition_blocks(health["blocs"][1:])
    fitness_points = [pt for pt in reading["points"] if pt["titre"] in FITNESS_POINTS]
    health_points = [pt for pt in reading["points"] if pt["titre"] not in FITNESS_POINTS]

    _inject_run_projection(part.fitness_kpis, fitness_points)
    _inject_weather_slot(fitness_points)

    prog = next((block for block in part.fitness_blocks if block["type"] == "programme"), None)
    if prog is not None:
        part.fitness_blocks = [prog, *[b for b in part.fitness_blocks if b is not prog]]
    if prog:
        fitness_points.insert(0, _build_today_session_point(prog["aujourdhui"]))

    today_session = prog["aujourdhui"] if prog else {"etat": "repos"}
    for pt in fitness_points:
        # every cell opens its full sentence, so all of them light up under the pointer
        pt["detail"] = True
        if pt["titre"] == "Aujourd'hui." and today_session.get("cat"):
            pt["teinte"] = "rk-sc-cardio" if today_session["cat"] == "cardio" else "rk-sc-muscu"
            pt.update(_other_sport_icon(today_session))

    health_tab = _build_health_tab(health, reading, part, health_points)
    fitness_tab = _build_fitness_tab(part, fitness_points, today_session)
    return health_tab, fitness_tab
