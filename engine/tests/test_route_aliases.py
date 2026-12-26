#!/usr/bin/env python3
"""The HTTP routes are one contract between the server, the page and the other repositories.

A route renamed on one side only is a silent 404 in production. These tests pin the French names still
accepted, check that the page only calls routes the server serves, and keep as a constant the routes
other repositories call: those repositories are not available here or in CI.

python3 -I tests/test_route_aliases.py
"""

from __future__ import annotations

import datetime
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api_fakes

from api import read_routes, route_aliases, state, write
from api.addon_routes import addon_post_routes
from api.route_aliases import LEGACY_PREFIXES, LEGACY_ROUTES, english_path
from core.addons import gathered

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402
from parts import needs  # noqa: E402

SOURCES = api_fakes.REPO / "src" / "js"

# (method, route, caller) in the other repositories (grep of). Update a line with its caller.
EXTERNAL_CALLS: tuple[tuple[str, str, str], ...] = (
    ("GET", "/voiture", "homebridge-car index.js"),
    ("POST", "/voiture", "homebridge-car index.js"),
    ("POST", "/taches", "siri-assistants add-task"),
    ("GET", "/notes", "siri-assistants google-bridge.py"),
    ("GET", "/etat", "home-server server/app-code.sh"),
)

# Routes matched one by one in `handle_get` and in the static routes, outside the tables.
HAND_MATCHED_GET_ROUTES = ("/ticks", "/context", "/status", "/profil.jpg", "/brief-data.json")
HAND_MATCHED_GET_PREFIXES = ("/documents/",)

FETCHED_ROUTE = re.compile(
    r"(?:fetch|rkFetchJson|navTaskSend|notifPostJson|ctx\.post|\.post|url:|notifFetchState\(\w+,)\s*\(?\s*"
    r"'(/[a-z][a-z0-9/.-]*)"
)
FRENCH_LITERAL = re.compile(r"['\"`](/[a-z][a-z0-9/-]*)")


def accepted_posts() -> set[str]:
    """The POST routes of the program and of its modules."""
    return {*state.ALLOWED_POST_PATHS, *addon_post_routes()}


def served_routes() -> set[str]:
    """Every exact route the server answers, GET and POST together."""
    return {
        *read_routes._CLEAN_GET_ROUTES,
        *HAND_MATCHED_GET_ROUTES,
        *gathered("routes", "GET_ROUTES"),
        *accepted_posts(),
    }


def served_prefixes() -> tuple[str, ...]:
    """Every route followed by a name or an identifier."""
    return (
        *(prefix for prefix, _route in read_routes._PREFIX_GET_ROUTES),
        *HAND_MATCHED_GET_PREFIXES,
        *gathered("routes", "GET_PREFIXES"),
        "/music/",
    )


def is_served(route: str) -> bool:
    """Whether the server answers this English route."""
    return route in served_routes() or route.startswith(served_prefixes())


def page_sources() -> list[tuple[str, str]]:
    """Name and content of every JavaScript module of the page."""
    return [(path.name, path.read_text(encoding="utf-8")) for path in page_files("js")]


class TestTable(unittest.TestCase):
    """The table itself."""

    @needs("addons/admin")
    def test_every_old_name_leads_to_a_served_route(self) -> None:
        for old, new in LEGACY_ROUTES.items():
            self.assertTrue(is_served(new), f"{old} -> {new}")
        for old, new in LEGACY_PREFIXES.items():
            self.assertIn(new, served_prefixes(), old)

    def test_no_name_is_both_old_and_current(self) -> None:
        self.assertEqual(served_routes() & set(LEGACY_ROUTES), set())
        self.assertEqual(len(set(LEGACY_ROUTES.values())), len(LEGACY_ROUTES))

    def test_query_and_file_name_are_kept(self) -> None:
        self.assertEqual(english_path("/maison?frais=1"), ("/home?frais=1", "/maison"))
        self.assertEqual(english_path("/papiers/Sant%C3%A9/a.pdf?x"), ("/documents/Sant%C3%A9/a.pdf?x", "/papiers/"))
        self.assertEqual(english_path("/systeme/reconnexion/claude")[0], "/system/sign-in/claude")

    def test_current_and_unknown_paths_are_left_alone(self) -> None:
        for path in ("/", "/?x=/maison", "/car", "/maisonnette", "/voiture/inconnu", "/emprunt", "/tickets/12"):
            self.assertEqual(english_path(path), (path, None))


