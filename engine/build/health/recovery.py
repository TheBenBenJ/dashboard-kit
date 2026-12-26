"""Morning check, daily recovery index (0-100), daily conclusion, and workout adaptation."""

from __future__ import annotations

import datetime
import json
import statistics
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NamedTuple

from build.budget.finances import DATA_COLORS
from build.context import INCIDENTS
from build.formatters import PERCENT
from build.health import easy_hr
from build.health.wire_models import (
    CheckMarkerRow,
    DayAdaptation,
    DayConclusion,
    IndexHistoryPoint,
    MorningCheck,
    RecoveryIndex,
)
from build.store_incidents import report_store_failure
from core.pacing_plan import pacing_plan
from core.paths import store_path

GREEN_RECOVERY_SCORE = 80  # a recovery score at or above this is "vert"
AMBER_RECOVERY_SCORE = 50  # a recovery score at or above this is "ambre"

# Morning check markers (5 primary night markers + 2 complementary markers).
CHECK_MARKERS = [
    ("fc_sommeil", "Cœur la nuit", "rk-coeur", "coeur"),
    ("vfc", "VFC de la nuit", "activite", "vfc"),
    ("profond", "Sommeil profond", "rk-lune", "sommeil"),
    ("recharge", "Recharge", "rk-batterie", "energie"),
    ("stress", "Stress la nuit", "rk-jauge", "stress"),
]

CHECK_EXTRAS = [("fc", "FC au repos"), ("respiration", "Respiration la nuit")]

CHECK_SAYINGS = {
    "fc_sommeil": ("cœur la nuit haut", "cœur la nuit un peu haut"),
    "vfc": ("VFC basse", "VFC sous tes nuits reposées"),
    "profond": ("peu de sommeil profond", ""),
    "recharge": ("Body Battery peu rechargée", "recharge un peu faible"),
    "stress": ("stress la nuit", ""),
    "fc": ("FC au repos haute", "FC au repos au-dessus de ta base"),
    "respiration": ("respiration rapide la nuit", ""),
}

RECOVERY_DAY: dict[str, Any] | None = None  # populated once per build: {"check", "indice", "conclusion"}

INDEX_DAYS = 14


class IndexState(NamedTuple):
    """One band of the recovery index: the lowest score it starts at, its state key, name and day advice."""

    min_score: int
    state: str
    name: str
    conclusion: str


INDEX_STATES: list[IndexState] = [
    IndexState(GREEN_RECOVERY_SCORE, "vert", "Récupéré", "Journée normale"),
    IndexState(AMBER_RECOVERY_SCORE, "ambre", "Récupération en cours", "Activité douce, sans effort soutenu"),
    IndexState(0, "rouge", "À ménager", "Journée de repos ou marche douce"),
]

SIGNAL_SAYINGS = {
    **{k: v[0] for k, v in CHECK_SAYINGS.items()},
    "sommeil": "nuit courte ou mauvaise",
    "bb": "Body Battery basse au réveil",
}

SYMPTOM_SEVERITY_MIN = 2
SIGNAL_STOP_COUNT = 2
SLEEP_HR_REST_OFFSET_BPM = 2
SLEEP_HR_SIGNAL_OFFSET_BPM = 5
HRV_REST_OFFSET_MS = 4
HRV_SIGNAL_OFFSET_MS = 10
HRV_SIGNAL_FLOOR_MS = 65
RECHARGE_SIGNAL_DEFAULT = 50
RECHARGE_REST_DEFAULT = 60
RECHARGE_CEILING_MARGIN = 5
BODY_BATTERY_MAX = 100
RESTING_HR_LOOKBACK_DAYS = 14
RESTING_HR_MIN_SAMPLES = 5
CAP_WINDOW_WITH_SIGNAL = 49
CAP_WINDOW_ONLY = 50
CAP_TWO_SIGNALS = 49
CAP_ONE_SIGNAL = 79
CAP_JOURNAL = 30

