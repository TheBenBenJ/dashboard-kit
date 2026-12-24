"""The web server as a browser meets it: the setup code, the password, and what a stranger is refused."""

import http.client
import json
import threading
import unittest
from typing import Any
from unittest import mock

from kit.auth import FAILURES_ALLOWED, Auth
from kit.contract import ProviderError
from kit.dashboard import Dashboard, Install
from kit.server import COOKIE, GUARD_HEADER, build_server
from tests.support import KitTest

PASSWORD = "a long password"
GUARD = {GUARD_HEADER: "1", "Content-Type": "application/json"}


class ServerTest(KitTest):
    """A server on a free port, with an empty data folder."""

    def setUp(self) -> None:
        super().setUp()
        self.auth = Auth(self.store)
        self.server = build_server(Dashboard(self.store, Install("native", 8787)), self.auth, ("127.0.0.1", 0))
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.cookie = ""

    def request(
        self, method: str, path: str, body: Any = None, headers: dict[str, str] | None = None
    ) -> tuple[int, Any]:
        """Send a request as the page does; returns the status and the body."""
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=5)
        try:
            sent = {**(GUARD if headers is None else headers), "Cookie": self.cookie}
            connection.request(method, path, json.dumps(body) if body is not None else None, sent)
            answer = connection.getresponse()
            self.answered = answer.headers
            text = answer.read().decode()
            is_json = answer.headers["Content-Type"].startswith("application/json")
            return answer.status, json.loads(text) if is_json else text
        finally:
            connection.close()

    def keep_cookie(self) -> str:
        """Do what the browser does with the session cookie."""
        self.cookie = self.answered["Set-Cookie"].split(";")[0]
        return self.answered["Set-Cookie"]

    def claim(self) -> None:
        code = self.auth.setup_code
        self.assertEqual(self.request("POST", "/api/claim", {"code": code, "password": PASSWORD})[0], 200)
        self.keep_cookie()


class Opening(ServerTest):
    """The first opening and the next ones."""

    def test_from_the_setup_code_to_the_page(self) -> None:
        self.assertEqual(self.request("GET", "/api/session")[1], {"state": "new"})
        self.claim()
        self.assertEqual(self.request("GET", "/api/session")[1], {"state": "open"})
        status, state = self.request("GET", "/api/state")
        self.assertEqual((status, state["preferences"]["ready"]), (200, False))

    def test_a_wrong_code_or_a_short_password_is_refused(self) -> None:
        self.assertEqual(self.request("POST", "/api/claim", {"code": "guess", "password": PASSWORD})[0], 403)
        code = self.auth.setup_code
        self.assertEqual(self.request("POST", "/api/claim", {"code": code, "password": "short"})[0], 403)
        self.assertEqual(self.request("GET", "/api/session")[1], {"state": "new"})

    def test_nobody_can_claim_it_twice(self) -> None:
        code = self.auth.setup_code
        self.claim()
        self.assertEqual(self.request("POST", "/api/claim", {"code": code, "password": "another one"})[0], 403)
        self.assertEqual(Auth(self.store).setup_code, "")

    def test_the_code_survives_a_restart_and_dies_with_the_password(self) -> None:
        self.assertEqual(Auth(self.store).setup_code, self.auth.setup_code)
        self.claim()
        self.assertFalse((self.folder / "setup.json").exists())

    def test_the_cookie_is_out_of_reach_of_scripts_and_other_sites(self) -> None:
        self.claim()
        self.request("POST", "/api/login", {"password": PASSWORD})
        cookie = self.keep_cookie()
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        token = self.cookie.removeprefix(f"{COOKIE}=")
        self.assertNotIn(token, (self.folder / "sessions.json").read_text(encoding="utf-8"))

    def test_logging_out_closes_the_session(self) -> None:
        self.claim()
        self.assertEqual(self.request("POST", "/api/logout", {})[0], 200)
        self.assertEqual(self.request("GET", "/api/state")[0], 401)

    def test_a_new_password_closes_the_other_sessions(self) -> None:
        self.claim()
        body = {"current": PASSWORD, "password": "the next password"}
        self.assertEqual(self.request("POST", "/api/password", body)[0], 200)
        renewed = self.answered["Set-Cookie"].split(";")[0]
        self.assertEqual(self.request("GET", "/api/state")[0], 401)
        self.cookie = renewed
        self.assertEqual(self.request("GET", "/api/state")[0], 200)

    def test_guessing_the_password_is_slowed_down(self) -> None:
        self.claim()
        for _ in range(FAILURES_ALLOWED):
            self.assertIn("incorrect", self.request("POST", "/api/login", {"password": "wrong one"})[1]["error"])
        self.assertIn("attends", self.request("POST", "/api/login", {"password": PASSWORD})[1]["error"])


