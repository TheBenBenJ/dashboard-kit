"""What films a page: the recording, the pointer and its caption, the two dashboards of the film."""

import base64
import subprocess
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType

import imageio_ffmpeg
from playwright.sync_api import Browser, BrowserContext, Locator, Page, Playwright

from kit.auth import Auth
from kit.dashboard import Dashboard, Install
from kit.server import build_server
from kit.store import Store
from tools.demo import PASSWORD, PICTURES, _picture, fill

HERE = Path(__file__).resolve().parent
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
RATE = 30  # frames a second
LIGHT = ("-threads", "2")  # an encoder keeps several pictures in memory for each of its threads
WIDE, PHONE = (1440, 810), (390, 844)  # what the page sees, in CSS pixels
WIDE_SCALE, PHONE_SCALE = 1920 / 1440, 1  # the phones stand in the film at their own size
GLIDE_MS = 600  # the pointer arrives
KEY_MS = 32  # between two letters


class Reel:
    """What a page shows, written to a file at a steady rate: the browser sends a picture only when something moves."""

    def __init__(self, page: Page, path: Path, size: tuple[int, int]) -> None:
        self._page, self._start, self._written, self._last = page, 0.0, 0, b""
        command = [FFMPEG, "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-r", str(RATE), "-i", "-"]
        shape = ["-vf", f"scale={size[0]}:{size[1]}:flags=lanczos,format=yuv420p"]
        quality = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "12", *LIGHT]
        self._encoder = subprocess.Popen([*command, *shape, *quality, str(path)], stdin=subprocess.PIPE)
        self._session = page.context.new_cdp_session(page)
        self._session.on("Page.screencastFrame", self._keep)
        limits = {"maxWidth": size[0], "maxHeight": size[1]}
        self._session.send("Page.startScreencast", {"format": "jpeg", "quality": 94, **limits})

    def _keep(self, frame: dict) -> None:
        self._fill_until(frame["metadata"]["timestamp"])
        self._last = base64.b64decode(frame["data"])
        self._session.send("Page.screencastFrameAck", {"sessionId": frame["sessionId"]})

    def _fill_until(self, moment: float) -> None:
        self._start = self._start or moment
        stdin = self._encoder.stdin
        assert stdin is not None
        while self._last and self._written < (moment - self._start) * RATE:
            stdin.write(self._last)
            self._written += 1

    def stop(self) -> None:
        """Repeat the last picture up to now, then close the file."""
        now = self._page.evaluate("() => Date.now() / 1000")
        self._session.send("Page.stopScreencast")
        self._fill_until(now)
        if self._encoder.stdin is not None:
            self._encoder.stdin.close()
        self._encoder.wait()


class Actor:
    """The hand and the voice of the film, over a page."""

    def __init__(self, page: Page) -> None:
        self.page = page

    def say(self, text: str) -> None:
        """Write the caption."""
        self.page.evaluate("text => window.film.say(text)", text.replace("'", "\u2019"))

    def rest(self, seconds: float) -> None:
        """Leave the time to look."""
        self.page.wait_for_timeout(seconds * 1000)

    def point(self, target: Locator) -> None:
        """Bring the pointer over something."""
        target.scroll_into_view_if_needed()
        box = target.bounding_box() or {"x": 0, "y": 0, "width": 0, "height": 0}
        across = min(box["width"] / 2, 120)
        self.page.evaluate("([x, y]) => window.film.point(x, y)", [box["x"] + across, box["y"] + box["height"] / 2])
        self.page.wait_for_timeout(GLIDE_MS)

    def touch(self, target: Locator) -> None:
        """Point, then click."""
        self.point(target)
        self.page.evaluate("() => window.film.touch()")
        target.click()

    def press(self, label: str) -> None:
        """Touch a button by its name."""
        self.touch(self.page.get_by_role("button", name=label.replace("'", "\u2019"), exact=True).last)

    def line(self, name: str) -> None:
        """Touch a line by its title."""
        self.touch(self.page.get_by_text(name.replace("'", "\u2019"), exact=True).first)

    def write(self, target: Locator, text: str) -> None:
        """Type in a field, letter after letter."""
        self.touch(target)
        target.press_sequentially(text, delay=KEY_MS)

    def choose(self, target: Locator, label: str) -> None:
        """Pick a value of a list."""
        self.point(target)
        self.page.evaluate("() => window.film.touch()")
        target.select_option(label=label)

    def scroll(self, top: int, seconds: float) -> None:
        """Slide the page, slower than the browser would."""
        move = """([top, ms]) => { const from = scrollY, begun = performance.now();
          const step = (now) => { const part = Math.min(1, (now - begun) / ms);
            scrollTo({ top: from + (top - from) * (1 - Math.cos(Math.PI * part)) / 2, behavior: 'instant' });
            if (part < 1) requestAnimationFrame(step); };
          requestAnimationFrame(step); }"""
        self.page.evaluate(move, [top, seconds * 1000])
        self.rest(seconds + 0.2)

    def open(self, screen: str) -> None:
        """Change screen."""
        self.page.evaluate("name => window.DashboardPage.open(name)", screen)


