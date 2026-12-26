#!/usr/bin/env python3
"""Capture a Dashboard screen built from this worktree on a headless Linux machine.

An agent joins these captures to its pull request, or to its ticket.

  python3 tools/capture.py OUT.png [--hash tickets/4] [--width 1440] [--height 900] [--dark]
                                   [--full] [--scale 2] [--store DIR | --demo-tickets
                                   [--demo-capture IMG ...]] [--demo-notifications]
                                   [--wait 1500] [--slow MS] [--js EXPR] [--eval EXPR]

  1. Page: `templates/brief-template.html` filled with `data/output/brief-data.json` when
     present (Mac real data), otherwise a demo day (no personal data, live admin screens).
  2. Server: read-only `server.py` handler on a free `127.0.0.1` port (all POST refused), with
     port 8765 rewritten to the ephemeral port. Supports `--store`, `--demo-tickets` (via
     `tools/ticket_standin.py`), and `--demo-notifications`.
  3. Rendering: WebKitGTK (`gir1.2-webkit-6.0`) inside `xvfb-run`, animations disabled, optional
     `--dark`, `--hash`, `--js`, `--selector`, `--full`, `--scale 2`, and `--eval`.

Prints the capture path and dimensions plus any page JavaScript errors; exits 1 on failure.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import gzip
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import sys
import tempfile
import threading
import time
from http import HTTPStatus
from pathlib import Path
from typing import Any

if str(Path(__file__).resolve().parent) not in sys.path:  # loaded by path (tests, demo_server) or run as a script
    sys.path.insert(0, str(Path(__file__).resolve().parent))
SETTINGS = Path(__file__).resolve().parent.parent / "config" / "routine-config.json"
if not SETTINGS.is_file():  # the program without anybody's settings (as the kit holds it): those of an invented person
    os.environ.setdefault("DASHBOARD_CONFIG", str(SETTINGS.parents[1] / "fixtures" / "config"))

from capture_demo import (  # noqa: E402, F401
    ROOT,
    _demo_budget_theme,
    _demo_fitness_theme,
    _demo_home_theme,
    _demo_pacing_day,
    _demo_pacing_theme,
    _demo_pacing_treatments,
    _demo_shared_charts,
    demo_admin_themes,
    demo_day,
    demo_themes,
)

DEFAULT_WIDTH_PX = 1440
DEFAULT_HEIGHT_PX = 900
MIN_SIZE_PX = 200
MAX_WIDTH_PX = 3840
MAX_HEIGHT_PX = 4000
DEFAULT_WAIT_MS = 1500  # after the load: the page draws its charts and fetches its data
SCREEN_MIN_WIDTH_PX = 1920  # the virtual display is never smaller than this, nor than the page times its scale
SCREEN_MIN_HEIGHT_PX = 1200
SCREEN_MARGIN_PX = 64
TEMPLATE_HASH_CHARS = 12
SELECTOR_SETTLE_MS = 300  # after scrolling the target into view, before measuring it
JS_SETTLE_MS = 400  # after the load, before the optional --js runs
CAPTURE_TIMEOUT_SECONDS = 90
WATCHDOG_MARGIN_SECONDS = 60  # for the page to build and the display to close
ADMIN = ("systeme", "routines", "workflows", "activite", "tickets", "notifications")


NO_MOTION = (
    "<style>*,*::before,*::after{animation-duration:0s!important;animation-delay:0s!important;transition-duration:0s!important;"
    "transition-delay:0s!important;caret-color:transparent!important}</style>"
)


def say(text: str, *, err: bool = False) -> None:
    """Write one line to stdout or stderr."""
    (sys.stderr if err else sys.stdout).write(text + "\n")


def arguments(argv: list[str]) -> argparse.Namespace:
    """Parse the command line of the capture."""
    ap = argparse.ArgumentParser(
        prog="capture.py", description="Capture a screen of the Dashboard built from this worktree (Linux, WebKitGTK)."
    )
    ap.add_argument("out", help="the PNG to write")
    ap.add_argument(
        "--hash", default="", help="the screen, as in the page's address: tickets, tickets/4, systeme, finances…"
    )
    ap.add_argument("--width", type=int, default=DEFAULT_WIDTH_PX)
    ap.add_argument("--height", type=int, default=DEFAULT_HEIGHT_PX)
    ap.add_argument("--dark", action="store_true", help="the dark mode")
    ap.add_argument("--full", action="store_true", help="the whole page, not only the window")
    ap.add_argument("--scale", type=int, choices=(1, 2), default=1, help="2: a Retina capture, twice the pixels")
    ap.add_argument(
        "--store", help="the ticket store to show (TICKETS_ROOT); default: the server's, when this account reads it"
    )
    ap.add_argument("--demo-tickets", action="store_true", help="a demo ticket store instead (a ticket in each column)")
    ap.add_argument(
        "--demo-capture", nargs="*", default=[], metavar="IMG", help="images attached to the demo ticket « À valider »"
    )
    ap.add_argument(
        "--demo-notifications", action="store_true", help="a demo choice of notification groups and a week of journal"
    )
    ap.add_argument(
        "--demo-jour",
        action="store_true",
        help=(
            "a rich synthetic day (Accueil, À traiter, Forme, Budget, Santé) with canonical blocks "
            "(.deux, KPIs, charts, tables) and no personal data"
        ),
    )
    ap.add_argument(
        "--wait", type=int, default=DEFAULT_WAIT_MS, help="milliseconds after the load (and --js) before the capture"
    )
    ap.add_argument(
        "--slow",
        type=int,
        default=0,
        metavar="MS",
        help="hold every live reading that long: with a shorter --wait, the capture shows the loading shapes",
    )
    ap.add_argument(
        "--single-file",
        action="store_true",
        help="the page in one file, style sheet and code embedded, instead of the shell that production serves",
    )
    ap.add_argument("--js", default="", help="JavaScript run once the page is loaded, before the wait")
    ap.add_argument(
        "--selector",
        default="",
        help=(
            "CSS selector of the target widget: scrolls it into the center of the viewport "
            "and fails (exit 1) if missing or not visible"
        ),
    )
    ap.add_argument(
        "--eval", default="", help="an expression evaluated just before the capture; its value is printed as JSON"
    )
    a = ap.parse_args(argv)
    if not MIN_SIZE_PX <= a.width <= MAX_WIDTH_PX or not MIN_SIZE_PX <= a.height <= MAX_HEIGHT_PX:
        ap.error(f"--width and --height: {MIN_SIZE_PX} to {MAX_WIDTH_PX} and {MAX_HEIGHT_PX} px")
    return a


def on_screen(a: argparse.Namespace) -> None:
    """Re-exec inside an appropriately sized `xvfb-run` display for WebKitGTK rendering."""
    if sys.platform == "darwin":
        sys.exit("capture: Linux only (WebKitGTK); on the Mac, outils/shot2.sh")
    if os.environ.get("CAPTURE_XVFB"):
        return
    if not shutil.which("xvfb-run"):
        sys.exit("capture: no xvfb-run (Ubuntu package xvfb)")
    w = max(SCREEN_MIN_WIDTH_PX, a.width * a.scale + SCREEN_MARGIN_PX)
    h = max(SCREEN_MIN_HEIGHT_PX, a.height * a.scale + SCREEN_MARGIN_PX)
    os.environ["CAPTURE_XVFB"] = "1"
    os.execvp("xvfb-run", ["xvfb-run", "-a", "-s", f"-screen 0 {w}x{h}x24", sys.executable, *sys.argv])


def arm_watchdog(seconds: int = CAPTURE_TIMEOUT_SECONDS + WATCHDOG_MARGIN_SECONDS) -> None:
    """End this process after `seconds` whatever it is waiting for.

    The main loop's own time limit does not run when the loop is not turning (a frozen WebKit, a thread that never
    ends): a capture stayed 33 hours that way, with half a gigabyte of the server's memory. The default action of
    SIGALRM needs neither Python nor GLib.
    """
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.alarm(seconds)


def _demo_data(questions: int | list[Any], rich: bool) -> dict[str, Any]:
    """The demo day; the rich one also gets Accueil's week, « À traiter », and Finances and Actu before the admin.

    Added here rather than in `demo_themes`: they need the project's models and the date of the day they join. The
    page adds Accueil itself, so the hand-made theme of that name makes way for « À traiter ».
    """
    day = demo_day(questions, rich=rich)
    if rich:
        from capture_demo_finances import demo_finances_theme
        from capture_demo_home import (
            add_home_readings,
            demo_figures,
            demo_home_week,
            demo_reminders,
            demo_weather,
        )
        from capture_demo_inbox import demo_inbox_theme
        from capture_demo_knowledge import demo_knowledge
        from capture_demo_news import demo_news_theme
        from capture_demo_sport import demo_sport_theme

        from build.live_part import add_live_parts
        from core.clock import paris_now

        brief = day["briefs"][0]
        themes = brief["themes"]
        today = datetime.date.fromisoformat(brief["date"])
        first_admin = next((index for index, theme in enumerate(themes) if theme.get("admin")), len(themes))
        themes[first_admin:first_admin] = [demo_finances_theme(today), demo_sport_theme(today), demo_news_theme(today)]
        themes[0] = demo_inbox_theme(today)
        add_home_readings(themes)
        add_live_parts(themes)
        brief.update(
            semaine=demo_home_week(today),
            tuiles=demo_reminders(),
            chiffres=demo_figures(),
            savoir=demo_knowledge(),
            meteo_du_lieu=demo_weather(paris_now()),
        )
    return day


def shows_invented_data(rich_demo: bool) -> bool:
    """Whether the page holds the demo day or the fixtures of `dev_data.py`, not the owner's data."""
    from core.paths import DATA_DIR, output_path

    return rich_demo or not output_path("brief-data.json").is_file() or (DATA_DIR / "dev-data.json").is_file()


