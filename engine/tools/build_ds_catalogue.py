#!/usr/bin/env python3
"""Generate the Dashboard perso Design System catalogue (HTML + PDF).

Builds standalone, self-contained HTML review books and vector PDFs directly from
the real CSS (`src/css/`) and real JS component builders (`src/js/`) of the
Dashboard, aligned with `design-system/DESIGN_SYSTEM.md`.

Output directory: `design-system/catalogue/`
  - index.html
  - 01-fondations-tokens.{html,pdf}
  - 02-controles-navigation.{html,pdf}
  - 03-cartes-listes-fiches.{html,pdf}
  - 04-graphiques-dataviz.{html,pdf}
  - 05-pictos-marques-exceptions.{html,pdf}
  - 06-catalogue-complet.{html,pdf}

Usage:
  python3 tools/build_ds_catalogue.py           # HTML + PDF
  python3 tools/build_ds_catalogue.py --html    # HTML only
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from build.assemble import collect_sources, validate_html_scripts  # noqa: E402

OUT_DIR = ROOT / "design-system" / "catalogue"
ASSETS_DIR = Path(__file__).resolve().parent / "ds_catalogue_assets"
BUILD_DATE = "2 décembre 2026"

SVG_FILTERS = (ASSETS_DIR / "svg_filters.html").read_text(encoding="utf-8")
CATALOGUE_CSS = (ASSETS_DIR / "catalogue.css").read_text(encoding="utf-8")
SHOWCASE_JS = (ASSETS_DIR / "showcase.js").read_text(encoding="utf-8")
BRAND_LOGO_SVG = (ASSETS_DIR / "brand_logo.svg").read_text(encoding="utf-8")

DOCUMENTS: list[dict[str, Any]] = [
    {
        "slug": "01-fondations-tokens",
        "num": "01",
        "title": "Fondations, Règles & Tokens",
        "short": "Fondations & Tokens",
        "subtitle": (
            "Les 9 règles de la charte, palettes clair/sombre, couleurs des données, "
            "typographie Geist, rayons, reliefs et formatage des dates."
        ),
        "sections": ["fondations"],
    },
    {
        "slug": "02-controles-navigation",
        "num": "02",
        "title": "Contrôles, Boutons & Navigation",
        "short": "Contrôles & Navigation",
        "subtitle": (
            "Boutons canoniques, interrupteurs, segments, badges d’état sans pastille, "
            "compteurs, champs, onglets A1/A2 et menu latéral."
        ),
        "sections": ["controles"],
    },
    {
        "slug": "03-cartes-listes-fiches",
        "num": "03",
        "title": "Conteneurs, Bandeaux, Listes & Fiches",
        "short": "Cartes, Listes & Fiches",
        "subtitle": (
            "Cadres de blocs, bandeaux de gros chiffres (standard et à plat), listes à filets, "
            "colonnes, lectures du jour et fiches modales / bottom-sheet."
        ),
        "sections": ["conteneurs"],
    },
    {
        "slug": "04-graphiques-dataviz",
        "num": "04",
        "title": "Graphiques & Mini-visuels",
        "short": "Graphiques & Dataviz",
        "subtitle": (
            "Anneaux modèle Budget, anneaux batteries, barres verticales et horizontales, "
            "courbes pleines, sparklines de cours et mini-visuels de cases."
        ),
        "sections": ["graphiques"],
    },
    {
        "slug": "05-pictos-marques-exceptions",
        "num": "05",
        "title": "Pictogrammes, Marques & Exceptions",
        "short": "Pictos & Exceptions",
        "subtitle": (
            "Bibliothèque complète des pictos pleins Phosphor (B1), logos de marque, "
            "feuille de date et exceptions assumées (Télécommande, Budget Bankin’, Agenda)."
        ),
        "sections": ["pictos"],
    },
    {
        "slug": "06-catalogue-complet",
        "num": "00",
        "title": "Catalogue complet de revue & challenge",
        "short": "Catalogue complet",
        "subtitle": (
            "Dossier intégral réunissant les 5 cahiers, la matrice Canonique vs Déprécié "
            "et la synthèse des points à challenger."
        ),
        "sections": ["fondations", "controles", "conteneurs", "graphiques", "pictos", "synthese"],
    },
]


def _skip_whitespace(css_text: str, i: int, n: int) -> int:
    """Skip whitespace and return next non-whitespace position."""
    while i < n and css_text[i].isspace():
        i += 1
    return i


def _find_body_end(css_text: str, brace: int, n: int) -> tuple[str, int]:
    """Find matching closing brace and return (body, end_position)."""
    depth = 1
    j = brace + 1
    while j < n and depth > 0:
        if css_text[j] == "{":
            depth += 1
        elif css_text[j] == "}":
            depth -= 1
        j += 1
    return css_text[brace + 1 : j - 1], j


def _process_rule(
    header: str,
    body: str,
    matched: list[str],
    recurse: Callable[[str], list[str]],
) -> None:
    """Handle at-rules and dark-theme rules."""
    if header.startswith("@"):
        if header.startswith(("@media", "@supports", "@container")):
            inner = recurse(body)
            if inner:
                matched.append(f"{header} {{\n" + "\n".join(inner) + "\n}")
        return
    if "data-theme" in header and "dark" in header and ":not(" not in header:
        new_sels = _rewrite_dark_selectors(header)
        if new_sels:
            matched.append(f"{', '.join(new_sels)} {{{body}}}")


def _process_chunk(css_text: str) -> list[str]:
    """Parse CSS text, extract dark-theme rules, and return rewritten rules."""
    matched: list[str] = []
    i = 0
    n = len(css_text)
    while i < n:
        i = _skip_whitespace(css_text, i, n)
        if i >= n:
            break
        brace = css_text.find("{", i)
        if brace == -1:
            break
        header = css_text[i:brace].strip()
        body, end_pos = _find_body_end(css_text, brace, n)
        i = end_pos
        _process_rule(header, body, matched, _process_chunk)
    return matched


def _rewrite_dark_selectors(header: str) -> list[str]:
    """Rewrite comma-separated selectors that target dark theme."""
    new_sels: list[str] = []
    for sel in header.split(","):
        s = sel.strip()
        if "data-theme" not in s or "dark" not in s:
            continue
        s2 = re.sub(
            r"(?::root|html)?\[data-theme=['\"]dark['\"]\]\s*body\.rk\b",
            "body.rk .ds-dark",
            s,
        )
        s2 = re.sub(
            r"(?::root|html)?\[data-theme=['\"]dark['\"]\]",
            ".ds-dark",
            s2,
        )
        new_sels.append(s2)
    return new_sels


def extract_dark_scoped_css(raw_css: str) -> str:
    """Duplicate every CSS rule targeting dark theme onto `.ds-dark` so Light and Dark previews
    can render authentically side-by-side inside a single page and PDF.
    """
    clean = re.sub(r"/\*.*?\*/", "", raw_css, flags=re.S)
    out: list[str] = _process_chunk(clean)
    base = """
