"""Easy-pace heart rate recovery indicator (6:30/km normalized HR) and 'Ta récupération' block."""

from __future__ import annotations

import datetime
import json
import re
import statistics
from typing import Any

from build.context import CONFIG, DAY_DATA, INCIDENTS, date_fr
from build.formatters import ISO_DATE_LENGTH, ISO_TIME_HHMM, METERS_PER_KM, SECONDS_PER_MINUTE
from build.health.shared import dedupe_sessions, garmin_extra_days
from build.health.wire_models import EasyHeartBlock, EasyPaceHeart, RecoveryRule
from build.store_incidents import report_store_failure
from core.owner import owner
from core.pacing_plan import pacing_plan
from core.paths import store_path

# Easy-pace heart rate indicator: normalizes each run's HR to 6:30/km (390 s/km).
EASY_PACE_S = 390
EASY_PACE_BOUNDS_S = (360, 450)  # 6:00 to 7:30/km
EASY_PACE_START_S = 480  # exclude first 8 min while HR ramps up
EASY_PACE_MIN_S = 300  # require >= 5 min at easy pace
EFFORT_RECOVERY_GAPS = (6, 16)  # <= +6 recovered, <= +16 incomplete, > +16 unrecovered
EFFORT_RECOVERY_WEEKS = 6
EFFORT_RECOVERY_FRESH_DAYS = 14
EFFORT_RECOVERY: dict[str, Any] | None = None  # populated once per build by effort_recovery()

MIN_RUN_DISTANCE_KM = 2
MIN_SERIES_POINTS = 20
MAX_SERIES_STEP_S = 60
MIN_SPLIT_DISTANCE_M = 800
MIN_GARMIN_BLOCK_DISTANCE_M = 200
MIN_VALID_BASE_BPM = 90
MAX_VALID_BASE_BPM = 200
MAX_RECOVERY_DAY_CEILING_MIN = 10

_VERDICTS_BY_STATE = {
    "vert": "Récupéré",
    "ambre": "Récupération incomplète",
    "rouge": "Pas récupéré",
    "": "Pas de mesure récente",
}
_SAYINGS_BY_STATE = {
    "vert": "Ton cœur à allure facile était dans ta base.",
    "ambre": "Ton cœur montait un peu à allure facile.",
    "rouge": "Ton cœur montait trop à allure facile.",
    "": "Plus de mesure depuis 14 jours : le kilomètre test dira où tu en es.",
}
_LATEST_RUN_KEYS = ("date", "heure", "km", "allure_s", "fc", "estime", "methode", "etat")
_WINDOW_RUN_KEYS = ("date", "heure", "km", "allure_s", "fc", "estime", "methode", "etat", "raison")


def easy_hr_pieces(
    pieces: list[tuple[float, float, float, float | None]],
    use_median: bool,
) -> str | tuple[float, float] | None:
    """Estimate heart rate at 6:30/km from run segments [(start_s, dur_s, pace_s_km, hr)].

    Returns 'rapide' if >50% of time after 8 min is faster than 6:00/km, None if <5 min
    in easy pace zone, else (bpm, retained_seconds).
    """
    after_warmup = [seg for seg in pieces if seg[1] > 0 and seg[2] and seg[0] + seg[1] / 2 >= EASY_PACE_START_S]
    ran_s = sum(seg[1] for seg in after_warmup)
    if ran_s and sum(seg[1] for seg in after_warmup if seg[2] < EASY_PACE_BOUNDS_S[0]) > ran_s / 2:
        return "rapide"
    in_zone = [seg for seg in after_warmup if EASY_PACE_BOUNDS_S[0] <= seg[2] <= EASY_PACE_BOUNDS_S[1] and seg[3]]
    dur_s = sum(seg[1] for seg in in_zone)
    if dur_s < EASY_PACE_MIN_S:
        return None
    estimates = [(seg[3] or 0.0) * seg[2] / EASY_PACE_S for seg in in_zone]
    bpm = statistics.median(estimates) if use_median else sum(e * seg[1] for e, seg in zip(estimates, in_zone)) / dur_s
    return bpm, dur_s