class TestDispatch(unittest.TestCase):
    """An old name reaches the same code as the new one, behind the same checks."""

    def setUp(self) -> None:
        route_aliases._SEEN_CALLS.clear()

    def test_get_answers_the_same_under_both_names(self) -> None:
        page = api_fakes.SANDBOX / "brief.html"
        for old in ("/etat", "/coches", "/deplacements", "/tv-souhaits"):
            answers = []
            for path in (old, LEGACY_ROUTES[old]):
                handler = api_fakes.FakeHandler(path)
                with self.assertLogs(route_aliases.logger) if path == old else self.assertNoLogs(route_aliases.logger):
                    read_routes.handle_get(handler, page)
                answers.append(handler.sent)
            self.assertEqual(answers[0][0], 200, old)
            self.assertEqual(answers[0], answers[1], old)

    def test_every_old_post_name_reaches_its_handler(self) -> None:
        headers = {"X-Dashboard": "1"}
        for old, new in LEGACY_ROUTES.items():
            if new not in write._POST_ROUTES:
                continue
            reached = mock.Mock()
            with mock.patch.dict(write._POST_ROUTES, {new: reached}), self.assertLogs(route_aliases.logger):
                write.handle_post(api_fakes.FakeHandler(old, {}, headers))
            reached.assert_called_once()

    def test_old_names_do_not_open_a_door(self) -> None:
        with self.assertNoLogs(route_aliases.logger):
            outsider = api_fakes.FakeHandler("/voiture", {}, {"X-Dashboard": "1"}, private=False)
            write.handle_post(outsider)
            reader = api_fakes.FakeHandler("/voiture", private=False)
            read_routes.handle_get(reader, api_fakes.SANDBOX / "brief.html")
        with self.assertLogs(route_aliases.logger):
            no_header = api_fakes.FakeHandler("/voiture", {})
            write.handle_post(no_header)
        self.assertEqual([outsider.code, reader.code, no_header.code], [403, 403, 403])

    def test_a_caller_is_logged_once_a_day(self) -> None:
        def call(caller: str) -> None:
            route_aliases.adopt_english_path(api_fakes.FakeHandler("/etat", headers={"User-Agent": caller}))

        with self.assertLogs(route_aliases.logger) as logs:
            call("curl")
            call("curl")
            call("line\nbreak")
            with mock.patch.object(route_aliases, "paris_today", return_value=datetime.date(2031, 1, 1)):
                call("curl")
        self.assertEqual(len(logs.output), 3)
        self.assertIn("legacy route /etat called by 'curl'", logs.output[0])
        self.assertNotIn("\n", logs.output[1])


class TestCallers(unittest.TestCase):
    """The page speaks English; the other repositories are still answered."""

    def test_the_page_only_calls_served_routes(self) -> None:
        calls = {(name, route) for name, text in page_sources() for route in FETCHED_ROUTE.findall(text)}
        self.assertGreater(len(calls), 40)
        unknown = {(name, r) for name, r in calls if not is_served(r)}
        self.assertEqual(unknown, set())

    def test_the_page_has_no_old_name_left(self) -> None:
        old = {
            (name, route)
            for name, text in page_sources()
            for route in FRENCH_LITERAL.findall(text)
            if english_path(route)[1]
        }
        self.assertEqual(old, set())

    def test_music_actions_of_the_page_exist(self) -> None:
        actions = {a for _name, text in page_sources() for a in re.findall(r"musicPostAction\('([a-z-]+)'", text)}
        self.assertEqual(actions, {"command", "add", "like", "dismiss", "genre"})
        for action in actions:
            self.assertIn("/music/" + action, state.ALLOWED_POST_PATHS)

    def test_other_repositories_are_answered(self) -> None:
        for method, route, caller in EXTERNAL_CALLS:
            current = english_path(route)[0]
            table = accepted_posts() if method == "POST" else served_routes()
            self.assertIn(current, table, f"{caller} calls {method} {route}")


if __name__ == "__main__":
    unittest.main()