def use_demo_media(work: Path) -> None:
    """Give Musique and Notes invented contents: production reads them from Spotify and from the keychain."""
    from capture_demo_media import NOTES_SECRET, demo_notes, install_demo_library

    from core.clock import paris_now

    now = paris_now()
    install_demo_library(work / "spotify", now)
    from api import read_routes

    read_secret = read_routes.read_json_secret
    notes = demo_notes(now)
    read_routes.read_json_secret = lambda name: notes if name == NOTES_SECRET else read_secret(name)


def use_demo_tools() -> None:
    """Give Voiture and Télécommande invented live answers: production reads the car's bridge and the Mac."""
    from capture_demo_tools import demo_car, demo_home_states

    from api import read_routes
    from core.clock import paris_now

    now = paris_now()
    local_car, home_index = read_routes.car_state, read_routes.home_index
    read_routes.car_state = lambda: demo_car(local_car(), now)
    read_routes.home_state = lambda *_args, **_options: demo_home_states(home_index(), now)


def use_demo_live() -> None:
    """Give the « En direct » views invented feeds and prices: a capture reads no network."""
    from capture_demo_live import demo_download, demo_notifications_sent, demo_saved_quotes

    from core.clock import paris_now
    from panels import live

    now = paris_now()
    live._download = lambda url: demo_download(url, now)
    live._saved_quotes = lambda: demo_saved_quotes(now)
    live._latest_notifications = lambda: demo_notifications_sent(now)


