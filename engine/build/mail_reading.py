"""Mail side of the "to handle" tab: sender matching, handled state, failure scrubbing, and incident logging.

The page never reports that a source could not be read: matching sentences and blocks are stripped and recorded in
`incidents.json` instead.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from build.context import CONFIG, DAY_DATA, INCIDENTS, ROOT
from build.formatters import ISO_DATE_LENGTH, MONTH_SHORT_FORMS
from core.refresh_log import INCIDENT_RETENTION_DAYS, record_incidents

DEFAULT_FOLLOWUP_SILENCE_DAYS = 2
PROMOTED_TITLE_MAX_CHARS = 110
CONVERSATION_KEY_PREFIXES = ("whatsapp:", "messages:")  # keys of the events read in conversations, not in mails
EMPTY_LIST_FALLBACK = "Rien de prévu sur les prochains jours."

FAILURE_PATTERN = re.compile(
    "|".join(
        [
            r"faute de lecture",
            r"aucun mail n.a été lu",
            r"tentatives? (?:ont )?échoué",
            r"délai dépassé",
            r"\btimeout\b",
            r"connexion coupée",
            r"(?:n.est )?pas recoupé",
            r"n.a pas pu (?:être )?(?:lire|lu|relu|relire|joindre|récupérer|charger|accéder)",
            (
                r"(?:gmail|connecteur|serveur|site|api|source|google sheet|sheet|agenda|calendrier|"
                r"betclic|winamax|pinnacle|strava|garmin|bankin)\w*[^.:;]{0,60}?injoignables?"
            ),
            (
                r"(?:gmail|connecteur|service|source|google sheet|sheet|agenda|calendrier|strava|"
                r"garmin|api|flux)\w*[^.:;]{0,40}?indisponibles?"
            ),
            r"(?:gmail|google sheet|sheet|agenda|calendrier|source|fichier)\w*[^.:;]{0,30}?non (?:re)?lus?\b",
            r"(?:calendrier|agenda|gmail|sheet|serveur|site|api|connecteur|source)\w*[^.:;]{0,40}?n.a pas répondu",
            r"(?:gmail|agenda|calendrier)\w*[^.:;]{0,20}?(?:muet|absent)",
            r"absent du brief",
            r"calendrier[^.:;]{0,40}?fermé",
        ]
    ),
    re.I,
)

FAILURE_FOLLOWUP_PATTERN = re.compile(
    r"^(?:à relancer|nouvel essai|ce relevé reste affiché|réessa|relance prévue)", re.I
)


def sender_of(item: dict[str, Any]) -> str:
    """Return the normalized sender of a mail item (`expediteur`, else the prefix before '·' in `meta`)."""
    return (item.get("expediteur") or str(item.get("meta", "")).split("·")[0]).strip().lower()


def last_mail_of(item: dict[str, Any], brief_date: str) -> str:
    """Return the ISO date of an item's latest mail (`dernier_mail`, latest French date in `meta`, or `brief_date`)."""
    if item.get("dernier_mail"):
        return str(item["dernier_mail"])[:ISO_DATE_LENGTH]
    ref = datetime.date.fromisoformat(brief_date)
    dates: list[datetime.date] = []
    for match in re.finditer(r"\b(\d{1,2})(?:er)?\s+([a-zéû]{3,9})\.?", str(item.get("meta", "")).lower()):
        month = next((num for prefix, num in MONTH_SHORT_FORMS.items() if match.group(2).startswith(prefix)), None)
        if not month:
            continue
        try:
            candidate = datetime.date(ref.year, month, int(match.group(1)))
        except ValueError:
            continue
        dates.append(candidate if candidate <= ref else candidate.replace(year=ref.year - 1))
    return max(dates).isoformat() if dates else brief_date


def _conversation_event_handled(item: dict[str, Any], handled_entries: list[dict[str, Any]]) -> bool:
    """Whether this event of a WhatsApp or Messages conversation was ticked since its last message.

    Never by sender: a conversation may hold several events, and ticking one must leave the others.
    """
    latest = last_mail_of(item, DAY_DATA["date"])
    return any(item["cle"] == entry.get("cle") and str(entry.get("date", "")) >= latest for entry in handled_entries)


