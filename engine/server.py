#!/usr/bin/env python3
"""Local HTTP server (port 8765) serving brief.html and dashboard APIs over loopback & Tailscale."""

from __future__ import annotations

import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from api.background import batteries_loop, tasks_sync_loop
from api.read_routes import handle_get
from api.section_chat import SERVICE as SECTION_CHAT
from api.security import is_private_request, send_bytes
from api.state import PAGE
from api.write import handle_post
from core.batteries import read_local_batteries
from core.paths import migrate_legacy_layout

PORT = int(os.environ.get("DASHBOARD_PORT", "8765"))
HOST = os.environ.get("DASHBOARD_HOST", "")


def read_batteries() -> list[dict[str, Any]]:

    return read_local_batteries()


class DashboardHandler(BaseHTTPRequestHandler):
    """HTTP handler: the route modules in `api/` only see the methods below (api.state.HttpHandler)."""

    def reply(self, code: int, body: bytes, content_type: str = "application/json; charset=utf-8") -> None:
        """Send `body` as a non-cached response."""
        send_bytes(self, code, body, content_type)

    def is_private(self) -> bool:
        """Whether the client is on loopback or Tailscale with a known Host, with the key of a gate if any."""
        return is_private_request(self.client_address[0], self.headers)

    def do_GET(self) -> None:
        """Dispatch a GET to the read routes."""
        return handle_get(self, PAGE)

    def do_POST(self) -> None:
        """Dispatch a POST to the write routes."""
        return handle_post(self)

    def log_message(self, format: str, *args: Any) -> None:
        """Silence the per-request access log."""


if __name__ == "__main__":
    migrate_legacy_layout()
    server = ThreadingHTTPServer((HOST, PORT), DashboardHandler)
    if os.environ.get("DASHBOARD_SYNC_TASKS") == "1":
        threading.Thread(target=tasks_sync_loop, daemon=True).start()
        threading.Thread(target=batteries_loop, daemon=True).start()
    threading.Thread(target=SECTION_CHAT.resume_interrupted, daemon=True).start()
    server.serve_forever()
