"""The program of the page, run by the kit: kept apart from the machine, reached only by the person."""

import fcntl
import http.client
import json
import os
import socket
import stat
import subprocess
import sys
import tarfile
import threading
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

from kit.auth import Auth
from kit.contract import ProviderError
from kit.dashboard import Dashboard, Install
from kit.engine import GATE_HEADER, LOCK, PROGRAM, Engine, is_installed
from kit.moving import Former, Packed, move_in, pack
from kit.server import SETTINGS, build_server
from tests.support import KitTest

PASSWORD = "a long password"
WAIT_SECONDS = 10
# A program as small as can be: it answers what it was asked, and its first page is a file.
SERVER = """
import http.server, json, os
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        sent = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        told = {"path": self.path, "headers": dict(self.headers), "body": sent}
        body = json.dumps(told).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Inside", "1")
        self.end_headers()
        self.wfile.write(body)
    do_POST = do_GET
    def log_message(self, *_): pass
http.server.HTTPServer((os.environ["DASHBOARD_HOST"], int(os.environ["DASHBOARD_PORT"])), Handler).serve_forever()
"""
BUILD = """
import os, pathlib
page = pathlib.Path(os.environ["DASHBOARD_DATA"]) / "output" / "brief.html"
page.parent.mkdir(exist_ok=True)
page.write_text("page")
"""


class EngineTest(KitTest):
    """A small program in place of `engine/`."""

    def setUp(self) -> None:
        super().setUp()
        self.program = self.folder / "program"
        example = self.program / "config" / "example"
        example.mkdir(parents=True)
        (example / "routine-config.json").write_text('{"neutral": true}')
        for name, text in {"server.py": SERVER, "build_site.py": BUILD, "write_brief.py": "", "refresh.py": ""}.items():
            (self.program / name).write_text(text)
        self.engine = Engine(self.folder / "engine", f"{SETTINGS}/", self.program)

    def start(self) -> None:
        """Run the program as `start.py` does, until its page is there and it answers."""
        stop = threading.Event()
        running = threading.Thread(target=self.engine.run, args=(stop, lambda: True), daemon=True)
        running.start()
        self.addCleanup(running.join)
        self.addCleanup(stop.set)
        end = time.monotonic() + WAIT_SECONDS
        while time.monotonic() < end:
            try:
                socket.create_connection(("127.0.0.1", self.engine.port), timeout=1).close()
            except OSError:
                time.sleep(0.02)
                continue
            if self.engine.has_page:
                return
        self.fail("the program did not start")