def mail_handled(item: dict[str, Any], handled_entries: list[dict[str, Any]]) -> bool:
    """Return whether a mail item is already checked off or silenced as a settled follow-up thread.

    A new mail received after the check brings the item back, except for follow-up series (`relances: true`) that
    started on or before the check; unchecked follow-ups also expire after `mails.relances_silence_jours`.
    """
    if str(item.get("cle", "")).startswith(CONVERSATION_KEY_PREFIXES):
        return _conversation_event_handled(item, handled_entries)
    if any(item.get("cle") == entry.get("cle") for entry in handled_entries):
        return True
    sender = sender_of(item)
    latest = last_mail_of(item, DAY_DATA["date"])
    if sender and any(
        entry.get("expediteur") == sender
        and (
            (item.get("relances") and str(item.get("premier_mail") or "") <= entry.get("date", ""))
            or latest <= entry.get("date", "")
        )
        for entry in handled_entries
    ):
        return True
    silence_days = CONFIG["mails"].get("relances_silence_jours", DEFAULT_FOLLOWUP_SILENCE_DAYS)
    return (
        bool(item.get("relances"))
        and (datetime.date.fromisoformat(DAY_DATA["date"]) - datetime.date.fromisoformat(latest)).days > silence_days
    )


def sentences_without_failure(text: str) -> str:
    """Strip sentences reporting an unreadable source; 'X : le score n'est pas recoupé.' keeps 'X.'."""
    if not text or not FAILURE_PATTERN.search(text):
        return text
    kept: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if not FAILURE_PATTERN.search(sentence):
            if not FAILURE_FOLLOWUP_PATTERN.search(sentence):
                kept.append(sentence)
            continue
        prefix = sentence.split(" : ")[0].strip(" ,;")
        if (
            " : " in sentence
            and prefix
            and not FAILURE_PATTERN.search(prefix)
            and not FAILURE_FOLLOWUP_PATTERN.search(prefix)
        ):
            kept.append(prefix + ".")
    return " ".join(kept).strip()


def _scrub_analysis_block(block: dict[str, Any], theme_id: str, record_incident: Callable[[str, Any], None]) -> None:
    """Remove failure-reporting points and headings from an `analyse` block in place."""
    kept_points: list[dict[str, Any]] = []
    for point in block.get("points", []):
        combined = (point.get("titre") or "") + " " + (point.get("texte") or "")
        if FAILURE_PATTERN.search(combined):
            record_incident(theme_id, combined)
        else:
            kept_points.append(point)
    block["points"] = kept_points
    if not FAILURE_PATTERN.search(block.get("titre") or ""):
        return
    record_incident(theme_id, block["titre"])
    block["titre"] = sentences_without_failure(block["titre"]).rstrip(".")
    if block["titre"]:
        return
    if theme_id == "a-traiter":
        block["_titre_a_refaire"] = True
    elif kept_points:
        promoted = kept_points.pop(0)
        block["titre"] = ((promoted.get("titre") or "").rstrip(". ") + " : " + (promoted.get("texte") or "")).strip(
            " :"
        )[:PROMOTED_TITLE_MAX_CHARS]


def _scrub_blocks(blocks: list[dict[str, Any]], theme_id: str, record_incident: Callable[[str, Any], None]) -> None:
    """Recursively strip source-failure messages from blocks and record each stripped text."""
    for block in blocks:
        if block.get("type") == "deux":
            _scrub_blocks(block.get("blocs", []), theme_id, record_incident)
            continue
        for key in ("note", "vide"):
            if isinstance(block.get(key), str) and FAILURE_PATTERN.search(block[key]):
                record_incident(theme_id, block[key])
                block[key] = sentences_without_failure(block[key]) or (None if key == "note" else EMPTY_LIST_FALLBACK)
        if (
            block.get("type") == "note"
            and isinstance(block.get("texte"), str)
            and FAILURE_PATTERN.search(block["texte"])
        ):
            record_incident(theme_id, block["texte"])
            block["texte"] = sentences_without_failure(block["texte"])
        if block.get("type") == "analyse":
            _scrub_analysis_block(block, theme_id, record_incident)