def _with_demo_files(data: str) -> str:
    """The page built from the fixtures, plus the Fichiers tab: a worktree has no iCloud nor Google Drive to list."""
    from capture_demo_tools import add_demo_files

    day = json.loads(data)
    add_demo_files(day)
    return json.dumps(day, ensure_ascii=False).replace("</", "<\\/")


def page_data(questions: int | list[Any], rich_demo: bool = False) -> str:
    """The data of the page to capture, as JSON: the real brief-data.json, else the demo day."""
    sys.path.insert(0, str(ROOT))
    from core.paths import output_path

    real_data_file = output_path("brief-data.json")
    use_real = real_data_file.is_file() and not rich_demo
    data = (
        real_data_file.read_text(encoding="utf-8")
        if use_real
        else json.dumps(_demo_data(questions, rich_demo), ensure_ascii=False)
    )
    if use_real and shows_invented_data(rich_demo):
        data = _with_demo_files(data)
    return data


def _on_port(code: str, port: int) -> str:
    """Makes this port "the page server's", whatever the spacing the formatter gave the source."""
    return re.sub(r"location\.port\s*===\s*'8765'", f"location.port === '{port}'", code)


def page(port: int, questions: int | list[Any], rich_demo: bool = False) -> str:
    """The HTML of the page in a single file, with its style sheet, its code and its data embedded."""
    sys.path.insert(0, str(ROOT))
    from build.assemble import assemble_template

    template = assemble_template(ROOT)
    html = template.replace("<!--DONNEES-->", page_data(questions, rich_demo), 1).replace(
        "__GABARIT__", hashlib.md5(template.encode("utf-8")).hexdigest()[:TEMPLATE_HASH_CHARS]
    )
    return _on_port(html, port).replace("<head>", "<head>" + NO_MOTION, 1)


