"""Assemble the lightweight HTML shell, hashed static CSS/JS assets, PWA manifest and Service Worker.

`build_site.py` still writes standalone `brief.html` for static exports (`--publier`) and fallback, while
`server.py` serves this split shell so mobile browsers cache CSS and JS across reloads (`immutable`) and
fetch only today's compact JSON data in parallel.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from build.assemble import CSS_MARKER, assemble_template, collect_sources, inline_boot_script
from build.slim_sources import slim_css, slim_js
from core.paths import ROOT, template_path

ASSET_HASH_CHARS = 12
TEMPLATE_HASH_CHARS = 12
TEMPLATE_HASH_MARKER = "__GABARIT__"
SERVICE_WORKER_TEMPLATE = "service-worker.js"
INLINE_STYLE_BLOCK = f"<style>\n{CSS_MARKER}\n</style>"
DATA_SCRIPT_BLOCK = '<script type="application/json" id="data">\n<!--DONNEES-->\n</script>'

_MAIN_SCRIPT_PATTERN = re.compile(
    r"<script>\s*// Every POST to server\.py must include this header.*?</script>",
    re.S,
)


@dataclass(slots=True, frozen=True)
class ShellAssets:
    """Immutable snapshot of the split web shell and its versioned assets for one source revision."""

    template_hash: str
    css_hash: str
    js_hash: str
    css_path: str
    js_path: str
    css_bytes: bytes
    js_bytes: bytes
    shell_html_bytes: bytes
    manifest_bytes: bytes
    sw_bytes: bytes


def _short_sha256(payload: bytes) -> str:
    """First 12 hex characters of SHA-256, used as content-addressed asset fingerprint."""
    return hashlib.sha256(payload).hexdigest()[:ASSET_HASH_CHARS]


def _build_app_js(js_sources: str) -> str:
    """Wrap the concatenated frontend modules in `window.__rkStartApp(DATA)` with parallel fetch boot."""
    return (
        "// Every POST to server.py must include this header; otherwise the server rejects cross-origin web pages.\n"
        "(() => {\n"
        "  const nativeFetch = window.fetch;\n"
        "  window.fetch = (url, options) => {\n"
        "    let opts = options;\n"
        "    if (opts && opts.method === 'POST' && String(url).charAt(0) === '/') {\n"
        "      const headers = new Headers(opts.headers);\n"
        "      headers.set('X-Dashboard', '1');\n"
        "      opts = Object.assign({}, opts, { headers });\n"
        "    }\n"
        "    return nativeFetch.call(window, url, opts);\n"
        "  };\n"
        "})();\n"
        "window.__rkStartApp = (DATA) => {\n"
        "  var PUBLIE = false;\n"
        "  window.__rkOwner = DATA.proprietaire;\n"
        "  window.__rkChatModels = DATA.discussion;\n"
        "  let briefs = DATA.briefs;\n"
        "  let dayIndex = 0;\n"
        "  let themeIndex = 0;\n"
        f"  {js_sources}\n"
        "  try {\n"
        "    renderBrief(rkInitialTabId());\n"
        "    rkApplyHashRoute(rkParseHashRoute());\n"
        "    initLiveSync();\n"
        "  } catch (bootError) {\n"
        "    if (window.__rkReportBootError) window.__rkReportBootError(bootError, 'boot');\n"
        "    throw bootError;\n"
        "  }\n"
        "};\n"
        "(() => {\n"
        "  const pending = window.__rkDataPromise;\n"
        "  if (!pending) return;\n"
        "  pending\n"
        "    .then((data) => {\n"
        "      window.__rkStartApp(data);\n"
        "    })\n"
        "    .catch((dataError) => {\n"
        "      if (window.__rkReportBootError) window.__rkReportBootError(dataError, 'data');\n"
        "      throw dataError;\n"
        "    });\n"
        "})();\n"
    )


def _build_shell_head_preload(css_path: str) -> str:
    """Stylesheet link, parallel data fetch, and secure-context Service Worker registration."""
    return (
        f'<link rel="stylesheet" href="{css_path}">\n'
        "<script>\n"
        "window.__rkDataPromise = fetch('/brief-data.json', { cache: 'no-store' }).then((response) => {\n"
        "  if (!response.ok) throw new Error('Données indisponibles (HTTP ' + response.status + ')');\n"
        "  return response.json();\n"
        "});\n"
        "if ('serviceWorker' in navigator && window.isSecureContext) {\n"
        "  window.addEventListener('load', () => {\n"
        "    navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {});\n"
        "  });\n"
        "}\n"
        "</script>"
    )


def _build_manifest_bytes() -> bytes:
    """Web App Manifest for standalone Home Screen installation on iOS and desktop."""
    manifest = {
        "name": "Dashboard perso",
        "short_name": "Dashboard",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#FFFFFF",
        "theme_color": "#2F55D4",
        "icons": [
            {"src": "/apple-touch-icon.png", "sizes": "180x180", "type": "image/png", "purpose": "any"},
            {"src": "/logo.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"},
        ],
    }
    return json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")


def _build_service_worker_bytes(template_hash: str, css_path: str, js_path: str) -> bytes:
    """Service Worker caching only the code shell and immutable assets, never personal data."""
    precache = json.dumps(["/", css_path, js_path, "/manifest.webmanifest", "/apple-touch-icon.png", "/logo.svg"])
    script = template_path(SERVICE_WORKER_TEMPLATE).read_text(encoding="utf-8")
    return script.replace("__TEMPLATE_HASH__", template_hash).replace("__PRECACHE_URLS__", precache).encode("utf-8")


def build_shell_assets(root: Path = ROOT) -> ShellAssets:
    """Build the split HTML shell, hashed CSS/JS bundles, PWA manifest and Service Worker from `root`."""
    tpl = template_path("brief-template.html", root=root)
    raw_template = inline_boot_script(tpl.read_text(encoding="utf-8"), root)
    css_text = slim_css(collect_sources(root / "src" / "css", ".css"))
    js_sources = slim_js(collect_sources(root / "src" / "js", ".js"))

    # Keep the exact template hash contract shared with build_pipeline/output.py (`__GABARIT__`).
    inline_template = assemble_template(root)
    template_hash = hashlib.md5(inline_template.encode("utf-8")).hexdigest()[:TEMPLATE_HASH_CHARS]

    css_bytes = css_text.encode("utf-8")
    js_bytes = _build_app_js(js_sources).encode("utf-8")
    css_hash = _short_sha256(css_bytes)
    js_hash = _short_sha256(js_bytes)
    css_path = f"/assets/app.{css_hash}.css"
    js_path = f"/assets/app.{js_hash}.js"

    if INLINE_STYLE_BLOCK not in raw_template or DATA_SCRIPT_BLOCK not in raw_template:
        raise ValueError("brief-template.html is missing expected style or data markers")
    shell_html = raw_template.replace('<html lang="fr">', '<html lang="fr" data-shell="1">', 1)
    shell_html = shell_html.replace(TEMPLATE_HASH_MARKER, template_hash, 1)
    shell_html = shell_html.replace(INLINE_STYLE_BLOCK, _build_shell_head_preload(css_path), 1)
    shell_html = shell_html.replace(DATA_SCRIPT_BLOCK, "", 1)
    shell_html, replaced = _MAIN_SCRIPT_PATTERN.subn(
        f'<script src="{js_path}" defer></script>',
        shell_html,
        count=1,
    )
    if replaced != 1:
        raise ValueError("brief-template.html is missing the main boot script block")

    return ShellAssets(
        template_hash=template_hash,
        css_hash=css_hash,
        js_hash=js_hash,
        css_path=css_path,
        js_path=js_path,
        css_bytes=css_bytes,
        js_bytes=js_bytes,
        shell_html_bytes=shell_html.encode("utf-8"),
        manifest_bytes=_build_manifest_bytes(),
        sw_bytes=_build_service_worker_bytes(template_hash, css_path, js_path),
    )