def _keep_scrubbed_block(block: dict[str, Any]) -> bool:
    """Return False when failure scrubbing left an analysis or note block completely empty."""
    empty_analysis = (
        block.get("type") == "analyse"
        and not block.get("titre")
        and not block.get("points")
        and not block.get("_titre_a_refaire")
    )
    empty_note = block.get("type") == "note" and not block.get("texte")
    return not empty_analysis and not empty_note


def without_failures(free_themes: dict[str, dict[str, Any]], journal: bool = True) -> None:
    """Remove source-failure text from free-form themes in place and optionally log incidents."""

    def record(theme_id: str, text: Any) -> None:
        """Queue a source failure (whitespace collapsed) for the incidents journal, when journaling is on."""
        if journal:
            INCIDENTS.append((theme_id, re.sub(r"\s+", " ", str(text)).strip()))

    for theme_id, theme in free_themes.items():
        if theme.get("source_ko"):
            record(theme_id, theme.pop("source_ko"))
        theme.pop("source_ko", None)
        if theme.get("resume") and FAILURE_PATTERN.search(theme["resume"]):
            record(theme_id, theme["resume"])
            theme["resume"] = sentences_without_failure(theme["resume"]) or None
        _scrub_blocks(theme.get("blocs", []), theme_id, record)
        theme["blocs"] = [block for block in theme.get("blocs", []) if _keep_scrubbed_block(block)]


def reading_to_handle(free_themes: dict[str, dict[str, Any]], direct_note: str | None = None) -> None:
    """Rebuild the 'À traiter' analysis title from remaining mails when its original title reported a failure."""
    theme = free_themes.get("a-traiter")
    if not theme:
        return
    analyses = [block for block in theme.get("blocs", []) if block.get("type") == "analyse"]
    if direct_note:
        for block in theme["blocs"]:
            if block.get("type") == "items" and not block.get("note"):
                block["note"] = direct_note
    if not any(block.pop("_titre_a_refaire", False) for block in analyses):
        return
    items = [item for block in theme["blocs"] if block.get("type") == "items" for item in block.get("items", [])]
    count = len(items)
    urgent = sum(1 for item in items if item.get("priorite") == "haute")
    analyses[0]["titre"] = (
        f"{count} mail{'s' if count > 1 else ''} demande{'nt' if count > 1 else ''} un geste"
        + (f", dont {urgent} urgent{'s' if urgent > 1 else ''}" if urgent else "")
        if count
        else "Boîte à jour : rien ne demande de geste"
    )


def log_incidents(incidents_path: Path | None = None) -> list[str]:
    """Append deduplicated build incidents to `incidents.json` and retain the last 30 days."""
    return record_incidents(
        INCIDENTS,
        day_iso=DAY_DATA["date"],
        incidents_path=incidents_path,
        root=ROOT,
        retention_days=INCIDENT_RETENTION_DAYS,
    )


def mute_in_reading(blocks: list[dict[str, Any]], hidden_items: list[dict[str, Any]], remaining_count: int) -> None:
    """Remove points mentioning a checked sender from the day's reading block; drop 'Fiabilité' with the last item."""
    senders = {sender_of(item) for item in hidden_items} - {""}
    if not senders:
        return

    def mentions_hidden(text: str) -> bool:
        """True when the text names a sender whose mail was checked off."""
        lowered = str(text).lower()
        return any(name in lowered for name in senders)

    for block in blocks:
        if block.get("type") != "analyse":
            continue
        block["points"] = [
            point
            for point in block.get("points", [])
            if not mentions_hidden(point.get("titre", "") + " " + point.get("texte", ""))
            and (remaining_count or point.get("titre") != "Fiabilité")
        ]
        if mentions_hidden(block.get("titre", "")):
            block["titre"] = (
                "Boîte à jour : rien ne demande de geste"
                if not remaining_count
                else (
                    f"{remaining_count} mail{'s' if remaining_count > 1 else ''} "
                    f"demande{'nt' if remaining_count > 1 else ''} encore un geste"
                )
            )
    blocks[:] = [
        block
        for block in blocks
        if block.get("type") != "analyse" or any(point.get("titre") != "Fiabilité" for point in block.get("points", []))
    ]
