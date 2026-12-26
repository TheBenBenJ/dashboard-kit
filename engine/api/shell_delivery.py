"""Serve the split HTML shell, immutable hashed CSS/JS assets, today-only brief JSON, and PWA files.

Separates static code delivery (cached permanently by content hash) from live personal data
(`Cache-Control: no-store`, today's brief only by default) so mobile reloads skip megabytes of CSS,
JS, and archived days.
"""

from __future__ import annotations

import gzip
import json
import os
import threading
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path

from api.state import HttpHandler
from build.shell_assets import ShellAssets, build_shell_assets
from core.paths import ROOT, asset_path

GZIP_LEVEL = 6
IMMUTABLE_CACHE_CONTROL = "private, max-age=31536000, immutable"
MANIFEST_CACHE_CONTROL = "private, max-age=3600"
ICON_CACHE_CONTROL = "private, max-age=86400"
COMPACT_JSON_SEPARATORS = (",", ":")

HTML_CONTENT_TYPE = "text/html; charset=utf-8"
CSS_CONTENT_TYPE = "text/css; charset=utf-8"
JS_CONTENT_TYPE = "application/javascript; charset=utf-8"
JSON_CONTENT_TYPE = "application/json; charset=utf-8"
MANIFEST_CONTENT_TYPE = "application/manifest+json; charset=utf-8"


@dataclass(slots=True)
class PreparedShellBundle:
    """Built `ShellAssets` plus pre-compressed gzip payloads, computed once per server process."""

    root: Path | None = None
    assets: ShellAssets | None = None
    css_gzip: bytes = b""
    js_gzip: bytes = b""
    shell_gzip: bytes = b""


@dataclass(slots=True)
class BriefDataGzipCache:
    """Today-only compact JSON compressed once per `brief-data.json` build on disk."""

    key: tuple[str, int, int, int] | None = None
    gzip_body: bytes = b""


SHELL_BUNDLE_CACHE = PreparedShellBundle()
SHELL_BUNDLE_LOCK = threading.Lock()
BRIEF_DATA_CACHE = BriefDataGzipCache()
BRIEF_DATA_LOCK = threading.Lock()


def get_shell_bundle(root: Path = ROOT) -> PreparedShellBundle:
    """Return the cached shell bundle for `root`, building and compressing it once."""
    with SHELL_BUNDLE_LOCK:
        if SHELL_BUNDLE_CACHE.assets is None or SHELL_BUNDLE_CACHE.root != root:
            assets = build_shell_assets(root)
            SHELL_BUNDLE_CACHE.root = root
            SHELL_BUNDLE_CACHE.assets = assets
            SHELL_BUNDLE_CACHE.css_gzip = gzip.compress(assets.css_bytes, GZIP_LEVEL, mtime=0)
            SHELL_BUNDLE_CACHE.js_gzip = gzip.compress(assets.js_bytes, GZIP_LEVEL, mtime=0)
            SHELL_BUNDLE_CACHE.shell_gzip = gzip.compress(assets.shell_html_bytes, GZIP_LEVEL, mtime=0)
        return SHELL_BUNDLE_CACHE


def current_template_hash(root: Path = ROOT) -> str:
    """Current `__GABARIT__` hash of the live source tree, exposed via `/status`."""
    assets = get_shell_bundle(root).assets
    return assets.template_hash if assets else ""


def _send_response(
    handler: HttpHandler,
    body: bytes,
    *,
    content_type: str,
    cache_control: str,
    gzipped: bool = False,
    extra_headers: tuple[tuple[str, str], ...] = (),
) -> None:
    """Send an HTTP 200 payload with explicit cache and optional gzip headers."""
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(body)))
    if gzipped:
        handler.send_header("Content-Encoding", "gzip")
        handler.send_header("Vary", "Accept-Encoding")
    handler.send_header("Cache-Control", cache_control)
    for name, value in extra_headers:
        handler.send_header(name, value)
    handler.end_headers()
    handler.wfile.write(body)


def _today_brief_gzip(data_path: Path) -> bytes:
    """Compress only today's brief (`briefs[:1]`) once per `brief-data.json` revision."""
    with data_path.open("rb") as data_file:
        stat = os.fstat(data_file.fileno())
        key = (str(data_path), stat.st_ino, stat.st_mtime_ns, stat.st_size)
        with BRIEF_DATA_LOCK:
            if BRIEF_DATA_CACHE.key != key:
                parsed = json.loads(data_file.read().decode("utf-8"))
                document = parsed if isinstance(parsed, dict) else {}
                briefs = document.get("briefs")
                # Only the archived days are left out: whatever else the build says reaches the page.
                today_doc = {**document, "briefs": briefs[:1] if isinstance(briefs, list) else []}
                compact = json.dumps(today_doc, ensure_ascii=False, separators=COMPACT_JSON_SEPARATORS).encode("utf-8")
                BRIEF_DATA_CACHE.gzip_body = gzip.compress(compact, GZIP_LEVEL, mtime=0)
                BRIEF_DATA_CACHE.key = key
            return BRIEF_DATA_CACHE.gzip_body


