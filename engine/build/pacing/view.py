"""KPIs, reading points and stage block of the pacing theme, built from the computed state.

`build_pacing_theme` in `build/pacing/__init__.py` passes the state and configuration in through `_PacingViewContext`
and keeps the blocks that read the stores the tests patch there (heart curve, journal timeline).
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Any

from build.context import date_fr
from build.formatters import last_known_index
from build.health import easy_hr
from build.health import recovery as health_recovery
from build.pacing.labels import (
    day_in_sentence,
    relative_day_label,
    since_window_label,
    stage_days_value,
    stage_held,
    window_cause_label,
)
from build.pacing.night import CALCULATED_NIGHT_STATES, NIGHT_WITHOUT_MARKERS_TEXT
from build.pacing.rules import PACING_STAGES
from build.pacing.trends import TREND_DAYS
from core.models import AnalysisPoint, KpiItem
from core.pacing_models import (
    PacingBarVisual,
    PacingForecastDay,
    PacingLoadDay,
    PacingStageBlock,
    PacingStepDay,
    PacingWindowVisual,
)
from core.pacing_plan import pacing_plan

LIGHT_LEVELS = {"vert": 1, "orange": 2, "rouge": 3}  # bar heights of the traffic light history
MIN_COUNTED_MARKERS = 2  # out-of-range markers from which the light's note counts them instead of naming them
MAX_SUMMARY_MARKERS = 3  # morning markers named in the one-line summary
MAX_PACING_POINTS = 5  # reading points kept in the pacing analysis
HOURS_PER_DAY = 24
UPCOMING_RISK_DAYS = 3  # days ahead shown in the post-effort window strip


@dataclass(slots=True)
class _PacingViewContext:
    """Bundled state and formatted labels for rendering pacing KPIs and reading points."""

    state: dict[str, Any]
    cfg: dict[str, Any]
    stage: dict[str, Any]
    ceiling: int
    window: dict[str, Any] | None
    window_days: int
    cause_text: str
    since_text: str
    night_ok: bool


def _recovery_index_kpi(ix: dict[str, Any]) -> KpiItem:
    """KPI of the recovery index with its 14-day bar history."""
    cap, count, hist = ix.get("plafond"), ix["n"], ix["historique"]
    last = len(hist) - 1 if ix["valeur"] is not None else last_known_index([h["v"] for h in hist])
    if ix["valeur"] is not None:
        note = f"{ix['nom'].lower()} · " + (cap["raison"] if cap else f"sur {count} repère{'s' if count > 1 else ''}")
    else:
        note = NIGHT_WITHOUT_MARKERS_TEXT.get(ix["nuit"], "pas de relevé de la nuit")
        if last is not None:
            note = f"{relative_day_label(ix['dates'][last])} · {note}"
    hist = hist[: last + 1] if last is not None else hist
    return KpiItem(
        label="Récupération",
        icon="rk-lever",
        value=f"{hist[last]['v']} / 100" if last is not None else "—",
        note=note,
        visual=PacingBarVisual(
            values=[h["v"] for h in hist],
            dates=ix["dates"][: len(hist)],
            title="Indice de récupération, 14 jours",
            titles=[
                date_fr(day_iso)
                + " : "
                + (
                    f"{h['v']}" + (f", {h['plafond']}" if h["plafond"] else "")
                    if h["v"] is not None
                    else NIGHT_WITHOUT_MARKERS_TEXT.get(night_state, "pas de relevé")
                )
                for day_iso, h, night_state in zip(ix["dates"], hist, ix["nuits"])
            ],
        ),
    )


def _light_kpi(ctx: _PacingViewContext) -> KpiItem:
    """KPI of today's traffic light with its reason (or the reassuring night note when green)."""
    p = ctx.state
    night_note = (
        "marqueurs dans ta norme"
        if ctx.night_ok
        else NIGHT_WITHOUT_MARKERS_TEXT.get(p["nuit"], "pas de relevé de la nuit")
    )
    return KpiItem(
        label="Feu du jour",
        icon="rk-batterie",
        value=p["feu"].capitalize(),
        note=night_note if p["feu"] == "vert" else _light_note(p),
        visual=_light_history_visual(p["feux"]),
    )


def _window_end_label(window: dict[str, Any]) -> str:
    """End of the post-effort window in two words (`Demain matin`, `Mer. 2 au matin`): the cell holds nothing else."""
    label = relative_day_label(window["fin"], True)
    if label == "aujourd'hui":
        return "Ce matin"
    return "Demain matin" if label == "demain" else f"{label[:1].upper()}{label[1:]} au matin"