_PROVISIONAL_NIGHT_STATES = ("pas calculée", "incomplète")
_PRESENT_ZONES = ("repos", "entre", "signal")
_EMPTY_STATE_VERDICTS = {
    "absente": "Pas encore de relevé de la nuit",
    "pas calculée": "Nuit pas encore calculée",
    "incomplète": "Nuit incomplète",
    "non portée": "Pas de relevé cette nuit",
}
_EMPTY_STATE_TEXTS = {
    "absente": "la montre n'a pas encore synchronisé : ouvre Garmin Connect, puis actualise",
    "pas calculée": "synchronise ta montre (ouvre Garmin Connect), puis Actualiser",
    "incomplète": "montre retirée en cours de nuit : Garmin ne calculera pas ce sommeil",
    "non portée": "porte la montre pour dormir",
}


def _recharge_thresholds(bedtime: int | float | None) -> tuple[int | float, int | float]:
    """Return (signal, rested) Body Battery recharge thresholds adjusted for bedtime level."""
    if bedtime is None:
        return RECHARGE_SIGNAL_DEFAULT, RECHARGE_REST_DEFAULT
    ceiling = BODY_BATTERY_MAX - bedtime - RECHARGE_CEILING_MARGIN
    return min(RECHARGE_SIGNAL_DEFAULT, ceiling), min(RECHARGE_REST_DEFAULT, ceiling)


def _collect_check_markers(
    markers_by_key: dict[str, dict[str, Any]],
    has_night: bool,
    provisional: dict[str, str],
) -> tuple[list[CheckMarkerRow], list[str], list[str], list[str], list[str]]:
    """Build display marker rows and classify keys into signal, between, waiting, and missing lists."""
    markers: list[CheckMarkerRow] = []
    signals: list[str] = []
    between: list[str] = []
    waiting: list[str] = []
    missing: list[str] = []
    zone_buckets = {"signal": signals, "entre": between, "attente": waiting, "absent": missing}
    all_specs = CHECK_MARKERS + [(key, label, None, None) for key, label in CHECK_EXTRAS]
    for key, label, icon, tint in all_specs:
        marker = markers_by_key.get(key) if has_night else None
        if marker:
            zone = marker.get("zone") or ("repos" if marker["ok"] else "signal")
        elif has_night:
            zone = "absent"
        elif provisional.get(key):
            zone = "provisoire"
        else:
            zone = ""
        if zone in zone_buckets:
            zone_buckets[zone].append(key)
        markers.append(
            CheckMarkerRow(
                key=key,
                name=label,
                icon=icon,
                tint=DATA_COLORS.get(tint) if tint else None,
                value=(marker or {}).get("valeur", "") or provisional.get(key, ""),
                base=(marker or {}).get("base", ""),
                note=(marker or {}).get("note", ""),
                zone=zone,
                is_complement=icon is None,
            )
        )
    return markers, signals, between, waiting, missing


def _morning_verdict_and_text(
    state: str,
    night_state: str,
    reasons: list[str],
    mild: list[str],
) -> tuple[str, str]:
    """Return the French verdict title and base body text for the morning check state."""
    verdict = {
        "pas_course": "Pas un jour de course",
        "en_cours": "Récupération en cours",
        "repose": "Reposé",
        "": _EMPTY_STATE_VERDICTS.get(night_state, "Pas de relevé de la nuit"),
    }[state]
    text = {
        "pas_course": ", ".join(reasons),
        "en_cours": ", ".join(mild),
        "repose": "tes repères dans tes valeurs reposées",
        "": _EMPTY_STATE_TEXTS.get(night_state, ""),
    }[state]
    return verdict, text