def _serve_brief_data(
    handler: HttpHandler, raw_path: str, page_path: Path, accepts_gzip_fn: Callable[[str | None], bool]
) -> None:
    """Serve `GET /brief-data.json`: today's brief only by default, full archive on `?complet=1`."""
    data_path = page_path.with_name("brief-data.json")
    if not data_path.is_file():
        handler.reply(HTTPStatus.NOT_FOUND, b"{}")
        return
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(raw_path).query)
    wants_full = query.get("complet", [""])[0] == "1"
    wants_gzip = accepts_gzip_fn(handler.headers.get("Accept-Encoding"))
    try:
        if wants_full:
            raw = data_path.read_bytes()
            body = gzip.compress(raw, GZIP_LEVEL, mtime=0) if wants_gzip else raw
            _send_response(handler, body, content_type=JSON_CONTENT_TYPE, cache_control="no-store", gzipped=wants_gzip)
            return
        compressed = _today_brief_gzip(data_path)
    except (OSError, ValueError):
        handler.reply(HTTPStatus.INTERNAL_SERVER_ERROR, b"{}")
        return
    if wants_gzip:
        _send_response(handler, compressed, content_type=JSON_CONTENT_TYPE, cache_control="no-store", gzipped=True)
        return
    _send_response(
        handler, gzip.decompress(compressed), content_type=JSON_CONTENT_TYPE, cache_control="no-store", gzipped=False
    )


def _serve_hashed_asset(
    handler: HttpHandler, clean_path: str, bundle: PreparedShellBundle, accepts_gzip_fn: Callable[[str | None], bool]
) -> None:
    """Serve `/assets/app.<hash>.{css,js}` with immutable caching, or 404 on unknown hash."""
    assets = bundle.assets
    wants_gzip = accepts_gzip_fn(handler.headers.get("Accept-Encoding"))
    if assets and clean_path == assets.css_path:
        body = bundle.css_gzip if wants_gzip else assets.css_bytes
        _send_response(
            handler, body, content_type=CSS_CONTENT_TYPE, cache_control=IMMUTABLE_CACHE_CONTROL, gzipped=wants_gzip
        )
        return
    if assets and clean_path == assets.js_path:
        body = bundle.js_gzip if wants_gzip else assets.js_bytes
        _send_response(
            handler, body, content_type=JS_CONTENT_TYPE, cache_control=IMMUTABLE_CACHE_CONTROL, gzipped=wants_gzip
        )
        return
    handler.reply(HTTPStatus.NOT_FOUND, b"{}")


def try_shell_or_pwa_route(
    handler: HttpHandler,
    raw_path: str,
    clean_path: str,
    page_path: Path,
    accepts_gzip_fn: Callable[[str | None], bool],
    *,
    root: Path = ROOT,
) -> bool:
    """Handle the split shell, versioned assets, brief JSON, and PWA endpoints; False otherwise."""
    if clean_path == "/brief-data.json":
        _serve_brief_data(handler, raw_path, page_path, accepts_gzip_fn)
        return True
    if clean_path.startswith("/assets/app."):
        _serve_hashed_asset(handler, clean_path, get_shell_bundle(root), accepts_gzip_fn)
        return True
    if clean_path == "/manifest.webmanifest":
        assets = get_shell_bundle(root).assets
        if assets:
            _send_response(
                handler, assets.manifest_bytes, content_type=MANIFEST_CONTENT_TYPE, cache_control=MANIFEST_CACHE_CONTROL
            )
            return True
    if clean_path == "/sw.js":
        assets = get_shell_bundle(root).assets
        if assets:
            _send_response(
                handler,
                assets.sw_bytes,
                content_type=JS_CONTENT_TYPE,
                cache_control="no-store",
                extra_headers=(("Service-Worker-Allowed", "/"),),
            )
            return True
    if clean_path == "/logo.svg":
        logo = asset_path("logo.svg", root=root)
        if logo.is_file():
            _send_response(handler, logo.read_bytes(), content_type="image/svg+xml", cache_control=ICON_CACHE_CONTROL)
            return True
    if (raw_path == "/" or raw_path.startswith("/?")) and page_path.with_name("brief-data.json").is_file():
        bundle = get_shell_bundle(root)
        assets = bundle.assets
        if assets:
            wants_gzip = accepts_gzip_fn(handler.headers.get("Accept-Encoding"))
            body = bundle.shell_gzip if wants_gzip else assets.shell_html_bytes
            _send_response(handler, body, content_type=HTML_CONTENT_TYPE, cache_control="no-store", gzipped=wants_gzip)
            return True
    return False
