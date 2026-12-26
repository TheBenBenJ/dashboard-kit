"""Template assembly and JavaScript syntax validation (`node --check`).

Shared by `build_site.py` and `tools/capture.py` so every build and capture uses the exact same assembled HTML from
`brief-template.html` + `src/`.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

from core.addons import addon_folders
from core.json_store import write_json_atomic
from core.paths import ROOT, asset_path, cache_path, template_path

logger = logging.getLogger(__name__)

CSS_MARKER = "/* {{SRC_CSS}} */"
JS_MARKER = "/* {{SRC_JS}} */"
# The script that paints the loading shapes before the stylesheet's screens and the application: always inlined.
BOOT_MARKER = "/* {{SRC_BOOT}} */"
SUBDIRS = ("core", "blocks")
CHECKED_JS_SUBDIRS = ("boot", *SUBDIRS)
# Files that only document the code (JSDoc typedefs): syntax-checked like the others, never shipped in the page.
DOCUMENTATION_ONLY = frozenset({"00-types.js"})
# Under data/cache: the fingerprint of the last JavaScript that passed every `node --check`.
JS_CHECK_STAMP = "js-check.json"
# Logos kept in assets/brands, by the marker that stands for them in the JavaScript.
BRAND_LOGOS = {
    "__WHATSAPP_LOGO_BASE64__": "whatsapp.svg",
    "__PEUGEOT_LOGO_BASE64__": "peugeot.svg",
    "__GARMIN_PACING_LOGO_BASE64__": "garmin-pacing.png",
    "__APPLE_MESSAGES_LOGO_BASE64__": "apple-messages.jpg",
    "__CARTE_VITALE_LOGO_BASE64__": "carte-vitale.webp",
}
GLOW_MARKER = re.compile(r"__([A-Z_]+)_GLOW_BASE64__")
FOOTBALL_PITCH_MARKER = "__FOOTBALL_PITCH_BASE64__"
# Files the stylesheet carries, by the marker that stands for them in `src/css`.
STYLE_FILES = {
    FOOTBALL_PITCH_MARKER: "sports/football-pitch.jpg",
    "__GEIST_LATIN_BASE64__": "fonts/geist-latin.woff2",
    "__GEIST_LATIN_EXT_BASE64__": "fonts/geist-latin-ext.woff2",
}


def _embedded(*parts: str, root: Path) -> str:
    """A picture or a font in base64; nothing when it is not installed: the page then does without it."""
    path = asset_path(*parts, root=root)
    return base64.b64encode(path.read_bytes()).decode("ascii") if path.exists() else ""


def _embed_brand_logos(text: str, root: Path) -> str:
    """Replace the marker of each kept logo with its file, so that the page asks no other site for it."""
    for marker, name in BRAND_LOGOS.items():
        if marker in text:
            text = text.replace(marker, _embedded("brands", name, root=root))
    return text


def _embed_style_files(text: str, root: Path) -> str:
    """Replace the marker of the page's font and of the turf with the file, so that the stylesheet comes complete."""
    for marker, name in STYLE_FILES.items():
        if marker in text:
            text = text.replace(marker, _embedded(name, root=root))
    return text


def _embed_brand_glows(text: str, root: Path) -> str:
    """Replace `__APPLE_HEALTH_GLOW_BASE64__` with `apple-health-glow.webp`, and so on for every glow a script names.

    The file name comes from the marker so that a new card backdrop needs no change here.
    """
    return GLOW_MARKER.sub(
        lambda marker: _embedded("brands", f"{marker[1].lower().replace('_', '-')}-glow.webp", root=root), text
    )


def added_files(suffix: str, root: Path = ROOT) -> list[Path]:
    """The scripts (`.js`) or styles (`.css`) of the modules added to this program; none for another tree."""
    if root.resolve() != ROOT.resolve():
        return []
    kind = suffix.removeprefix(".")
    return [path for folder in addon_folders() for path in (folder / kind).glob(f"*{suffix}")]


def page_files(base_dir: Path, suffix: str) -> list[Path]:
    """The files of the page in the order it loads them: `core/`, then `blocks/` and the added modules', by name.

    A module's files sit among the blocks: `addons/admin/css/07b-office.css` keeps its rank in the cascade.
    """
    core, blocks = ([path for path in (base_dir / sub).glob(f"*{suffix}") if path.is_file()] for sub in SUBDIRS)
    blocks += added_files(suffix, base_dir.parent.parent)
    return sorted(core) + sorted(blocks, key=lambda path: path.name)


