"""One way for a collector to leave a trace of a source failure it recovers from."""

from __future__ import annotations

from core.refresh_log import record_incident

CAUSE_MAX_CHARS = 160


def report_incident(source: str, step: str, error: BaseException) -> None:
    """Record `source` (the incident category), the `step` that failed and the cause, deduplicated per day."""
    record_incident(source, f"{step} : {type(error).__name__} {str(error)[:CAUSE_MAX_CHARS]}".strip())