def morning_check(p: dict[str, Any] | None = None) -> dict[str, Any]:
    """Evaluate resting morning markers and symptom journal to judge morning readiness."""
    from build import pacing as pacing_mod

    p = p or pacing_mod.cached_pacing_state() or pacing_mod.refresh_pacing_state()
    markers_by_key = {m["cle"]: m for m in p.get("marqueurs") or []}
    night_state = p.get("nuit") or "absente"
    journal, today = pacing_mod.read_pacing_journal(), datetime.date.today()
    recent_days = [
        journal.get(today.isoformat()) or {},
        journal.get((today - datetime.timedelta(days=1)).isoformat()) or {},
    ]
    symptoms = [
        symptom.short
        for symptom in pacing_plan().named(pacing_plan().morning)
        if any((entry.get(symptom.key) or 0) >= SYMPTOM_SEVERITY_MIN for entry in recent_days)
    ]
    pem = any(entry.get("mpe") for entry in recent_days)
    has_night = night_state in pacing_mod.CALCULATED_NIGHT_STATES
    provisional = (p.get("provisoires") or {}) if night_state in _PROVISIONAL_NIGHT_STATES else {}

    markers, signals, between, waiting, missing = _collect_check_markers(markers_by_key, has_night, provisional)
    long_sleep = bool(has_night and (markers_by_key.get("sommeil") or {}).get("long"))
    present = [row for row in markers if row.zone in _PRESENT_ZONES]
    if len(signals) >= SIGNAL_STOP_COUNT or symptoms or pem:
        state = "pas_course"
    elif not present:
        state = ""
    elif signals or between or long_sleep:
        state = "en_cours"
    else:
        state = "repose"

    lower_names = {row.key: row.name.lower().replace("vfc", "VFC").replace("fc ", "FC ") for row in markers}
    reasons = [CHECK_SAYINGS[k][0] for k in signals] + symptoms + (["malaise noté au journal"] if pem else [])
    mild = [CHECK_SAYINGS[k][1] for k in (signals if len(signals) == 1 else []) + between if CHECK_SAYINGS[k][1]] + (
        ["nuit bien plus longue que d'habitude"] if long_sleep else []
    )
    if len(signals) == 1:
        mild = [CHECK_SAYINGS[signals[0]][0]] + [item for item in mild if item != CHECK_SAYINGS[signals[0]][1]]

    verdict, text = _morning_verdict_and_text(state, night_state, reasons, mild)
    if state and waiting:
        text += " ; en attente du résumé Garmin : " + ", ".join(lower_names[k] for k in waiting)
    if state and missing and present:
        text += " ; sans " + ", ".join(lower_names[k] for k in missing)
    return MorningCheck(
        state=state,
        night_state=night_state,
        verdict=verdict,
        text=text[:1].upper() + text[1:] + "." if text else "",
        reasons=reasons,
        signals=signals,
        between=between,
        waiting=waiting,
        missing=missing,
        long_sleep=long_sleep,
        markers=markers,
        nights=(p.get("bases") or {}).get("nuits", 0),
    ).to_dict()


def marker_note(
    marker_key: str,
    day_data: dict[str, Any],
    baselines: dict[str, Any],
    marker: dict[str, Any] | None,
) -> int | None:
    """Score a single night marker on 0..100 against personal rested/signal thresholds."""
    from build.pacing import bedtime_body_battery

    zone = (marker or {}).get("zone")
    if zone in ("repos", "signal"):
        return PERCENT if zone == "repos" else 0
    if zone != "entre":
        return None
    if marker_key == "fc_sommeil":
        sig = baselines["fc_sommeil"] + SLEEP_HR_SIGNAL_OFFSET_BPM
        rest = baselines["fc_sommeil"] + SLEEP_HR_REST_OFFSET_BPM
        val = day_data["fc_sommeil"]
    elif marker_key == "vfc":
        sig = max(HRV_SIGNAL_FLOOR_MS, baselines["vfc"] - HRV_SIGNAL_OFFSET_MS)
        rest = baselines["vfc"] - HRV_REST_OFFSET_MS
        val = day_data["hrv_nuit"]
    elif marker_key == "recharge":
        sig, rest = _recharge_thresholds(bedtime_body_battery(day_data))
        val = day_data["bb_recharge"]
    else:
        return None
    return round(max(0, min(PERCENT, (val - sig) / ((rest - sig) or 1) * PERCENT)))


