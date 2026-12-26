#!/usr/bin/env python3
"""Generate `jour.json` without Claude on each `refresh.py` pass, immediately before `build_site.py`.

A local model (`core/local_ai.py`, served by mlx-serve) handles judgment-heavy work: mail
classification and the daily action, sports, and news summaries. Deterministic rules handle
banking activity, freelance data, action tiles, article selection, weather, the header, and
incidents. The Claude routine's betting summary is merged here. On matchday,
use the club's match summary when available; otherwise summarize collected facts.

Call the model only when relevant input changes and the minimum interval has elapsed, within
`redaction.budget_s`. Reject invalid generated text twice, then use today's cached text or a
deterministic fallback. Record source failures in `incidents` for `build_site.py` to write to
`incidents.json`; never expose them in the dashboard text.

Pure parts (prompts, mail rules, fallbacks, section builders) live in `write_brief_parts/`;
this file runs the pass: lock, assembly of `jour.json`, outputs.

    python3 write_brief.py              # normal pass
    python3 write_brief.py --fusion     # rebuild from cached text without calling the model
    python3 write_brief.py --forcer     # regenerate summaries without waiting for their interval

Runtime state (clock, settings, caches, incidents) lives in `write_brief_parts.context.RunContext`,
created by `main` and passed to the pipeline modules: `action_summary`, `generated_text`,
`mail_pipeline`, `day_data`, `sports_pipeline`, `news_pipeline`.
"""

from __future__ import annotations

import fcntl
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import IO

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from core import local_ai  # noqa: E402,F401  (tests patch `local_ai` through this module)
from core.paths import cache_path, log_path, migrate_legacy_layout, store_path  # noqa: E402
from write_brief_parts.action_summary import build_action_summary  # noqa: E402
from write_brief_parts.context import RunContext  # noqa: E402
from write_brief_parts.day_data import (  # noqa: E402
    bank_activity,
    build_tiles,
    build_weather_summary,
    load_freelance_data,
    upcoming_events,
    upcoming_payments,
    without_short_alert_fields,
)
from write_brief_parts.fallbacks import (  # noqa: E402
    fallback_action_summary,
    fallback_news_summary,
    fallback_sports_summary,
    format_rank,
    summarize_form,
)
from write_brief_parts.generated_text import format_day_label  # noqa: E402
from write_brief_parts.mail_pipeline import inbox_items  # noqa: E402
from write_brief_parts.mail_rules import classify_by_rules, email_domain, email_key, sender_brand  # noqa: E402
from write_brief_parts.message_pipeline import merge_inbox, message_items  # noqa: E402
from write_brief_parts.news_constants import news_category_from_url  # noqa: E402
from write_brief_parts.news_pipeline import _build_news_summary, news_headlines  # noqa: E402
from write_brief_parts.shapes import JsonDict  # noqa: E402
from write_brief_parts.sports_pipeline import (  # noqa: E402
    build_match_analysis,
    build_sports_theme,
    evening_sports_matches,
    followed_team,
    select_football_articles,
)
from write_brief_parts.text import (  # noqa: E402
    data_fingerprint,
    format_euros,
    missing_proper_names,
    normalize_generated_text,
    numbers_in_text,
    remove_accents,
    slugify,
    split_words,
)
from write_brief_parts.tunables import LOCK_POLL_S, LOCK_WAIT_S  # noqa: E402

__all__ = [
    "classify_by_rules",
    "data_fingerprint",
    "email_domain",
    "email_key",
    "fallback_action_summary",
    "fallback_news_summary",
    "fallback_sports_summary",
    "format_euros",
    "format_rank",
    "main",
    "missing_proper_names",
    "news_category_from_url",
    "normalize_generated_text",
    "numbers_in_text",
    "remove_accents",
    "say",
    "sender_brand",
    "slugify",
    "split_words",
    "summarize_form",
]


def say(text: str) -> None:
    """Write one status line to stdout for `refresh.py` logs."""
    sys.stdout.write(text + "\n")


def _migrate_legacy_files() -> None:
    """Move a `jour.json` left at the repository root by the old layout into the data folders."""
    if (ROOT / "jour.json").exists() and not store_path("jour.json").exists():
        migrate_legacy_layout()


def acquire_lock(ctx: RunContext) -> IO[str] | None:
    """Acquire the generation lock and reload state after any concurrent writer finishes.

    Returns the open lock file (the lock lives as long as it is referenced), or None after waiting
    six minutes.
    """
    migrate_legacy_layout()
    lock_file = open(log_path(".rediger.verrou", ensure=True), "w", encoding="utf-8")  # noqa: SIM115  kept open on purpose
    waiting_since = time.time()
    while True:
        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            if time.time() - waiting_since > LOCK_WAIT_S:
                return None
            time.sleep(LOCK_POLL_S)
    ctx.cache.clear()
    ctx.cache.update(ctx.read_json("redaction-cache.json", {}) or {})
    ctx.previous_day.clear()
    ctx.previous_day.update(ctx.read_json("jour.json", {}) or {})
    ctx.started_at = time.time()
    return lock_file


