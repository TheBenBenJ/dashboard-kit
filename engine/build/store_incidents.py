"""Report an unreadable data store to the incident journal instead of swallowing it silently."""

from __future__ import annotations

from collections.abc import MutableSequence

INCIDENT_TEXT_MAX_CHARS = 200


def report_store_failure(
    incidents: MutableSequence[tuple[str, str]],
    category: str,
    store_name: str,
    step: str,
    error: Exception,
) -> None:
    """Queue `(category, text)` saying which step could not read which store, and why; once when read twice."""
    text = f"{step} : {store_name} illisible ({type(error).__name__} : {error})"
    incident = (category, text[:INCIDENT_TEXT_MAX_CHARS])
    if incident not in incidents:
        incidents.append(incident)
