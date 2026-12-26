"""Shared helpers of the build pipeline: status output, tolerated build errors, incident logging."""

from __future__ import annotations

import sys

from build.context import INCIDENTS

# Errors a data-reading build step may raise on malformed or missing input; anything else is a bug.
BUILD_ERRORS = (OSError, ValueError, KeyError, TypeError, ZeroDivisionError, IndexError, AttributeError, RuntimeError)
MAX_INCIDENT_TEXT_CHARS = 200


def say(text: str) -> None:
    """Write one status line to stdout for build logs."""
    sys.stdout.write(text + "\n")


def record_build_failure(category: str, label: str, error: Exception) -> None:
    """Queue an incident for `incidents.json` (never shown on the page) describing a failed build step."""
    INCIDENTS.append((category, f"{label} ({type(error).__name__} : {error})"[:MAX_INCIDENT_TEXT_CHARS]))