def _collect_segment_sources(
    session: dict[str, Any],
    garmin_act: dict[str, Any] | None,
) -> list[tuple[str, list[tuple[float, float, float, float | None]], bool]]:
    """Extract ordered candidate segment streams (curve, Strava splits, Garmin laps) for HR estimation."""
    sources: list[tuple[str, list[tuple[float, float, float, float | None]], bool]] = []
    series = session.get("serie") or []
    if len(series) >= MIN_SERIES_POINTS:
        curve = [
            (pt[0], min(series[idx + 1][0] - pt[0], MAX_SERIES_STEP_S), pt[2], pt[3])
            for idx, pt in enumerate(series[:-1])
        ]
        sources.append(("courbe", curve, True))

    elapsed = 0
    laps: list[tuple[float, float, float, float | None]] = []
    for split in session.get("splits") or []:
        if split.get("s") and split.get("m"):
            if split["m"] >= MIN_SPLIT_DISTANCE_M:
                laps.append((elapsed, split["s"], split["s"] * METERS_PER_KM / split["m"], split.get("fc")))
            elapsed += split["s"]
    if laps:
        sources.append(("tours", laps, False))

    garmin_blocks = [
        (blk[0], blk[1] - blk[0], (blk[1] - blk[0]) * METERS_PER_KM / blk[2], blk[3])
        for blk in (garmin_act or {}).get("blocs") or []
        if blk[2] and blk[2] >= MIN_GARMIN_BLOCK_DISTANCE_M and blk[1] > blk[0]
    ]
    if garmin_blocks:
        sources.append(("tours", garmin_blocks, False))
    return sources


def easy_pace_heart(
    session: dict[str, Any],
    garmin_act: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Estimate a run's heart rate normalized to 6:30/km from curve, splits, laps, or average."""
    km = session.get("distance_km") or 0
    if km < MIN_RUN_DISTANCE_KM or not session.get("duree_min"):
        return EasyPaceHeart(reason="courte").to_dict()
    hr = session.get("fc_moy") or (garmin_act or {}).get("fc_moy")
    if not hr:
        return EasyPaceHeart(reason="sans cœur").to_dict()
    for method, segments, use_median in _collect_segment_sources(session, garmin_act):
        res = easy_hr_pieces(segments, use_median)
        if isinstance(res, str):  # the only string easy_hr_pieces returns is "rapide"
            return EasyPaceHeart(reason="rapide").to_dict()
        if res:
            return EasyPaceHeart(
                estimate=round(res[0]), method=method, minutes=round(res[1] / SECONDS_PER_MINUTE)
            ).to_dict()
    pace = session["duree_min"] * SECONDS_PER_MINUTE / km
    if pace < EASY_PACE_BOUNDS_S[0]:
        return EasyPaceHeart(reason="rapide").to_dict()
    if pace > EASY_PACE_BOUNDS_S[1]:
        return EasyPaceHeart(reason="lente").to_dict()
    return EasyPaceHeart(
        estimate=round(hr * pace / EASY_PACE_S), method="moyenne", minutes=round(session["duree_min"])
    ).to_dict()


def _load_run_records(today_iso: str) -> tuple[list[dict[str, Any]], set[str]]:
    """Load Strava and unmatched Garmin runs up to `today_iso`, returning scored run records and run dates."""
    try:
        sessions = json.loads(store_path("sante.json").read_text(encoding="utf-8")).get("seances") or []
    except FileNotFoundError:
        sessions = []
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "forme", "sante.json", "Cœur à allure facile", error)
        sessions = []
    sessions = [item for item in sessions if item.get("date") and item["date"] <= today_iso]
    pairs, unmatched = dedupe_sessions(
        sessions, [act for act in garmin_extra_days()[0] if act.get("type") == "running"]
    )
    combined = [(item, pairs.get(id(item))) for item in sessions if item.get("type") == "Course"] + [
        (
            {
                "date": act["date"],
                "heure": (act.get("debut") or "")[ISO_TIME_HHMM],
                "distance_km": act.get("distance_km"),
                "duree_min": act.get("duree_min"),
                "fc_moy": act.get("fc_moy"),
            },
            act,
        )
        for act in unmatched
        if act.get("date") and act["date"] <= today_iso
    ]
    runs: list[dict[str, Any]] = []
    for session, garmin_act in combined:
        km = session.get("distance_km") or 0
        rec = {
            "date": session["date"],
            "heure": session.get("heure") or "",
            "km": round(km, 2),
            "allure_s": round(session["duree_min"] * SECONDS_PER_MINUTE / km)
            if km and session.get("duree_min")
            else None,
            "fc": round(session.get("fc_moy") or (garmin_act or {}).get("fc_moy") or 0) or None,
            **easy_pace_heart(session, garmin_act),
        }
        if rec.get("raison") != "courte":
            runs.append(rec)
    runs.sort(key=lambda row: (row["date"], row["heure"]))
    run_days = {item["date"] for item in sessions if item.get("type") == "Course"} | {
        act["date"] for act in unmatched if act.get("date")
    }
    return runs, run_days


