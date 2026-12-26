"""Date labels and the validated, cached generation of reading texts by the local model."""

from __future__ import annotations

import datetime
import json
import re
import time
from collections.abc import Callable
from typing import Any, cast

from core import local_ai
from core.dates_fr import date_fr
from core.owner import owner
from write_brief_parts.context import RunContext
from write_brief_parts.prompts import READING_RULES, READING_SCHEMA
from write_brief_parts.shapes import JsonDict, reading_block
from write_brief_parts.text import (
    ADVICE_PATTERN,
    COINCIDENCE_PATTERN,
    FAILURE_PATTERN,
    RELATIVE_TIME_PATTERN,
    SECOND_PERSON_PATTERN,
    data_fingerprint,
    missing_proper_names,
    normalize_generated_text,
    numbers_in_text,
    split_words,
)
from write_brief_parts.tunables import (
    MAX_PROBLEMS_FED_BACK,
    MIN_GOOD_POINTS,
    POINT_TEXT_MAX_WORDS,
    POINT_TITLE_MAX_WORDS,
    QUOTED_TEXT_CHARS,
    READING_ATTEMPTS,
    READING_MAX_POINTS,
    READING_MAX_TOKENS,
    READING_TIMEOUT_S,
    SECONDS_PER_MINUTE,
    TEXT_VERSION,
    TIME_TEXT_CHARS,
    TITLE_MAX_WORDS,
)


def format_day_label(day: datetime.date) -> str:
    """Head of the day, « Mardi 17 novembre » (charter « Dates »)."""
    return date_fr(day, "jour")


def format_french_time(time_value: Any) -> str:
    """French time of an "HH:MM" string, « 21 h » or « 21 h 05 »."""
    return date_fr(str(time_value)[:TIME_TEXT_CHARS])


def format_clear_date(ctx: RunContext, iso_value: str, include_time: bool = False) -> str:
    """Format an ISO date as a French date label, optionally including its local time."""
    parsed_date = (
        datetime.datetime.fromisoformat(iso_value)
        if "T" in iso_value
        else datetime.datetime.fromisoformat(iso_value + "T00:00")
    )
    relative_label = (
        "aujourd'hui"
        if parsed_date.date() == ctx.today
        else "hier"
        if parsed_date.date() == ctx.today - datetime.timedelta(days=1)
        else date_fr(parsed_date.date())
    )
    return relative_label + (
        f", {format_french_time(parsed_date.strftime('%H:%M'))}" if include_time and "T" in iso_value else ""
    )


def relative_date(ctx: RunContext, day: datetime.date) -> str:
    """Relative French label of a day ('demain', 'il y a 3 jours')."""
    offset_days = (day - ctx.today).days
    return (
        "aujourd'hui"
        if offset_days == 0
        else "demain"
        if offset_days == 1
        else "hier"
        if offset_days == -1
        else f"dans {offset_days} jours"
        if offset_days > 1
        else f"il y a {-offset_days} jours"
    )


def validate_generated_text(ctx: RunContext, text: str, data: Any, max_words: int | None = None) -> list[str]:
    """Return validation issues for generated text without changing its French wording."""
    problems: list[str] = []
    if max_words and len(split_words(text)) > max_words:
        problems.append(f"« {text[:QUOTED_TEXT_CHARS]}… » dépasse {max_words} mots ({len(split_words(text))})")
    serialized_data = json.dumps(data, ensure_ascii=False)
    unknown_numbers = (
        numbers_in_text(text) - numbers_in_text(serialized_data) - {str(ctx.today.day), str(ctx.today.year)}
    )
    if unknown_numbers:
        problems.append(f"chiffres absents des données : {', '.join(sorted(unknown_numbers))}")
    lowered_data = serialized_data.lower()
    for time_phrase in set(RELATIVE_TIME_PATTERN.findall(text.lower())):
        if time_phrase not in lowered_data:
            problems.append(
                f"« {time_phrase} » ne figure pas dans les données : reprends la date telle qu'elle est donnée"
            )
    if SECOND_PERSON_PATTERN.search(text):
        problems.append(f"vouvoiement : tutoie {owner().first_name} ou reste impersonnel")
    unknown_names = missing_proper_names(text, data)
    if unknown_names:
        problems.append(
            f"noms absents des données : {', '.join(unknown_names)} (n'écris que ce que les données contiennent)"
        )
    if COINCIDENCE_PATTERN.search(text):
        problems.append("rapprochement de deux faits sans date commune dans les données")
    for pattern, label in (
        (FAILURE_PATTERN, "phrase d'échec ou de source non lue"),
        (ADVICE_PATTERN, "conseil d'achat ou de vente"),
    ):
        found = pattern.search(text)
        if found:
            problems.append(f"{label} interdite : « {found.group(0)} »")
    return problems