def _write_brief_outputs(ctx: RunContext, day: JsonDict, items: list[JsonDict]) -> None:
    """Write `jour.json` atomically and the reading cache, then log a one-line summary."""
    day_path = store_path("jour.json", ensure=True)
    temporary = day_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(day, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporary, day_path)
    cache_file = cache_path("redaction-cache.json", ensure=True)
    cache_file.write_text(json.dumps(ctx.cache, ensure_ascii=False), encoding="utf-8")
    stats = local_ai.STATS
    say(
        f"rédaction : {len(items)} item(s) à traiter, {len(day['tuiles'])} tuile(s), "
        f"{stats['appels']} appel(s) au modèle en {stats['secondes']:.0f} s"
        + (f" ({stats['echecs']} échec(s))" if stats["echecs"] else "")
        + " ; textes : "
        + ", ".join(f"{k} {v}" for k, v in ctx.text_origins.items())
    )


def _bets_readings(ctx: RunContext) -> JsonDict:
    """Today's football readings of the bets written by the Claude routine (empty when none)."""
    file_data = ctx.read_json("paris-lecture.json", {}) or {}
    return dict(file_data.get("lectures", {})) if file_data.get("date") == ctx.today.isoformat() else {}


@dataclass(slots=True)
class DayParts:
    """Everything `main` computed, ready to be assembled into `jour.json`."""

    items: list[JsonDict]
    note: str
    bank: JsonDict | None
    freelance: JsonDict | None
    payments: list[JsonDict]
    events: list[JsonDict]
    readings: dict[str, JsonDict]
    action_reading: JsonDict
    football_theme: JsonDict
    news_reading: JsonDict
    news_sections: dict[str, list[JsonDict]]


def _assemble_day(ctx: RunContext, parts: DayParts) -> JsonDict:
    """Assemble the `jour.json` document from the computed sections."""
    day: JsonDict = {
        "date": ctx.today.isoformat(),
        "genere_a": ctx.now.isoformat(timespec="minutes"),
        "jour_libelle": format_day_label(ctx.today),
        "meteo": build_weather_summary(ctx),
        "sources": list(
            dict.fromkeys(ctx.sources + (["Calendriers du Mac (EventKit)"] if ctx.read_json("agenda.json") else []))
        ),
        "tuiles": build_tiles(ctx, parts.bank, parts.payments, parts.events),
        "themes": [
            {
                "id": "a-traiter",
                "blocs": [
                    parts.action_reading,
                    {
                        "type": "items",
                        "titre": "Mails et messages",
                        "note": parts.note,
                        "items": parts.items,
                    },
                ],
            },
            parts.football_theme,
            {
                "id": "actu",
                "blocs": [
                    parts.news_reading,
                    *({"type": "liens", "titre": name, "items": items} for name, items in parts.news_sections.items()),
                ],
            },
        ],
        "redaction": {
            "par": "write_brief.py",
            "modele": ctx.model_name,
            "textes": ctx.text_origins,
            "appels": local_ai.STATS,
        },
    }
    if parts.bank:
        day["banque"] = without_short_alert_fields(parts.bank)
    if parts.freelance:
        day["freelance"] = parts.freelance
    if parts.readings:
        day["paris_lecture"] = parts.readings
    if ctx.incidents:
        day["incidents"] = ctx.incidents
    return day


def main(ctx: RunContext | None = None) -> int:
    """Write `jour.json`: model-assisted readings with deterministic fallbacks. Returns the exit code."""
    _migrate_legacy_files()
    ctx = ctx or RunContext.from_environment()
    lock = acquire_lock(ctx)
    if lock is None:
        say("rédaction : un autre passage tient le verrou depuis 6 min, rien d'écrit")
        return 0
    items, note = merge_inbox(inbox_items(ctx), message_items(ctx))
    bank, freelance, events = bank_activity(ctx), load_freelance_data(ctx), upcoming_events(ctx)
    payments = upcoming_payments(ctx, freelance)
    action_reading = build_action_summary(ctx, items, bank=bank, payments=payments, events=events)
    followed = followed_team(ctx)
    evening = evening_sports_matches(ctx)
    football_theme = build_sports_theme(
        ctx, followed, evening, analysis=build_match_analysis(ctx, followed), articles=select_football_articles(ctx)
    )
    sections = news_headlines(ctx)
    news_reading = _build_news_summary(ctx, sections)
    readings = _bets_readings(ctx)
    if readings:
        ctx.sources.append("Routine Claude (lecture foot des paris)")
    if ctx.model_name:
        ctx.sources.append("Modèle local (" + ctx.model_name.split("/")[-1] + ")")
    day = _assemble_day(
        ctx,
        DayParts(
            items=items,
            note=note,
            bank=bank,
            freelance=freelance,
            payments=payments,
            events=events,
            readings=readings,
            action_reading=action_reading,
            football_theme=football_theme,
            news_reading=news_reading,
            news_sections=sections,
        ),
    )
    _write_brief_outputs(ctx, day, items)
    return 0


if __name__ == "__main__":
    sys.exit(main())