def _compute_recovery_caps(
    window_day: str | None,
    signals: list[str],
    signal_phrase: str,
    pem_day: str | None,
    marked_symptoms: list[tuple[str, str]],
) -> list[tuple[int, str, str]]:
    """Return pacing cap tuples `(max_value, cap_key, reason)` applicable to a day."""
    from build.pacing import day_in_sentence

    caps: list[tuple[int, str, str]] = []
    if window_day:
        cap_val = CAP_WINDOW_WITH_SIGNAL if signals else CAP_WINDOW_ONLY
        suffix = f" et {signal_phrase}" if signals else ""
        caps.append((cap_val, "fenetre", "fenêtre post-effort" + suffix))
    if len(signals) >= SIGNAL_STOP_COUNT:
        caps.append((CAP_TWO_SIGNALS, "signaux", signal_phrase))
    elif signals:
        caps.append((CAP_ONE_SIGNAL, "signal", signal_phrase))
    if pem_day or marked_symptoms:
        unique_syms = list(dict.fromkeys(sym for sym, _ in marked_symptoms))
        if pem_day:
            reason = f"malaise noté {day_in_sentence(pem_day)}"
        else:
            plural = "s" if len(unique_syms) > 1 else ""
            reason = f"{' et '.join(unique_syms)} marqué{plural} au journal {day_in_sentence(marked_symptoms[0][1])}"
        caps.append((CAP_JOURNAL, "journal", reason))
    return caps


@dataclass(slots=True)
class DayIndex:
    """Morning recovery index of one day; `to_dict()` writes the wire keys read by the front."""

    date: str
    value: int | None
    raw_score: int | None
    night_state: str
    scores: dict[str, int]
    state: str
    name: str
    conclusion: str
    cap: dict[str, Any] | None
    window_day: str | None
    journal_text: str
    signals: list[str]
    zones: dict[str, Any]
    baselines: dict[str, Any]
    values: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        """Serialize the recovery index of a day with the French wire keys read by `src/js`."""
        return {
            "date": self.date,
            "valeur": self.value,
            "brut": self.raw_score,
            "nuit": self.night_state,
            "n": len(self.scores),
            "notes": self.scores,
            "etat": self.state,
            "nom": self.name,
            "conclusion": self.conclusion,
            "plafond": self.cap,
            "fenetre": self.window_day,
            "journal": self.journal_text,
            "signaux": self.signals,
            "zones": self.zones,
            "bases": self.baselines,
            "valeurs": self.values,
        }


def _resting_hr_median(garmin_days: dict[str, dict[str, Any]], ref_date: datetime.date) -> float | None:
    """Median resting heart rate over the previous days, None when there are too few samples."""
    resting_hrs = []
    for n in range(1, RESTING_HR_LOOKBACK_DAYS + 1):
        day_iso = (ref_date - datetime.timedelta(days=n)).isoformat()
        if (garmin_days.get(day_iso) or {}).get("fc_repos"):
            resting_hrs.append(garmin_days[day_iso]["fc_repos"])
    return statistics.median(resting_hrs) if len(resting_hrs) >= RESTING_HR_MIN_SAMPLES else None


def _post_effort_window_day(
    garmin_days: dict[str, dict[str, Any]],
    journal: dict[str, dict[str, Any]],
    ref_date: datetime.date,
    cfg: dict[str, Any],
) -> str | None:
    """Most recent day, within the pacing window, that opened a post-effort window."""

    def opens_window(iso: str) -> bool:
        """True when `iso` was a heavy day (effort, screen time or logged crash) that opens a window."""
        return (
            ((garmin_days.get(iso) or {}).get("min_plafond") or 0) >= cfg["seuil_charge_min"]
            or ((journal.get(iso) or {}).get("ecran_h") or 0) >= cfg["seuil_ecran_h"]
            or bool((journal.get(iso) or {}).get("mpe"))
        )

    for k in range(1, cfg["fenetre_jours"] + 1):
        iso = (ref_date - datetime.timedelta(days=k)).isoformat()
        if opens_window(iso):
            return iso
    return None


