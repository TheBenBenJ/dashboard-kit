"""One way for a collector to leave a trace of a source failure it recovers from.

The project rule is that a failing source is never displayed on the page; it goes to `data/logs/incidents.json`
through `core/refresh_log.py`, where the refresh journal can show it. A collector keeps its fallback (same value,
same output file) and only adds this call, so the failure stops being invisible.
"""

from __future__ import annotations

from core.refresh_log import record_incident

CAUSE_MAX_CHARS = 160


def report_incident(source: str, step: str, error: BaseException) -> None:
    """Record `source` (the incident category), the `step` that failed and the cause, deduplicated per day.

    Never raises: `record_incident` already tolerates an unwritable log.
    """
    record_incident(source, f"{step} : {type(error).__name__} {str(error)[:CAUSE_MAX_CHARS]}".strip())
