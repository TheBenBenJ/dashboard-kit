#!/usr/bin/env python3
"""Serve this worktree's Dashboard read-only on demo data (no personal data, a demo ticket store), for browser checks.

The page is built from the sources at start-up: restart the server after every change. Nothing is written anywhere but
a temporary folder; every POST is refused. Used by tools/refactor_snapshot.cjs.

  python3 tools/demo_server.py [PORT]      default 8801
"""

from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
DEFAULT_PORT = 8801
IDLE_SLEEP_SECONDS = 3600  # the server runs in a daemon thread: the main thread only has to stay alive


def main() -> int:
    """Serve the rich demo page and a demo tickets store on a local port until interrupted."""
    port = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PORT
    store = Path(tempfile.mkdtemp(prefix="demo-tickets-"))
    os.environ["TICKETS_ROOT"] = str(store)
    import capture

    if importlib.util.find_spec("capture_demo_admin"):  # an installation without the admin module has no tickets
        import capture_demo_admin

        os.environ["TICKET_CLI"] = str(capture_demo_admin.STANDIN)
        capture_demo_admin.demo_store(store, [])
    page = Path(tempfile.mkdtemp()) / "page.html"
    page.write_text(capture.page(port, [], rich_demo=True), encoding="utf-8")
    capture.serve(port, page)
    sys.stdout.write(f"demo Dashboard on http://127.0.0.1:{port}/ (store {store})\n")
    sys.stdout.flush()
    while True:
        time.sleep(IDLE_SLEEP_SECONDS)


if __name__ == "__main__":
    sys.exit(main())