def _light_note(p: dict[str, Any]) -> str:
    """Why the light is not green, in a few words: several night markers are counted, not listed."""
    alerts = [m for m in p["marqueurs"] if not m["ok"]]
    if not p["risque"] or len(alerts) < MIN_COUNTED_MARKERS:
        return p["pourquoi"]
    return f"fenêtre post-effort · {len(alerts)} repères hors norme sur {len(p['marqueurs'])}"


def _light_history_visual(history: list[dict[str, Any]]) -> PacingBarVisual:
    """Bars of the last traffic lights: the stricter the light, the taller the bar, in its colour."""
    return PacingBarVisual(
        values=[LIGHT_LEVELS.get(day["feu"]) for day in history],
        title=f"Feu du jour, {len(history)} jours",
        titles=[
            f"{date_fr(day['date'])} : " + (f"{day['feu']}, {day['pourquoi']}" if day["feu"] else "pas de relevé")
            for day in history
        ],
        tones=[day["feu"] for day in history],
        dates=[day["date"] for day in history],
    )


def _steps_kpi(p: dict[str, Any]) -> KpiItem:
    """KPI of today's steps against the 7-day average."""
    recent = p["jours"][-len(p["feux"]) :]
    return KpiItem(
        label="Pas aujourd'hui",
        value=f"{p['pas_auj']:,}".replace(",", " "),
        note=f"moyenne 7 jours {p['pas_moy7']:,}".replace(",", " ") if p["pas_moy7"] else "",
        visual=PacingBarVisual(
            values=[j.get("pas") for j in recent],
            title=f"Pas par jour, {len(recent)} jours",
            titles=[
                f"{date_fr(j['date'])} : " + ("pas de relevé" if j.get("pas") is None else f"{j['pas']} pas")
                for j in recent
            ],
        ),
    )


def _pacing_kpis(ctx: _PacingViewContext) -> list[KpiItem]:
    """Build the top KPI strip for the pacing theme."""
    p, cfg, window = ctx.state, ctx.cfg, ctx.window
    kpis = [
        _light_kpi(ctx),
        KpiItem(
            label=f"Au-dessus de {ctx.ceiling} bpm",
            icon="rk-coeur",
            value=f"{p['min_auj']} min" if p["min_auj"] is not None else "—",
            note=(f"hier {p['min_hier']} min · " if p["min_hier"] is not None else "")
            + f"chargée à {cfg['seuil_charge_min']} min",
        ),
        KpiItem(
            label="Fenêtre post-effort",
            icon="rk-horloge",
            value=_window_end_label(window) if window else "Aucune",
            note="" if window else "pas de journée chargée " + ctx.since_text,
            tint="d-charge",
            visual=PacingWindowVisual(window["depuis"], window["fin"], ctx.cause_text) if window else None,
        ),
        KpiItem(
            label="Jours sans malaise",
            icon="rk-bouclier",
            value=stage_days_value(p["jours_sans"], cfg["jours_palier"]),
            note=f"palier {cfg['palier']}{' tenu' if stage_held(p['jours_sans'], cfg['jours_palier']) else ''} · "
            + (
                f"{p['renseignes']} jour{'s' if p['renseignes'] > 1 else ''} au journal"
                if p["renseignes"]
                else "journal à remplir"
            ),
        ),
    ]
    ix = (health_recovery.RECOVERY_DAY or {}).get("indice")
    if ix:
        kpis.insert(1, _recovery_index_kpi(ix))
    elif p["vfc"]:
        kpis.append(
            KpiItem(
                label="VFC de la nuit",
                value=f"{p['vfc']} ms",
                note=f"moyenne de la semaine {p['vfc_semaine']} ms" if p["vfc_semaine"] else "",
            )
        )
    if p["pas_auj"] is not None:
        kpis.append(_steps_kpi(p))
    return kpis