body.rk .ds-dark {
  color-scheme: dark;
  background: var(--rk-fond, #0a0a0a);
  color: var(--rk-texte, #fafafa);
}
"""
    return base + "\n".join(out)


def build_topbar(active_slug: str) -> str:
    """Build the shared top navigation bar HTML for catalogue pages."""
    links = [f'<a href="index.html" class="{"active" if active_slug == "index" else ""}">Index</a>']
    for doc in DOCUMENTS:
        cls = "active" if doc["slug"] == active_slug else ""
        label = doc["num"] if doc["num"] != "00" else "Tout"
        links.append(f'<a href="{doc["slug"]}.html" class="{cls}">{label} · {doc["short"]}</a>')
    pdf_btn = ""
    if active_slug != "index":
        pdf_btn = f'<a class="ds-tool-btn primary" href="{active_slug}.pdf" target="_blank">PDF ↓</a>'
    return f"""<header class="ds-topbar">
  <a class="ds-brand" href="index.html">
    {BRAND_LOGO_SVG}
    <b>dashboard</b><span>design system</span>
  </a>
  <nav class="ds-nav-links">{"".join(links)}</nav>
  <div class="ds-topbar-tools">
    <button type="button" class="ds-tool-btn" id="ds-toggle-accent">Accent : A1</button>
    <button type="button" class="ds-tool-btn" id="ds-toggle-theme">Mode sombre</button>
    {pdf_btn}
  </div>
</header>"""


def build_doc_html(doc: dict[str, Any], app_css: str, dark_scoped_css: str, app_js: str) -> str:
    """Build a standalone HTML document for one Design System catalogue book."""
    kicker = "Dossier complet" if doc["num"] == "00" else f"Cahier {doc['num']} / 05"
    sections_json = json.dumps(doc["sections"])
    return f"""<!doctype html>
<html lang="fr" data-theme="light" class="rk-pret">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{doc["title"]} — Design System Dashboard perso</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
{app_css}
/* === Scoped Dark Preview === */
{dark_scoped_css}
{CATALOGUE_CSS}
</style>
</head>
<body class="rk ds-doc">
{SVG_FILTERS}
{build_topbar(doc["slug"])}
<main class="ds-wrap">
  <section class="ds-cover">
    <div class="ds-cover-top">
      <div class="ds-cover-brand">
        {BRAND_LOGO_SVG}
        <span>Dashboard perso · Design System</span>
      </div>
      <span class="ds-kicker">{kicker}</span>
    </div>
    <h1>{doc["title"]}</h1>
    <p class="ds-lead">{doc["subtitle"]}</p>
    <div class="ds-meta-row">
      <span>Généré le <b>{BUILD_DATE}</b></span>
      <span>Source : <b>DESIGN_SYSTEM.md + src/css + src/js</b></span>
      <span>Rendu : <b>composants réels (Clair &amp; Sombre)</b></span>
      <span>Objectif : <b>visualisation &amp; challenge design</b></span>
    </div>
  </section>
  <div id="ds-root"></div>
</main>
<script>
(() => {{
  const DATA = {{ briefs: [{{ date: '2026-11-24', themes: [] }}] }};
  const FOLDER = '/Users/camille/dashboard';
  var PUBLIE = false;
  let briefs = DATA.briefs;
  let dayIndex = 0;
  let themeIndex = 0;
  {app_js}
  {SHOWCASE_JS}
  window.DS_MOUNT({sections_json});
}})();
</script>
</body>
</html>
"""


def build_index_html(app_css: str, dark_scoped_css: str) -> str:
    """Build the landing index.html linking all 6 Design System catalogue books."""
    cards: list[str] = []
    ordered = [DOCUMENTS[-1]] + DOCUMENTS[:-1]
    for doc in ordered:
        is_feat = doc["num"] == "00"
        kicker = "Dossier tout-en-un · 5 cahiers + matrice" if is_feat else f"Cahier {doc['num']} / 05"
        cards.append(f"""<article class="ds-index-card {"featured" if is_feat else ""}">
  <div><span class="ds-kicker">{kicker}</span></div>
  <h3>{doc["title"]}</h3>
  <p>{doc["subtitle"]}</p>
  <div class="ds-index-actions">
    <a class="ds-tool-btn primary" href="{doc["slug"]}.html">Ouvrir HTML interactif →</a>
    <a class="ds-tool-btn" href="{doc["slug"]}.pdf" target="_blank">Télécharger PDF</a>
  </div>
</article>""")

    lead = (
        "Chaque cahier est généré directement depuis les vrais styles (<code>src/css/</code>) "
        "et les vrais constructeurs JavaScript (<code>src/js/</code>) du Dashboard perso, "
        "en thèmes <b>Clair</b> et <b>Sombre</b>, avec des points de challenge ciblés "
        "pour faire relire et critiquer l’interface."
    )
    bullet_global = (
        "<b>Revue globale rapide (PDF unique)</b> : partager <code>06-catalogue-complet.pdf</code> "
        "qui rassemble fondations, contrôles, conteneurs, dataviz, pictos, exceptions et matrice de migration."
    )
    bullet_theme = (
        "<b>Atelier ciblé par thème</b> : envoyer uniquement le cahier concerné "
        "(ex. <code>04-graphiques-dataviz.pdf</code> pour challenger la dataviz, "
        "ou <code>02-controles-navigation.pdf</code> pour trancher A1 vs A2 et la suppression des pastilles)."
    )
    bullet_live = (
        "<b>Test interactif en direct</b> : ouvrir les fichiers <code>.html</code> pour tester les switches, "
        "segments, boutons de confirmation 4 s, bascule A1/A2, mode sombre et modales "
        "<code>rkFiche</code> / <code>rkInfo</code>."
    )

    return f"""<!doctype html>
<html lang="fr" data-theme="light" class="rk-pret">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Catalogue du Design System — Dashboard perso</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
{app_css}
{dark_scoped_css}
{CATALOGUE_CSS}
</style>
</head>
<body class="rk ds-doc">
{build_topbar("index")}
<main class="ds-wrap">
  <section class="ds-cover">
    <div class="ds-cover-top">
      <div class="ds-cover-brand">
        {BRAND_LOGO_SVG}
        <span>Dashboard perso · Design System</span>
      </div>
      <span class="ds-kicker">Portail de revue &amp; challenge</span>
    </div>
    <h1>Catalogue des composants du Design System</h1>
    <p class="ds-lead">{lead}</p>
    <div class="ds-meta-row">
      <span>Date : <b>{BUILD_DATE}</b></span>
      <span>Cahiers : <b>5 thématiques + 1 dossier complet</b></span>
      <span>Formats : <b>HTML interactif + PDF vectoriel A4</b></span>
      <span>Régénération : <b>python3 tools/build_ds_catalogue.py</b></span>
    </div>
  </section>

  <section class="ds-index-grid">
    {"".join(cards)}
  </section>

  <section class="ds-spec">
    <div class="ds-spec-head">
      <div class="ds-spec-title">
        <h3>Mode d’emploi pour une session de challenge</h3>
      </div>
    </div>
    <p class="ds-spec-desc">Deux façons d’utiliser ces documents selon votre interlocuteur :</p>
    <div class="ds-challenge" style="margin-top:0">
      <div class="ds-challenge-h">Revue recommandée</div>
      <ul>
        <li>{bullet_global}</li>
        <li>{bullet_theme}</li>
        <li>{bullet_live}</li>
      </ul>
    </div>
  </section>
</main>
<script>
const thBtn = document.getElementById('ds-toggle-theme');
if (thBtn) thBtn.onclick = () => {{
  const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  document.documentElement.dataset.theme = next;
  thBtn.textContent = next === 'dark' ? 'Mode clair' : 'Mode sombre';
}};
const acBtn = document.getElementById('ds-toggle-accent');
if (acBtn) acBtn.onclick = () => {{
  const on = document.body.classList.toggle('rk-a2');
  acBtn.textContent = on ? 'Accent : A2' : 'Accent : A1';
}};
</script>
</body>
</html>
"""


def render_pdfs_and_verify(out_dir: Path, preview_dir: Path | None = None) -> None:
    """Render every HTML catalogue book to an A4 vector PDF via Playwright."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1240, "height": 900},
            reduced_motion="reduce",
        )
        page = context.new_page()

        errors: list[str] = []
        page.on("pageerror", lambda err: errors.append(f"pageerror: {err}"))

        for doc in DOCUMENTS:
            slug = doc["slug"]
            html_path = out_dir / f"{slug}.html"
            pdf_path = out_dir / f"{slug}.pdf"
            errors.clear()

            page.goto(html_path.as_uri(), wait_until="networkidle")
            page.wait_for_function("() => window.__DS_READY__ === true", timeout=15000)
            page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
            page.wait_for_timeout(300)

            if errors:
                raise RuntimeError(f"JS errors on {slug}.html: {errors}")

            if preview_dir is not None and slug != "06-catalogue-complet":
                preview_dir.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(preview_dir / f"{slug}.png"), full_page=False)

            header_tpl = (
                "<div style='width:100%;font-family:Geist,system-ui,sans-serif;font-size:8px;"
                "color:#737373;padding:0 12mm;display:flex;justify-content:space-between;'>"
                f"<span>Dashboard perso · Design System</span><span>{doc['title']}</span></div>"
            )
            footer_tpl = (
                "<div style='width:100%;font-family:Geist,system-ui,sans-serif;font-size:8px;"
                "color:#737373;padding:0 12mm;display:flex;justify-content:space-between;'>"
                f"<span>Document de visualisation &amp; challenge · {BUILD_DATE}</span>"
                "<span>Page <span class='pageNumber'></span> / <span class='totalPages'></span></span></div>"
            )

            page.emulate_media(media="print")
            page.pdf(
                path=str(pdf_path),
                format="A4",
                print_background=True,
                display_header_footer=True,
                header_template=header_tpl,
                footer_template=footer_tpl,
                margin={"top": "14mm", "bottom": "15mm", "left": "11mm", "right": "11mm"},
            )
            page.emulate_media(media="screen")
            size_kb = pdf_path.stat().st_size / 1024
            log.info("  PDF %-35s (%6.1f KB)", pdf_path.name, size_kb)

        browser.close()


