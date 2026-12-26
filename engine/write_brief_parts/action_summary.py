"""The 'À traiter' action summary: mail reading, agenda cross-reference and bank alerts."""

from __future__ import annotations

import json
import re

from write_brief_parts.context import RunContext
from write_brief_parts.fallbacks import fallback_action_summary
from write_brief_parts.generated_text import daily_text, format_day_label, write_reading
from write_brief_parts.prompts import ACTION_SUMMARY_PROMPT
from write_brief_parts.shapes import JsonDict
from write_brief_parts.text import PRESSURE_PATTERN
from write_brief_parts.tunables import ACTION_REFRESH_MIN

__all__ = ["build_action_summary", "verify"]


def verify(
    text: str,
    data: JsonDict,
    events: list[JsonDict],
) -> list[str]:
    """Problems of a generated mail reading: pressure, advice or invented facts (empty when valid).

    This is the extracted verification logic that was previously nested inside
    ``build_action_summary``.  External callers (tests, CI hooks) can invoke it
    directly without going through the full pipeline.
    """
    problems: list[str] = []
    pressure = PRESSURE_PATTERN.search(text)
    if pressure:
        problems.append(f"invitation à l'effort interdite (pacing) : « {pressure.group(0)} »")
    # Guard against mistaking personal non-sports appointments (e.g. "Coupe premium") for
    # sports matches.  Also recognize sport/sportif/sportive/tournoi/compétition in data_blob
    # so legitimate sports events pass verification.
    data_blob = json.dumps(data, ensure_ascii=False).lower()
    if re.search(r"\b(match|se joue|rencontre sportive|compétition)\b", text, re.I) and not re.search(
        r"\b(match|stade|ligue|football|tennis|rugby|sport|sportif|sportive|tournoi|compétition)\b",
        data_blob,
    ):
        problems.append(
            "événement personnel d'agenda pris à tort pour un match sportif : lis l'adresse, la durée et la description"
        )
    if re.search(r"lieu à confirmer", text, re.I) and any(e.get("lieu") for e in events):
        problems.append(
            "le lieu est présent dans les données (ne pas interpréter un sigle d'enseigne comme « à confirmer »)"
        )
    return problems


def build_action_summary(
    ctx: RunContext, items: list[JsonDict], *, bank: JsonDict | None, payments: list[JsonDict], events: list[JsonDict]
) -> JsonDict:
    """The reading of the 'À traiter' tab (model text, cache or fallback)."""
    data: JsonDict = {
        "date": format_day_label(ctx.today),
        "mails_a_traiter": [
            {k: i[k] for k in ("expediteur", "titre", "priorite", "action", "detail", "meta")} for i in items
        ],
        "agenda": events,
        "alertes_banque": [a["texte"] for a in (bank or {}).get("alertes", [])],
        "prelevements_a_venir": payments,
    }

    def _verify(text: str) -> list[str]:
        """Wrap verify so the builder lambda stays short."""
        return verify(text, data, events)

    return daily_text(
        ctx,
        "a-traiter",
        data,
        ACTION_SUMMARY_PROMPT,
        fallback=lambda: fallback_action_summary(items),
        min_interval_min=ACTION_REFRESH_MIN,
        builder=lambda instruction, payload: write_reading(ctx, instruction, payload, _verify),
    )


# Compatibility re-export for callers that still reference the old name.
_build_action_summary = build_action_summary
