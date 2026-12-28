#!/usr/bin/env python3
"""The glass redesign stays in one revertible layer and keeps what floats legible.

The layer is `src/css/blocks/95-verre.css`, loaded last, every selector starting with `:root` so that it repeats no
selector of an earlier layer. What floats over the content (sheet, menus, tooltips) keeps a nearly opaque glass: a
translucent sheet let the page show through its text. The chart shapes of the redesign (smooth curves, ring parts that
touch with flat ends) are checked, the JavaScript ones run in node. Offline: reads the sources only.

python3 -I tests/test_glass_redesign.py
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
BLOCKS = ROOT / "src" / "css" / "blocks"
GLASS = BLOCKS / "95-verre.css"
GLASS_CHARTS_JS = ROOT / "src" / "js" / "blocks" / "00b-charts-glass.js"
RANKETTA_JS = ROOT / "src" / "js" / "core" / "04-ranketta.js"
CHARTS_JS = ROOT / "src" / "js" / "blocks" / "01e-analysis-charts.js"
FLOATING = (".rk-lect-pan", ".rk-menu", ".bulle")
MIN_FLOATING_OPACITY = 0.9


def _css() -> str:
    """The glass layer without its comments."""
    return re.sub(r"/\*.*?\*/", "", GLASS.read_text(encoding="utf-8"), flags=re.S)


def _selectors(css: str) -> list[str]:
    """Every selector of the style rules (at-rule headers left out), one per comma-separated item."""
    headers = re.findall(r"([^{};]+)\{", css)
    selectors: list[str] = []
    for header in headers:
        header = header.strip()
        if header.startswith("@"):
            continue
        selectors.extend(part.strip() for part in _split_top_level(header) if part.strip())
    return selectors


def _split_top_level(header: str) -> list[str]:
    """A selector list cut at its commas outside parentheses (`:is(a, b:not(c))` stays whole)."""
    parts, depth, start = [], 0, 0
    for index, char in enumerate(header):
        depth += {"(": 1, ")": -1}.get(char, 0)
        if char == "," and depth == 0:
            parts.append(header[start:index])
            start = index + 1
    parts.append(header[start:])
    return parts


def _float_alphas(css: str) -> list[float]:
    """The alpha of every `--v-float` colour (light and dark)."""
    return [float(alpha) for alpha in re.findall(r"--v-float:\s*rgba\([^)]*,\s*([\d.]+)\)", css)]


def _js_function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _js_const(source: str, name: str) -> str:
    """The declaration line of a top-level JavaScript constant."""
    match = re.search(rf"^const {name} = .*?;\n", source, re.M)
    if not match:
        raise AssertionError(f"no constant {name}")
    return match.group(0)


WCAG_AA_TEXT = 4.5  # minimum contrast ratio of a small label
WCAG_AA_BOLD = 3.0  # minimum contrast ratio of bold text and pictograms


def _luminance(color: tuple[float, ...]) -> float:
    """WCAG relative luminance of an sRGB color (0-255 channels)."""
    red, green, blue = (c / 255 / 12.92 if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in color)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(first: tuple[float, ...], second: tuple[float, ...]) -> float:
    """WCAG contrast ratio of two colors, from 1 to 21."""
    dark, light = sorted((_luminance(first), _luminance(second)))
    return (light + 0.05) / (dark + 0.05)


class GlassLayerTest(unittest.TestCase):
    """One file, loaded last, isolated, legible."""

    css = _css()

    def test_loaded_last(self) -> None:
        self.assertEqual(sorted(path.name for path in BLOCKS.glob("*.css"))[-1], GLASS.name)

    def test_every_selector_starts_with_root(self) -> None:
        stray = [selector for selector in _selectors(self.css) if not selector.startswith(":root")]
        self.assertEqual(stray, [])

    def test_floating_surfaces_are_nearly_opaque(self) -> None:
        for name in FLOATING:
            with self.subTest(surface=name):
                self.assertRegex(self.css, rf":is\([^)]*{re.escape(name)}[^)]*\)\s*\{{\s*background: var\(--v-float\)")
        alphas = _float_alphas(self.css)
        self.assertEqual(len(alphas), 2)
        self.assertTrue(all(alpha >= MIN_FLOATING_OPACITY for alpha in alphas), alphas)

    def test_rings_have_flat_ends(self) -> None:
        self.assertRegex(self.css, r":is\(\.anneau svg path, \.bk-an-seg\)\s*\{\s*stroke-linecap: butt;")
        self.assertRegex(self.css, r"path\.rk-an-alone\s*\{\s*stroke-linecap: round;")

    def test_the_figure_of_a_ring_is_not_shrunk_to_chart_text(self) -> None:
        # `.graphe svg text` is !important: small and grey, it made the centre figure dull
        self.assertRegex(self.css, r"\.rk-an-c2\)\s*\{\s*font-size: var\(--an-px\);")
        self.assertRegex(self.css, r"svg \.rk-an-c1\s*\{\s*fill: var\(--rk-texte\);")

    def test_the_way_back_is_written_down(self) -> None:
        way_back = "git revert --no-edit avant-refonte-verre..refonte-verre"
        self.assertIn(way_back, GLASS.read_text(encoding="utf-8"))
        self.assertIn(way_back, (ROOT / "design-system" / "DESIGN_SYSTEM.md").read_text(encoding="utf-8"))

    def test_thicker_curves_leave_the_rings_whole(self) -> None:
        # a ring arc has the attributes of a curve: caught by the stroke rule, its band shrank to a line
        curve = r"path\[stroke-linecap='round'\]\[fill='none'\]"
        rules = re.findall(rf"([^{{}}]*{curve}[^{{}}]*)\{{[^}}]*stroke-width: 2\.5px", self.css)
        self.assertEqual(len(rules), 1)
        self.assertIn(":not(.anneau > svg path)", rules[0])

    def test_glass_charts_disable_legacy_polish_filters(self) -> None:
        # 89-polish SVG filters clashed with glass gradients and hollow dashed bars
        self.assertIn("filter: none !important;", self.css)

    def test_gauges_have_no_protruding_knob(self) -> None:
        prog = re.search(r":root body\.rk \.rk-prog \{([^}]*)\}", self.css)
        self.assertIsNotNone(prog)
        self.assertIn("overflow: hidden;", prog.group(1))
        knob = re.search(r":root body\.rk \.rk-prog i::after \{([^}]*)\}", self.css)
        self.assertIsNone(knob)

    def test_food_vendors_list_uses_real_logo_slots(self) -> None:
        logo = re.search(r":root body\.rk \.rk-alim \.rk-alim-logo \{([^}]*)\}", self.css)
        self.assertIsNotNone(logo)
        self.assertIn("border-radius: 50%;", logo.group(1))
        self.assertIn("background: #fff;", logo.group(1))

    def test_list_row_pictograms_are_round_and_brand_logos_have_white_backing(self) -> None:
        pic = re.search(r":root body\.rk :is\(\.rk-liste \.rk-li > \.rk-li-pic, \.rk-feu-pic\) \{([^}]*)\}", self.css)
        self.assertIsNotNone(pic)
        self.assertIn("border-radius: 50% !important;", pic.group(1))
        self.assertIn("border: 1px solid var(--v-rim) !important;", pic.group(1))
        logo = re.search(r":root body\.rk \.rk-liste \.rk-li > \.rk-li-pic\.rk-a-logo \{([^}]*)\}", self.css)
        self.assertIsNotNone(logo)
        self.assertIn("background: #fff !important;", logo.group(1))

    def test_tabs_are_part_of_the_top_bar(self) -> None:
        # « intégrés à la barre du haut sans effet flou »: no capsule, one hairline under the whole bar
        rule = self.css.split(":root body.rk .page .rk-onglets {", 1)[1].split("}", 1)[0]
        for declaration in (
            "background: transparent !important;",
            "border: 0;",
            "border-bottom: 1px solid var(--v-line);",
            "box-shadow: none;",
        ):
            with self.subTest(declaration=declaration):
                self.assertIn(declaration, rule)
        self.assertNotIn("border-radius", rule)
        self.assertNotIn("fit-content", rule)

    def test_phone_tabs_stick_right_under_the_logo_line(self) -> None:
        phone = re.search(
            r"@media \(max-width: 860px\) \{\s*:root body\.rk \.page \.rk-barre \{(.*?)\n\}", self.css, re.S
        )
        self.assertIsNotNone(phone)
        block = phone.group(0)
        for rule in (
            "top: calc(56px + var(--rk-top-clear));",
            "margin: 0 -12px 0 !important;",
            "padding-top: 14px !important;",
            "margin-left: 10px;",
        ):
            self.assertIn(rule, block)
        self.assertNotIn("button[aria-selected", block)

    def test_uniform_gap_under_the_top_bar(self) -> None:
        # Accueil (`#journal`) and sections (`.diapo`) share the exact same top gap under `.rk-onglets`
        self.assertRegex(self.css, r":root body\.rk :is\(#journal, \.scene\) \{\s*margin-top: 0;\s*\}")
        self.assertRegex(self.css, r":root body\.rk :is\(#journal, \.diapo\) \{\s*padding-top: 20px !important;\s*\}")
        notes = (BLOCKS / "06l-notes.css").read_text(encoding="utf-8")
        self.assertRegex(notes, r"body\.rk \.nt-barre \{[^}]*margin: 0 0 18px;")

    def test_the_active_tab_keeps_its_blue_pill(self) -> None:
        active = re.search(r":root body\.rk \.rk-onglets button\[aria-selected='true'\] \{([^}]*)\}", self.css)
        self.assertIsNotNone(active)
        self.assertIn("background: var(--rk-relief-bleu) !important;", active.group(1))
        self.assertIn("color: #fff !important;", active.group(1))
        self.assertIn("box-shadow: none;", active.group(1))

    def test_segments_use_blue_pill_without_grey_track(self) -> None:
        # Standard segmented controls mirror the top bar tabs: no outer grey capsule, solid blue pill for active.
        track = re.search(r":root body\.rk \.rk-seg:not\(\.rk-week-days, \.rk-day-choices\) \{([^}]*)\}", self.css)
        self.assertIsNotNone(track)
        for declaration in ("border: 0;", "background: transparent;"):
            self.assertIn(declaration, track.group(1))
        base = re.search(r":root body\.rk \.rk-seg \{([^}]*)\}", self.css)
        self.assertIsNotNone(base)
        self.assertIn("box-shadow: none !important;", base.group(1))
        active = re.search(
            r":root body\.rk \.rk-seg:not\(\.rk-week-days, \.rk-day-choices\) button\[aria-pressed='true'\]"
            r"[^{]*\{([^}]*)\}",
            self.css,
        )
        self.assertIsNotNone(active)
        for declaration in (
            "background: var(--rk-relief-bleu);",
            "color: #fff;",
            "box-shadow: none !important;",
        ):
            self.assertIn(declaration, active.group(1))
        # Day-grid selectors keep their glass frame.
        self.assertIn(":root body.rk .rk-seg:is(.rk-week-days, .rk-day-choices) {", self.css)
        # Keep the sidebar Tableau / Lecture switch untouched.
        self.assertNotIn("rk-bascule", self.css[self.css.index(".rk-seg:is") :])

    def test_band_container_carries_no_shadow(self) -> None:
        # the card shadow of 90-overrides on the band container drew its top highlight across the gaps between tiles
        self.assertRegex(
            self.css,
            r":root body\.rk \.page :is\(\.rk-kpis\.accueil, \.bloc > \.rk-kpis:not\(\.plat\)\)\s*\{\s*"
            r"box-shadow: none !important;",
        )

    def test_a_card_alone_on_the_page_keeps_a_visible_glass(self) -> None:
        # a transparent `--rk-panneau` left the ticket, note and Apprendre cards without a surface
        panels = re.findall(r"--rk-panneau:\s*([^;]+);", self.css)
        self.assertEqual(panels, ["var(--v-glass)", "var(--v-glass)"])

    def test_every_list_of_the_day_card_sits_on_the_card(self) -> None:
        # each « À venir » day group had a glass list, rounded at its top only: a cut hover 90-overrides paints them
        # with --rk-panneau through these exact selectors: the glass layer repeats them
        for selector in (
            ":root body.rk .jour-agenda .sem-jour > ol:not(.ja-suite),",
            ":root body.rk .jour-agenda .sem-jour > ol.ja-suite > li.ja-tete > ol,",
            ":root body.rk .jour-agenda .sem-jour > ol.ja-suite > li.pt,",
        ):
            with self.subTest(selector=selector):
                self.assertIn(selector, self.css)

    def test_the_diagram_legend_draws_no_band(self) -> None:
        # its --rk-panneau drew a square glass band under the rounded diagram of Workflows
        rule = re.search(r":root body\.rk \.sy-sch-pied \{([^}]*)\}", self.css)
        self.assertIsNotNone(rule)
        self.assertIn("background: transparent;", rule.group(1))
        self.assertIn("backdrop-filter: blur(16px);", rule.group(1))

    def test_a_card_whose_background_is_a_photo_keeps_it(self) -> None:
        # `background: transparent !important` also erased the stadium photo of the match poster
        for selector in (":root body.rk .rk-cadre > :not(.rk-cadre-t):not(.photo) {",):
            with self.subTest(selector=selector):
                self.assertIn(selector, self.css)

    def test_the_ticked_separator_is_not_a_strip(self) -> None:
        # « Traitées » was a square glass strip from edge to edge
        self.assertRegex(self.css, r":root body\.rk \.afaire li\.rk-faites \{\s*background: transparent;")

    def test_the_header_hides_the_scrolling_page_without_blur(self) -> None:
        # « il faut que tu enlèves l'effet flou »: the ambient background itself, opaque, in the same box as the page's
        # own layer, so that no strip shows at rest
        layer = re.search(r":root body\.rk header\.tete::after \{([^}]*)\}", self.css)
        page = re.search(r":root body\.rk::before \{([^}]*)\}", self.css)
        self.assertIsNotNone(layer)
        self.assertIsNotNone(page)
        for declaration in ("position: fixed;", "inset: calc(-1 * var(--v-overscan)) 0;", "var(--v-ambient);"):
            with self.subTest(declaration=declaration):
                self.assertIn(declaration, layer.group(1))
                self.assertIn(declaration, page.group(1))
        self.assertIn("pointer-events: none;", layer.group(1))
        self.assertIn("#000 calc(var(--v-cut) - 1px), transparent var(--v-cut)", layer.group(1))
        self.assertNotIn("--v-fade", self.css)

    def test_no_header_surface_carries_a_blur(self) -> None:
        rules = re.findall(r"([^{}]*(?:header\.tete|\.rk-barre|\.rk-onglets)[^{}]*)\{([^{}]*)\}", self.css)
        self.assertTrue(rules)
        for selector, body in rules:
            with self.subTest(selector=selector.strip()[-80:]):
                self.assertNotIn("backdrop-filter", body)

    def test_phone_header_shows_the_desktop_background(self) -> None:
        start = self.css.index("@media (max-width: 860px) {\n  :root body.rk header.tete::after {")
        phone = re.search(r"header\.tete::after \{([^}]*)\}", self.css[start:])
        self.assertIsNotNone(phone)
        self.assertIn("--v-head: calc(103px + var(--rk-top-clear));", phone.group(1))
        self.assertNotIn("background", phone.group(1))
        self.assertNotIn("--v-base", self.css)

    def test_the_carousel_counter_is_not_a_pill(self) -> None:
        # `.vg-points.compte` (« 1 / 13 ») shares the class of the counters: as a pill, its figures overflowed it
        pills = [
            selector for selector in _selectors(self.css) if ".compte" in selector and "nav.themes" not in selector
        ]
        self.assertTrue(pills)
        self.assertTrue(all(".compte:not(.vg-points)" in selector for selector in pills), pills)

    def test_the_phone_tab_bar_is_neutral_liquid_glass(self) -> None:
        # the phone drawer gave way to a bottom tab bar, then « couleur neutre et transparent en mode liquid glass
        # vraiment »: a light tint, a slight blur, a bright rim, a specular light on the top edge; the active group now
        # has a solid neutral bubble for contrast
        surface = re.search(r":root body\.rk \.rk-tb-capsule::before \{([^}]*)\}", self.css)
        self.assertIsNotNone(surface)
        self.assertIn("background: var(--tb-sheen), var(--tb-glass);", surface.group(1))
        # iOS draws the backdrop filter the captures skip: blurred and saturated, the pane became a frosted mint band; «
        # vraiment transparent, légèrement flou peut-être mais vraiment pas beaucoup »
        self.assertIn("-webkit-backdrop-filter: var(--tb-blur);", surface.group(1))
        self.assertRegex(surface.group(1), r"(?<!-)backdrop-filter: var\(--tb-blur\);")
        # then, at 4 px: « trop flou… vraiment léger j'ai dit »
        blur = re.search(r"--tb-blur: blur\((\d+(?:\.\d+)?)px\);", self.css)
        self.assertIsNotNone(blur)
        self.assertLessEqual(float(blur.group(1)), 2, "a very slight blur only")
        self.assertNotIn("saturate", surface.group(1) + blur.group(0))
        capsule = re.search(r":root body\.rk \.rk-tb-capsule \{([^}]*)\}", self.css)
        self.assertIsNotNone(capsule)
        self.assertIn("border: 1px solid var(--tb-edge);", capsule.group(1))
        self.assertIn("var(--tb-light)", surface.group(1))
        tints = re.findall(r"--tb-glass: rgba\((\d+), (\d+), (\d+), (0?\.\d+)\);", self.css)
        self.assertEqual(len(tints), 2, "light and dark")
        for red, green, blue, alpha in tints:
            self.assertTrue(red == green == blue or abs(int(red) - int(blue)) <= 4, "neutral, not tinted")
            # a little more than 20 %, so that the labels hold
            self.assertLessEqual(float(alpha), 0.4, "really transparent: a 60 % veil looks black")
        self.assertRegex(self.css, r"--tb-light:\s+inset 0 1px 0 rgba\(255, 255, 255,")

    def test_the_buttons_of_the_phone_tab_bar_take_solid_inks(self) -> None:
        active = re.search(
            r":root body\.rk \.rk-tb-btn:is\(\[aria-current='page'\], \[aria-pressed='true'\]\) \{([^}]*)\}",
            self.css,
        )
        self.assertIsNotNone(active)
        self.assertIn("font-weight: 700;", active.group(1))
        self.assertNotRegex(self.css, r"--tb-halo", "no dark halo around the labels")
        bar_rules = re.findall(r"\.rk-tb-[^{]*\{([^}]*)\}", self.css)
        self.assertGreaterEqual(len(bar_rules), 4)
        # « on voit pas assez le picto et libellé, faut pas qu'ils soient transparents »: solid inks only
        resting = re.search(r":root body\.rk \.rk-tb-btn \{([^}]*)\}", self.css)
        self.assertIsNotNone(resting)
        self.assertIn(" color: var(--tb-ink);", resting.group(1))
        # light: a grey, not black, one step darker than the top tabs; dark: white
        self.assertEqual(re.findall(r"--tb-ink: ([^;]+);", self.css), ["var(--rk-t2)", "var(--rk-texte)"])
        sidebar = (BLOCKS.parent / "core" / "05-sidebar.css").read_text(encoding="utf-8")
        self.assertRegex(sidebar, r"body\.rk \.rk-onglets button \{[^}]*\n  color: var\(--rk-t3\);")
        self.assertNotIn("opacity", "".join(bar_rules))
        tokens = (BLOCKS.parent / "core" / "00-tokens.css").read_text(encoding="utf-8")
        for ink in ("--rk-texte", "--rk-t2", "--rk-t3", "--tb-blue"):
            values = re.findall(rf"{ink}: ([^;]+);", tokens + self.css)
            self.assertGreaterEqual(len(values), 2, "light and dark")
            for value in values:
                self.assertRegex(value, r"^#[0-9a-f]{6}$", f"{ink} must stay opaque")
        # « des pictos bleus », « uniquement quand on est dessus », « les libellés aussi »: the active button is blue as
        # a whole, its pictogram inherits the label's color
        rest = re.search(r":root body\.rk \.rk-tb-btn \.ico \{([^}]*)\}", self.css)
        self.assertIsNotNone(rest)
        self.assertIn("color: inherit;", rest.group(1))
        self.assertIn(" color: var(--tb-blue);", active.group(1))
        blue = [rule for rule in bar_rules if "--tb-blue" in rule]
        self.assertEqual(blue, [active.group(1)], "blue only in the active button")
        self.assertNotIn("rk-tiroir", self.css)

    def test_the_bubble_of_the_active_tab_is_glass_too(self) -> None:
        bubble = re.search(r":root body\.rk \.rk-tb-bubble \{([^}]*)\}", self.css)
        self.assertIsNotNone(bubble)
        self.assertIn("background: var(--tb-bubble);", bubble.group(1))
        # « pas de transparence derrière le picto actif ? »: the bubble is glass too, with the bar's blur
        self.assertIn("-webkit-backdrop-filter: var(--tb-blur);", bubble.group(1))
        self.assertRegex(bubble.group(1), r"(?<!-)backdrop-filter: var\(--tb-blur\);")

    def test_the_design_system_gives_the_real_values_of_the_phone_bar(self) -> None:
        # it still said a 20 % veil and the grey of the top tabs after both had changed
        charter = (ROOT / "design-system" / "DESIGN_SYSTEM.md").read_text(encoding="utf-8")
        rows = re.findall(r"^\| `(--tb-[a-z]+)` \| `([^`]+)` \| `([^`]+)` \|", charter, re.M)
        self.assertGreaterEqual(len(rows), 6)
        for name, light, dark in rows:
            with self.subTest(variable=name):
                values = re.findall(rf"{name}: ([^;]+);", self.css)
                self.assertIn(len(values), (1, 2), "light, then dark when it differs")
                self.assertEqual([light, dark], [values[0], values[-1]])

    def test_the_active_tab_stays_readable_over_any_content(self) -> None:
        # « je le vois vraiment pas bien », then « plus assez voyant » with a 45-55 % bubble: the page scrolls under the
        # bar, so the blue must hold on the bubble laid over white as well as over black
        inks = re.findall(r"--tb-blue: (#[0-9a-f]{6});", self.css)
        bubbles = re.findall(r"--tb-bubble: rgba\((\d+), (\d+), (\d+), (0?\.\d+)\);", self.css)
        self.assertEqual((len(inks), len(bubbles)), (2, 2), "light and dark")
        # dark mode: a charcoal bubble, not black; it keeps 4.5:1 over dark content and the bold-text minimum under the
        # rare white content of a dark page
        minima = ({0: WCAG_AA_TEXT, 255: WCAG_AA_TEXT}, {0: WCAG_AA_TEXT, 255: WCAG_AA_BOLD})
        for ink, (red, green, blue, alpha), minimum in zip(inks, bubbles, minima, strict=True):
            text = tuple(int(ink[i : i + 2], 16) for i in (1, 3, 5))
            for behind, ratio in minimum.items():
                surface = tuple(float(alpha) * int(c) + (1 - float(alpha)) * behind for c in (red, green, blue))
                self.assertGreaterEqual(_contrast(text, surface), ratio, f"{ink} over {behind}")

    def test_sheet_rows_keep_a_visible_highlight(self) -> None:
        hover = (BLOCKS / "91-row-hover.css").read_text(encoding="utf-8")
        rule = re.search(r"\.rk-fiche-corps ul\.rk-liste > \.rk-li\.ouvrable \{([^}]*)\}", hover)
        self.assertIsNotNone(rule)
        self.assertIn("--li-fond: var(--rk-relief)", rule.group(1))
        self.assertEqual(re.findall(r"--rk-relief:\s*([^;]+);", self.css), ["var(--v-glass-2)"] * 2)

    def test_reading_cells_share_the_hover_of_the_rows(self) -> None:
        # « on a pas de surbrillance ici quand on passe la souris, faire comme le reste »
        hover = (BLOCKS / "91-row-hover.css").read_text(encoding="utf-8")
        lists = re.findall(r":where\(\n([^)]*)\)", hover)
        self.assertEqual(len([one for one in lists if ".rk-kpis.plat .rk-kpi.ouvrable" in one]), 3)
        cell = re.search(r"\nbody\.rk \.rk-kpis\.plat \.rk-kpi\.ouvrable \{([^}]*)\}", hover)
        self.assertIsNotNone(cell)
        # the cell clipped its drawing: it would cut the highlight square too
        self.assertIn("overflow: visible", cell.group(1))

    def test_a_home_accessory_toggles_from_the_whole_tile(self) -> None:
        # no visible slider: the switch stays for the keyboard, invisible over the whole tile
        switch = re.search(r":root body\.rk \.maison-acc-carte > \.maison-switch \{([^}]*)\}", self.css)
        self.assertIsNotNone(switch)
        for declaration in ("position: absolute", "inset: 0", "opacity: 0"):
            with self.subTest(declaration=declaration):
                self.assertIn(declaration, switch.group(1))
        self.assertRegex(self.css, r"\.maison-acc-carte > button:not\(\.maison-switch\) \{[^}]*z-index: 2;")

    def test_a_lit_accessory_glows_in_the_colour_of_its_device(self) -> None:
        lit = re.search(r":root body\.rk \.maison-acc-carte\.on \{([^}]*)\}", self.css)
        self.assertIsNotNone(lit)
        self.assertIn("var(--rk-obj, var(--rk-bleu))", lit.group(1))

    def test_the_ambient_layer_is_shown(self) -> None:
        # 03-carnet.css hides body::before: without `display: block` the ambient background never showed
        self.assertRegex(self.css, r":root body\.rk::before\s*\{[^}]*display: block;")


@unittest.skipUnless(shutil.which("node"), "node is needed")
class GlassChartShapesTest(unittest.TestCase):
    """Smooth curves through every value; ring parts that touch, with no gap between them."""

    ranketta = RANKETTA_JS.read_text(encoding="utf-8")
    charts = CHARTS_JS.read_text(encoding="utf-8")

    def _node(self, code: str) -> str:
        return subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout.strip()

    def test_a_curve_of_a_single_day_has_a_place(self) -> None:
        source = (ROOT / "src" / "js" / "blocks" / "00-charts.js").read_text(encoding="utf-8")
        for name, margin, layout in (
            ("lineX", "LINE_MARGIN_LEFT_PX", "{points: [1], plotWidth: 100}"),
            ("areaX", "AREA_MARGIN_LEFT_PX", "{count: 1, plotWidth: 100}"),
        ):
            body = re.search(rf"^function {name}\(.*?^\}}", source, flags=re.S | re.M)[0]
            self.assertEqual(self._node(f"const {margin} = 44; {body} console.log({name}({layout}, 0));"), "44")

    def test_curve_passes_through_every_point(self) -> None:
        code = (
            "".join(
                _js_const(self.ranketta, name)
                for name in ("RK_PATH_DECIMALS", "RK_BEZIER_HANDLE_DIVISOR", "RK_MONOTONE_MAX_TANGENT")
            )
            + _js_function(self.ranketta, "rkMonotoneTangents")
            + _js_function(self.ranketta, "rkSmoothPath")
            + _js_function(self.charts, "chartRunPath")
            + "const d = chartRunPath(['0.0,50.0', '10.0,20.0', '20.0,40.0', '30.0,10.0']);"
            + "const ends = [d.match(/^M([\\d.]+,[\\d.]+)/)[1]].concat("
            + "[...d.matchAll(/ ([\\d.]+,[\\d.]+)(?= C|$)/g)].map((m) => m[1]));"
            + "console.log(ends.join(' '));"
        )
        self.assertEqual(self._node(code).split(), ["0.0,50.0", "10.0,20.0", "20.0,40.0", "30.0,10.0"])

    def test_ring_parts_touch_without_a_gap(self) -> None:
        constants = "".join(
            _js_const(self.charts, name)
            for name in (
                "DONUT_CENTER_PX",
                "DONUT_RADIUS_PX",
                "DONUT_STROKE_PX",
                "DONUT_PART_GAP",
                "DONUT_CLOSE_EPSILON",
                "DONUT_CAP_ANGLE",
                "DONUT_TRACK_COLOR",
            )
        )
        code = (
            constants
            + "const drawn = []; const arc = (cx, cy, r, from, to) => { drawn.push([from, to]); return ''; };"
            + "const svg = (tag, attrs) => ({ attrs, addEventListener() {} });"
            + "const glass = { layer: { appendChild() {} }, paint: (color) => color };"
            + _js_function(self.charts, "donutArcSpan")
            + _js_function(self.charts, "donutAppendArc")
            + "const ring = { block: { segments: [] }, tooltip: {}, total: 4, gap: DONUT_PART_GAP };"
            + "let angle = 0; for (const valeur of [2, 1, 1]) {"
            + " angle = donutAppendArc(glass, { valeur, couleur: 'x', nom: 'p' }, { ...ring, angle }); }"
            + "console.log(drawn.slice(1).every((part, i) => part[0] <= drawn[i][1]));"
        )
        self.assertEqual(self._node(code), "true")

    def test_a_lone_part_keeps_its_exact_length_with_round_ends(self) -> None:
        source = CHARTS_JS.read_text(encoding="utf-8")
        names = ("DONUT_RADIUS_PX", "DONUT_STROKE_PX", "DONUT_CLOSE_EPSILON", "DONUT_CAP_ANGLE")
        code = (
            "\n".join(_js_const(source, name) for name in names)
            + _js_function(source, "donutArcSpan")
            + """
            const span = (part, rounded) => donutArcSpan({ angle: 1, part, gap: 0, rounded });
            const drawn = (s) => s.to - s.from + (s.rounded ? 2 * DONUT_CAP_ANGLE : 0);
            const turn = Math.PI * 2;
            console.log(JSON.stringify([
              span(5, true).rounded && Math.abs(drawn(span(5, true)) - 5) < 1e-9,
              span(0.1, true).rounded,
              span(turn, true).rounded,
              span(turn, true).to - 1 < turn,
              span(2, false).rounded,
            ]));"""
        )
        self.assertEqual(self._node(code), "[true,false,false,true,false]")

    def _light_code(self) -> str:
        """The shared light and glow helpers over a minimal SVG stand-in, ready for a test's own code."""
        source = GLASS_CHARTS_JS.read_text(encoding="utf-8")
        constants = (
            "RING_GLOW_BLUR_RATIO",
            "BARS_GLOW_BLUR_PX",
            "GLOW_REACH_PER_BLUR",
            "GLOW_OPACITY",
            "LIGHT_COLOR_SHARE",
            "LIGHT_START",
            "LIGHT_END",
        )
        functions = ("chartGlowLayer", "chartAppendLight", "ringGlassLayer", "barsGlassLayer")
        return (
            "let glassGradientSequence = 0;"
            "const svg = (tag, attributes) => ({ tag, attributes, children: [],"
            " appendChild(child) { this.children.push(child); } });"
            + "".join(_js_const(source, name) for name in constants)
            + "".join(_js_function(source, name) for name in functions)
        )

    def test_ring_parts_share_one_light_and_one_glow(self) -> None:
        code = (
            self._light_code()
            + """
            const root = svg('svg');
            const { layer, paint } = ringGlassLayer(root, 120);
            const strokes = [paint('var(--cat-1)'), paint('var(--cat-2)')];
            const [defs, drawn] = root.children;
            const ids = defs.children.map((child) => 'url(#' + child.attributes.id + ')');
            const full = defs.children[1].children[1].attributes.style;
            console.log(JSON.stringify([
              drawn === layer, layer.attributes.filter === ids[0],
              strokes.join() === ids.slice(1).join(), new Set(ids).size, full,
            ]));"""
        )
        self.assertEqual(self._node(code), '[true,true,true,3,"stop-color:var(--cat-1)"]')

    def test_bars_share_one_gradient_per_colour_and_stacks_one_light(self) -> None:
        code = (
            self._light_code()
            + """
            const gradients = (options) => {
              const root = svg('svg');
              const { paint } = barsGlassLayer(root, { width: 300, height: 200, ...options });
              const same = paint('red') === paint('red') && paint('red') !== paint('blue');
              const light = root.children[0].children[1].attributes;
              return [same, root.children[0].children.length, light.gradientUnits || 'bar',
                light.x2, light.y2];
            };
            console.log(JSON.stringify([
              gradients({}), gradients({ horizontal: true }), gradients({ stacked: true }),
            ]));"""
        )
        self.assertEqual(self._node(code), '[[true,3,"bar",0,1],[true,3,"bar",1,0],[true,3,"userSpaceOnUse",0,200]]')

    def test_only_the_current_vertical_bar_glows(self) -> None:
        source = (ROOT / "src" / "js" / "blocks" / "00-charts.js").read_text(encoding="utf-8")
        code = (
            "const BARS_FORECAST_OPACITY = 0.45, GLASS_BAR_MUTED_OPACITY = 0.42, GLASS_BAR_CORNER_PX = 6;"
            "const svg = (tag, attributes) => ({ attributes, addEventListener() {} });"
            "const chartRoundedBarPath = () => '';"
            + _js_function(source, "barsAppendGroupedBar")
            + """
            const draw = (index, forecast, singleStats) => {
              let where = '';
              const group = (name) => ({ appendChild({ attributes: { fill, opacity } }) {
                where = name + fill + opacity; } });
              barsAppendGroupedBar(
                { block: {}, root: group('flat '), glass: { layer: group('glow '), paint: () => 'lit ' },
                  tooltip: {}, zero: 0, barWidth: 1, singleStats, series: [] },
                { category: '', dataSeries: {}, index, value: 1, left: 0, height: 1, forecast });
              return where;
            };
            console.log([draw(2, false, { lastIdx: 2 }), draw(1, false, { lastIdx: 2 }),
              draw(2, true, { lastIdx: 2 }), draw(1, false, null)].join());"""
        )
        self.assertEqual(self._node(code), "glow lit 1,flat var(--serie-1)0.42,flat var(--serie-1)0.45,flat lit 1")

    def test_the_last_point_of_a_curve_has_a_ring_unless_it_ends_a_reference_line(self) -> None:
        source = GLASS_CHARTS_JS.read_text(encoding="utf-8")
        names = (
            "GLASS_LAST_DOT_RADIUS_PX",
            "GLASS_LAST_DOT_STROKE_PX",
            "GLASS_LAST_RING_RADIUS_PX",
            "GLASS_LAST_RING_OPACITY",
        )
        code = (
            self._light_code()
            + "".join(_js_const(source, name) for name in names)
            + _js_function(source, "chartAppendLastDot")
            + """
            const radii = (plain) => {
              const root = svg('svg');
              chartAppendLastDot(root, { x: 1, y: 2, color: 'red', plain });
              return root.children.map((circle) => circle.attributes.r);
            };
            console.log(JSON.stringify([radii(false), radii(true)]));"""
        )
        self.assertEqual(self._node(code), "[[9,5.5],[5.5]]")

    def test_a_measured_curve_glows_and_a_forecast_does_not(self) -> None:
        source = (ROOT / "src" / "js" / "blocks" / "00-charts.js").read_text(encoding="utf-8")
        code = (
            "const LINE_FORECAST_FILL_OPACITY = 0.5, LINE_STROKE_PX = 2.5, CURVE_GLOW_BLUR_PX = 4;"
            "const svg = (tag, attributes) => ({ attributes });"
            "const rkSmoothPath = () => 'M0,0', lineX = (_, i) => i, lineY = (_, value) => value;"
            + _js_function(source, "lineAppendTrace")
            + """
            const trace = (dashed) => {
              const drawn = [];
              const group = (name) => ({ appendChild({ attributes }) {
                drawn.push(name + attributes.class); } });
              globalThis.chartGlowLayer = () => ({ layer: group('glow ') });
              lineAppendTrace({ root: group('flat '), points: [0, 1], values: [3, 4], width: 9,
                height: 9, marginTop: 0, plotHeight: 9, areaFill: '' }, { from: 0, to: 1, dashed });
              return drawn;
            };
            console.log([trace(false), trace(true)].join());"""
        )
        self.assertEqual(self._node(code), "flat rk-aire,glow rk-lisse,flat rk-aire,flat rk-lisse")

    def test_a_price_curve_runs_from_edge_to_edge(self) -> None:
        source = (ROOT / "src" / "js" / "blocks" / "00-charts.js").read_text(encoding="utf-8")
        names = ("WIDTH_PX", "HEIGHT_PX", "HEIGHT_LARGE_PX", "PADDING_PX", "DATES_ROOM_PX", "AREA_OPACITY")
        code = (
            self._light_code()
            + "".join(_js_const(source, "SPARK_" + name) for name in (*names, "STROKE_PX", "GLOW_BLUR_RATIO"))
            + _js_function(source, "sparkline")
            + """
            let points = [], dots = 0;
            globalThis.rkSmoothPath = (list) => { points = list; return 'M'; };
            globalThis.sparkAppendLastDot = () => { dots += 1; };
            const draw = (options) => {
              dots = 0;
              sparkline([['a', 1], ['b', 3], ['c', 2]], options);
              return [points[0].x, points[2].x, points[0].y, points[1].y, dots];
            };
            console.log(JSON.stringify([draw(), draw({ flush: true, datesRoom: true })]));"""
        )
        self.assertEqual(self._node(code), "[[0,200,43,3,1],[0,200,35,3,0]]")

    def test_a_mini_curve_reaches_the_edge_and_marks_the_dot_its_cell_hides(self) -> None:
        source = (ROOT / "src" / "js" / "core" / "05-viz.js").read_text(encoding="utf-8")
        functions = ("rkSparkY", "rkSparkLastDot", "rkSparkCanvas", "rkSparklineWithGaps", "rkSparklineContinuous")
        code = (
            "const node = (cls) => ({ cls, style: {}, children: [],"
            " appendChild(child) { this.children.push(child); } });"
            "const svg = () => node(''), el = (tag, cls) => node(cls);"
            "const rkSmoothPath = () => 'M', rkSparkSegment = () => {};"
            + "".join(_js_const(source, "RK_SPARK_" + name) for name in ("WIDTH", "HEIGHT", "MARGIN", "PLOT_LOSS"))
            + "".join(_js_function(source, name) for name in functions)
            + """
            const scale = { min: 1, range: 2 };
            const dot = ({ children }) => [children[1].cls, children[1].style.left];
            console.log(JSON.stringify([
              dot(rkSparklineContinuous([1, 3, 2], undefined, scale)),
              dot(rkSparklineContinuous([1, 3, 2], 1, scale)),
              dot(rkSparklineWithGaps([1, null, 2], scale)),
            ]));"""
        )
        self.assertEqual(self._node(code), '[["pt fin","100%"],["pt","50%"],["pt fin","100%"]]')
        cells_css = (ROOT / "src" / "css" / "blocks" / "03-fitness.css").read_text(encoding="utf-8")
        self.assertIn("body.rk .rk-kpi > .rk-sw .pt.fin {\n  display: none;", cells_css)

    def test_price_moves_are_signed_and_green_or_red_even_when_all_rise(self) -> None:
        source = (ROOT / "src" / "js" / "blocks" / "00-charts.js").read_text(encoding="utf-8")
        code = (
            "const HBARS_PALETTE = ['blue', 'violet'], HBARS_BRAND_COLOURS = {}, formatNumber = String;"
            + _js_function(source, "hbarsTint")
            + _js_function(source, "hbarsValueText")
            + """
            const block = { categories: ['A', 'B'] };
            const bar = (signed, index, value) =>
              [hbarsTint(block, { signed, index, value }), hbarsValueText(signed, '%', { value })];
            console.log([bar(true, 0, 3), bar(true, 1, -2), bar(false, 1, 3)].join('|'));"""
        )
        self.assertEqual(
            self._node(code), "var(--rk-vert,var(--bon)),+3 %|var(--rk-rouge,var(--mauvais)),-2 %|violet,3 %"
        )
        self.assertIn("const signed = !!block.signe || !positive;", source)

    def test_signed_bars_say_so_on_the_wire_only_when_set(self) -> None:
        from core.models import BarsBlock

        self.assertTrue(BarsBlock(title="T", categories=[], signed=True).to_dict()["signe"])
        self.assertNotIn("signe", BarsBlock(title="T", categories=[]).to_dict())

    def test_a_reference_series_does_not_glow(self) -> None:
        source = (ROOT / "src" / "js" / "blocks" / "01e-analysis-charts.js").read_text(encoding="utf-8")
        code = (
            "const MULTILINE_STROKE_PX = 2.5;"
            "const svg = (tag, attributes) => ({ attributes });"
            "const chartRunPath = () => '', chartAppendRunArea = () => {};"
            + _js_function(source, "linesAppendRun")
            + """
            const where = (constant) => {
              let drawnIn = '';
              const group = (name) => ({ appendChild() { drawnIn = name; } });
              linesAppendRun({ root: group('root'), backLayer: group('back'),
                glowLayer: group('glow'), constant: [constant] }, ['0,1', '1,1'],
                { dataSeries: { couleur: 'serie-1' }, k: 0 });
              return drawnIn;
            };
            console.log([where(false), where(true)].join());"""
        )
        self.assertEqual(self._node(code), "glow,back")

    def test_compact_ticks_keep_at_most_three_dashed_lines(self) -> None:
        glass_js = GLASS_CHARTS_JS.read_text(encoding="utf-8")
        code = (
            _js_const(glass_js, "GLASS_MAX_DASHED_TICKS")
            + _js_function(glass_js, "chartCompactTicks")
            + "console.log(JSON.stringify(["
            + "chartCompactTicks([0, 20, 40, 60, 80, 100], true).length,"
            + "chartCompactTicks([30, 50, 70, 90, 110], false).length"
            + "]));"
        )
        self.assertEqual(self._node(code), "[4,3]")

    def test_zone_band_extracts_haut_and_bas_reference_series(self) -> None:
        glass_js = GLASS_CHARTS_JS.read_text(encoding="utf-8")
        code = (
            _js_function(glass_js, "linesExtractZoneBand")
            + "const b = linesExtractZoneBand({ series: ["
            + "{ nom: 'VFC', points: [['2026-11-01', 64], ['2026-11-02', 72]] },"
            + "{ nom: 'haut', points: [['2026-11-01', 98], ['2026-11-02', 98]] },"
            + "{ nom: 'bas', points: [['2026-11-01', 59], ['2026-11-02', 59]] }"
            + "] });"
            + "console.log(JSON.stringify({ low: b.low, high: b.high, kept: b.dataSeries.length }));"
        )
        self.assertEqual(self._node(code), '{"low":59,"high":98,"kept":1}')

    def test_rounded_bar_path_stays_flat_on_baseline(self) -> None:
        glass_js = GLASS_CHARTS_JS.read_text(encoding="utf-8")
        code = (
            _js_const(glass_js, "GLASS_BAR_CORNER_PX")
            + _js_function(glass_js, "chartRoundedBarPath")
            + "const d = chartRoundedBarPath({ left: 10, zero: 100, width: 20, height: 40 });"
            + "console.log(d.startsWith('M10.0,100.0') && d.endsWith('V100.0Z'));"
        )
        self.assertEqual(self._node(code), "true")

    def test_bars_block_food_vendor_wire_keys(self) -> None:
        from core.models import BarsBlock, BarSeries

        block = BarsBlock(
            title="Tes dépenses d'alimentation",
            categories=["sept.", "oct.", "nov.", "déc."],
            unit="€",
            by_vendor=True,
            series=[
                BarSeries("PrepMyMeal", "prepmymeal", [279, 349, 329, 0]),
                BarSeries("HelloFresh", "hellofresh", [188, 235, 94, 0], note="en pause depuis le 15 nov."),
            ],
        )
        wire = block.to_dict()
        self.assertTrue(wire["par_fournisseur"])
        self.assertNotIn("note", wire["series"][0])
        self.assertEqual(wire["series"][1]["note"], "en pause depuis le 15 nov.")