class Studio:
    """An empty dashboard to install, a full one to visit, and the browsers that film them."""

    def __init__(self, playwright: Playwright, folder: Path) -> None:
        self.folder = folder
        self._playwright = playwright
        self._browsers: dict[float, Browser] = {}
        self.empty, self.code = self._serve("empty", full=False)
        self.full, _ = self._serve("full", full=True)

    def _serve(self, name: str, *, full: bool) -> tuple[str, str]:
        store = Store(self.folder / name)
        auth, dashboard = Auth(store), Dashboard(store, Install("native", 0))
        command_mod = dashboard.connections.providers["ai-command"].module
        assert isinstance(command_mod, ModuleType)
        command_mod.USUAL_FOLDERS = ()  # type: ignore[attr-defined]
        code = auth.setup_code
        if full:
            auth.claim(code, PASSWORD, "film")
            fill(dashboard, store)
        pictures = {f"/demo-{index}.svg": _picture(index) for index in range(PICTURES)}
        server = build_server(dashboard, auth, ("127.0.0.1", 0), pictures)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return f"http://localhost:{server.server_address[1]}/", code

    def _browser(self, scale: float) -> Browser:
        if scale not in self._browsers:
            # The scale is given to the whole browser: a scale of the context is not in the pictures it sends.
            self._browsers[scale] = self._playwright.chromium.launch(args=[f"--force-device-scale-factor={scale:.5f}"])
        return self._browsers[scale]

    def close(self) -> None:
        """Give back the memory of the browsers: a page filmed in full definition keeps hundreds of megabytes."""
        for browser in self._browsers.values():
            browser.close()
        self._browsers.clear()

    def context(self, *, phone: bool = False, dark: bool = False, still: bool = False) -> BrowserContext:
        """A window, with the pointer and the caption of the film; `still` for a sharp picture instead of a clip."""
        width, height = PHONE if phone else WIDE
        context = self._browser(PHONE_SCALE if phone else WIDE_SCALE).new_context(
            viewport={"width": width, "height": height},
            device_scale_factor=WIDE_SCALE if still else 1,
            is_mobile=phone,
            has_touch=phone,
            locale="fr-FR",
            timezone_id="Europe/Paris",
            color_scheme="dark" if dark else "light",
        )
        context.set_default_timeout(8000)
        context.add_init_script(path=HERE / "overlay.js")
        return context

    def visit(self, context: BrowserContext) -> Page:
        """The full dashboard, signed in and drawn."""
        page = context.new_page()
        page.goto(self.full)
        page.get_by_label("Mot de passe").fill(PASSWORD)
        page.keyboard.press("Enter")
        page.locator("html.rk-pret").wait_for()
        page.wait_for_timeout(700)  # the entrance of the cards
        return page

    @contextmanager
    def filming(self, page: Page, name: str, *, phone: bool = False) -> Iterator[Actor]:
        """Film what happens to the page."""
        size, scale = (PHONE, PHONE_SCALE) if phone else (WIDE, WIDE_SCALE)
        reel = Reel(page, self.folder / f"{name}.mp4", (round(size[0] * scale), round(size[1] * scale)))
        try:
            yield Actor(page)
        finally:
            reel.stop()

    def card(self, body: str, kind: str = "", *, still: bool = False) -> Page:
        """A page of text, in the look of the dashboard."""
        font = base64.b64encode((HERE.parent.parent / "engine/assets/fonts/geist-latin.woff2").read_bytes()).decode()
        page = self.context(still=still).new_page()
        text = (HERE / "card.html").read_text(encoding="utf-8").replace("FONT", f"data:font/woff2;base64,{font}")
        page.set_content(text.replace("<body>BODY", f'<body class="{kind}">{body}'))
        return page
