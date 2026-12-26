"""Shared fakes for the api/ characterization tests (not a test module itself).

Importing this module BEFORE any `api.*` module redirects every runtime path (stores, caches, car bridge,
Mac relay) into a throw-away folder, because api/ resolves several file paths at import time. It also
offers a fake HTTP handler so route functions can be called directly, without a socket.
"""

from __future__ import annotations

import atexit
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
_SANDBOX_DIR = tempfile.TemporaryDirectory(prefix="api-tests-")
atexit.register(_SANDBOX_DIR.cleanup)
SANDBOX = Path(_SANDBOX_DIR.name)
os.environ["DASHBOARD_DATA"] = str(SANDBOX / "data")
os.environ["DASHBOARD_CAR_BRIDGE"] = str(SANDBOX / "car-bridge")
os.environ["DASHBOARD_MAC_RELAY"] = str(SANDBOX / "mac-relay")
os.environ["DASHBOARD_CONFIG"] = str(REPO / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(REPO))


class FakeHandler:
    """Records what a route function sends, through reply() or send_response()/send_header()."""

    def __init__(
        self, path: str = "/", body: object = b"", headers: dict[str, str] | None = None, private: bool = True
    ) -> None:
        self.path = path
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.rfile = io.BytesIO(raw)
        self.wfile = io.BytesIO()
        self.headers = {"Content-Length": str(len(raw)), **(headers or {})}
        self._private = private
        self.sent = None
        self.response_code = None
        self.response_headers = []

    def is_private(self) -> bool:
        """Whether the fake request counts as coming from the private network."""
        return self._private

    def reply(self, code: int, body: bytes, content_type: str = "application/json; charset=utf-8") -> None:
        """Record the answer instead of sending it."""
        self.sent = (code, body, content_type)

    def send_response(self, code: int) -> None:
        """Record the status code."""
        self.response_code = code

    def send_header(self, name: str, value: str) -> None:
        """Record one header."""
        self.response_headers.append((name, value))

    def end_headers(self) -> None:
        """Nothing to flush on a fake."""
        pass

    @property
    def code(self) -> int | None:
        """The status code sent, whichever way the route answered."""
        return self.sent[0] if self.sent else self.response_code

    def json(self) -> Any:
        """The JSON body of the recorded reply."""
        return json.loads(self.sent[1])