class GlassPolishTests(unittest.TestCase):
    """Overscan background, ring without a grey disc, separate scrolling body for recent expenses."""

    def test_ambient_layer_overscans_the_screen(self) -> None:
        css = _css()
        self.assertIn("--v-overscan", css)
        self.assertIn("inset: calc(-1 * var(--v-overscan)) 0", css)

    def test_page_prevents_vertical_rubber_band(self) -> None:
        css = _css()
        root_rule = css.split(":root:has(> body.rk) {", 1)[1].split("}", 1)[0]
        self.assertIn("overscroll-behavior-y: none", root_rule)

    def test_ring_has_no_grey_disc(self) -> None:
        self.assertNotIn("rk-an-disc", _css())
        self.assertNotIn("rk-an-disc", CHARTS_JS.read_text(encoding="utf-8"))

    def test_recent_expenses_header_is_transparent_outside_scroll_body(self) -> None:
        verre = _css()
        polish = (ROOT / "src" / "css" / "blocks" / "89-polish.css").read_text(encoding="utf-8")
        self.assertNotIn("thead th", verre)
        self.assertIn(".carte.defile.t-fixe > table.t-reports > thead", polish)
        self.assertIn(".carte.defile.t-fixe > table.t-reports > tbody", polish)
        self.assertIn("overflow-y: auto;", polish)

    def test_home_agenda_time_uses_second_column_only_with_route_button(self) -> None:
        polish = (ROOT / "src" / "css" / "blocks" / "89-polish.css").read_text(encoding="utf-8")
        time_rule = polish.split("body.rk .jour-agenda .sem-jour .pt > time {", 1)[1].split("}", 1)[0]
        self.assertIn("grid-template-columns: auto;", time_rule)
        self.assertIn("align-self: center;", time_rule)
        self.assertIn("body.rk .jour-agenda .sem-jour .pt > time:has(> .itin)", polish)

    def test_the_rooms_frame_has_no_wash_under_its_halo(self) -> None:
        self.assertNotIn(".rk-cadre[data-type='maison']", _css())

    def test_program_frame_is_a_deep_blue_horizon_without_garmin(self) -> None:
        """No glow for Garmin; the deep blue of the dark mode stays."""
        css = _css()
        self.assertNotIn(".rk-cadre[data-type='programme'].rk-fond-img", css)
        frame = re.search(r":root\[data-theme='dark'\] body\.rk \.rk-cadre\[data-type='programme'\] \{([^}]*)\}", css)
        self.assertIsNotNone(frame)
        self.assertIn("--sky-base: linear-gradient(", frame.group(1))
        self.assertRegex(css, r"\.rk-sky-horizon \{[^}]*var\(--sky-base, var\(--rk-cadre\)\)")
        tones = re.findall(r"--rk-programme-bleu-\w+: rgba\(\d+, \d+, \d+, ([\d.]+)\);", css)
        self.assertEqual(len(tones), 2)
        self.assertLess(max(map(float, tones)), 0.6, "the page shows through the blue frame")
        steps = re.search(r":root body\.rk \.rk-prog-sport \.rk-program-steps \{([^}]*)\}", css)
        self.assertIsNotNone(steps)
        self.assertIn("flex-direction: column;", steps.group(1))

    def test_a_long_card_title_keeps_its_menu_beside_it(self) -> None:
        """« Ton programme · Palier 1 · Stabiliser » pushed its « … » alone on a second line on the phone."""
        css = (BLOCKS / "94-card.css").read_text(encoding="utf-8")
        header = re.search(r":root body\.rk \.rk-cadre-t \{([^}]*)\}", css)
        self.assertIsNotNone(header)
        self.assertIn("flex-wrap: nowrap;", header.group(1))
        self.assertRegex(css, r"\.rk-cadre-t > b \{\s*flex: 0 1 auto;\s*min-width: 0;")

    def test_the_sidebar_is_pinned_to_the_window(self) -> None:
        """A sticky sidebar is pushed up when the document outgrows `.page`."""
        css = _css()
        card = re.search(r"body\.rk nav\.themes \{\s*position: ([^;]+);([^}]*)\}", css)
        self.assertIsNotNone(card)
        self.assertEqual(card.group(1), "fixed")
        columns = (ROOT / "src/css/core/05-sidebar.css").read_text(encoding="utf-8")
        for width in re.findall(r"width: calc\((\d+)px - 14px\);", css):
            self.assertIn(f"grid-template-columns: {width}px minmax(0, 1fr)", columns)
        self.assertRegex(css, r":root body\.rk \.page \{\s*align-content: start;")

    def test_energy_gauge_uses_two_greys_and_no_traffic_light_colour(self) -> None:
        css = _css()
        self.assertNotIn("--feu", css)
        self.assertRegex(css, r"\.rk-pc-segs \.seg\.on \{\s*background: var\(--seg-on\);")
        tones = re.findall(r"--seg-(?:on|off): #([0-9a-f]{6});", css)
        self.assertEqual(len(tones), 4)
        for tone in tones:
            channels = [int(tone[index : index + 2], 16) for index in (0, 2, 4)]
            self.assertLess(max(channels) - min(channels), 16, f"#{tone} is grey")


if __name__ == "__main__":
    unittest.main()
