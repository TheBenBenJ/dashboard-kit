#!/usr/bin/env python3
"""Read-only design-system audit (`design-system/DESIGN_SYSTEM.md`) against the live dashboard page.

Usage:
  ~/.local/share/psa-car-controller/venv/bin/python tools/audit_design.py [section ...]

Audits the top bar, every section, every sub-tab, and the Reading view in light mode, dark mode,
the 390 px phone and the 1015 px 9:16 screen without clicking mutating controls. Exits with code 1 on any
violation.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

URL = os.environ.get("AUDIT_URL", "http://127.0.0.1:8765/")
JS_DIR = Path(__file__).with_name("audit_design_js")  # the probes run in the page, one file each

STYLE_AUDIT_JS = (JS_DIR / "style.js").read_text(encoding="utf-8")

MARGINS_AUDIT_JS = (JS_DIR / "margins.js").read_text(encoding="utf-8")

BLUE_TEXT_AUDIT_JS = (JS_DIR / "blue_text.js").read_text(encoding="utf-8")

# Deprecated legacy component classes tracked as non-fatal warnings during migration.
SETTLE_AFTER_NAVIGATION_MS = 1500  # the page animates a tab or a sub-view change before it can be measured
SETTLE_AFTER_VIEW_SWITCH_MS = 1200
SETTLE_AFTER_STYLE_CHANGE_MS = 400
SETTLE_AFTER_LOAD_MS = 2000
MAX_ISSUES_SHOWN = 40
ISSUE_MAX_CHARS = 130
MAX_JS_ERRORS_SHOWN = 5
DESKTOP_VIEWPORT = {"width": 1440, "height": 1000}
MOBILE_VIEWPORT = {"width": 390, "height": 844}
PORTRAIT_VIEWPORT = {"width": 1015, "height": 1800}  # the 9:16 screen, side menu open (CLAUDE.md)
NARROW_VIEWS = (("390 px", MOBILE_VIEWPORT), ("1015 px 9:16", PORTRAIT_VIEWPORT))
# a page wider than its screen scrolls sideways: the classic phone bug, never a design choice
PAGE_OVERFLOW_JS = """() => { const extra = document.documentElement.scrollWidth - document.documentElement.clientWidth;
  return extra > 1 ? ['page scrolls sideways by ' + extra + ' px'] : []; }"""
DEPRECATED_AUDIT_JS = (JS_DIR / "deprecated.js").read_text(encoding="utf-8")

WARNINGS: set[str] = set()


def iter_views(page: Any, requested_sections: list[str]) -> Iterator[tuple[str, str]]:
    """Yield `(label, selector)` for the top bar, every section/sub-tab, and the Reading view."""
    if not requested_sections:
        yield "top bar", ".rk-barre"
    for section in page.evaluate(
        "[...document.querySelectorAll('#scene .diapo')].map(d => d.dataset.rub || 'accueil')"
    ):
        if requested_sections and section not in requested_sections:
            continue
        page.evaluate(
            (
                "(t)=>{const ds=[...document.querySelectorAll('#scene "
                ".diapo')],i=ds.findIndex(d=>(d.dataset.rub||'accueil')===t);"
                "document.querySelectorAll('#onglets .onglet')[i].click()}"
            ),
            section,
        )
        page.wait_for_timeout(SETTLE_AFTER_NAVIGATION_MS)
        parts = page.locator(f'.diapo[data-rub="{section}"] .rk-parties button')
        for idx in range(max(parts.count(), 1)):
            if parts.count():
                parts.nth(idx).click()
            page.wait_for_timeout(SETTLE_AFTER_NAVIGATION_MS)
            label = section + (" › " + parts.nth(idx).text_content() if parts.count() else "")
            yield label, "#scene .diapo.active"
    if not requested_sections:
        page.evaluate("""document.querySelector('.rk-bascule button[data-vue="lecture"]').click()""")
        page.wait_for_timeout(SETTLE_AFTER_VIEW_SWITCH_MS)
        yield "reading", "#rk-lecture"
        page.evaluate("""document.querySelector('#rk-onglets button[data-sous="savoir"]').click()""")
        page.wait_for_timeout(SETTLE_AFTER_VIEW_SWITCH_MS)
        yield "learn", "#rk-lecture"


def say(text: str) -> None:
    """Print one line of the audit report (the output is the tool's interface)."""
    sys.stdout.write(text + "\n")


def inspect_zone(page: Any, cdp: Any, zone: str) -> list[str]:
    """Run style, margin, and accent-text audits at rest and under forced hover via CDP."""
    code = STYLE_AUDIT_JS.replace("ZONE", repr(zone))
    page.evaluate(
        "document.querySelectorAll('.maison-acc-carte,.rk-pc-mpe').forEach(x => "
        "x.classList.add('on')); document.querySelectorAll('.pap-dossier').forEach(x => "
        "x.setAttribute('aria-pressed', 'true'))"
    )
    page.wait_for_timeout(SETTLE_AFTER_STYLE_CHANGE_MS)
    violations = page.evaluate(code) + page.evaluate(MARGINS_AUDIT_JS, zone) + page.evaluate(BLUE_TEXT_AUDIT_JS, zone)
    root_id = cdp.send("DOM.getDocument", {"depth": 0})["root"]["nodeId"]
    node_ids = cdp.send("DOM.querySelectorAll", {"nodeId": root_id, "selector": f"{zone} *"})["nodeIds"]

    def force_pseudo(classes: list[str]) -> None:
        """Force (or release, with an empty list) CSS pseudo-states on every node of the zone."""
        for node_id in node_ids:
            try:
                cdp.send("CSS.forcePseudoState", {"nodeId": node_id, "forcedPseudoClasses": classes})
            except PlaywrightError:  # a node removed since the query, or one the page does not allow to force
                pass

    force_pseudo(["hover"])
    page.wait_for_timeout(SETTLE_AFTER_STYLE_CHANGE_MS)
    hover_issues = page.evaluate(code) + page.evaluate(BLUE_TEXT_AUDIT_JS, zone)
    force_pseudo([])
    WARNINGS.update(page.evaluate(DEPRECATED_AUDIT_JS, zone))
    return violations + [item + " (hover)" for item in hover_issues if item not in violations]


def main() -> int:
    """Audit every requested view (all of them by default) and return the number of issues found."""
    requested = sys.argv[1:]
    total = 0

    def report(name: str, issues: list[str]) -> None:
        """Print one view's verdict and add its issues to the running total."""
        nonlocal total
        total += len(issues)
        say(("✓ " if not issues else "✗ ") + name + ("" if not issues else f": {len(issues)} issue(s)"))
        for issue in issues[:MAX_ISSUES_SHOWN]:
            say("    " + issue[:ISSUE_MAX_CHARS])

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for dark_mode in (False, True):
            suffix = " (dark)" if dark_mode else ""
            page = browser.new_context(
                viewport=DESKTOP_VIEWPORT,
                color_scheme="dark" if dark_mode else "light",
            ).new_page()
            js_errors: list[str] = []
            page.on("pageerror", lambda err: js_errors.append(str(err)))
            if dark_mode:
                page.add_init_script('try{localStorage.setItem("perso:mode","dark")}catch(e){}')
            page.goto(URL)
            page.wait_for_timeout(SETTLE_AFTER_LOAD_MS)
            cdp = page.context.new_cdp_session(page)
            cdp.send("DOM.enable")
            cdp.send("CSS.enable")
            for name, zone in iter_views(page, requested):
                report(name + suffix, inspect_zone(page, cdp, zone))
            if js_errors:
                total += len(js_errors)
                say("\n    ".join(["JS errors:", *js_errors[:MAX_JS_ERRORS_SHOWN]]))

        for label, viewport in NARROW_VIEWS:
            narrow_page = browser.new_context(viewport=viewport).new_page()
            narrow_page.goto(URL)
            narrow_page.wait_for_timeout(SETTLE_AFTER_LOAD_MS)
            for name, zone in iter_views(narrow_page, requested):
                issues = narrow_page.evaluate(MARGINS_AUDIT_JS, zone) + narrow_page.evaluate(PAGE_OVERFLOW_JS)
                report(f"{name} ({label})", issues)
        browser.close()

    if WARNINGS:
        say("\n    ".join(["Warnings (legacy components awaiting migration, non-fatal):", *sorted(WARNINGS)]))
    say("All checks passed." if not total else f"{total} issue(s) to fix or document in DESIGN_SYSTEM.md.")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