def use_production_shell(port: int) -> None:
    """Makes the server of this capture answer as production does: style sheet and code in files of their own.

    The captures used to show the single-file page only. The glass of the tab bar read the `<style>` of the page, which
    production does not have: right on every capture, wrong on the iPhone.
    """
    sys.path.insert(0, str(ROOT))
    from api import shell_delivery

    bundle = shell_delivery.get_shell_bundle()
    if bundle.assets is None:
        raise RuntimeError("the production shell was not built")
    html = bundle.assets.shell_html_bytes.decode("utf-8")
    # the browser of a capture keeps nothing, and its port changes each time
    html = html.replace("'serviceWorker' in navigator", "false", 1)
    html = _on_port(html, port).replace("<head>", "<head>" + NO_MOTION, 1)
    code = _on_port(bundle.assets.js_bytes.decode("utf-8"), port)
    bundle.assets = dataclasses.replace(
        bundle.assets, shell_html_bytes=html.encode("utf-8"), js_bytes=code.encode("utf-8")
    )
    bundle.shell_gzip = gzip.compress(bundle.assets.shell_html_bytes)
    bundle.js_gzip = gzip.compress(bundle.assets.js_bytes)


def write_page(work: Path, port: int, questions: int | list[Any], *, rich_demo: bool, single_file: bool) -> Path:
    """Writes in `work` what the server needs to show the page to capture; returns the path of that page.

    With `brief-data.json` beside that path, the server answers with the shell of production.
    """
    html_file = work / "brief.html"
    if single_file:
        html_file.write_text(page(port, questions, rich_demo), encoding="utf-8")
    else:
        use_production_shell(port)
        html_file.with_name("brief-data.json").write_text(page_data(questions, rich_demo), encoding="utf-8")
    return html_file


