"""Characterize the capture command-line options without starting WebKitGTK."""

from __future__ import annotations

import datetime
import gzip
import hashlib
import importlib.util
import json
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
SPEC = importlib.util.spec_from_file_location("capture_under_test", ROOT / "tools/capture.py")
assert SPEC and SPEC.loader
capture = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(capture)


class _FrozenNaiveDateTime(datetime.datetime):
    """`datetime` whose naive `now()` is the frozen capture moment."""

    @classmethod
    def now(cls, tz: datetime.tzinfo | None = None) -> _FrozenNaiveDateTime:
        return cls(2026, 11, 24, 12, 0)


class CaptureArgumentTests(unittest.TestCase):
    """Command-line options, demo payloads and page scripts of the capture tool."""

    def test_default_capture_options(self) -> None:
        """Without options the capture is a 1440 x 900 light page at scale 1, after 1.5 s."""
        args = capture.arguments(["capture.png"])

        self.assertEqual(args.out, "capture.png")
        self.assertEqual((args.width, args.height, args.scale, args.wait), (1440, 900, 1, 1500))
        self.assertFalse(args.dark)
        self.assertFalse(args.full)
        self.assertFalse(args.demo_jour)

    def test_capture_options_and_dimension_limits(self) -> None:
        """Width, height, dark mode and scale are taken from the options; a width under 200 is refused."""
        args = capture.arguments(["capture.png", "--width", "390", "--height", "800", "--dark", "--scale", "2"])
        self.assertEqual((args.width, args.height, args.scale), (390, 800, 2))
        self.assertTrue(args.dark)

        with self.assertRaises(SystemExit):
            capture.arguments(["capture.png", "--width", "199"])

    def test_slow_holds_the_live_readings_and_never_the_page(self) -> None:
        self.assertEqual(capture.arguments(["out.png", "--slow", "1500"]).slow, 1500)
        held = [capture.is_live_reading(url) for url in ("/tickets", "/musique/etat?x=1", "/", "/assets/app.1.js?v=2")]
        self.assertEqual(held, [True, True, False, False])

    def test_demo_themes_match_the_characterized_wire_payload(self) -> None:
        themes = capture.demo_themes()
        serialized = json.dumps(themes, ensure_ascii=False, separators=(",", ":")).encode()

        self.assertEqual([theme["id"] for theme in themes], ["accueil", "pacing", "forme", "budget"])
        self.assertEqual([len(theme["blocs"]) for theme in themes], [6, 2, 3, 2])
        self.assertEqual(
            hashlib.sha256(serialized).hexdigest(),
            "c1744a166e536e0cc1d558d530498d2cbeb0f871b4327d2dcd817ea4b5c5ddf3",
        )

    def test_demo_day_matches_the_characterized_wire_payloads(self) -> None:
        expected = {
            False: "df161239321b18192981e797aaf5510d094ce03291c22d9f4be6508acdb21d11",
            True: "7d85b0aba53811feaa53aed67854eeb6c872db9b76dac2ee5d9c94742f21f942",
        }
        with mock.patch.object(datetime, "datetime", _FrozenNaiveDateTime):
            for rich, digest in expected.items():
                day = capture.demo_day(3, rich=rich)
                owner = day.pop("proprietaire")
                briefs = day["briefs"][0]  # the screens of the admin module are tested with it
                briefs["themes"] = [theme for theme in briefs["themes"] if not theme.get("admin")]
                payload = json.dumps(day, ensure_ascii=False, separators=(",", ":")).encode()
                with self.subTest(rich=rich):
                    self.assertEqual(owner["prenom"], "Camille")
                    self.assertEqual(hashlib.sha256(payload).hexdigest(), digest)

    def test_a_capture_shows_the_page_as_production_serves_it(self) -> None:
        """The glass of the tab bar was right in the single-file page and wrong on the iPhone."""
        self.assertFalse(capture.arguments(["out.png"]).single_file)
        with tempfile.TemporaryDirectory() as folder:
            path = capture.write_page(Path(folder), 4321, 3, rich_demo=True, single_file=False)
            self.assertFalse(path.exists())
            day = json.loads(path.with_name("brief-data.json").read_text(encoding="utf-8"))
        self.assertTrue(day["briefs"])

        from api.shell_delivery import get_shell_bundle

        bundle = get_shell_bundle()
        shell = gzip.decompress(bundle.shell_gzip).decode("utf-8")
        self.assertEqual(shell.encode("utf-8"), bundle.assets.shell_html_bytes)
        self.assertIn(f'<link rel="stylesheet" href="{bundle.assets.css_path}">', shell)
        self.assertIn(capture.NO_MOTION, shell)
        self.assertNotIn("'serviceWorker' in navigator", shell)
        code = gzip.decompress(bundle.js_gzip).decode("utf-8")
        self.assertIn("location.port === '4321'", code)
        self.assertNotRegex(code, r"location\.port\s*===\s*'8765'")

    def test_the_single_file_page_stays_available(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = capture.write_page(Path(folder), 4321, 3, rich_demo=True, single_file=True)
            html = path.read_text(encoding="utf-8")
            self.assertFalse(path.with_name("brief-data.json").exists())
        self.assertNotIn('<link rel="stylesheet"', html)

    def test_preload_script_selects_theme_and_admin_tab(self) -> None:
        args = capture.arguments(["capture.png", "--hash", "tickets/4", "--dark"])

        self.assertEqual(
            capture._preload_script(args),
            "try{localStorage.setItem('perso:mode',\"dark\");localStorage.removeItem('perso:theme');"
            "localStorage.setItem('rk:admin','1');localStorage.setItem('rk:admin-onglet',\"tickets\");"
            "}catch(e){}window.__erreurs=[];addEventListener('error',function(e){"
            "window.__erreurs.push(String(e.message)+' @'+e.lineno);});",
        )

    def test_selector_scripts_keep_centering_and_viewport_measurement(self) -> None:
        self.assertEqual(
            capture._selector_scroll_script("#target"),
            '(function(){var el=document.querySelector("#target");'
            "if(!el)return {ok:false,reason:'not found'};"
            "el.scrollIntoView({behavior:'instant',block:'center',inline:'nearest'});"
            "return {ok:true};})()",
        )
        self.assertEqual(
            capture._selector_rect_script("#target"),
            '(function(){var el=document.querySelector("#target");'
            "if(!el)return null;"
            "var r=el.getBoundingClientRect();"
            "return {x:Math.round(r.left),y:Math.round(r.top),w:Math.round(r.width),h:Math.round(r.height),"
            "vw:window.innerWidth,vh:window.innerHeight};})()",
        )

    def test_selector_visibility_errors_match_capture_boundaries(self) -> None:
        visible = {"x": 10, "y": 10, "w": 20, "h": 20, "vw": 100, "vh": 100}

        self.assertIsNone(capture._selector_visibility_error(visible, False))
        self.assertEqual(
            capture._selector_visibility_error({**visible, "w": 0}, False),
            "has zero size or disappeared",
        )
        outside = {**visible, "x": 100}
        self.assertEqual(capture._selector_visibility_error(outside, False), "is outside the viewport")
        self.assertIsNone(capture._selector_visibility_error(outside, True))
        self.assertEqual(capture._selector_visibility_error(None, False), "has zero size or disappeared")

    def test_snapshot_callback_keeps_region_and_saved_file_behavior(self) -> None:
        class FakeTexture:
            """WebKit texture stand-in that records where it is saved."""

            def save_to_png(self, path: str) -> None:
                self.path = path

            def get_width(self) -> int:
                return 390

            def get_height(self) -> int:
                return 800

        class FakeView:
            """WebKit view stand-in that keeps the snapshot region and callback."""

            def get_snapshot(
                self, region: object, options: object, cancellable: object, callback: Callable[..., object]
            ) -> None:
                self.region = region
                self.callback = callback

            def get_snapshot_finish(self, result: object) -> FakeTexture:
                return FakeTexture()

        class FakeGLibError(Exception):
            """Stand-in for `GLib.Error`."""

            pass

        webkit = SimpleNamespace(
            SnapshotRegion=SimpleNamespace(FULL_DOCUMENT="full", VISIBLE="visible"),
            SnapshotOptions=SimpleNamespace(NONE="none"),
        )
        glib = SimpleNamespace(Error=FakeGLibError)
        for full, expected_region in ((False, "visible"), (True, "full")):
            with self.subTest(full=full):
                view = FakeView()
                args = SimpleNamespace(full=full, out="capture.png")
                completed: list[int] = []
                snapshot = capture._snapshot_callback(view, args, glib, webkit, completed.append)
                self.assertFalse(snapshot())
                self.assertEqual(view.region, expected_region)
                view.callback(view, "snapshot")
                self.assertEqual(completed, [0])

    def test_the_watchdog_ends_a_capture_that_no_loop_can_stop(self) -> None:
        script = (
            "import importlib.util, signal, time\n"
            f"spec = importlib.util.spec_from_file_location('c', {str(ROOT / 'tools/capture.py')!r})\n"
            "c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)\n"
            "c.arm_watchdog(1); time.sleep(30)\n"
        )
        done = subprocess.run([sys.executable, "-c", script], timeout=20, check=False)
        self.assertEqual(done.returncode, -signal.SIGALRM)


if __name__ == "__main__":
    unittest.main()
