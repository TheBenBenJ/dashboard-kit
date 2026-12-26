"""Pacing configuration: the defaults of `routine-config.json` -> `pacing`, and the symptoms and stages of the plan.

`build.pacing` re-exports these names (the tests patch `build.pacing.pacing_cfg`, which the facade and the health
builders look up there).
"""

from __future__ import annotations

import datetime
from typing import Any

from build.context import CONFIG
from core.pacing_plan import DEFAULT_STAGES, pacing_plan

# Deterministic pacing defaults derived from garmin.json and pacing-journal.json.
# Post-effort window covers the days following a heavy day plus the next night ("<= 48h + one night").
DEFAULT_PACING_CONFIG: dict[str, Any] = {
    "plafond_fc": 140,
    "palier": "1",
    "palier_depuis": None,
    "seuil_charge_min": 30,
    "seuil_ecran_h": 7,
    "jours_palier": 21,
    "fenetre_jours": 2,
}

PACING_SYMPTOMS: list[tuple[str, str]] = [(symptom.key, symptom.name) for symptom in pacing_plan().symptoms]
# Tier definitions expressed in maximum heavy days per week; strength `grille` is [ex_min, ex_max, sets_min, sets_max].
PACING_STAGES: dict[str, dict[str, Any]] = pacing_plan().stages or DEFAULT_STAGES


def pacing_cfg() -> dict[str, Any]:
    """Load and validate pacing configuration with safe defaults."""
    cfg = dict(DEFAULT_PACING_CONFIG)
    cfg.update({k: v for k, v in (CONFIG.get("pacing") or {}).items() if v not in (None, "") and not k.startswith("_")})
    for key in ("plafond_fc", "seuil_charge_min", "jours_palier", "fenetre_jours"):
        try:
            cfg[key] = int(float(cfg[key]))
        except (TypeError, ValueError):
            cfg[key] = DEFAULT_PACING_CONFIG[key]
    cfg["fenetre_jours"] = max(1, cfg["fenetre_jours"])
    try:
        cfg["seuil_ecran_h"] = float(cfg["seuil_ecran_h"])
    except (TypeError, ValueError):
        cfg["seuil_ecran_h"] = DEFAULT_PACING_CONFIG["seuil_ecran_h"]
    cfg["palier"] = str(cfg.get("palier")) if str(cfg.get("palier")) in PACING_STAGES else "1"
    try:
        cfg["palier_depuis"] = datetime.date.fromisoformat(str(cfg.get("palier_depuis"))).isoformat()
    except ValueError:
        cfg["palier_depuis"] = None
    return cfg
