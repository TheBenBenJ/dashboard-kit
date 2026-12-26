#!/usr/bin/env python3
"""Offline tests of three small core modules: activity journal, Gmail IMAP connection, Google API calls.

No network, no secret: `urlopen` and `imaplib` are replaced by recorders, the journal lives in a temporary folder.
Each behaviour below was also checked against the implementation that existed before the readability refactoring.

python3 -I tests/test_core_services.py
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import time
import types
import unittest
import urllib.request
from collections.abc import Callable
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import activity, gmail_imap  # noqa: E402

# google_api imports its secret reader from the keychain module: give it a stand-in first.
SECRETS = {
    "google_oauth_app": {"client_id": "id", "client_secret": "secret"},
    "google_dashboard": {"refresh_token": "rt"},
}
sys.modules["core.keychain_secrets"] = types.SimpleNamespace(read_json_secret=lambda name: SECRETS.get(name))
from core import google_api  # noqa: E402


class FakeResponse:
    """Fake `urlopen` response: a context manager whose `read()` returns the canned body."""

    def __init__(self, data: bytes) -> None:
        self.data = data

    def read(self) -> bytes:
        return self.data

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False


class ActivityTests(unittest.TestCase):
    """The activity journal: fields kept, private file, write errors, rotation."""

    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "journal.jsonl"

    def tearDown(self) -> None:
        self.folder.cleanup()

    def events(self) -> list[dict]:
        """The journal lines written so far, decoded."""
        return [json.loads(line) for line in self.path.read_text().splitlines()]

    def test_an_event_keeps_known_fields_cut_to_their_length_and_drops_empty_ones(self) -> None:
        activity.log_event(
            self.path,
            "a" * 80,
            "o" * 400,
            detail="d" * 1500,
            engine="local",
            model=None,
            run=[],
            confidence="0.123456",
            extra="x",
        )
        (event,) = self.events()
        self.assertEqual(len(event["action"]), activity.ACTION_MAX_CHARS)
        self.assertEqual(len(event["object"]), activity.SUBJECT_MAX_CHARS)
        self.assertEqual(len(event["detail"]), activity.DETAIL_MAX_CHARS)
        self.assertEqual(event["engine"], "local")
        self.assertEqual(event["confidence"], 0.123)
        self.assertNotIn("model", event)
        self.assertNotIn("run", event)
        self.assertNotIn("extra", event)
        datetime.datetime.fromisoformat(event["time"])

    def test_the_file_is_private_and_appended_to(self) -> None:
        activity.log_event(self.path, "one", "x")
        activity.log_event(self.path, "two", "y")
        self.assertEqual([event["action"] for event in self.events()], ["one", "two"])
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o600)

    def test_a_write_error_never_raises(self) -> None:
        activity.log_event(Path(self.folder.name) / "missing" / "journal.jsonl", "one", "x")

    def test_rotation_keeps_the_last_90_days_and_drops_unreadable_lines(self) -> None:
        now = datetime.datetime.now().astimezone()
        lines = [
            json.dumps(
                {"time": (now - datetime.timedelta(days=days)).isoformat(timespec="seconds"), "action": f"d{days}"}
            )
            for days in (200, 91, 89, 1)
        ]
        self.path.write_text("\n".join([*lines, "not json", json.dumps({"no_time": 1})]) + "\n")
        os.chmod(self.path, 0o640)
        with self.assertLogs("core.activity", level="WARNING") as logs:
            activity.rotate(self.path)
        self.assertTrue(any("2 unreadable line(s)" in msg for msg in logs.output))
        self.assertEqual([event["action"] for event in self.events()], ["d89", "d1"])
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o640, "the rotated file keeps its mode")

    def test_rotation_keeps_at_most_the_last_lines(self) -> None:
        stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        count = activity.MAX_LINES + 5
        self.path.write_text("".join(json.dumps({"time": stamp, "action": str(i)}) + "\n" for i in range(count)))
        activity.rotate(self.path)
        events = self.events()
        self.assertEqual(len(events), activity.MAX_LINES)
        self.assertEqual(events[-1]["action"], str(count - 1))


class GmailImapTests(unittest.TestCase):
    """The Gmail IMAP connection with an app password or OAuth."""

    def connect_with(self, credentials: dict) -> dict:
        """Connect with these credentials against fake IMAP and OAuth servers; return what each one saw."""
        seen = {"urlopen": [], "imap": []}

        class FakeImap:
            """`imaplib.IMAP4_SSL` stand-in that records the connection, login and authentication."""

            def __init__(self, host: str, port: int, timeout: float | None = None) -> None:
                seen["imap"].append(("connect", host, port, timeout))

            def login(self, user: str, password: str) -> None:
                seen["imap"].append(("login", user, password))

            def authenticate(self, mechanism: str, callback: Callable[[bytes | None], bytes]) -> None:
                seen["imap"].append(("authenticate", mechanism, callback(None)))

        def fake_urlopen(request: urllib.request.Request, timeout: float | None = None) -> FakeResponse:
            seen["urlopen"].append((request.full_url, request.data, timeout))
            return FakeResponse(json.dumps({"access_token": "TOKEN"}).encode())

        with (
            mock.patch.object(gmail_imap.imaplib, "IMAP4_SSL", FakeImap),
            mock.patch.object(urllib.request, "urlopen", fake_urlopen),
        ):
            gmail_imap.connect(credentials, timeout=42)
        return seen

    def test_the_app_password_form_logs_in_directly(self) -> None:
        seen = self.connect_with({"adresse": "me@example.test", "mot_de_passe": "pw"})
        self.assertEqual(seen["imap"], [("connect", "imap.gmail.com", 993, 42), ("login", "me@example.test", "pw")])
        self.assertEqual(seen["urlopen"], [])

    def test_the_oauth_form_exchanges_the_refresh_token_then_authenticates_with_xoauth2(self) -> None:
        credentials = {"adresse": "me@example.test", "app": {"client_id": "i"}, "token": {"refresh_token": "r"}}
        seen = self.connect_with(credentials)
        ((url, body, timeout),) = seen["urlopen"]
        self.assertEqual(url, "https://oauth2.googleapis.com/token")
        self.assertEqual(
            sorted(body.decode().split("&")), ["client_id=i", "grant_type=refresh_token", "refresh_token=r"]
        )
        self.assertEqual(timeout, 30)
        self.assertEqual(
            seen["imap"][1], ("authenticate", "XOAUTH2", b"user=me@example.test\x01auth=Bearer TOKEN\x01\x01")
        )


class GoogleApiTests(unittest.TestCase):
    """Google API calls: address, headers, body, token reuse and a missing grant."""

    def setUp(self) -> None:
        google_api._token_cache.update(value=None, expires_at=0)
        self.requests: list[tuple] = []

    def run_calls(self, calls: Callable[[], list]) -> list:
        """Run `calls` against a fake Google endpoint and return their answers; the requests land in `self.requests`."""

        def fake_urlopen(request: urllib.request.Request, timeout: float | None = None) -> FakeResponse:
            self.requests.append(
                (request.full_url, request.data, request.get_method(), dict(request.header_items()), timeout)
            )
            if "oauth2" in request.full_url:
                return FakeResponse(json.dumps({"access_token": "TOKEN", "expires_in": 100}).encode())
            return FakeResponse(b"" if request.get_method() == "DELETE" else json.dumps({"ok": 1}).encode())

        with mock.patch.object(urllib.request, "urlopen", fake_urlopen):
            return calls()

    def test_call_builds_the_address_the_headers_and_the_body(self) -> None:
        answers = self.run_calls(
            lambda: [
                google_api.call("https://x.test/a", fields="id"),
                google_api.call("https://x.test/b?z=1", "POST", {"k": 1}, q="v w"),
                google_api.call("https://x.test/c", "DELETE"),
            ]
        )
        self.assertEqual(answers, [{"ok": 1}, {"ok": 1}, {}], "an empty answer (a deletion) gives {}")
        token_request, get, post, delete = self.requests
        self.assertEqual(token_request[0], "https://oauth2.googleapis.com/token")
        self.assertEqual(get[0], "https://x.test/a?fields=id")
        self.assertEqual(get[3]["Authorization"], "Bearer TOKEN")
        self.assertNotIn("Content-type", get[3])
        self.assertEqual(post[0], "https://x.test/b?z=1&q=v+w")
        self.assertEqual((post[1], post[2]), (b'{"k": 1}', "POST"))
        self.assertEqual(post[3]["Content-type"], "application/json")
        self.assertEqual(delete[2], "DELETE")
        self.assertEqual(post[4], google_api.CALL_TIMEOUT_SECONDS)

    def test_the_token_is_reused_until_a_minute_before_it_expires(self) -> None:
        self.run_calls(lambda: [google_api.call("https://x.test/a"), google_api.call("https://x.test/a")])
        self.assertEqual(sum("oauth2" in request[0] for request in self.requests), 1)
        google_api._token_cache["expires_at"] = time.time() + google_api.TOKEN_REFRESH_MARGIN_SECONDS - 1
        self.run_calls(lambda: google_api.call("https://x.test/a"))
        self.assertEqual(sum("oauth2" in request[0] for request in self.requests), 2)

    def test_a_missing_grant_is_reported(self) -> None:
        with mock.patch.dict(SECRETS, {"google_dashboard": None}), self.assertRaises(RuntimeError):
            google_api.access_token()


if __name__ == "__main__":
    unittest.main()