def _normalize_reading(reading: JsonDict) -> None:
    """Normalize the title and points of a generated reading in place."""
    reading["titre"] = normalize_generated_text(reading["titre"]).rstrip(".")
    for point in reading["points"]:
        point["titre"] = normalize_generated_text(point["titre"]).rstrip(".:") + "."
        point["texte"] = normalize_generated_text(point["texte"])


def _reading_block(title: str, points: list[JsonDict]) -> JsonDict:
    """The 'analyse' block of a daily reading."""
    return reading_block(title, points)


def write_reading(
    ctx: RunContext, instruction: str, data: Any, verify: Callable[[str], list[str]] | None = None
) -> JsonDict | None:
    """Generate and validate a `{titre, points}` summary, retrying once with validation feedback."""
    feedback, best = "", None
    extra_checks: Callable[[str], list[str]] = verify or (lambda text: [])
    for _ in range(READING_ATTEMPTS):
        if not ctx.model_ready():
            return best
        reading = local_ai.answer(
            instruction + "\n\n" + READING_RULES + feedback,
            data,
            READING_SCHEMA,
            local_ai.CallOptions(max_tokens=READING_MAX_TOKENS, timeout=READING_TIMEOUT_S, name="lecture"),
        )
        if not reading:
            return best
        _normalize_reading(reading)
        title_problems = validate_generated_text(ctx, reading["titre"], data, TITLE_MAX_WORDS) + extra_checks(
            reading["titre"]
        )
        if re.match(r"(synth[eè]se|r[ée]sum[ée]|lecture|point)\b", reading["titre"], re.I):
            title_problems.append("le titre est un intitulé, pas une conclusion")
        point_problems = [
            validate_generated_text(ctx, p["titre"], data, POINT_TITLE_MAX_WORDS)
            + validate_generated_text(ctx, p["texte"], data, POINT_TEXT_MAX_WORDS)
            + extra_checks(p["titre"] + " " + p["texte"])
            for p in reading["points"]
        ]
        good_points = [p for p, problems in zip(reading["points"], point_problems) if not problems]
        if not title_problems and len(good_points) == len(reading["points"]):
            return _reading_block(reading["titre"], reading["points"][:READING_MAX_POINTS])
        best = (
            _reading_block(reading["titre"], good_points[:READING_MAX_POINTS])
            if not title_problems and len(good_points) >= MIN_GOOD_POINTS
            else None
        )
        feedback = (
            "\n\nTon essai précédent a été refusé : "
            + " ; ".join(
                (title_problems + [x for problems in point_problems for x in problems])[:MAX_PROBLEMS_FED_BACK]
            )
            + ". Corrige ces points."
        )
    return best  # second attempt still imperfect: keep its correct points when two remain


def daily_text(  # noqa: PLR0913  the context plus the six parameters the callers already passed
    ctx: RunContext,
    name: str,
    data: Any,
    instruction: str,
    *,
    fallback: Callable[[], JsonDict],
    min_interval_min: int,
    builder: Callable[[str, Any], JsonDict | None] | None = None,
) -> JsonDict:
    """Reuse cached text, generate a fresh summary when due, or call the deterministic fallback."""
    if ctx.cache.get("version_textes") != TEXT_VERSION:
        ctx.cache.update({"version_textes": TEXT_VERSION, "textes": {}})
    texts = ctx.cache.setdefault("textes", {})
    cached = texts.get(name) if (texts.get(name) or {}).get("date") == ctx.today.isoformat() else None
    fingerprint = data_fingerprint(data)
    if cached and (
        cached["hash"] == fingerprint
        or (not ctx.force_refresh and (time.time() - cached["t"]) / SECONDS_PER_MINUTE < min_interval_min)
    ):
        ctx.text_origins[name] = "cache"
        return cast(JsonDict, cached["valeur"])
    value = (
        (builder(instruction, data) if builder else write_reading(ctx, instruction, data))
        if ctx.model_ready()
        else None
    )
    if value:
        texts[name] = {"date": ctx.today.isoformat(), "hash": fingerprint, "t": time.time(), "valeur": value}
        ctx.text_origins[name] = "modèle"
        return value
    if cached:
        ctx.text_origins[name] = "cache (données changées)"
        return cast(JsonDict, cached["valeur"])
    ctx.text_origins[name] = "calcul"
    return fallback()