def _journal_flags(
    journal: dict[str, dict[str, Any]], day_iso: str, ref_date: datetime.date
) -> tuple[str | None, list[tuple[str, str]]]:
    """`(pem_day, marked_symptoms)` from the journal of the day and the day before."""
    from build.pacing import PACING_SYMPTOMS

    previous = (ref_date - datetime.timedelta(days=1)).isoformat()
    recent_journal = ((day_iso, journal.get(day_iso) or {}), (previous, journal.get(previous) or {}))
    pem_day = next((iso for iso, entry in recent_journal if entry.get("mpe")), None)
    marked_symptoms = [
        (label.lower(), iso)
        for iso, entry in recent_journal
        for key, label in PACING_SYMPTOMS
        if (entry.get(key) or 0) >= SYMPTOM_SEVERITY_MIN
    ]
    return pem_day, marked_symptoms


def _index_values(day_data: dict[str, Any], calculated: bool, markers: dict[str, Any]) -> dict[str, Any]:
    """Raw night metrics shown beside the index (None while the night is not computed)."""

    def metric(key: str, transform: Callable[[Any], Any] | None = None) -> Any:
        """Read a Garmin field of the day, only when the night is fully calculated."""
        if calculated and day_data.get(key):
            return transform(day_data[key]) if transform else day_data[key]
        return None

    return {
        "fc_sommeil": metric("fc_sommeil", round),
        "vfc": metric("hrv_nuit"),
        "profond": metric("sommeil_profond_h", lambda x: round(x, 2)),
        "recharge": metric("bb_recharge") if markers.get("recharge", {}).get("zone") != "attente" else None,
        "stress": metric("stress_sommeil", round),
        "fc": metric("fc_repos"),
        "respiration": metric("resp_sommeil", lambda x: round(x, 1)),
    }