def _load_analysis_point(ctx: _PacingViewContext) -> AnalysisPoint:
    """Build the 'Charge.' reading point for the active lookback window."""
    p, cfg = ctx.state, ctx.cfg
    heavy_days = [j for j in p["jours"][-(ctx.window_days + 1) :] if j["lourd"]]
    if not heavy_days:
        return AnalysisPoint(
            tone="bon",
            title="Charge.",
            text=(
                f"Aucune journée à {cfg['seuil_charge_min']} min ou plus "
                f"au-dessus de {ctx.ceiling} bpm {ctx.since_text}."
            ),
        )
    parts = [
        (f"{j['min_plafond']} min" if j["cause"] == "effort" else f"{j['journal'].get('ecran_h'):g} h d'écran")
        + " "
        + day_in_sentence(j["date"])
        for j in heavy_days
    ]
    joined = ", ".join(parts)
    return AnalysisPoint(
        tone="alerte",
        title="Charge.",
        subtitle=f"au-dessus de {ctx.ceiling} bpm : {joined}",
        detail=True,
        text=(
            f"Au-dessus de {ctx.ceiling} bpm : {joined}. "
            f"Rester longtemps au-dessus, {cfg['seuil_charge_min']} min ou plus dans la journée, "
            "c'est ce qui expose aux malaises décalés, souvent 24 à 48 h plus tard."
        ),
    )


def _calculated_night_point(markers: list[dict[str, Any]]) -> AnalysisPoint:
    """Build the 'Ce matin.' point summarizing the first three morning markers of a calculated night."""
    alerts = [m for m in markers if not m["ok"]]

    def marker_name(marker: dict[str, Any]) -> str:
        """Lower-case a marker name, keeping acronyms such as HRV upper-case."""
        return marker["nom"] if marker["nom"][:2].isupper() else marker["nom"].lower()

    summary_line = ", ".join(f"{marker_name(m)} {m['valeur']}" for m in markers[:MAX_SUMMARY_MARKERS])
    return AnalysisPoint(
        tone="alerte" if alerts else "bon",
        title="Ce matin.",
        subtitle=(
            f"{len(alerts)} repère{'s' if len(alerts) > 1 else ''} hors norme sur {len(markers)}"
            if alerts
            else f"{len(markers)} repères dans ta norme"
        ),
        detail=True,
        text=summary_line[:1].upper()
        + summary_line[1:]
        + (
            " : " + ", ".join(m["nom"].lower() for m in alerts) + " hors de ta norme."
            if alerts
            else (
                " : dans ta norme. Ils ne prédisent pas un malaise décalé : "
                "c'est le journal des prochains jours qui le dira."
            )
        ),
    )


def _morning_analysis_point(ctx: _PacingViewContext) -> AnalysisPoint | None:
    """Build the 'Ce matin.' reading point for calculated or provisional nights."""
    p = ctx.state
    if p["marqueurs"]:
        return _calculated_night_point(p["marqueurs"])
    if ctx.night_ok:
        return None

    prov = p.get("provisoires") or {}
    prov_label = "Relevé partiel" if p["nuit"] == "incomplète" else "Pour l'instant"
    vals = ", ".join(
        f"{label} {prov[key]}"
        for key, label in (("recharge", "recharge"), ("fc", "FC au repos"), ("vfc", "VFC"))
        if prov.get(key)
    )
    night_texts = {
        "pas calculée": (
            "Nuit pas encore calculée par Garmin : synchronise ta montre (ouvre Garmin Connect), puis Actualiser."
        ),
        "incomplète": (
            "Nuit incomplète : la montre a été retirée en cours de nuit, Garmin ne calculera pas ce sommeil."
        ),
        "non portée": "Pas de relevé cette nuit : la montre n'a pas été portée pour dormir.",
        "absente": (
            "Pas encore de relevé de la nuit : la montre n'a pas encore synchronisé, "
            "ouvre Garmin Connect, puis Actualiser."
        ),
    }
    base_text = night_texts.get(p["nuit"], "Pas de relevé de la nuit.")
    return AnalysisPoint(
        tone="info",
        title="Ce matin.",
        subtitle=(
            "nuit incomplète : montre retirée"
            if p["nuit"] == "incomplète"
            else NIGHT_WITHOUT_MARKERS_TEXT.get(p["nuit"], "pas de relevé de la nuit")
        ),
        detail=True,
        text=(
            base_text + " Ses repères ne comptent pas dans le feu, "
            "qui se décide sur la fenêtre post-effort, la charge et le journal."
            + (f" {prov_label} : {vals}." if vals else "")
        ),
    )


