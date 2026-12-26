#!/usr/bin/env python3
"""The phone tab bar: four groups then « Lecture » in one capsule, low on the screen, no drawer.

`rkTabBarTarget` picks the section a group opens; it runs in node with the real `RK_NAV_GROUPS` and `RK_NO_LINK_TABS`.
The other checks read the sources: the bar is wired into the render, the drawer is gone, the bar shows on the phone
only. Offline.

python3 -I tests/test_tab_bar.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

TAB_BAR_JS = ROOT / "src" / "js" / "core" / "04b-tab-bar.js"
RANKETTA_JS = ROOT / "src" / "js" / "core" / "04-ranketta.js"
TAB_BAR_CSS = ROOT / "src" / "css" / "blocks" / "92-tab-bar.css"
SRC = ROOT / "src"
DAY_IDS = ["accueil", "a-traiter", "foot", "finances", "budget", "patrimoine", "pacing", "forme", "maison", "voiture"]


def _js_function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _js_const(source: str, name: str) -> str:
    """A top-level JavaScript constant, up to its closing `];`."""
    match = re.search(rf"^const {name} = .*?;\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no constant {name}")
    return match.group(0)


def _target(group: str, last: str | None = None, active: bool = False) -> str | None:
    """`rkTabBarTarget` for the group titled `group` of RK_NAV_GROUPS, over DAY_IDS."""
    ranketta = RANKETTA_JS.read_text(encoding="utf-8")
    code = (
        _js_const(ranketta, "RK_NAV_GROUPS")
        + _js_const(ranketta, "RK_NO_LINK_TABS")
        + _js_function(TAB_BAR_JS.read_text(encoding="utf-8"), "rkTabBarTarget")
        + f"const group = RK_NAV_GROUPS.find((entry) => entry.title === {json.dumps(group)});\n"
        + f"console.log(JSON.stringify(rkTabBarTarget({{ ids: {json.dumps(DAY_IDS)}, groupIds: group.ids, "
        + f"last: {json.dumps(last)}, active: {json.dumps(active)} }})));\n"
    )
    result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
    return json.loads(result.stdout)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class TabBarTargetTest(unittest.TestCase):
    """A group opens where it was left, its first section on a second tap, never a missing one."""

    def test_a_group_opens_its_first_section_of_the_day(self) -> None:
        self.assertEqual(_target("Argent"), "budget")
        self.assertEqual(_target("Aujourd’hui"), "accueil")

    def test_argent_opens_budget_even_after_visiting_another_section(self) -> None:
        self.assertEqual(_target("Argent", last="finances"), "budget")
        self.assertEqual(_target("Argent", last="patrimoine", active=True), "budget")

    def test_a_group_reopens_its_last_section(self) -> None:
        self.assertEqual(_target("Vie", last="forme"), "forme")
        self.assertEqual(_target("Aujourd’hui", last="foot"), "foot")

    def test_a_second_tap_goes_back_to_the_first_section(self) -> None:
        self.assertEqual(_target("Vie", last="forme", active=True), "pacing")

    def test_music_sits_right_after_the_remote_in_tools(self) -> None:
        groups = _js_const(RANKETTA_JS.read_text(encoding="utf-8"), "RK_NAV_GROUPS")
        self.assertIn("ids: ['maison', 'musique', 'voiture',", groups)
        self.assertEqual(groups.count("'musique'"), 1)

    def test_a_last_section_missing_today_is_skipped(self) -> None:
        self.assertEqual(_target("Outils", last="notes"), "maison")


class TabBarWiringTest(unittest.TestCase):
    """The bar is built and kept in step; the drawer has gone; phone only."""

    def test_the_bar_lists_the_four_groups_then_reading(self) -> None:
        source = TAB_BAR_JS.read_text(encoding="utf-8")
        labels = re.findall(r"\{ label: '([^']+)', icon: '[^']+' \}", _js_const(source, "RK_TAB_BAR_ITEMS"))
        self.assertEqual(labels, ["Accueil", "Argent", "Vie", "Outils"])
        self.assertIn("label: 'Lecture'", _js_const(source, "RK_TAB_BAR_READING"))
        build = _js_function(source, "rkBuildTabBar")
        self.assertLess(build.index("RK_TAB_BAR_ITEMS.forEach"), build.index("capsule.appendChild(reading)"))
        self.assertNotIn("rkBuildReadingTab(", RANKETTA_JS.read_text(encoding="utf-8"))

    def test_the_render_builds_and_updates_the_bar(self) -> None:
        ranketta = RANKETTA_JS.read_text(encoding="utf-8")
        self.assertIn("rkBuildTabBar(brief);", _js_function(ranketta, "rkPostRender"))
        self.assertIn("rkUpdateTabBar(theme.id);", _js_function(ranketta, "rkUpdateActiveTab"))
        self.assertIn("rkUpdateTabBar(null);", _js_function(ranketta, "rkSetViewMode"))

    def test_the_drawer_is_gone(self) -> None:
        for path in page_files("js") + page_files("css"):
            text = path.read_text(encoding="utf-8")
            for name in ("rkToggleDrawer", "rk-tiroir", "rk-voile", "rk-fermer"):
                with self.subTest(path=path.name, name=name):
                    self.assertNotIn(name, text)

    def test_the_bar_shows_on_the_phone_only(self) -> None:
        css = TAB_BAR_CSS.read_text(encoding="utf-8")
        self.assertRegex(css, r"(?m)^body\.rk \.rk-tabbar \{\s*display: none;\s*\}", "hidden on a wide screen")
        self.assertIn("@media (max-width: 860px)", css)
        self.assertIn("env(safe-area-inset-bottom", css)

    def test_the_bar_sits_low_over_the_home_indicator(self) -> None:
        css = TAB_BAR_CSS.read_text(encoding="utf-8")
        self.assertIn("--tb-bottom: max(8px, calc(env(safe-area-inset-bottom, 0px) - 14px));", css)
        self.assertIn("bottom: var(--tb-bottom);", css)
        self.assertIn("padding-bottom: calc(var(--tb-h) + var(--tb-bottom) + 26px) !important;", css)


class TabBarStaysPutTest(unittest.TestCase):
    """A computed shift once sent the bar mid-screen, then off the bottom."""

    def test_nothing_moves_the_bar(self) -> None:
        self.assertNotIn("transform", TAB_BAR_CSS.read_text(encoding="utf-8").split(".rk-tb-capsule")[0])
        source = TAB_BAR_JS.read_text(encoding="utf-8")
        self.assertNotIn("innerHeight", source)
        self.assertNotIn("--tb-", source)


_FAKE_DOM = """
const calls = [];
const el = (tag, cls) => ({tag, className: cls || '', children: [], dataset: {}, attrs: {}, text: '',
  classList: {add() {}}, setAttribute(key, value) { this.attrs[key] = value; },
  getAttribute(key) { return this.attrs[key] ?? null; }, removeAttribute(key) { delete this.attrs[key]; },
  appendChild(child) { this.children.push(child); return child; }});