def recovery_day_index(
    garmin_days: dict[str, dict[str, Any]],
    journal: dict[str, dict[str, Any]],
    day_iso: str,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Compute the morning recovery index (0..100) for a single day, capped by pacing rules."""
    from build.pacing import CALCULATED_NIGHT_STATES, classify_night, day_in_sentence, morning_markers, night_baselines

    day_data, ref_date = garmin_days.get(day_iso) or {}, datetime.date.fromisoformat(day_iso)
    night_state, baselines = classify_night(day_data), night_baselines(garmin_days, day_iso)
    markers = {m["cle"]: m for m in morning_markers(day_data, _resting_hr_median(garmin_days, ref_date), baselines)}
    scores = {
        k: score
        for k, *_ in CHECK_MARKERS
        if (score := marker_note(k, day_data, baselines, markers.get(k))) is not None
    }
    window_day = _post_effort_window_day(garmin_days, journal, ref_date, cfg)
    pem_day, marked_symptoms = _journal_flags(journal, day_iso, ref_date)
    signals = [key for key, marker in markers.items() if not marker["ok"]]
    phrase = ", ".join(SIGNAL_SAYINGS.get(key, markers[key]["nom"].lower()) for key in signals)
    caps = _compute_recovery_caps(window_day, signals, phrase, pem_day, marked_symptoms)

    calculated = night_state in CALCULATED_NIGHT_STATES
    raw_score = round(statistics.mean(scores.values())) if scores and calculated else None
    best_cap = min(caps, key=lambda item: item[0]) if caps else None
    value = None if raw_score is None else min(raw_score, best_cap[0]) if best_cap else raw_score
    index_state = next(item for item in INDEX_STATES if value >= item.min_score) if value is not None else None
    journal_text = (
        f"malaise noté {day_in_sentence(pem_day)}"
        if pem_day
        else f"symptôme marqué au journal {day_in_sentence(marked_symptoms[0][1])}"
        if marked_symptoms
        else ""
    )
    capped = best_cap and raw_score is not None and best_cap[0] < raw_score
    return DayIndex(
        date=day_iso,
        value=value,
        raw_score=raw_score,
        night_state=night_state,
        scores=scores,
        state=index_state.state if index_state else "",
        name=index_state.name if index_state else "",
        conclusion=index_state.conclusion if index_state else "",
        cap={"valeur": best_cap[0], "cle": best_cap[1], "raison": best_cap[2]} if capped and best_cap else None,
        window_day=window_day,
        journal_text=journal_text,
        signals=signals,
        zones={key: marker.get("zone") for key, marker in markers.items()},
        baselines=baselines,
        values=_index_values(day_data, calculated, markers),
    ).to_dict()


def _format_marker_bounds(baselines: dict[str, Any], bedtime: int | float | None) -> dict[str, str]:
    """Build French 0..100 threshold descriptions for each recovery index marker."""

    def fmt_num(value: float) -> str:
        """Format a number with one decimal at most and a French decimal comma."""
        return f"{round(value, 1):g}".replace(".", ",")

    sig_r, rest_r = _recharge_thresholds(bedtime)
    sleep_hr_base = baselines.get("fc_sommeil")
    hrv_base = baselines.get("vfc")
    bedtime_note = f" (au coucher : {bedtime})" if bedtime is not None else ""
    return {
        "fc_sommeil": (
            f"100 jusqu'à {fmt_num(sleep_hr_base + SLEEP_HR_REST_OFFSET_BPM)} bpm, "
            f"0 à {fmt_num(sleep_hr_base + SLEEP_HR_SIGNAL_OFFSET_BPM)} bpm et plus"
        )
        if sleep_hr_base
        else "",
        "vfc": (
            f"100 à {fmt_num(hrv_base - HRV_REST_OFFSET_MS)} ms et plus, "
            f"0 à {fmt_num(max(HRV_SIGNAL_FLOOR_MS, hrv_base - HRV_SIGNAL_OFFSET_MS))} ms et moins, "
            "ou sous ta plage habituelle de Garmin"
        )
        if hrv_base
        else "",
        "profond": "100 à 0 h 48 et plus, 0 en dessous : tes nuits reposées descendent jusque-là",
        "recharge": (
            f"100 à +{rest_r} et plus, ou une Body Battery de 95 et plus au réveil ; 0 sous +{sig_r}{bedtime_note}"
        ),
        "stress": "100 sous 20, 0 à 20 et plus : tes nuits reposées montent jusqu'à 19",
    }


def recovery_index(p: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute today's recovery index, 14-day history, and per-marker series."""
    from build import pacing as pacing_mod

    p = p or pacing_mod.cached_pacing_state() or pacing_mod.refresh_pacing_state()
    try:
        garmin_days = json.loads(store_path("garmin.json").read_text(encoding="utf-8")).get("jours", {})
    except FileNotFoundError:
        garmin_days = {}
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "forme", "garmin.json", "Indice de récupération", error)
        garmin_days = {}
    journal, cfg, today = pacing_mod.read_pacing_journal(), p["cfg"], datetime.date.today()
    days = [
        recovery_day_index(garmin_days, journal, (today - datetime.timedelta(days=k)).isoformat(), cfg)
        for k in range(INDEX_DAYS - 1, -1, -1)
    ]
    curr, baselines, raw_today = days[-1], days[-1]["bases"], garmin_days.get(today.isoformat()) or {}
    bounds = _format_marker_bounds(baselines, pacing_mod.bedtime_body_battery(raw_today))
    keys = [key for key, *_ in CHECK_MARKERS] + [key for key, _ in CHECK_EXTRAS]
    base_nums = {
        "fc_sommeil": baselines.get("fc_sommeil"),
        "vfc": baselines.get("vfc"),
        "profond": baselines.get("profond"),
        "recharge": baselines.get("recharge"),
        "stress": baselines.get("stress"),
        "fc": baselines.get("fc_repos"),
        "respiration": baselines.get("respiration"),
    }
    return RecoveryIndex(
        today=curr,
        dates=[day["date"] for day in days],
        nights=[day["nuit"] for day in days],
        bounds=bounds,
        baselines={key: round(val, 2) for key, val in base_nums.items() if val is not None},
        history=[
            IndexHistoryPoint(
                value=day["valeur"],
                raw_score=day["brut"],
                state=day["etat"],
                cap_reason=day["plafond"]["raison"] if day["plafond"] else "",
            )
            for day in days
        ],
        series={key: [[day["valeurs"].get(key), day["notes"].get(key)] for day in days] for key in keys},
    ).to_dict()