def _easy_hr_analysis_point() -> AnalysisPoint | None:
    """Build the 'Cœur à allure facile.' reading point when easy-pace HR data is available."""
    cf = easy_hr.EFFORT_RECOVERY or {}
    if not cf.get("derniere"):
        return None
    latest = cf["derniere"]
    low_thr, high_thr = cf["seuils"]
    conclusion = (health_recovery.RECOVERY_DAY or {}).get("conclusion")
    today_summary = ""
    if conclusion and (conclusion.get("etat") or conclusion.get("titre")):
        parts = [x[:1].lower() + x[1:] for x in (conclusion.get("etat"), conclusion.get("titre")) if x]
        today_summary = f"Aujourd'hui : {', '.join(parts)}. "
    verdict_sub = cf["verdict"][0].lower() + cf["verdict"][1:] + " " if cf["etat"] else "dernière mesure "
    return AnalysisPoint(
        tone={"vert": "bon", "ambre": "alerte", "rouge": "mauvais"}.get(cf["etat"], "info"),
        title="Cœur à allure facile.",
        value=f"{latest['estime']} bpm",
        subtitle=verdict_sub + day_in_sentence(latest["date"]) + f" · base {cf['base']}",
        detail=True,
        text=(
            f"À 6:30/km, ton cœur était estimé à {latest['estime']} bpm {day_in_sentence(latest['date'])}, "
            f"pour {cf['base']} sur ta base, une sortie faite reposé. "
            + (f"{cf['verdict']}. " if cf["etat"] else "")
            + today_summary
            + f"Si tu cours, le kilomètre test : après 5 min de marche, 1 km à 6:30–7:00 ; "
            f"vers {cf['base'] + 1} ou moins, récupéré ; entre {low_thr} et {high_thr}, "
            f"récupération incomplète ; au-dessus de {high_thr}, pas le jour. "
            "Le feu du jour ne tient pas compte du cœur à allure facile."
        ),
        viz={
            "type": "points",
            "points": [
                [r["date"], r["estime"], r["etat"], r.get("methode") == "moyenne"]
                for r in cf["sorties"]
                if r.get("estime")
            ],
            "base": cf["base"],
            "debut": cf["debut"],
            "fin": cf["fin"],
        },
    )


def _stage_days_sentence(name: str, days_without: int, target_days: int) -> str:
    """Opening of the stage reading: the days on the way to the target, or the stage held past it."""
    days = f"{days_without} jour{'s' if days_without > 1 else ''}"
    if stage_held(days_without, target_days):
        return f"{name}, palier tenu : {days} sans malaise"
    return f"{name}, {days} sur {target_days} sans malaise"


def _stage_analysis_point(ctx: _PacingViewContext) -> AnalysisPoint:
    """Build the 'Palier.' reading point summarizing days without PEM and weekly heavy days."""
    p, cfg, pal = ctx.state, ctx.cfg, ctx.stage
    heavy_count, max_heavy = len(p["chargees7"]), pal["chargees_max"]
    allowed_txt = "n'en prévoit aucune" if max_heavy == 0 else f"en permet {max_heavy} par semaine"
    heavy_plural = "s" if heavy_count > 1 else ""
    since_clause = (
        (", commence le " if p["depuis"] > datetime.date.today().isoformat() else ", compté depuis le ")
        + date_fr(p["depuis"])
        if p["depuis"]
        else ""
    )
    return AnalysisPoint(
        tone="alerte" if heavy_count > max_heavy else "info",
        title="Palier.",
        value=stage_days_value(p["jours_sans"], cfg["jours_palier"]),
        subtitle=(
            f"jours sans malaise, {pal['nom']} · {heavy_count} journée{heavy_plural} chargée{heavy_plural} sur 7 jours"
        ),
        detail=True,
        text=(
            _stage_days_sentence(pal["nom"], p["jours_sans"], cfg["jours_palier"])
            + since_clause
            + f". {heavy_count} journée{heavy_plural} chargée{heavy_plural} sur 7 jours, le palier {allowed_txt}."
        ),
    )


def _pacing_analysis_points(ctx: _PacingViewContext) -> list[AnalysisPoint]:
    """Assemble up to five editorial reading points for the pacing section."""
    points: list[AnalysisPoint] = [_load_analysis_point(ctx)]
    morning_pt = _morning_analysis_point(ctx)
    if morning_pt:
        points.append(morning_pt)
    easy_pt = _easy_hr_analysis_point()
    if easy_pt:
        points.append(easy_pt)
    points.append(_stage_analysis_point(ctx))
    if ctx.state["journal_auj"] and ctx.state["symptomes_forts"]:
        points.append(
            AnalysisPoint(
                tone="alerte",
                title="Journal.",
                text="Marqué aujourd'hui : " + ", ".join(s.lower() for s in ctx.state["symptomes_forts"]) + ".",
            )
        )
    return points[:MAX_PACING_POINTS]