const createIcon = (name) => ({icon: name});
const rkSetViewMode = (mode) => calls.push(mode);
"""


def _node(code: str) -> object:
    """Runs `code` after the fake DOM and returns what it printed, parsed."""
    result = subprocess.run(["node", "-e", _FAKE_DOM + code], capture_output=True, text=True, check=True, timeout=30)
    return json.loads(result.stdout)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class ReadingNavigationTest(unittest.TestCase):
    """« Lecture » is the last button of the bar, lit alone in the reading view."""

    def test_the_groups_then_reading_reach_their_views(self) -> None:
        source = TAB_BAR_JS.read_text(encoding="utf-8")
        code = """
const RK_NAV_GROUPS = [{ids: ['accueil']}, {ids: ['budget']}];
const RK_TAB_BAR_ITEMS = [{label: 'Accueil', icon: 'accueil'}, {label: 'Argent', icon: 'budget'}];
const body = el('body');
const document = {getElementById: () => null, body};
const rkTabBarButton = (item, callback) => ({label: item.label, classList: {add() {}}, dataset: {},
  onclick: callback});
const rkTabBarOpenGroup = (brief, groupIndex) => calls.push('groupe ' + groupIndex);
const rkKeepOnScreen = () => {};
const rkBuildTabBubble = () => {};
const rkAttachGlassLens = () => {};
"""
        code += _js_const(RANKETTA_JS.read_text(encoding="utf-8"), "RK_READING_ICON")
        code += _js_const(source, "RK_TAB_BAR_READING") + _js_function(source, "rkBuildTabBar")
        code += """
rkBuildTabBar({themes: [{id: 'accueil'}, {id: 'budget'}]});
const capsule = body.children[0].children[0];
capsule.children.forEach((button) => button.onclick());
console.log(JSON.stringify({labels: capsule.children.map((button) => button.label), calls}));
"""
        self.assertEqual(
            _node(code),
            {"labels": ["Accueil", "Argent", "Lecture"], "calls": ["groupe 0", "groupe 1", "lecture"]},
        )

    def test_reading_is_lit_alone_in_the_reading_view(self) -> None:
        source = TAB_BAR_JS.read_text(encoding="utf-8")
        code = _js_const(RANKETTA_JS.read_text(encoding="utf-8"), "RK_NAV_GROUPS")
        code += _js_const(source, "RK_TAB_BAR_LAST")
        code += _js_function(source, "rkTabBarGroupOf") + _js_function(source, "rkUpdateTabBar")
        code += """
const buttons = [0, 1, 2, 3].map((index) => Object.assign(el('button'), {dataset: {groupe: String(index)}}));
const reading = el('button');
const document = {getElementById: () => ({querySelectorAll: () => buttons, querySelector: () => reading})};
const rkPlaceTabBubble = () => {};
const lit = () => buttons.concat([reading]).map((button) => button.getAttribute('aria-current'));
rkUpdateTabBar('budget');
const board = lit();
rkUpdateTabBar(null);
console.log(JSON.stringify({board, reading: lit(), last: RK_TAB_BAR_LAST}));
"""
        self.assertEqual(
            _node(code),
            {
                "board": [None, "page", None, None, None],
                "reading": [None, None, None, None, "page"],
                "last": {"1": "budget"},
            },
        )


if __name__ == "__main__":
    unittest.main()
