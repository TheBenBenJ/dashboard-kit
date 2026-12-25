"""The web server as a browser meets it: the setup code, the password, and what a stranger is refused."""

import base64
import contextlib
import gzip
import http.client
import io
import json
import re
import socket
import struct
import threading
import unittest
from datetime import datetime, timedelta
from typing import Any
from unittest import mock
from urllib.parse import quote

from kit.auth import FAILURES_ALLOWED, Auth
from kit.contract import ProviderError
from kit.dashboard import Dashboard, Install
from kit.page.assembly import page_style
from kit.server import COOKIE, GUARD_HEADER, KEPT, NOT_KEPT, build_server
from tests.support import ZONE, KitTest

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


class Files(ServerTest):
    """A file opened from the page: only one that was listed, only for the person."""

    def setUp(self) -> None:
        super().setUp()
        for name, text in (("Mot é.txt", "Bonjour"), ("Page.html", "<script>1</script>"), (".secret", "no")):
            (self.folder / "papers").mkdir(exist_ok=True)
            (self.folder / "papers" / name).write_text(text, encoding="utf-8")
        self.claim()
        settings = {"service": "folder", "path": str(self.folder / "papers")}
        self.ident = self.request("POST", "/api/connections/save", {"provider": "files-folder", "settings": settings})[
            1
        ]["id"]

    def open(self, name: str) -> int:
        """The status of a file of the folder."""
        status, self.text = self.request("GET", f"/files/{self.ident}/{quote(name)}")
        return status

    def test_what_a_browser_shows_is_shown_and_the_rest_is_saved(self) -> None:
        self.assertEqual((self.open("Mot é.txt"), self.text), (200, "Bonjour"))
        self.assertEqual(self.answered["Content-Type"], "text/plain; charset=utf-8")
        self.assertEqual(self.answered["Content-Disposition"], "inline; filename*=UTF-8''Mot%20%C3%A9.txt")
        self.assertEqual(self.answered["Content-Length"], "7")
        self.assertEqual((self.open("Page.html"), self.answered["Content-Type"]), (200, "application/octet-stream"))
        self.assertTrue(self.answered["Content-Disposition"].startswith("attachment;"))

    def test_nothing_else_is_given(self) -> None:
        for name in (".secret", "absent.txt", "../config.json", "Mot é.txt/.."):
            with self.subTest(name=name):
                self.assertEqual(self.open(name), 404)
                self.assertIn("<p>Ce fichier n&#x27;est plus dans la liste de ton Dashboard.</p>", self.text)
        self.ident = "unknown"
        self.assertEqual(self.open("Mot é.txt"), 404)

    def test_a_stranger_is_refused(self) -> None:
        self.cookie = ""
        self.assertEqual(self.open("Mot é.txt"), 401)
        self.assertNotIn("Bonjour", self.text)

    def test_an_imported_document_is_opened_like_a_file(self) -> None:
        paper = {"name": "relevé.html", "content": base64.b64encode(b"<script>1</script>").decode()}
        record = {"kind": "account", "values": {"name": "Livret A", "value": 5}}
        body = {"capability": "wealth", "records": [record], "paper": paper}
        status, answer = self.request("POST", "/api/records/accept", body)
        self.assertEqual(status, 200)
        found = next(
            item for item in self.request("GET", "/api/state")[1]["connections"] if item["id"] == answer["list"]
        )
        path = f"/papers/{answer['list']}/{found['papers'][0]['id']}"
        self.assertEqual(self.request("GET", path)[0], 200)
        self.assertEqual(self.answered["Content-Type"], "application/octet-stream")
        self.assertIn("relev%C3%A9.html", self.answered["Content-Disposition"])
        self.assertEqual(self.request("GET", f"{path}/../../config.json")[0], 404)
        self.cookie = ""
        self.assertEqual(self.request("GET", path)[0], 401)

    def test_a_long_answer_is_packed_when_the_browser_knows_how(self) -> None:
        plain = self.request("GET", "/api/state")[1]
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=5)
        self.addCleanup(connection.close)
        connection.request("GET", "/api/state", headers={"Cookie": self.cookie, "Accept-Encoding": "gzip"})
        answer = connection.getresponse()
        packed = answer.read()
        self.assertEqual(answer.headers["Content-Encoding"], "gzip")
        self.assertLess(len(packed), 60_000)
        self.assertEqual(json.loads(gzip.decompress(packed))["providers"], plain["providers"])