def _index_why(ix: dict[str, Any], window: dict[str, Any] | None, count: int) -> str:
    """Explain why the index has its value: the cap that applies, or the markers slightly off."""
    from build import pacing as pacing_mod

    cap = ix.get("plafond")
    if cap:
        what = (
            f"fenêtre post-effort {pacing_mod.until_wake_label(window['fin'])}"
            + cap["raison"][len("fenêtre post-effort") :]
            if cap["cle"] == "fenetre" and window
            else cap["raison"]
        )
        why = f"{what} : {cap['valeur']} au plus (sur {count} repères : {ix['brut']})"
    else:
        mild = [
            CHECK_SAYINGS[k][1]
            for k, zone in (ix.get("zones") or {}).items()
            if zone == "entre" and k in ix["notes"] and CHECK_SAYINGS[k][1]
        ]
        why = (
            f"sur {count} repères : " + ", ".join(mild)
            if mild
            else f"sur {count} repères, tous dans tes valeurs reposées"
        )
    return why


def _conclusion_with_index(
    ix: dict[str, Any],
    window: dict[str, Any] | None,
    ceiling: int | float,
    effort_note: str,
    no_run: str,
) -> dict[str, Any]:
    """Build daily recovery conclusion when today's numeric recovery index is available."""
    from build import pacing as pacing_mod

    count = ix["n"]
    wait_note = (
        " ; la recharge attend le résumé de Garmin"
        if count < len(CHECK_MARKERS) and (ix.get("zones") or {}).get("recharge") == "attente"
        else ""
    )
    why = _index_why(ix, window, count)

    title, tone = ix["conclusion"], ix["etat"]
    if tone == "rouge":
        run_mode, reason, text = "marche", "à ménager", "Pas de course aujourd'hui : marche douce ou repos."
    elif window:
        run_mode, reason, text = "marche", "fenêtre post-effort", no_run
        if window["depuis"] == datetime.date.today().isoformat():
            title = "Repos ou marche douce pour la suite"
            why = f"fenêtre post-effort ouverte {pacing_mod.window_cause_label(window)}"
    elif tone == "ambre":
        run_mode, reason, text = (
            "prudent",
            "récupération en cours",
            "Si tu cours : kilomètre test très prudent, 20 min au plus." + effort_note,
        )
    else:
        run_mode, reason, text = (
            None,
            "récupéré",
            f"Si tu cours : kilomètre test d'abord, puis 20 à 30 min sous {ceiling} bpm s'il dit récupéré."
            + effort_note,
        )
    return DayConclusion(
        tone=tone, state=ix["nom"], title=title, why=why + wait_note, run_mode=run_mode, reason=reason, text=text
    ).to_dict()


def _easy_hr_conclusion(r_data: dict[str, Any]) -> DayConclusion | None:
    """Conclusion fields driven by the latest easy-pace heart-rate state (red or amber), else None."""
    from build import pacing as pacing_mod

    hr_state = r_data.get("etat")
    if hr_state not in ("rouge", "ambre"):
        return None
    latest: Any = r_data.get("derniere")
    latest_day = pacing_mod.day_in_sentence(latest["date"])
    prefix = f"Ton dernier cœur à allure facile : {latest['estime']} {latest_day}, pour {r_data['base']} sur ta base"
    if hr_state == "rouge":
        return DayConclusion(
            tone="rouge",
            title="De la marche à la place",
            run_mode="marche",
            reason=f"{r_data['verdict'].lower()} {latest_day}",
            text=f"{prefix} : de la marche, et plus de repos.",
        )
    return DayConclusion(
        tone="ambre",
        title="Course raccourcie",
        run_mode="raccourcie",
        reason=f"{r_data['verdict'].lower()} {latest_day}",
        text=f"{prefix} : plus lente et plus courte, en marchant par moments.",
    )