class Environment(EngineTest):
    """What the program knows of the machine, and what may be chosen."""

    def test_nothing_of_the_machine_reaches_it(self) -> None:
        with mock.patch.dict(os.environ, {"TICKETS_ROOT": "/var/lib/tickets", "DASHBOARD_RECAP": "/elsewhere"}):
            told = self.engine.environment()
        self.assertNotIn("DASHBOARD_RECAP", told)
        for name in ("HOME", "TICKETS_ROOT", "HOME_SERVER_SERVICES", "DASHBOARD_DATA", "DASHBOARD_CONFIG"):
            self.assertTrue(told[name].startswith(str(self.folder)), name)

    def test_the_settings_choose_places_never_the_door(self) -> None:
        self.engine.prepare()
        chosen = {"TICKETS_ROOT": "/srv/tickets", "DASHBOARD_HOST": "0.0.0.0", "DASHBOARD_GATE_KEY": "", "PATH": "/x"}
        (self.engine.config / "environment.json").write_text(json.dumps(chosen))
        told = self.engine.environment()
        self.assertEqual(told["TICKETS_ROOT"], "/srv/tickets")
        self.assertEqual((told["DASHBOARD_HOST"], told["DASHBOARD_GATE_KEY"]), ("127.0.0.1", self.engine.key))
        self.assertNotEqual(told["PATH"], "/x")

    def test_a_module_is_named_by_the_installation_never_by_the_settings(self) -> None:
        # a module is code, and settings may come from a file somebody else made
        self.engine.prepare()
        (self.engine.config / "environment.json").write_text(json.dumps({"DASHBOARD_ADDONS": "/elsewhere"}))
        self.assertEqual(self.engine.environment()["DASHBOARD_ADDONS"], "")
        told = Engine(self.folder / "engine", "", self.program, addons="/opt/modules").environment()
        self.assertEqual(told["DASHBOARD_ADDONS"], "/opt/modules")

    def test_the_program_takes_a_module_beside_it(self) -> None:
        """The real one: its page carries the scripts of the module, and its server answers the addresses it brings."""
        module = self.folder / "addons" / "garden"
        (module / "js").mkdir(parents=True)
        (module / "js" / "50-garden.js").write_text("rkAddScreens({ ids: ['garden'] });")
        (module / "routes.py").write_text("GET_ROUTES = {'/garden': print}")
        asked = (
            "from api.addon_routes import addon_get_route; from build.assemble import assemble_template;"
            "assert addon_get_route('/garden') and \"ids: ['garden']\" in assemble_template()"
        )
        told = Engine(self.folder / "engine", "", addons=str(module.parent)).environment()
        done = subprocess.run([sys.executable, "-c", asked], cwd=PROGRAM, env=told, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_damaged_choices_are_said_and_left_out(self) -> None:
        self.engine.prepare()
        (self.engine.config / "environment.json").write_text("{")
        with self.assertLogs("kit.engine", "WARNING"):
            self.assertIn("TICKETS_ROOT", self.engine.environment())

    def test_the_settings_of_the_person_are_never_replaced(self) -> None:
        self.engine.prepare()
        settings = self.engine.config / "routine-config.json"
        self.assertEqual(json.loads(settings.read_text()), {"neutral": True})
        settings.write_text('{"mine": true}')
        self.engine.prepare()
        self.assertEqual(json.loads(settings.read_text()), {"mine": True})
        self.assertEqual(stat.S_IMODE(self.engine.data.stat().st_mode), 0o700)

    def test_the_program_may_be_elsewhere_on_the_machine(self) -> None:
        asked = [sys.executable, "-c", "from kit.engine import PROGRAM, is_installed; print(PROGRAM, is_installed())"]
        told = {**os.environ, "KIT_PROGRAM": str(self.program)}
        answer = subprocess.run(
            asked, cwd=Path(__file__).parent.parent, env=told, capture_output=True, text=True, check=True
        )
        self.assertEqual(answer.stdout.split(), [str(self.program), "True"])

    def test_its_page_asks_for_the_manifest_with_the_session(self) -> None:
        # a browser leaves the cookie out of this request unless told, and the kit then refuses it
        page = (Path(__file__).parent.parent / "engine" / "templates" / "brief-template.html").read_text("utf-8")
        self.assertRegex(page, r'<link rel="manifest"[^>]* crossorigin="use-credentials">')

    def test_without_the_program_the_kit_shows_its_own_page(self) -> None:
        self.assertTrue(is_installed(self.program))
        self.assertFalse(is_installed(self.folder / "nothing"))


class Told(EngineTest):
    """What the kit knows reaches the program without waiting for its next pass."""

    def setUp(self) -> None:
        super().setUp()
        self.giving = mock.Mock(zone="Europe/Paris", **{"introduce.return_value": False, "refresh.return_value": set()})
        self.engine.giving = self.giving
        self.engine.prepare()

    def ran(self, *changed: str) -> list[str]:
        """The scripts that run after some capabilities answered."""
        self.giving.refresh.return_value = set(changed)
        with mock.patch.object(self.engine, "_run") as run:
            self.engine._follow(threading.Event())
        return [call.args[0] for call in run.call_args_list]

    def test_the_program_lives_in_the_time_zone_of_the_person(self) -> None:
        told = self.engine.environment()
        self.assertEqual((told["TZ"], told["DASHBOARD_TIMEZONE"]), ("Europe/Paris", "Europe/Paris"))
        self.assertEqual(told["DASHBOARD_GIVEN"], str(self.engine.given))

    def test_what_changed_is_read_once_then_the_page_is_built_again(self) -> None:
        self.assertEqual(self.ran("mail", "bank"), ["collectors/gmail.py"])
        page = self.engine.data / "output" / "brief.html"
        page.parent.mkdir()
        page.write_text("page")
        self.assertEqual(self.ran("mail", "bank"), ["collectors/gmail.py", "write_brief.py", "build_site.py"])
        self.assertEqual(self.ran(), [])

    def test_what_came_during_another_pass_waits_for_its_end(self) -> None:
        """The person asked for one from the page: two passes would write the same files."""
        lock = self.engine.data / LOCK
        lock.parent.mkdir(parents=True)
        with lock.open("w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            self.assertEqual(self.ran("mail"), [])
        self.assertEqual(self.ran("news"), ["collectors/gmail.py", "collectors/web.py"])
        self.assertEqual(self.ran(), [])

    def test_the_server_starts_again_only_for_what_it_reads_once(self) -> None:
        started = [mock.Mock(**{"poll.return_value": None}) for _ in range(3)]
        with (
            mock.patch.object(self.engine, "_open", side_effect=started) as opened,
            mock.patch("kit.engine._end", side_effect=lambda process: process.poll.configure_mock(return_value=0)),
        ):
            self.engine._serve()
            self.engine._serve()
            self.assertEqual(opened.call_count, 1)
            self.giving.zone = "America/Montreal"
            self.engine._serve()
            self.assertEqual(opened.call_count, 2)
            self.giving.introduce.side_effect = [True, False]
            self.engine._serve()
            self.engine._serve()
            self.assertEqual(opened.call_count, 3)


class Relay(EngineTest):
    """The program behind the password."""

    def setUp(self) -> None:
        super().setUp()
        self.auth = Auth(self.store)
        dashboard = Dashboard(self.store, Install("native", 8787))
        self.server = build_server(dashboard, self.auth, ("127.0.0.1", 0), engine=self.engine)
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        for ending in (thread.join, self.server.server_close, self.server.shutdown):
            self.addCleanup(ending)

    def ask(self, method: str, path: str, body: str = "", **headers: str) -> tuple[int, http.client.HTTPMessage, str]:
        """One request; the names of the headers are written with underscores."""
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=WAIT_SECONDS)
        self.addCleanup(connection.close)
        connection.request(method, path, body, {name.replace("_", "-"): value for name, value in headers.items()})
        answer = connection.getresponse()
        return answer.status, answer.headers, answer.read().decode()

    def session(self) -> str:
        """The cookie of a person who chose their password."""
        assert self.auth.setup_code
        return f"dashboard_kit_session={self.auth.claim(self.auth.setup_code, PASSWORD, '127.0.0.1')}"

    def test_a_stranger_meets_the_password_and_nothing_else(self) -> None:
        self.start()
        status, headers, _ = self.ask("GET", "/")
        self.assertEqual((status, headers["Location"]), (302, f"{SETTINGS}/"))
        self.assertEqual(self.ask("GET", "/brief-data.json")[0], 401)
        self.assertEqual(self.ask("POST", "/tick", "{}", X_Dashboard="1")[0], 401)
        status, _, page = self.ask("GET", f"{SETTINGS}/")
        self.assertEqual(status, 200)
        self.assertIn("/boot.js", page)

    def test_the_person_reaches_the_program_without_giving_it_their_session(self) -> None:
        self.start()
        cookie = self.session()
        _, headers, text = self.ask("GET", "/music/list?id=3", Cookie=cookie, Accept="*/*")
        told: dict[str, Any] = json.loads(text)
        self.assertEqual(told["path"], "/music/list?id=3")
        self.assertEqual(told["headers"][GATE_HEADER], self.engine.key)
        self.assertNotIn("Cookie", told["headers"])
        self.assertNotIn("X-Inside", headers)
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])

    def test_only_the_page_itself_changes_something(self) -> None:
        self.start()
        cookie, here = self.session(), f"http://127.0.0.1:{self.server.server_address[1]}"
        status, _, text = self.ask("POST", "/tick", '{"a": 1}', Cookie=cookie, Origin=here, X_Dashboard="1")
        self.assertEqual(status, 200)
        told = json.loads(text)
        self.assertEqual((told["body"], told["headers"]["X-Dashboard"]), ('{"a": 1}', "1"))
        self.assertNotIn("Origin", told["headers"])
        self.assertEqual(self.ask("POST", "/tick", "{}", Cookie=cookie, Origin="https://elsewhere.example")[0], 403)

    def test_the_screens_of_the_kit_keep_their_addresses(self) -> None:
        cookie = self.session()
        status, _, text = self.ask("GET", f"{SETTINGS}/brief-data.json", Cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual([theme["id"] for theme in json.loads(text)["briefs"][0]["themes"]][0], "services")
        self.assertEqual(self.ask("GET", "/api/session", Cookie=cookie)[2], '{"state": "open"}')

    def test_the_first_page_is_awaited(self) -> None:
        status, _, text = self.ask("GET", "/", Cookie=self.session())
        self.assertEqual(status, 200)
        self.assertIn('http-equiv="refresh"', text)


class Moving(EngineTest):
    """A dashboard that ran by itself comes in with what is its owner's."""

    def setUp(self) -> None:
        super().setUp()
        self.former = self.folder / "former"
        for name, text in {
            "data/stores/agenda.json": "{}",
            "data/stores/.half.json.x.tmp": "",
            "data/output/brief.html": "old page",
            "data/output/brief-data.json": '{"briefs": []}',
            "config/routine-config.json": '{"mine": true}',
            "config/example/routine-config.json": "{}",
            "assets/me.jpg": "photo",
            "account/.config/dashboard/secrets/bank.json": "secret",
            "account/other.txt": "not ours",
        }.items():
            path = self.former / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    def bring(self) -> dict[str, int]:
        """Move it in, as `configure.py bring` does."""
        former = Former.of(self.former, home=self.former / "account")
        return move_in(former, self.folder / "engine", datetime(2026, 12, 24, 22, 0))

    def test_what_is_the_owners_comes_and_the_rest_stays(self) -> None:
        self.assertEqual(self.bring(), {"data": 2, "config": 2, "home": 1})
        engine = self.folder / "engine"
        found = sorted(str(path.relative_to(engine)) for path in engine.rglob("*.*") if path.is_file())
        kept = [name for name in found if name.startswith(("data", "home")) or "assets" in name]
        places = [
            "config/assets/me.jpg",
            "data/output/brief-data.json",
            "data/stores/agenda.json",
            "home/.config/dashboard/secrets/bank.json",
        ]
        self.assertEqual(kept, places)
        self.assertEqual(json.loads((engine / "config" / "routine-config.json").read_text()), {"mine": True})
        self.assertEqual(stat.S_IMODE((engine / places[2]).stat().st_mode), 0o600)

    def test_what_the_kit_had_is_set_aside(self) -> None:
        self.engine.prepare()
        (self.engine.data / "mine.json").write_text("{}")
        self.bring()
        self.assertTrue((self.folder / "engine.20261224-220000" / "data" / "mine.json").is_file())

    def test_a_rehearsal_leaves_the_secrets(self) -> None:
        former = replace(Former.of(self.former, home=self.former / "account"), home=None)
        self.assertEqual(
            move_in(former, self.folder / "engine", datetime(2026, 12, 24, 22, 0)), {"data": 2, "config": 2}
        )

    def test_the_day_that_was_moved_in_is_not_written_again(self) -> None:
        for name, scripts in (("agenda.json", ["write_brief.py", "build_site.py"]), ("jour.json", ["build_site.py"])):
            with self.subTest(name), mock.patch.object(self.engine, "_run") as run:
                self.engine.prepare()
                (self.engine.data / "stores").mkdir(exist_ok=True)
                (self.engine.data / "stores" / name).write_text("{}")
                stop = mock.Mock(**{"is_set.side_effect": [False, True]})
                with mock.patch.object(self.engine, "_serve"):
                    self.engine.run(stop, lambda: True)
                self.assertEqual([call.args[0] for call in run.call_args_list], scripts)

    def test_another_folder_is_refused(self) -> None:
        with self.assertRaises(ProviderError):
            Former.of(Path(self.folder))

    def tree(self) -> dict[str, tuple[bytes, int]]:
        """What is in the folder of the engine, with the age of each file the former dashboard gave."""
        engine = self.folder / "engine"
        paths = [path for path in engine.rglob("*") if path.is_file() and path.name != "journal.log"]
        return {str(path.relative_to(engine)): (path.read_bytes(), path.stat().st_mtime_ns) for path in paths}

    def test_one_file_gives_the_same_dashboard_as_its_folder(self) -> None:
        os.utime(self.former / "data/stores/agenda.json", ns=(1_700_000_000_123_456_789,) * 2)
        self.bring()
        from_folder = self.tree()
        path = self.folder / "mine.tar.gz"
        pack(Former.of(self.former, home=self.former / "account"), path)
        move_in(Packed(path), self.folder / "engine", datetime(2026, 12, 24, 23, 0))
        from_file = self.tree()
        self.assertEqual({name: item[0] for name, item in from_file.items()}, {k: v[0] for k, v in from_folder.items()})
        store = "data/stores/agenda.json"
        self.assertAlmostEqual(from_file[store][1], from_folder[store][1], delta=1_000_000)

    def refused_file(self, *members: tarfile.TarInfo) -> None:
        """A file with these entries is refused, and what the kit had stays with nothing beside it."""
        path = self.folder / "strange.tar.gz"
        with tarfile.open(path, "w:gz") as archive:
            for member in members:
                archive.addfile(member)
        with self.assertRaises(ProviderError):
            move_in(Packed(path), self.folder / "engine", datetime(2026, 12, 24, 22, 0))
        self.assertTrue((self.folder / "engine" / "config" / "kept.json").is_file())
        self.assertFalse((self.folder / "engine.arriving").exists())

    def test_a_file_only_fills_the_places_of_a_dashboard(self) -> None:
        self.engine.prepare()
        (self.engine.config / "kept.json").write_text("{}")
        for name in ("../out.json", "/tmp/out.json", "config/../../out.json", "data/output/a.html", "home/.ssh/id"):
            with self.subTest(name):
                self.refused_file(tarfile.TarInfo(name))
        link = tarfile.TarInfo("config/link.json")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        self.refused_file(link)
        self.refused_file(tarfile.TarInfo("config/owner.json"))  # neither data nor settings

    def test_a_damaged_file_changes_nothing(self) -> None:
        path = self.folder / "mine.tar.gz"
        pack(Former.of(self.former, home=self.former / "account"), path)
        path.write_bytes(path.read_bytes()[:-60])
        with self.assertRaises(ProviderError):
            move_in(Packed(path), self.folder / "engine", datetime(2026, 12, 24, 22, 0))
        self.assertFalse((self.folder / "engine").exists())