class Notes(ServerTest):
    """The notes, their gestures, and one asked for by a touch."""

    def setUp(self) -> None:
        super().setUp()
        self.claim()
        self.request("POST", "/api/connections/save", {"provider": "notes-page", "settings": {}})
        self.request("POST", "/notes", {"action": "save", "note": {"title": "Portail", "text": "digicode 4821"}})

    def test_a_note_is_written_listed_and_opened(self) -> None:
        (note,) = self.request("GET", "/notes")[1]["notes"]
        self.assertEqual((note["titre"], note["texte"], note["sensible"]), ("Portail", "", True))
        self.assertNotIn("saisie", note)
        status, whole = self.request("GET", f"/notes/{quote(note['id'])}")
        self.assertEqual((status, whole["texte"], whole["saisie"]), (200, "digicode 4821", "digicode 4821"))
        self.assertEqual(self.request("GET", "/notes/unknown.1")[0], 400)

    def test_a_stranger_reads_nothing(self) -> None:
        (note,) = self.request("GET", "/notes")[1]["notes"]
        self.cookie = ""
        for path in ("/notes", f"/notes/{note['id']}"):
            with self.subTest(path=path):
                status, answer = self.request("GET", path)
                self.assertEqual(status, 401)
                self.assertNotIn("Portail", json.dumps(answer))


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
            "/api/chores/try",
            "/api/chores/save",
            "/api/chores/delete",
            "/api/connections/mute",
            "/api/records/read",
            "/api/records/accept",
            "/api/records/change",
        ]
        actions += ["/ticks", "/tick", "/tasks", "/refresh", "/budget-envelope", "/treatments", "/notes"]
        actions += ["/expense-visibility", "/expense-deferral", "/expense-category"]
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
        with mock.patch("kit.server.MAX_BODY_BYTES", 5):
            self.assertEqual(self.request("POST", "/api/preferences", {"name": "Alice"})[0], 413)

    def test_the_text_of_an_authorisation_failure_is_escaped(self) -> None:
        handler = self.server.RequestHandlerClass
        with mock.patch.object(handler.dashboard, "finish_authorisation", side_effect=ProviderError("<b>non</b>")):
            page = self.request("GET", "/oauth/callback?state=x")[1]
        self.assertIn("&lt;b&gt;non", page)


class LeftPage(ServerTest):
    """A browser that closes the connection while the answer is made."""

    def test_nobody_to_answer_is_not_an_error(self) -> None:
        self.claim()
        gone, answered = threading.Event(), threading.Event()

        def state() -> dict[str, Any]:
            gone.wait(5)
            answered.set()
            return {}

        said = io.StringIO()
        with mock.patch.object(Dashboard, "state", lambda _: state()), contextlib.redirect_stderr(said):
            client = socket.create_connection(self.server.server_address)
            client.sendall(f"GET /api/state HTTP/1.1\r\nHost: x\r\nCookie: {self.cookie}\r\n\r\n".encode())
            client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))  # closes with a reset
            client.close()
            gone.set()
            self.assertTrue(answered.wait(5))
            for thread in [item for item in threading.enumerate() if "process_request" in item.name]:
                thread.join(5)
        self.assertEqual(said.getvalue(), "")


class Actions(ServerTest):
    """A signed-in person."""

    def test_a_service_is_tested_saved_then_removed(self) -> None:
        self.claim()
        export = "Date;Libellé;Montant\n24/12/2026;Boulangerie;-3,20\n"
        draft = {"provider": "bank-csv", "settings": {"file": export, "balance": "100"}}
        self.assertIn("1\u00a0opération", self.request("POST", "/api/test", draft)[1]["message"])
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


