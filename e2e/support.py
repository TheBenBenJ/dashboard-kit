"""One dashboard, one browser: what the browser tests share.

The server runs in this process, on a free port and with a throwaway data folder; the services are those of
`stand_ins.py`. Every test also fails on what a person would not see: an error of the page, or a refused request.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

from e2e.stand_ins import PIXEL, Internet, MailServer
from kit.auth import Auth
from kit.collector import Collector
from kit.dashboard import Dashboard, Install
from kit.engine import Engine
from kit.server import build_server
from kit.store import Store

try:
    from playwright.sync_api import Browser, Dialog, Locator, Page, Playwright, Response, Route, expect, sync_playwright
except ImportError as error:
    raise unittest.SkipTest("Playwright is not installed") from error

WIDE, PHONE = {"width": 1440, "height": 900}, {"width": 390, "height": 844}
WAIT_MS = int(os.environ.get("KIT_E2E_WAIT_MS", "10000"))
STEP_SECONDS = 0.05  # between two looks of the collector at what is due
SECRET = "un mot de passe"
CONSENT_PAGES = (
    "https://accounts.google.com/**",
    "https://accounts.spotify.com/authorize**",
    "https://www.strava.com/oauth/authorize**",
    "https://www.dropbox.com/oauth2/authorize**",
)

expect.set_options(timeout=WAIT_MS)


def typeset(text: str) -> str:
    """A text as the page writes it."""
    return text.replace("'", "\u2019")


def _granted(route: Route) -> None:
    """The consent page of a service, accepted at once: it comes back to the dashboard."""
    asked = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(route.request.url).query))
    back = urllib.parse.urlencode({"code": "accepted", "state": asked["state"]})
    route.fulfill(status=302, headers={"Location": f"{asked['redirect_uri']}?{back}"})


class BrowserTest(unittest.TestCase):
    """A test with its own dashboard, opened in a page of its own."""

    size = WIDE
    host = "localhost"  # the name the browser knows this machine by
    engine: Engine | None = None  # the program that shows the day, when there is one
    playwright: Playwright
    browser: Browser

    @classmethod
    def setUpClass(cls) -> None:
        """One browser for the tests of a class: starting it is what takes time."""
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        names = f"--host-resolver-rules=MAP {cls.host} 127.0.0.1"
        cls.browser = cls.playwright.chromium.launch(args=[names])
        cls.addClassCleanup(cls.browser.close)

    def setUp(self) -> None:
        """Start an empty dashboard and open a page that is not signed in."""
        self.folder = Path(tempfile.mkdtemp(prefix="kit-e2e-"))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.programs = self.folder / "programs"
        self.programs.mkdir()
        self.home_folder = self.folder / "home"  # « ~ » for the dashboard
        self.home_folder.mkdir()
        self._cut_the_machine_off()
        self._serve()
        self._open_page()

    def _cut_the_machine_off(self) -> None:
        """No real service, no real mailbox, no program of this machine."""
        self.internet = Internet()
        for patch in (
            mock.patch("kit.http._OPENER", self.internet),
            mock.patch("imaplib.IMAP4_SSL", MailServer),
            mock.patch("kit.dashboard.LOOP_SECONDS", STEP_SECONDS),
            mock.patch.dict(os.environ, {"PATH": str(self.programs), "HOME": str(self.home_folder)}),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def _serve(self) -> None:
        store = Store(self.folder / "data")
        auth = Auth(store)
        self.code = auth.setup_code
        self.dashboard = Dashboard(store, Install("native", 0))
        self.dashboard.connections.providers["ai-command"].module.USUAL_FOLDERS = ()
        server = build_server(self.dashboard, auth, ("127.0.0.1", 0), engine=self.engine)
        self.port = server.server_address[1]
        self.dashboard._install = Install("native", self.port)  # the port is known once it listens
        stop = threading.Event()
        serving = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        passing = threading.Thread(target=self.dashboard.run_background, args=(stop,), daemon=True)
        serving.start()
        passing.start()
        for ending in (serving.join, passing.join, server.server_close, server.shutdown, stop.set):
            self.addCleanup(ending)

    def _open_page(self) -> None:
        context = self.browser.new_context(viewport=self.size, locale="fr-FR", timezone_id="Europe/Paris")
        self.addCleanup(context.close)
        context.set_default_timeout(WAIT_MS)
        self.problems: list[str] = []
        self.expected: list[int] = []  # the refusals a test provokes, by status
        context.route(lambda url: urllib.parse.urlsplit(url).hostname not in (self.host, "127.0.0.1"), self._outside)
        for consent in CONSENT_PAGES:
            context.route(consent, _granted)
        self.page: Page = context.new_page()
        self.page.on("pageerror", lambda error: self.problems.append(f"page: {error}"))
        self.page.on("response", self._watch)
        self.questions: list[str] = []
        self.page.on("dialog", self._accept)
        self.addCleanup(lambda: self.assertEqual(self.problems, []))
        self.addCleanup(self._keep_picture)

    def _keep_picture(self) -> None:
        """What the page showed when the test failed, in the folder `KIT_E2E_PICTURES`."""
        folder = os.environ.get("KIT_E2E_PICTURES")
        result = self._outcome.result  # type: ignore[attr-defined] - what unittest knows of the test so far
        if folder and any(test.id().startswith(self.id()) for test, _ in [*result.failures, *result.errors]):
            self.page.screenshot(path=Path(folder) / f"{self._testMethodName}.png", full_page=True)

    def _outside(self, route: Route) -> None:
        """Pictures and logos only: anything else asked by the page itself is a mistake."""
        if route.request.resource_type == "image":
            route.fulfill(body=PIXEL, content_type="image/png")
        else:
            self.problems.append(f"asked outside: {route.request.url}")
            route.abort()

    def _watch(self, response: Response) -> None:
        if response.status >= 400 and response.status not in self.expected:
            self.problems.append(f"{response.status} {urllib.parse.urlsplit(response.url).path}")

    def _accept(self, dialog: Dialog) -> None:
        self.questions.append(dialog.message)
        dialog.accept()

    @property
    def address(self) -> str:
        """The page, as the person opens it."""
        return f"http://{self.host}:{self.port}/"

    @property
    def collector(self) -> Collector:
        """What reads the services."""
        return self.dashboard.collector

    def press(self, label: str) -> None:
        """Touch the button of this name, the last one drawn when several are in sight."""
        self.page.get_by_role("button", name=typeset(label), exact=True).last.click()

    def see(self, text: str, area: Locator | None = None) -> None:
        """Wait for a text, in the whole page or in a part of it."""
        expect((area or self.page).get_by_text(typeset(text)).first).to_be_visible()

    def open_line(self, name: str, area: Locator | None = None) -> None:
        """Touch a line by its title."""
        (area or self.page).get_by_text(typeset(name), exact=True).first.click()

    def field(self, label: str, area: Locator | None = None) -> Locator:
        """A field by its name, whether it is optional or not."""
        named = re.compile(f"^{re.escape(typeset(label))}( ?facultatif)?$")
        return (area or self.page).get_by_label(named).first

    def card(self, title: str) -> Locator:
        """A card of the page by its title; the screen just left stays there for the time of its animation."""
        named = self.page.locator(".rk-cadre-t").get_by_text(typeset(title), exact=True)
        found = self.page.locator(".rk-cadre:not(.diapo:not(.active) *)").filter(has=named)
        expect(found).to_be_visible()
        return found

    def claim(self) -> None:
        """First opening, with the address of the terminal."""
        self.page.goto(f"{self.address}#code={self.code}")
        self.page.get_by_label("Choisis un mot de passe").fill(SECRET)
        self.press("Commencer")
        self.see("Bienvenue")

    def install(self) -> None:
        """A dashboard whose first installation is over, with nothing plugged in."""
        self.claim()
        self.dashboard.connections.change_config(ready=True, name="Alice")
        self.home()

    def home(self) -> None:
        """Open the dashboard and wait until it is drawn."""
        self.page.goto(self.address)
        expect(self.page.locator("html.rk-pret")).to_be_visible()

    def parts(self) -> None:
        """Open the services with one card for each thing the dashboard shows."""
        self.screen("services")
        self.press("Par rubrique")

    def screen(self, name: str) -> None:
        """Open a screen of the settings."""
        self.page.evaluate("name => window.DashboardPage.open(name)", name)