def _resolve_baseline(measured: list[dict[str, Any]]) -> tuple[int, str | None, str]:
    """Resolve easy-pace HR baseline (bpm, date, source) from config value, reference date, or fallback.

    Without any baseline told, the run where the heart was the lowest: the strictest one, that never says recovered
    too early.
    """
    told = owner().history
    wanted = ((CONFIG.get("sport") or {}).get("recuperation") or {}).get("base", told.easy_run_day)
    base: int | None = None
    base_date: str | None = None
    source = "valeur"
    try:
        if (isinstance(wanted, (int, float)) and not isinstance(wanted, bool)) or re.match(
            r"^\s*\d{2,3}(?:[.,]\d+)?\s*$", str(wanted)
        ):
            base = round(float(str(wanted).replace(",", ".")))
        else:
            iso = datetime.date.fromisoformat(str(wanted).strip()[:ISO_DATE_LENGTH]).isoformat()
            ref = next((row for row in measured if row["date"] == iso), None)
            if ref:
                base, base_date, source = ref["estime"], iso, "date"
    except ValueError:
        pass
    if not base or not MIN_VALID_BASE_BPM <= base <= MAX_VALID_BASE_BPM:
        if told.easy_run_heart:
            return told.easy_run_heart, told.easy_run_day, "repli"
        lowest = min(measured, key=lambda row: row["estime"])
        return lowest["estime"], lowest["date"], "repli"
    return base, base_date, source


def _load_recovery_days(window_start: str, today_iso: str, run_days: set[str]) -> list[str]:
    """Return non-running dates in the 6-week window with <= 10 min above the HR ceiling."""
    try:
        garmin_days = json.loads(store_path("garmin.json").read_text(encoding="utf-8")).get("jours", {})
    except FileNotFoundError:
        garmin_days = {}
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "forme", "garmin.json", "Cœur à allure facile", error)
        garmin_days = {}
    return [
        day
        for day in sorted(garmin_days)
        if window_start <= day <= today_iso
        and day not in run_days
        and (garmin_days[day] or {}).get("min_plafond") is not None
        and garmin_days[day]["min_plafond"] <= MAX_RECOVERY_DAY_CEILING_MIN
    ]


def _build_baseline_explanation(
    source: str,
    base: int,
    base_date: str | None,
    measured: list[dict[str, Any]],
    thresholds: tuple[int, int],
) -> str:
    """Format the French explanation describing the chosen baseline and threshold markers."""
    v1, v2 = thresholds
    if source == "valeur":
        why = f"{base} bpm à 6:30/km : la valeur choisie comme base."
    elif base_date == owner().history.easy_run_day and owner().history.easy_run_story:
        why = owner().history.easy_run_story
    else:
        ref = next(row for row in measured if row["date"] == base_date)
        km_txt = str(ref["km"]).replace(".", ",")
        pace_txt = f"{ref['allure_s'] // SECONDS_PER_MINUTE}:{ref['allure_s'] % SECONDS_PER_MINUTE:02d}/km"
        why = (
            f"Le {date_fr(base_date)}, {km_txt} km à {pace_txt}, "
            f"cœur moyen {ref['fc']} : {base} à 6:30/km, la sortie choisie comme base."
        )
    return why + (
        f" Les repères la suivent : récupéré jusqu'à {v1}, récupération incomplète jusqu'à {v2}, "
        "pas récupéré au-delà. Pour en changer : sport.recuperation.base dans routine-config.json, "
        "la date d'une sortie ou une valeur en bpm."
    )