class Strangers(ServerTest):
    """What is refused."""

    def test_every_action_needs_a_session(self) -> None:
        actions = ["/api/test", "/api/connections/save", "/api/connections/delete", "/api/authorise", "/api/refresh"]
        actions += ["/api/authorise/finish", "/api/preferences", "/api/run", "/api/schedule"]
        actions += [
            "/api/detect",
            "/api/prepared/delete",
            "/api/routines/try",
            "/api/routines/save",
            "/api/routines/delete",
        ]
        self.assertEqual(set(actions), set(self.server.RequestHandlerClass.actions))
        for path in actions:
            with self.subTest(path=path):
                self.assertEqual(self.request("POST", path, {})[0], 401)
        self.assertEqual(self.request("GET", "/api/state")[0], 401)
        self.assertEqual(self.request("POST", "/api/password", {"current": "", "password": ""})[0], 404)

    def test_another_site_cannot_send_an_action(self) -> None:
        self.claim()
        self.assertEqual(
            self.request("POST", "/api/preferences", {"name": "x"}, {"Content-Type": "text/plain"})[0], 403
        )

    def test_only_the_files_of_the_page_are_served(self) -> None:
        self.assertIn("<!doctype html>", self.request("GET", "/")[1])
        self.assertEqual(self.request("GET", "/js/app.js")[0], 200)
        self.assertIn("<svg", self.request("GET", "/logos/music-spotify/logo.svg")[1])
        self.assertEqual(self.answered["Content-Type"], "image/svg+xml; charset=utf-8")
        for path in (
            "/../start.py",
            "/%2e%2e/start.py",
            "/js/../../start.py",
            "/data/auth.json",
            "/js",
            "/logos/music-spotify/provider.py",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.request("GET", path)[0], 404)

    def test_the_page_runs_no_foreign_script(self) -> None:
        self.request("GET", "/")
        self.assertIn("default-src 'self'", self.answered["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", self.answered["Content-Security-Policy"])

    def test_damaged_requests_are_answered(self) -> None:
        self.claim()
        self.assertEqual(self.request("POST", "/api/preferences", ["a list"])[0], 400)
        self.assertEqual(self.request("POST", "/api/unknown", {})[0], 404)
        size = {**GUARD, "Content-Length": "abc"}
        self.assertEqual(self.request("POST", "/api/preferences", {}, size)[0], 403)

    def test_the_text_of_an_authorisation_failure_is_escaped(self) -> None:
        handler = self.server.RequestHandlerClass
        with mock.patch.object(handler.dashboard, "finish_authorisation", side_effect=ProviderError("<b>non</b>")):
            page = self.request("GET", "/oauth/callback?state=x")[1]
        self.assertIn("&lt;b&gt;non", page)


class Actions(ServerTest):
    """A signed-in person."""

    def test_a_service_is_tested_saved_then_removed(self) -> None:
        self.claim()
        export = "Date;Libellé;Montant\n24/12/2026;Boulangerie;-3,20\n"
        draft = {"provider": "bank-csv", "settings": {"file": export, "balance": "100"}}
        self.assertIn("1 opérations", self.request("POST", "/api/test", draft)[1]["message"])
        ident = self.request("POST", "/api/connections/save", draft)[1]["id"]
        state = self.request("GET", "/api/state")[1]
        self.assertEqual(state["data"]["bank"]["accounts"][0]["balance"], 100)
        self.assertEqual(self.request("POST", "/api/connections/delete", {"id": ident})[0], 200)
        self.assertEqual(self.request("GET", "/api/state")[1]["connections"], [])

    def test_a_refusal_is_a_sentence(self) -> None:
        self.claim()
        status, body = self.request("POST", "/api/test", {"provider": "mail-imap"})
        self.assertEqual(status, 400)
        self.assertIn("il manque", body["error"])
        self.assertEqual(self.request("POST", "/api/test", {"provider": "gone"})[0], 400)


if __name__ == "__main__":
    unittest.main()