def free_port() -> int:
    """A free TCP port on the loopback interface."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def is_live_reading(url: str) -> bool:
    """Whether a GET asks for data a card waits for, not for the page or one of its files."""
    path = url.split("?")[0]
    return path != "/" and "." not in path.rsplit("/", 1)[-1]


def serve(port: int, html_file: Path, slow_ms: int = 0) -> Any:
    """Start a read-only Dashboard server on `port` that serves `html_file`; returns the HTTP server.

    `slow_ms` holds every live reading that long, to see a screen while it waits for its data.
    """
    sys.path.insert(0, str(ROOT))
    from http.server import ThreadingHTTPServer

    import server as serveur

    serveur.PAGE = html_file

    class ReadOnly(serveur.DashboardHandler):
        """The dashboard handler minus its POST routes, plus the invented photos of the demo day."""

        def do_GET(self) -> None:
            """Serve a demo photo, else what the dashboard serves."""
            from capture_demo_home import demo_picture

            if slow_ms and is_live_reading(self.path):
                time.sleep(slow_ms / 1000)
            picture = demo_picture(self.path)
            if picture is None:
                super().do_GET()
                return
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "image/svg+xml")
            self.send_header("Content-Length", str(len(picture)))
            self.end_headers()
            self.wfile.write(picture)

        def do_POST(self) -> None:  # a capture never writes: no tick, no ticket, no refresh
            """Refuse any write."""
            self.send_error(HTTPStatus.FORBIDDEN)

    httpd = ThreadingHTTPServer(("127.0.0.1", port), ReadOnly)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def _preload_script(args: argparse.Namespace) -> str:
    """Build the startup script that selects the theme, admin tab, and JavaScript error collector."""
    first = args.hash.split("/")[0] if args.hash else ""
    before = [
        "try{{localStorage.setItem('perso:mode',{});localStorage.removeItem('perso:theme');".format(
            json.dumps("dark" if args.dark else "light")
        )
    ]
    if first in ADMIN:
        before.append(
            f"localStorage.setItem('rk:admin','1');localStorage.setItem('rk:admin-onglet',{json.dumps(first)});"
        )
    before.append(
        "}catch(e){}window.__erreurs=[];addEventListener('error',"
        "function(e){window.__erreurs.push(String(e.message)+' @'+e.lineno);});"
    )
    return "".join(before)


def _selector_scroll_script(selector: str) -> str:
    """Build the browser expression that centers one requested selector in the viewport."""
    selector_json = json.dumps(selector)
    return (
        f"(function(){{var el=document.querySelector({selector_json});"
        "if(!el)return {ok:false,reason:'not found'};"
        "el.scrollIntoView({behavior:'instant',block:'center',inline:'nearest'});"
        "return {ok:true};})()"
    )


def _selector_rect_script(selector: str) -> str:
    """Build the browser expression that measures a selector and the visible viewport."""
    selector_json = json.dumps(selector)
    return (
        f"(function(){{var el=document.querySelector({selector_json});"
        "if(!el)return null;"
        "var r=el.getBoundingClientRect();"
        "return {x:Math.round(r.left),y:Math.round(r.top),w:Math.round(r.width),h:Math.round(r.height),"
        "vw:window.innerWidth,vh:window.innerHeight};})()"
    )


def _selector_visibility_error(rect: dict[str, int] | None, full_document: bool) -> str | None:
    """Explain why a selected widget cannot be framed in the requested capture."""
    if not rect or rect["w"] <= 0 or rect["h"] <= 0:
        return "has zero size or disappeared"
    if not full_document and (
        rect["y"] + rect["h"] <= 0 or rect["y"] >= rect["vh"] or rect["x"] + rect["w"] <= 0 or rect["x"] >= rect["vw"]
    ):
        return "is outside the viewport"
    return None


def _snapshot_callback(view: Any, a: argparse.Namespace, GLib: Any, WebKit: Any, finish: Any) -> Any:
    def saved(v: Any, res: Any) -> None:
        """Write the finished snapshot to the output PNG and finish the main loop."""
        try:
            texture = v.get_snapshot_finish(res)
            texture.save_to_png(a.out)
            say(f"{a.out} : {texture.get_width()} × {texture.get_height()} px")
            finish(0)
        except GLib.Error as e:
            say(f"capture: no capture ({e.message})", err=True)
            finish(1)

    def snap() -> bool:
        """Ask WebKit for the snapshot once; False so GLib does not call it again."""
        region = WebKit.SnapshotRegion.FULL_DOCUMENT if a.full else WebKit.SnapshotRegion.VISIBLE
        view.get_snapshot(region, WebKit.SnapshotOptions.NONE, None, saved)
        return False

    return snap


class _CaptureSession:
    """WebKitGTK callback coordinator for loading, optional JS/selector/eval, and snapshotting."""

    def __init__(self, view: Any, args: argparse.Namespace, glib: Any, webkit: Any, state: dict[str, Any]) -> None:
        self.view = view
        self.args = args
        self.glib = glib
        self.webkit = webkit
        self.loop = state["loop"]
        self.result = state["result"]
        self.snap = _snapshot_callback(view, args, glib, webkit, self.finish)

    def finish(self, code: int) -> bool:
        """Record the exit code and stop the main loop; returns False so a GLib timeout does not repeat."""
        self.result["code"] = code
        self.loop.quit()
        return False

    def _eval_or_snap(self) -> None:
        if self.args.eval:
            self.view.evaluate_javascript(self.args.eval, -1, None, None, None, self.on_evaluated)
        else:
            self.snap()

    def check_selector(self) -> None:
        """Scroll the --selector element into view, or go straight to the eval/snapshot step."""
        if not self.args.selector:
            self._eval_or_snap()
            return
        self.view.evaluate_javascript(
            _selector_scroll_script(self.args.selector), -1, None, None, None, self.on_scrolled
        )

    def on_scrolled(self, view: Any, res: Any) -> None:
        """After the scroll script: fail the capture when the element is missing, else wait for the layout to settle."""
        try:
            value = view.evaluate_javascript_finish(res)
            info = json.loads(value.to_json(0)) if value else {"ok": False, "reason": "null"}
        except self.glib.Error as e:
            info = {"ok": False, "reason": e.message}
        if not info.get("ok"):
            say(f"capture: --selector {self.args.selector!r} failed ({info.get('reason')})", err=True)
            self.finish(1)
            return
        self.glib.timeout_add(SELECTOR_SETTLE_MS, self.verify_selector_visible)

    def verify_selector_visible(self) -> bool:
        """Measure the selector's rectangle once the scroll has settled."""
        self.view.evaluate_javascript(
            _selector_rect_script(self.args.selector), -1, None, None, None, self.on_verified_selector
        )
        return False

    def on_verified_selector(self, view: Any, res: Any) -> None:
        """Fail the capture when the element is hidden or off the page; otherwise continue."""
        try:
            value = view.evaluate_javascript_finish(res)
            rect = json.loads(value.to_json(0)) if value else None
        except self.glib.Error:
            rect = None
        visibility_error = _selector_visibility_error(rect, self.args.full)
        if visibility_error or rect is None:  # a missing rect always has an error: the test narrows the type
            say(f"capture: --selector {self.args.selector!r} {visibility_error} ({rect})", err=True)
            self.finish(1)
            return
        say(f"capture: selector {self.args.selector!r} visible ({rect['w']}×{rect['h']} at {rect['x']},{rect['y']})")
        self._eval_or_snap()

    def on_errors(self, view: Any, res: Any) -> None:
        """Report the JavaScript errors the page collected, then check the selector."""
        try:
            value = view.evaluate_javascript_finish(res)
            found = json.loads(value.to_json(0)) if value else []
        except self.glib.Error:
            found = []
        for err in found or []:
            say(f"capture: JavaScript error in the page: {err}", err=True)
        self.check_selector()

    def on_evaluated(self, view: Any, res: Any) -> None:
        """Print the --eval result, then take the snapshot."""
        try:
            value = view.evaluate_javascript_finish(res)
            say(value.to_json(0) if value else "null")
        except self.glib.Error as e:
            say(f"capture: --eval failed ({e.message})", err=True)
        self.snap()

    def after_wait(self) -> bool:
        """Read the page's collected JavaScript errors after the wait."""
        self.view.evaluate_javascript("window.__erreurs||[]", -1, None, None, None, self.on_errors)
        return False

    def on_js_ran(self, view: Any, res: Any) -> None:
        """After the --js script: wait the requested time before reading errors."""
        try:
            view.evaluate_javascript_finish(res)
        except self.glib.Error as e:
            say(f"capture: --js failed ({e.message})", err=True)
        self.glib.timeout_add(self.args.wait, self.after_wait)

    def on_load_changed(self, view: Any, event: Any) -> None:
        """Once the page is loaded, run the optional --js, then wait."""
        if event != self.webkit.LoadEvent.FINISHED:
            return
        if self.args.js:
            self.glib.timeout_add(
                JS_SETTLE_MS,
                lambda: (view.evaluate_javascript(self.args.js, -1, None, None, None, self.on_js_ran), False)[1],
            )
        else:
            self.glib.timeout_add(self.args.wait, self.after_wait)

    def on_load_failed(self, _view: Any, _event: Any, uri: str, error: Any) -> bool:
        """Fail the capture when the page does not load."""
        say(f"capture: {uri} did not load ({error.message})", err=True)
        return self.finish(1) or True

    def on_timeout(self) -> bool:
        """Give up when nothing has finished after the overall time limit."""
        say(f"capture: nothing after {CAPTURE_TIMEOUT_SECONDS} s", err=True)
        return self.finish(1)

    def run(self, url: str) -> int:
        """Load the URL and run the main loop; returns the exit code."""
        self.view.connect("load-changed", self.on_load_changed)
        self.view.connect("load-failed", self.on_load_failed)
        self.glib.timeout_add_seconds(CAPTURE_TIMEOUT_SECONDS, self.on_timeout)
        self.view.load_uri(url)
        self.loop.run()
        return self.result["code"]