def source_label(path: Path, root: Path = ROOT) -> str:
    """The path of a page file as shown in the page and in the checks; a module kept elsewhere starts at its folder."""
    return (path.relative_to(root) if path.is_relative_to(root) else path.relative_to(path.parents[2])).as_posix()


def collect_sources(base_dir: Path, suffix: str) -> str:
    """Concatenate the files of the page (see `page_files`)."""
    chunks: list[str] = []
    root = base_dir.parent.parent
    for path in page_files(base_dir, suffix):
        if path.name in DOCUMENTATION_ONLY:
            continue
        text = path.read_text(encoding="utf-8").strip()
        if suffix == ".js":
            text = _embed_brand_glows(_embed_brand_logos(text, root), root)
        else:
            text = _embed_style_files(text, root)
        if text:
            chunks.append(f"/* === {source_label(path, root)} === */\n{text}")
    return "\n\n".join(chunks)


def inline_boot_script(template: str, root: Path = ROOT) -> str:
    """Inject `src/js/boot/*.js` at its marker, in the standalone page and in the shell alike."""
    if BOOT_MARKER not in template:
        return template
    sources = [path.read_text(encoding="utf-8").strip() for path in sorted((root / "src" / "js" / "boot").glob("*.js"))]
    return template.replace(BOOT_MARKER, "\n\n".join(sources), 1)


def assemble_template(root: Path = ROOT) -> str:
    """Read `templates/brief-template.html` and inject `src/css` and `src/js` at their markers."""
    tpl = template_path("brief-template.html", root=root)
    if root != ROOT and not tpl.exists():
        tpl = root / "brief-template.html"
    template = inline_boot_script(tpl.read_text(encoding="utf-8"), root)
    if CSS_MARKER in template:
        css = collect_sources(root / "src" / "css", ".css")
        template = template.replace(CSS_MARKER, css, 1)
    if JS_MARKER in template:
        js = collect_sources(root / "src" / "js", ".js")
        template = template.replace(JS_MARKER, js, 1)
    return template