class FromAPhone(ServerTest):
    """What a phone sends by itself: it has no session, only the address the person gave it."""

    steps = {"data": {"metrics": [{"name": "step_count", "units": "count", "data": []}]}}

    def setUp(self) -> None:
        super().setUp()
        self.claim()
        now = datetime.now(ZONE)
        self.steps["data"]["metrics"][0]["data"] = [{"date": f"{now:%Y-%m-%d %H:%M:%S %z}", "qty": 1234}]
        self.inbox = f"/{self.request('GET', '/api/state')[1]['inbox']}"

    def send(self, path: str, body: Any = None) -> tuple[int, Any]:
        """Send as an application of the phone does, with no cookie and no header of the page."""
        cookie, self.cookie = self.cookie, ""
        try:
            return self.request("POST", path, body or self.steps, {"Content-Type": "application/json"})
        finally:
            self.cookie = cookie

    def plug(self) -> str:
        ident: str = self.request("POST", "/api/connections/save", {"provider": "health-phone"})[1]["id"]
        return ident

    def test_what_it_sends_is_shown_at_once_and_erased_with_the_service(self) -> None:
        ident = self.plug()
        self.assertEqual(self.send(f"{self.inbox}health-phone")[0], 200)
        self.assertEqual(self.request("GET", "/api/state")[1]["data"]["health"]["days"][0]["steps"], 1234)
        self.assertTrue((self.folder / "received" / f"{ident}.json").exists())
        self.request("POST", "/api/connections/delete", {"id": ident})
        self.assertFalse((self.folder / "received" / f"{ident}.json").exists())

    def test_the_line_of_the_service_tells_the_last_sending(self) -> None:
        """It is never read by the clock: it would say « up to date » while the phone sends nothing."""
        ident = self.plug()
        dashboard = self.server.RequestHandlerClass.dashboard

        def told() -> str:
            self.request("POST", "/api/refresh", {})
            found: str = self.request("GET", "/api/state")[1]["connections"][0]["collected"]
            return found

        self.assertEqual(told(), "")
        self.send(f"{self.inbox}health-phone", {"test": True, "steps": []})
        self.assertEqual(told(), "")
        self.send(f"{self.inbox}health-phone")
        self.assertEqual(told(), dashboard.connections.received_at(ident))
        later = datetime.now(ZONE) + timedelta(days=2)
        self.assertEqual(dashboard.collector.due(later), [])
        (self.folder / "cache" / f"{ident}.json").unlink()  # what was sent is still there: it is read again
        self.assertEqual([item.id for item in dashboard.collector.due(later)], [ident])

    def test_without_the_key_nothing_is_read(self) -> None:
        self.plug()
        for path in ("/in/health-phone", "/in//health-phone", "/in/wrong/health-phone", "/in/", self.inbox):
            with self.subTest(path=path):
                self.assertEqual(self.send(path)[0], 403)
        self.assertEqual(list((self.folder / "received").glob("*")), [])

    def test_a_medicine_written_in_the_page(self) -> None:
        self.request("POST", "/api/connections/save", {"provider": "treatment-list", "settings": {}})
        status, body = self.request("POST", "/treatments", {"action": "save", "medicine": {"name": "Vitamine C"}})
        self.assertEqual((status, body), (200, {"ok": True}))
        status, body = self.request("POST", "/treatments", {"action": "save", "medicine": {"name": ""}})
        self.assertEqual(status, 400)
        self.assertIn("nom", body["error"])

    def test_only_a_plugged_service_that_receives_takes_it(self) -> None:
        self.request("POST", "/api/connections/save", {"provider": "notify-ntfy", "settings": {"topic": "x"}})
        for provider in ("health-phone", "notify-ntfy", "unknown"):
            with self.subTest(provider=provider):
                status, body = self.send(f"{self.inbox}{provider}")
                self.assertEqual(status, 400)
                self.assertIn("pas branché", body["error"])

    def test_the_key_opens_nothing_else_and_stays_the_same(self) -> None:
        self.assertEqual(self.request("GET", "/api/state", None, {"Cookie": ""})[1]["inbox"], self.inbox[1:])
        self.assertEqual(self.request("GET", f"{self.inbox}health-phone")[0], 404)
        self.assertEqual((self.folder / "secrets" / "inbox.json").stat().st_mode & 0o777, 0o600)

    def test_what_is_damaged_is_said_and_keeps_what_was_there(self) -> None:
        self.plug()
        self.send(f"{self.inbox}health-phone")
        status, body = self.send(f"{self.inbox}health-phone", {"steps": "beaucoup"})
        self.assertEqual((status, "réglages de l'app" in body["error"]), (400, True))
        self.assertEqual(self.request("GET", "/api/state")[1]["data"]["health"]["days"][0]["steps"], 1234)


