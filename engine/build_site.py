#!/usr/bin/env python3
"""Dashboard build entry point: assembles jour.json + web-data.json -> brief-data.json and brief.html."""

from __future__ import annotations

from build_pipeline.builder import DashboardBuilder, main
from build_pipeline.common import BUILD_ERRORS, say
from build_pipeline.sports import parse_rfc2822_timestamp

__all__ = ["BUILD_ERRORS", "DashboardBuilder", "main", "parse_rfc2822_timestamp", "say"]

if __name__ == "__main__":
    from core import refresh_log as refresh_journal

    refresh_journal.outside_run("build_site.py", main)