def main() -> None:
    """CLI entrypoint to generate Design System HTML (and optionally PDF) books."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Build Design System HTML & PDF catalogue.")
    parser.add_argument("--html", action="store_true", help="Generate HTML files only (skip PDF export)")
    parser.add_argument("--previews", type=Path, default=None, help="Optional directory to save PNG previews")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    app_css = collect_sources(ROOT / "src" / "css", ".css")
    dark_scoped_css = extract_dark_scoped_css(app_css)
    app_js = collect_sources(ROOT / "src" / "js", ".js")

    log.info("Writing HTML documents into %s ...", OUT_DIR)
    index_html = build_index_html(app_css, dark_scoped_css)
    (OUT_DIR / "index.html").write_text(index_html, encoding="utf-8")
    log.info("  HTML %s", "index.html")

    for doc in DOCUMENTS:
        html = build_doc_html(doc, app_css, dark_scoped_css, app_js)
        out_path = OUT_DIR / f"{doc['slug']}.html"
        out_path.write_text(html, encoding="utf-8")
        if doc["slug"] == "06-catalogue-complet":
            validate_html_scripts(html, label=out_path.name)
        size_kb = out_path.stat().st_size / 1024
        log.info("  HTML %-35s (%6.1f KB)", out_path.name, size_kb)

    if not args.html:
        log.info("Exporting vector PDFs via Playwright ...")
        render_pdfs_and_verify(OUT_DIR, preview_dir=args.previews)

    log.info("Done.")


if __name__ == "__main__":
    main()