def _stage_rules(ctx: _PacingViewContext) -> list[list[str]]:
    """Safety rules shown under the program tier (progression, heavy days, threshold, screen time)."""
    cfg = ctx.cfg
    return [
        [
            "Passer au palier suivant",
            (f"{cfg['jours_palier']} jours sans malaise post-effort au journal, et jamais deux feux rouges de suite."),
        ],
        ["Après un malaise", "retour au palier précédent, et une semaine sans journée chargée."],
        [
            "Journées chargées",
            (
                f"jamais pendant une fenêtre post-effort ({ctx.window_days * HOURS_PER_DAY} h et la nuit suivante) "
                "ni un jour de feu orange ou rouge, "
                f"et toujours à {ctx.window_days + 1} jours d'écart au moins."
            ),
        ],
        [
            "Arrêt immédiat",
            f"{pacing_plan().stop_signs} : stop, puis relaxation dans le noir.",
        ],
        [
            "Seuil",
            (
                f"{ctx.ceiling} bpm, le haut de la zone 2 de ta montre : "
                f"{cfg['seuil_charge_min']} min ou plus au-dessus dans la journée, "
                "la journée compte comme chargée. Tes symptômes passent avant la montre."
            ),
        ],
        [
            "Écran",
            (
                f"au-delà de {cfg['seuil_ecran_h']:g} h d'écran, la journée compte comme chargée : "
                "pas de séance ce jour-là ni le lendemain."
            ),
        ],
    ]


def _build_stage_block(ctx: _PacingViewContext, zones: list[int]) -> PacingStageBlock:
    """Build the program tier block with weekly schedule, steps strip, and safety rules."""
    p, cfg, pal = ctx.state, ctx.cfg, ctx.stage
    next_stage = PACING_STAGES.get(str(int(cfg["palier"]) + 1))
    return PacingStageBlock(
        title=f"Ton programme · {pal['nom']}",
        stage=cfg["palier"],
        name=pal["nom"],
        days_without=p["jours_sans"],
        target=cfg["jours_palier"],
        since=p["depuis"],
        last_pem=p["dernier_mpe"],
        week=pal["semaine"],
        avoid=pal["a_eviter"],
        next_stage=next_stage["nom"] if next_stage else None,
        loaded=len(p["chargees7"]),
        loaded_max=pal["chargees_max"],
        threshold=ctx.ceiling,
        threshold_min=cfg["seuil_charge_min"],
        steps=[PacingStepDay(j["date"], j["pas"]) for j in p["jours"][:-1] if j.get("pas") is not None][-TREND_DAYS:],
        zones_under_threshold=sum(1 for z in zones[1:] if z <= ctx.ceiling + 1) if zones else 2,
        rules=_stage_rules(ctx),
        note=(
            "Proposition calée sur ton seuil et sur tes sorties récentes, à valider avec ton équipe médicale. "
            "Palier, seuil et durées se règlent dans le menu ⋯."
        ),
        load7=[PacingLoadDay(j["date"], j["min_plafond"], bool(j["lourd"])) for j in p["jours"][-TREND_DAYS:]],
    )


def _view_context(state: dict[str, Any]) -> _PacingViewContext:
    """Bundle the pacing state with the labels the KPIs, reading points and blocks share."""
    cfg = state["cfg"]
    window = state["fenetre"]
    window_days = cfg["fenetre_jours"]
    return _PacingViewContext(
        state=state,
        cfg=cfg,
        stage=PACING_STAGES[cfg["palier"]],
        ceiling=cfg["plafond_fc"],
        window=window,
        window_days=window_days,
        cause_text=window_cause_label(window, cfg["plafond_fc"]) if window else "",
        since_text=since_window_label(window_days),
        night_ok=state["nuit"] in CALCULATED_NIGHT_STATES,
    )


def _forecast_next_three_days(window: dict[str, Any] | None) -> list[PacingForecastDay]:
    """Flag which of the next three days still fall inside the active post-effort window."""
    return [
        PacingForecastDay(
            date_iso=(d := (datetime.date.today() + datetime.timedelta(days=k)).isoformat()),
            label=relative_day_label(d, True),
            risk=bool(window and d <= window["jusqua"]),
        )
        for k in range(1, UPCOMING_RISK_DAYS + 1)
    ]