class _ScriptExtractor(HTMLParser):
    """Extract executable `<script>` blocks (excluding `application/json`)."""

    def __init__(self) -> None:
        """Start with no script collected; `scripts` receives `(first line, source)` pairs."""
        super().__init__(convert_charrefs=False)
        self.scripts: list[tuple[int, str]] = []
        self._in_script = False
        self._start_line = 0
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Open a script buffer for executable scripts only (JSON data blocks are not code)."""
        if tag.lower() != "script":
            return
        attr_map = {key.lower(): (val or "").lower() for key, val in attrs}
        script_type = attr_map.get("type", "").strip()
        if script_type in ("application/json", "application/ld+json"):
            return
        self._in_script = True
        self._start_line = self.getpos()[0]
        self._buf = []

    def handle_data(self, data: str) -> None:
        """Collect the text of the script being read."""
        if self._in_script:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        """Close the script buffer and keep it when it holds code."""
        if tag.lower() == "script" and self._in_script:
            code = "".join(self._buf)
            if code.strip():
                self.scripts.append((self._start_line, code))
            self._in_script = False
            self._buf = []


def extract_scripts(html: str) -> list[tuple[int, str]]:
    """Return `(start_line, code)` for each non-JSON `<script>` in `html`."""
    parser = _ScriptExtractor()
    parser.feed(html)
    parser.close()
    return parser.scripts


def _run_node_check(node_bin: str, js_path: Path, label: str) -> None:
    proc = subprocess.run([node_bin, "--check", str(js_path)], capture_output=True, text=True)
    if proc.returncode != 0:
        sys.stderr.write(f"JS syntax check failed ({label}):\n")
        if proc.stderr:
            sys.stderr.write(proc.stderr.rstrip() + "\n")
        if proc.stdout:
            sys.stderr.write(proc.stdout.rstrip() + "\n")
        sys.exit(1)


def checked_js_files(root: Path = ROOT) -> list[Path]:
    """The non-empty scripts of `src/js/{boot,core,blocks}` and of the modules, in check order, for checks and stamp."""
    files: list[Path] = []
    js_root = root / "src" / "js"
    for sub in CHECKED_JS_SUBDIRS:
        folder = js_root / sub
        if not folder.is_dir():
            continue
        files.extend(path for path in sorted(folder.glob("*.js")) if path.is_file() and path.stat().st_size > 0)
    files.extend(path for path in sorted(added_files(".js", root)) if path.stat().st_size > 0)
    return files


def validate_js_files(root: Path = ROOT) -> None:
    """Run `node --check` on every JS file under `src/js/`."""
    node_bin = shutil.which("node")
    if not node_bin:
        sys.stderr.write("Warning: node not found, skipping JS syntax validation.\n")
        return
    for path in checked_js_files(root):
        _run_node_check(node_bin, path, source_label(path, root))


def validate_html_scripts(html: str, label: str = "brief.html") -> None:
    """Extract every executable `<script>` from `html` and validate it with `node --check`."""
    node_bin = shutil.which("node")
    if not node_bin:
        sys.stderr.write("Warning: node not found, skipping HTML <script> syntax validation.\n")
        return
    scripts = extract_scripts(html)
    for idx, (line_no, code) in enumerate(scripts, 1):
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tmp:
            tmp.write(code)
            tmp_path = Path(tmp.name)
        try:
            _run_node_check(node_bin, tmp_path, f"{label} <script #{idx} at line {line_no}>")
        finally:
            tmp_path.unlink(missing_ok=True)


def js_check_fingerprint(node_bin: str, html: str, root: Path = ROOT) -> str:
    """sha256 of what the `node --check` verdicts depend on: node itself, the src/js files and the page's scripts.

    The scripts are those `validate_html_scripts` checks. The data sits in an `application/json` script, which
    `extract_scripts` leaves out, so a new build of the same code gives the same fingerprint. Each part is
    length-prefixed so that two different inputs cannot hash alike by moving bytes from one part to the next.
    """
    digest = hashlib.sha256()
    node_stat = os.stat(node_bin)
    digest.update(f"node {os.path.realpath(node_bin)} {node_stat.st_size} {node_stat.st_mtime_ns}\n".encode())
    for path in checked_js_files(root):
        content = path.read_bytes()
        digest.update(f"file {source_label(path, root)} {len(content)}\n".encode())
        digest.update(content)
    for _, code in extract_scripts(html):
        encoded = code.encode("utf-8")
        digest.update(f"script {len(encoded)}\n".encode())
        digest.update(encoded)
    return digest.hexdigest()


def _last_checked_fingerprint() -> str | None:
    """The fingerprint the last successful check recorded; None (so: check) when the stamp is missing or unreadable."""
    stamp_path = cache_path(JS_CHECK_STAMP)
    try:
        stamp = json.loads(stamp_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        logger.warning("JS check stamp %s unreadable, checking again: %s", stamp_path, error)
        return None
    fingerprint = stamp.get("fingerprint") if isinstance(stamp, dict) else None
    return fingerprint if isinstance(fingerprint, str) else None


def _record_checked_fingerprint(fingerprint: str) -> None:
    """Remember a check that passed; failing to write the stamp only means the next build checks again."""
    try:
        write_json_atomic(cache_path(JS_CHECK_STAMP, ensure=True), {"fingerprint": fingerprint})
    except OSError as error:
        logger.warning("JS check stamp %s not written, the next build checks again: %s", JS_CHECK_STAMP, error)


def validate_page_javascript(html: str, root: Path = ROOT, label: str = "brief.html") -> None:
    """`validate_js_files` then `validate_html_scripts`, skipped when this exact JavaScript already passed them.

    Why: they start one node process per src/js file and per page script (3.1 s of every build on the server), and
    every refresh pass rebuilds the page while the code changes only a few times a day. The stamp is written only
    after both checks passed (a failing check exits first), so broken code is checked, and fails, on every build
    until it is fixed. Without node, both checks print their warning as before and nothing is recorded.
    """
    node_bin = shutil.which("node")
    fingerprint = js_check_fingerprint(node_bin, html, root) if node_bin else None
    if fingerprint is not None and fingerprint == _last_checked_fingerprint():
        return
    validate_js_files(root)
    validate_html_scripts(html, label)
    if fingerprint is not None:
        _record_checked_fingerprint(fingerprint)
