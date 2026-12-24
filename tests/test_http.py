"""The door to the web: readable errors, bounded answers, and credentials that do not follow a redirect."""

import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from unittest import mock

from kit import http
from kit.http import HttpFailure, Request, send, send_json


class Site(BaseHTTPRequestHandler):
    """A small site that repeats the credential it received."""

    def log_message(self, format: str, *args: Any) -> None:
        """Stay silent."""

    def do_GET(self) -> None:  # noqa: N802 - the name http.server calls
        """Redirect, refuse or repeat."""
        port = self.server.server_address[1]
        if self.path.startswith("/to-"):
            host = "localhost" if self.path == "/to-other" else "127.0.0.1"
            self.send_response(302)
            self.send_header("Location", f"http://{host}:{port}/seen")
            self.end_headers()
            return
        self.send_response(401 if self.path == "/refused" else 200)
        self.end_headers()
        self.wfile.write((self.headers.get("Authorization") or "nothing").encode())


class RealRequests(unittest.TestCase):
    """Against a site of this machine."""

    def setUp(self) -> None:
        self.site = HTTPServer(("127.0.0.1", 0), Site)
        self.thread = threading.Thread(target=self.site.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self.thread.start()
        self.addCleanup(self.site.server_close)
        self.addCleanup(self.site.shutdown)

    def get(self, path: str) -> bytes:
        address = f"http://127.0.0.1:{self.site.server_address[1]}{path}"
        return send(Request(address, headers={"Authorization": "Bearer secret"}))

    def test_a_credential_stays_on_its_host(self) -> None:
        self.assertEqual(self.get("/to-same"), b"Bearer secret")
        self.assertEqual(self.get("/to-other"), b"nothing")

    def test_a_refusal_carries_its_status_and_no_address(self) -> None:
        with self.assertRaises(HttpFailure) as caught:
            self.get("/refused")
        self.assertEqual(caught.exception.status, 401)
        self.assertNotIn("/refused", str(caught.exception))

    def test_what_is_not_json_is_named(self) -> None:
        with self.assertRaisesRegex(HttpFailure, "illisible"):
            send_json(Request(f"http://127.0.0.1:{self.site.server_address[1]}/"))

    def test_an_endless_answer_is_refused(self) -> None:
        with mock.patch.object(http, "MAX_BYTES", 3), self.assertRaisesRegex(HttpFailure, "trop volumineuse"):
            self.get("/")

    def test_a_closed_port_and_a_local_file(self) -> None:
        self.site.shutdown()
        self.site.server_close()
        with self.assertRaisesRegex(HttpFailure, "injoignable"):
            self.get("/")
        with self.assertRaisesRegex(HttpFailure, "https://"):
            send(Request("file:///etc/passwd"))


if __name__ == "__main__":
    unittest.main()