def _run_capture_lifecycle(
    view: Any, a: argparse.Namespace, url: str, GLib: Any, WebKit: Any, state: dict[str, Any]
) -> int:
    return _CaptureSession(view, a, GLib, WebKit, state).run(url)


def render(a: argparse.Namespace, url: str) -> int:
    """Load `url` in WebKitGTK and write the screenshot; returns the exit code."""
    if a.scale > 1:
        os.environ["GDK_SCALE"] = str(a.scale)
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("WebKit", "6.0")
    from gi.repository import GLib, Gtk, WebKit

    Gtk.init()
    loop, result = GLib.MainLoop(), {"code": 1}
    contents = WebKit.UserContentManager()
    contents.add_script(
        WebKit.UserScript.new(
            _preload_script(a),
            WebKit.UserContentInjectedFrames.TOP_FRAME,
            WebKit.UserScriptInjectionTime.START,
            None,
            None,
        )
    )
    view = WebKit.WebView(user_content_manager=contents)
    view.get_settings().set_enable_write_console_messages_to_stdout(False)
    win = Gtk.Window()
    win.set_decorated(False)
    win.set_default_size(a.width, a.height)
    win.set_child(view)
    win.present()
    return _run_capture_lifecycle(view, a, url, GLib, WebKit, {"loop": loop, "result": result})