def effort_recovery() -> dict[str, Any]:
    """Compute easy-pace HR recovery state across runs over the last 6 weeks against baseline."""
    global EFFORT_RECOVERY
    from build import pacing as pacing_mod

    today = datetime.date.fromisoformat(DAY_DATA["date"])
    today_iso = today.isoformat()
    runs, run_days = _load_run_records(today_iso)
    measured = [row for row in runs if row.get("estime")]
    if not measured:
        EFFORT_RECOVERY = {}
        return {}

    base, base_date, source = _resolve_baseline(measured)
    v1, v2 = base + EFFORT_RECOVERY_GAPS[0], base + EFFORT_RECOVERY_GAPS[1]
    for item in measured:
        item["etat"] = "vert" if item["estime"] <= v1 else "ambre" if item["estime"] <= v2 else "rouge"

    latest = measured[-1]
    fresh = (today - datetime.date.fromisoformat(latest["date"])).days <= EFFORT_RECOVERY_FRESH_DAYS
    state = latest["etat"] if fresh else ""
    ceiling = ((pacing_mod.cached_pacing_state() or {}).get("cfg") or pacing_mod.pacing_cfg())["plafond_fc"]
    advice = {
        "vert": f"Prochaine sortie : normale, de 20 à 30 min, sous {ceiling} bpm.",
        "ambre": "Prochaine sortie : plus lente et plus courte, en marchant par moments.",
        "rouge": "Prochaine sortie : de la marche à la place, et plus de repos.",
        "": "Si tu cours, le kilomètre test dira où tu en es.",
    }[state]

    window_start = (today - datetime.timedelta(weeks=EFFORT_RECOVERY_WEEKS)).isoformat()
    window = [row for row in runs if row["date"] >= window_start]
    no_hr = [row for row in window if row.get("raison") == "sans cœur"]
    recovery_days = _load_recovery_days(window_start, today_iso, run_days)
    why = _build_baseline_explanation(source, base, base_date, measured, (v1, v2))

    result = {
        "base": base,
        "base_date": base_date,
        "source": source,
        "seuils": [v1, v2],
        "etat": state,
        "verdict": _VERDICTS_BY_STATE[state],
        "conseil": advice,
        "frais": fresh,
        "derniere": {key: latest.get(key) for key in _LATEST_RUN_KEYS},
        "debut": window_start,
        "fin": today_iso,
        "sorties": [{key: row[key] for key in _WINDOW_RUN_KEYS if row.get(key) is not None} for row in window],
        "sans_coeur": [row["date"] for row in no_hr],
        "pourquoi": why,
        "plafond": ceiling,
        "recup": recovery_days,
        "recup_depuis": len([day for day in recovery_days if day > latest["date"]]),
        "dit": _SAYINGS_BY_STATE[state],
    }
    EFFORT_RECOVERY = result
    return result


def index_note() -> str:
    """Return methodology explanation text for the recovery index info sheet."""
    from build import pacing as pacing_mod

    cfg = (pacing_mod.cached_pacing_state() or {}).get("cfg") or pacing_mod.pacing_cfg()
    window_n = cfg["fenetre_jours"]
    told = owner().history
    floor = f"{pacing_plan().hrv_floor_ms} ms ou " if pacing_plan().hrv_floor_ms else ""
    return (
        "Chaque matin, sans IA, cinq repères de ta nuit (cœur pendant le sommeil, VFC, sommeil profond, "
        "recharge de la Body Battery, stress pendant le sommeil) contre tes bases : la médiane de tes nuits "
        "des six dernières semaines, sans les nuits qui suivent un effort ni les nuits très perturbées "
        "(une soirée, une maladie). Chaque repère a sa note sur 100 : 100 dans tes valeurs reposées ou mieux, "
        "0 au seuil du signal, linéaire entre les deux. Cœur la nuit : 100 jusqu'à ta base + 2, "
        "0 à ta base + 5. VFC : 100 à ta base − 4 et plus, 0 à "
        f"{floor}ta base − 10 "
        "(ou sous ta plage habituelle de Garmin). Recharge : 100 à + 60 et plus, 0 sous + 50 ; "
        "une nuit ne monte pas au-delà de 100, alors ces seuils ne demandent jamais plus que ce qui restait "
        "possible depuis ton niveau au coucher, et une Body Battery de 95 et plus au réveil vaut 100. "
        "Sommeil profond et stress la nuit : un seul seuil, 0,8 h et 20, car tes nuits reposées vont jusque-là : "
        "100 ou 0. L'indice est la moyenne des repères relevés (« sur 4 repères » quand la recharge attend "
        "le résumé de Garmin), puis il n'est jamais plus optimiste que le feu du Traitement, qui lit les mêmes "
        "repères, plus la FC au repos, la respiration, la durée de la nuit et la Body Battery au réveil : "
        "un signal le garde à 79 au plus ; deux signaux, ou un signal pendant une fenêtre post-effort, à 49 ; "
        f"la fenêtre post-effort ouverte par une journée chargée ou un malaise des {window_n} jours d'avant, à 50 ; "
        "un symptôme marqué ou un malaise noté au journal, aujourd'hui ou hier, à 30. 80 et plus : récupéré, "
        "journée normale. De 50 à 79 : récupération en cours, activité douce, sans effort soutenu. "
        "Sous 50 : à ménager, journée de repos ou marche douce. Une journée chargée aujourd'hui ouvre la fenêtre "
        "post-effort : repos ou marche douce pour la suite, quel que soit l'indice du matin. "
        "Les petits dessins montrent tes 14 dernières nuits, ta base en pointillé gris, cette nuit en plein ; "
        "une nuit pas encore calculée ou incomplète en gris, rien pour une nuit sans montre ; "
        "chaque nuit dit sa valeur et sa note au survol, chaque repère s'ouvre en fiche. "
        "La FC au repos et la respiration, en complément, ne comptent que par le feu. Rien pour la nuit : "
        "la montre n'a pas encore synchronisé, ouvre Garmin Connect ; des traces de la nuit (une recharge, "
        "la FC au repos, le cœur entre 1 h et 7 h, la Body Battery qui monte) sans sommeil ni VFC : "
        "la nuit n'est pas encore calculée, synchronise ta montre puis Actualiser, les valeurs déjà là restent "
        "provisoires ; après 11 h, la même nuit est incomplète : la montre a été retirée en cours de nuit, "
        "une synchro n'y changera rien ; aucune trace : la montre n'a pas été portée pour dormir. "
        "Pas de nuit calculée, pas d'indice, jamais 0 : la fenêtre post-effort, le journal et ton dernier cœur "
        "à allure facile décident. L'indice dit quand ménager ton corps, il ne remplace ni tes symptômes ni le "
        f"kilomètre test{told.after(' : ', told.index_story)}. "
        "Un jour sans course est un jour de récupération, jamais une séance manquée."
    )


