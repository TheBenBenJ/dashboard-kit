#!/usr/bin/env python3
"""Drives the page in WebKitGTK and takes pictures: how a change of the interface is checked on a server (Linux only).

xvfb-run -a -s '-screen 0 1600x1400x24' python3 tools/capture.py URL SCRIPT.json FOLDER [--width 390] [--dark]

The script is a list of steps run in order: {"js": "code that may await"} or {"shot": "name"}. The JavaScript errors of
the page are printed and make the command fail.
"""

import argparse
import json
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import GLib, Gtk, WebKit  # noqa: E402

HEIGHT = 1000
SETTLE_MS = 500
LIMIT_SECONDS = 180
WATCH_ERRORS = (
    "window.__errors = []; addEventListener('error', (e) => __errors.push(e.message));"
    "addEventListener('unhandledrejection', (e) => __errors.push(String(e.reason)));"
)


class Session:
    """One page, its script and its pictures."""

    def __init__(self, options: argparse.Namespace) -> None:
        self.options = options
        self.steps = json.loads(Path(options.script).read_text(encoding="utf-8"))
        self.folder = Path(options.folder)
        self.loop = GLib.MainLoop()
        self.failed = False
        content = WebKit.UserContentManager()
        everywhere, start = WebKit.UserContentInjectedFrames.TOP_FRAME, WebKit.UserScriptInjectionTime.START
        content.add_script(WebKit.UserScript.new(WATCH_ERRORS, everywhere, start, None, None))
        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", options.dark)
        self.view = WebKit.WebView(user_content_manager=content, network_session=WebKit.NetworkSession.new_ephemeral())
        self.view.connect("load-changed", self.on_load)
        window = Gtk.Window(decorated=False)
        window.set_default_size(options.width, HEIGHT)
        window.set_child(self.view)
        window.present()
        self.started = False

    def run(self) -> int:
        """Load the page, play the script, return the exit code."""
        self.view.load_uri(self.options.url)
        GLib.timeout_add_seconds(LIMIT_SECONDS, self.stop, "time limit reached")
        self.loop.run()
        return int(self.failed)

    def stop(self, problem: str = "") -> bool:
        """End the session, on a problem when one is given."""
        if problem:
            sys.stderr.write(f"capture: {problem}\n")
            self.failed = True
        self.loop.quit()
        return False

    def on_load(self, _view: WebKit.WebView, event: WebKit.LoadEvent) -> None:
        """Start once: the page changes its address itself afterwards."""
        if event == WebKit.LoadEvent.FINISHED and not self.started:
            self.started = True
            GLib.timeout_add(SETTLE_MS, self.next)

    def next(self) -> bool:
        """Play the next step, or read the page's errors at the end."""
        if not self.steps:
            self.evaluate("return __errors.join(' | ')", self.on_errors)
            return False
        step = self.steps.pop(0)
        if "shot" in step:
            region = WebKit.SnapshotRegion.FULL_DOCUMENT
            self.view.get_snapshot(region, WebKit.SnapshotOptions.NONE, None, self.on_snapshot, step["shot"])
        else:
            self.evaluate(step["js"], self.on_step)
        return False

    def evaluate(self, code: str, callback: object) -> None:
        """Run JavaScript that may await."""
        self.view.call_async_javascript_function(code, -1, None, None, None, None, callback)

    def on_step(self, view: WebKit.WebView, result: object) -> None:
        """A step that throws stops the session."""
        try:
            view.call_async_javascript_function_finish(result)
        except GLib.Error as error:
            self.stop(error.message)
            return
        GLib.timeout_add(SETTLE_MS, self.next)

    def on_errors(self, view: WebKit.WebView, result: object) -> None:
        """The errors met by the page during the whole session."""
        self.stop(view.call_async_javascript_function_finish(result).to_string())

    def on_snapshot(self, view: WebKit.WebView, result: object, name: str) -> None:
        """Save the picture, then go on."""
        path = self.folder / f"{name}-{self.options.width}-{'dark' if self.options.dark else 'light'}.png"
        view.get_snapshot_finish(result).save_to_png(str(path))
        sys.stdout.write(f"{path}\n")
        self.next()


def main() -> int:
    """Read the command line and play the script."""
    parser = argparse.ArgumentParser(description="Drive the page and take pictures")
    for name in ("url", "script", "folder"):
        parser.add_argument(name)
    parser.add_argument("--width", type=int, default=1440)
    parser.add_argument("--dark", action="store_true")
    return Session(parser.parse_args()).run()


if __name__ == "__main__":
    sys.exit(main())
