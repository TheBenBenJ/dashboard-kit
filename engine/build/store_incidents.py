"""Report an unreadable data store to the incident journal instead of swallowing it silently.

The builders fall back to "no data" when an optional store is missing, and that stays silent: a missing file is a
normal state. A file that exists but cannot be read or parsed is a real failure of the source, so it is queued in
`build.context.INCIDENTS` (written to `data/logs/incidents.json` by `core/refresh_log.py` at the end of the build,
never displayed on the page) with the source, the step and the cause.
"""

from __future__ import annotations

from collections.abc import MutableSequence

# Longest incident text kept, in characters (the journal shows one line per incident).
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