def easy_heart_block(
    effort_state: dict[str, Any] | None,
    recovery_day_entry: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Build the 'Ta récupération' block combining recovery index, morning check, and easy-pace HR."""
    day_entry = recovery_day_entry or {}
    if not effort_state and not day_entry.get("check"):
        return None
    block = EasyHeartBlock(index_note=index_note())
    if day_entry.get("check"):
        block.morning, block.conclusion, block.index = (
            day_entry["check"],
            day_entry["conclusion"],
            day_entry.get("indice"),
        )
    if not effort_state:
        return block.to_dict()
    base, (v1, v2) = effort_state["base"], effort_state["seuils"]
    block.effort = effort_state
    block.rule_intro = "Après 5 min de marche, cours à 6:30–7:00 et regarde ton cœur au bout d'un kilomètre."
    block.rules = [
        RecoveryRule("vert", f"Vers {base + 1} ou moins", "récupéré : sortie normale de 20 à 30 min"),
        RecoveryRule(
            "ambre", f"Entre {v1} et {v2}", "récupération incomplète : ralentis, raccourcis, marche par moments"
        ),
        RecoveryRule("rouge", f"Au-dessus de {v2}", "pas le jour : rentre en marchant, plus de repos"),
    ]
    told = owner().history
    block.note = (
        "Pour chaque course de 2 km et plus faite avec la montre : les points de sa courbe après les "
        "8 premières minutes (le cœur met du temps à monter), à une allure de 6:00 à 7:30/km, chacun ramené "
        "à 6:30 par l'efficacité (la vitesse divisée par le cœur), puis la médiane. Sans courbe, les kilomètres "
        "un par un ; sans eux, la moyenne de la sortie, moins précise : un point creux. Une séance surtout plus "
        "rapide que 6:00/km (tempo, fractionné) n'a pas de mesure à allure facile. Une sortie sans la montre "
        "(téléphone seul) n'a pas de cœur : elle compte quand même comme charge. Le cœur au repos ne suffit "
        f"pas{told.after(' : ', told.resting_heart_story)}. "
        f"Récupéré jusqu'à {v1} (la base + 6), récupération incomplète jusqu'à {v2} (+ 16), pas récupéré "
        f"au-delà ; après {EFFORT_RECOVERY_FRESH_DAYS} jours sans mesure, le dernier état ne dit plus rien. "
        "Un chiffre à prendre avec recul : la chaleur, une côte, une nuit courte ou le capteur le font "
        "bouger, et tes symptômes passent avant."
    )
    return block.to_dict()