def _conclusion_without_index(
    check: dict[str, Any],
    ix: dict[str, Any],
    window: dict[str, Any] | None,
    r_data: dict[str, Any],
    no_run: str,
) -> dict[str, Any]:
    """Build fallback daily conclusion when no calculated night index is available."""
    raw_reason = check["texte"].rstrip(".")
    if window:
        conclusion = DayConclusion(
            tone="ambre",
            title="Activité douce, sans effort soutenu",
            run_mode="marche",
            reason="fenêtre post-effort",
            text=no_run,
        )
    elif ix.get("journal"):
        conclusion = DayConclusion(
            tone="rouge",
            title="Journée de repos ou marche douce",
            run_mode="marche",
            reason=ix["journal"],
            text="Pas de course aujourd'hui : marche douce ou repos.",
        )
    else:
        conclusion = _easy_hr_conclusion(r_data) or DayConclusion(
            tone="", title="", run_mode=None, reason="", text="Si tu cours, le kilomètre test d'abord."
        )
    conclusion.state = check["verdict"]
    conclusion.why = raw_reason[:1].lower() + raw_reason[1:]
    conclusion.check_first = True
    return conclusion.to_dict()


def day_conclusion(
    c: dict[str, Any] | None = None,
    p: dict[str, Any] | None = None,
    r: dict[str, Any] | None = None,
    ix: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Synthesize today's recovery conclusion and running guidance from check, pacing, HR, and index."""
    global RECOVERY_DAY
    from build import pacing as pacing_mod

    p = p or pacing_mod.cached_pacing_state() or pacing_mod.refresh_pacing_state()
    c = c or morning_check(p)
    r = easy_hr.EFFORT_RECOVERY if r is None else r
    ix = ix or recovery_index(p)
    r_data, ceiling, window = r or {}, p["cfg"]["plafond_fc"], p.get("fenetre")
    latest = r_data.get("derniere")
    effort_note = (
        f" Ton dernier cœur à allure facile : {latest['estime']} {pacing_mod.day_in_sentence(latest['date'])}, "
        f"pour {r_data['base']} sur ta base ; le kilomètre test dira si c'est passé."
        if latest and r_data.get("etat") in ("ambre", "rouge")
        else ""
    )
    no_run = (
        f"Pas de course pendant la fenêtre post-effort, ouverte {pacing_mod.window_cause_label(window)} : "
        "marche douce au plus."
        if window
        else ""
    )
    if ix.get("valeur") is not None:
        result = _conclusion_with_index(ix, window, ceiling, effort_note, no_run)
    else:
        result = _conclusion_without_index(c, ix, window, r_data, no_run)
    RECOVERY_DAY = {"check": c, "indice": ix, "conclusion": result}
    return result


def day_adaptation(conclusion: dict[str, Any] | None, session_name: str) -> dict[str, Any] | None:
    """Adapt today's scheduled run display based on daily recovery conclusion (display-only)."""
    mode = (conclusion or {}).get("course")
    if not conclusion or not mode:
        return None
    if mode == "marche":
        value, state, subtitle = "Marche", "Marche à la place", "à la place de la course prévue"
    elif mode == "prudent":
        value, state, subtitle = "Marche ou test", "Prudente", "ou kilomètre test très prudent, 20 min au plus"
    else:
        value, state, subtitle = (
            f"{session_name.replace('Séance ', '')} raccourcie",
            "Raccourcie",
            "plus lente et plus courte",
        )
    return DayAdaptation(
        tone=conclusion["ton"],
        mode=mode,
        text=conclusion["texte"],
        reason=conclusion["raison"],
        value=value,
        state=state,
        subtitle=subtitle,
    ).to_dict()