class ThePage(ServerTest):
    """The addresses the exported page asks."""

    def setUp(self) -> None:
        super().setUp()
        self.refused = [self.request("GET", path)[0] for path in ("/brief-data.json", "/status", "/ticks")]
        self.claim()

    def theme(self, ident: str) -> dict[str, Any]:
        day = self.request("GET", "/brief-data.json")[1]["briefs"][0]
        found: dict[str, Any] = next(theme for theme in day["themes"] if theme["id"] == ident)
        return found

    def test_its_data_needs_a_session(self) -> None:
        self.assertEqual(self.refused, [401, 401, 401])

    def test_what_is_added_changes_the_version_the_page_watches(self) -> None:
        before = self.request("GET", "/status")[1]
        added = self.request("POST", "/tasks", {"action": "ajouter", "libelle": "Pain"})[1]["tache"]
        self.assertEqual(added["libelle"], "Pain")
        after = self.request("GET", "/status")[1]
        self.assertNotEqual(before["version"], after["version"])
        self.assertEqual(before["gabarit"], after["gabarit"])
        self.assertEqual(self.request("POST", "/tasks", {"action": "ajouter"})[0], 400)

    def test_an_expense_sorted_by_its_shop_sorts_the_next_ones(self) -> None:
        today = datetime.now(ZONE).date()
        lines = "".join(f"{today:%d/%m/%Y};CB LIBRAIRIE {day}/01;-{day},00\n" for day in (10, 11))
        draft = {"provider": "bank-csv", "settings": {"file": f"Date;Libellé;Montant\n{lines}"}}
        self.request("POST", "/api/connections/save", draft)
        month = self.theme("budget")["blocs"][1]["mois"][-1]
        first = month["ops"][0]
        sent = {"id": first["id"], "categorie": "Livres", "marchand": True}
        self.assertEqual(self.request("POST", "/expense-category", sent)[0], 200)
        month = self.theme("budget")["blocs"][1]["mois"][-1]
        self.assertEqual([item["cat"] for item in month["ops"]], ["Livres", "Livres"])

    def test_a_service_turned_off_leaves_the_page(self) -> None:
        draft = {
            "provider": "bank-csv",
            "settings": {"file": "Date;Libellé;Montant\n24/12/2026;A;-1\n", "balance": "9"},
        }
        ident = self.request("POST", "/api/connections/save", draft)[1]["id"]
        self.assertEqual(self.theme("budget")["blocs"][-1]["type"], "deux")
        for muted, kind in ((True, "ecran"), (False, "deux")):
            with self.subTest(muted=muted):
                self.request("POST", "/api/connections/mute", {"id": ident, "muted": muted})
                self.assertEqual(self.theme("budget")["blocs"][-1]["type"], kind)

    def test_its_files_are_kept_by_the_browser_and_its_opening_is_not(self) -> None:
        opening = self.request("GET", "/")[1]
        self.assertNotIn("{{VERSION}}", opening)
        self.assertEqual(self.answered["Cache-Control"], NOT_KEPT)
        for path in ("/page.js", "/page.css"):
            with self.subTest(path=path):
                self.assertEqual(self.request("GET", f"{path}?v=1")[0], 200)
                self.assertEqual(self.answered["Cache-Control"], KEPT)

    def test_its_styles_ask_for_nothing_the_browser_refuses(self) -> None:
        style = page_style()
        self.assertIn("url('/fonts/geist-latin.woff2')", style)
        self.assertEqual(re.findall(r"data:font|__[A-Z_]+__", style), [])


if __name__ == "__main__":
    unittest.main()
