#!/usr/bin/env python3
"""Dashboard build entry point: assembles jour.json + web-data.json -> brief-data.json and brief.html.

The stages live in the `build_pipeline` package, the domain builders under `build/`. This file keeps
the command line and the names other tools import (`DashboardBuilder`, `main`, `say`).

    python3 build_site.py              # brief-data.json and brief.html
    python3 build_site.py --forcer     # also walk the files again instead of using their index (build/files.py)
    python3 build_site.py --publier    # also write the standalone brief-publie*.html pages (build/publishing.py)
"""

from __future__ import annotations

from build_pipeline.builder import DashboardBuilder, main
from build_pipeline.common import BUILD_ERRORS, say
from build_pipeline.sports import parse_rfc2822_timestamp

__all__ = ["BUILD_ERRORS", "DashboardBuilder", "main", "parse_rfc2822_timestamp", "say"]

if __name__ == "__main__":
    from core import refresh_log as refresh_journal

    refresh_journal.outside_run("build_site.py", main)