def use_admin_stores(a: argparse.Namespace, work: Path) -> None:
    """Show the ticket store and the notifications the options ask for, where the admin module is installed."""
    if a.demo_tickets or a.demo_notifications:
        import capture_demo_admin

        if a.demo_tickets:
            os.environ["TICKETS_ROOT"] = str(capture_demo_admin.demo_store(work / "tickets", a.demo_capture))
            os.environ["TICKET_CLI"] = str(capture_demo_admin.STANDIN)
        if a.demo_notifications:
            os.environ["NOTIFICATIONS_DIR"] = str(capture_demo_admin.demo_notifications(work / "notifications"))
    if a.store and not a.demo_tickets:
        os.environ["TICKETS_ROOT"] = str(Path(a.store).resolve())


def waiting_questions() -> int:
    """How many tickets wait for an answer: none without the admin module."""
    if not (ROOT / "addons" / "admin").is_dir():
        return 0
    import importlib

    count: int = importlib.import_module("addons.admin.tickets").questions()
    return count


def main(argv: list[str] | None = None) -> int:
    """Capture one screen of the Dashboard to a PNG; returns the exit code."""
    a = arguments(sys.argv[1:] if argv is None else argv)
    on_screen(a)
    arm_watchdog()
    a.out = str(Path(a.out).resolve())
    work = Path(tempfile.mkdtemp(prefix="capture-"))
    try:
        use_admin_stores(a, work)
        sys.path.insert(0, str(ROOT))
        if shows_invented_data(a.demo_jour):
            use_demo_media(work)
            use_demo_tools()
            use_demo_live()
        port = free_port()
        html_file = write_page(work, port, waiting_questions(), rich_demo=a.demo_jour, single_file=a.single_file)
        httpd = serve(port, html_file, a.slow)
        try:
            return render(a, f"http://127.0.0.1:{port}/" + (f"#{a.hash}" if a.hash else ""))
        finally:
            httpd.shutdown()
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
