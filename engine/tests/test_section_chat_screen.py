#!/usr/bin/env python3
"""The « Discuter » panel's page side: how the model's text is cut, and where the button is offered. Offline, in node.

python3 -I tests/test_section_chat_screen.py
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
sys.path.insert(0, str(ROOT))
from build.section_chat_context import CARD_GROUPS, SECTIONS  # noqa: E402
from core.section_chat_actions import FIELD_MAX_CHARS, KIND_FIELDS  # noqa: E402

BLOCKS = ROOT / "src" / "js" / "blocks"
PANEL = (BLOCKS / "13-section-chat.js").read_text(encoding="utf-8")
TEXT = (BLOCKS / "13a-section-chat-text.js").read_text(encoding="utf-8")
DRAWN = (BLOCKS / "13b-section-chat-blocks.js").read_text(encoding="utf-8")
OFFERED = (BLOCKS / "13c-section-chat-actions.js").read_text(encoding="utf-8")


def js_object(name: str) -> dict[str, str]:
    """A one-line constant object of the panel: `{ key: 'Label', … }`."""
    match = re.search(rf"^const {name} = \{{(.*?)\}};", PANEL, re.M | re.S)
    assert match, name
    return dict(re.findall(r"'?([\w-]+)'?: '([^']*)'", match.group(1)))


def run_js(expression: str) -> object:
    """The value of an expression that uses the panel's text functions, computed in node."""
    code = TEXT + DRAWN + OFFERED + f"console.log(JSON.stringify({expression}));"
    done = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
    return json.loads(done.stdout)


class SectionChatScreenTests(unittest.TestCase):
    def test_the_page_and_the_server_offer_the_same_sections_and_models(self) -> None:
        self.assertEqual(js_object("CHAT_SECTIONS"), SECTIONS)
        groups = re.search(r"^const CHAT_CARD_GROUPS = (\[.*?\n\]);", PANEL, re.M | re.S)
        assert groups
        written = re.sub(r",(\s*\])", r"\1", groups.group(1).replace("'", '"'))
        self.assertEqual([tuple(group) for group in json.loads(written)], list(CARD_GROUPS))

    def test_the_models_come_with_the_data_and_without_one_nothing_is_offered(self) -> None:
        start = PANEL.index("const CHAT_MODELS")
        code = PANEL[start : PANEL.index("const CHAT_MODEL_KEY")] + "console.log(JSON.stringify(CHAT_MODELS));"
        for told, expected in (("undefined", {}), ("[{id: 'opus', nom: 'Opus'}]", {"opus": "Opus"})):
            script = f"globalThis.__rkChatModels = {told};\n{code}"
            done = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True, timeout=30)
            self.assertEqual(json.loads(done.stdout), expected)
        self.assertIn("isKnown && Object.keys(CHAT_MODELS).length > 0", PANEL)

    @unittest.skipUnless(shutil.which("node"), "node absent")
    def test_the_panel_keeps_each_models_brand_domain_and_falls_back_to_an_icon(self) -> None:
        start = PANEL.index("const CHAT_MODEL_DOMAINS")
        code = PANEL[start : PANEL.index("const CHAT_POLL_MS")] + "console.log(JSON.stringify(CHAT_MODEL_DOMAINS));"
        for told, expected in (
            ("undefined", {}),
            ("[{id: 'a', nom: 'Claude', domaine: 'claude.ai'}, {id: 'b', nom: 'Local'}]", {"a": "claude.ai", "b": ""}),
        ):
            script = f"globalThis.__rkChatModels = {told};\n{code}"
            done = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True, timeout=30)
            self.assertEqual(json.loads(done.stdout), expected)
        viz = (ROOT / "src" / "js" / "core" / "05-viz.js").read_text(encoding="utf-8")
        seg = viz[viz.index("function rkMiniSegments(") : viz.index("function rkMiniSwitch(")]
        harness = (
            "function node(tag, cls, text) { return { tag, cls, text, attrs: {}, dataset: {}, children: [], "
            "classList: { add(c) { this.cls = c; } }, setAttribute(k, v) { this.attrs[k] = v; }, "
            "prepend(c) { this.children.unshift(c); }, appendChild(c) { this.children.push(c); } }; }\n"
            "const el = node; const rkLogo = (d, n, c, f) => node('logo', c, d + ':' + (f || '')); "
            "const createIcon = (name) => node('icon', '', name);\n" + seg + "\nconst g = rkMiniSegments(["
            "{ value: 'c', label: 'Claude', domain: 'claude.ai', icon: 'sparkles' }, "
            "{ value: 'l', label: 'Local', icon: 'sparkles' }], 'c');\n"
            "console.log(JSON.stringify(g.children.map((b) => b.children[0])));"
        )
        done = subprocess.run(["node", "-e", harness], capture_output=True, text=True, check=True, timeout=30)
        first, second = json.loads(done.stdout)
        self.assertEqual((first["tag"], first["text"]), ("logo", "claude.ai:sparkles"))
        self.assertEqual((second["cls"], second["children"][0]["text"]), ("rk-marque mini sans", "sparkles"))
        css = (ROOT / "src" / "css" / "blocks" / "07g-section-chat.css").read_text(encoding="utf-8")
        self.assertIn("img:not([src*='domain=claude.ai'])", css)
        seg_rule = css.split("body.rk .cx-row .rk-seg.cx-models {", 1)[1].split("}", 1)[0]
        self.assertIn("min-width: 0;", seg_rule)
        self.assertIn("overflow-x: auto;", seg_rule)
        self.assertIn("className: 'cx-models'", PANEL)
        self.assertIn("icon: 'send'", PANEL)
        self.assertIn("icon: 'stop'", PANEL)
        self.assertIn("cx-model-chip", PANEL)
        self.assertNotIn("cx-tools", css)

    def test_every_section_offers_questions_to_start_with(self) -> None:
        starters = re.search(r"^const CHAT_STARTERS = \{(.*?)^\};", PANEL, re.M | re.S)
        assert starters
        self.assertEqual(re.findall(r"^  '?([\w-]+)'?: \[", starters.group(1), re.M), list(SECTIONS))

    def test_the_answer_is_never_read_as_html(self) -> None:
        self.assertNotIn("innerHTML", TEXT + DRAWN + OFFERED + PANEL)

    def test_on_a_phone_the_button_covers_nothing_and_the_page_is_hidden_behind_the_keyboard(self) -> None:
        css = (ROOT / "src" / "css" / "blocks" / "07g-section-chat.css").read_text(encoding="utf-8")
        for rule in re.findall(r"([^{}]*\.cx-open[^{}]*)\{([^{}]*)\}", css):
            self.assertNotIn("fixed", rule[1], rule[0])
        self.assertRegex(css, r"body\.rk\.cx-on > :is\(\.page, \.rk-tabbar\) \{\s*visibility: hidden")
        self.assertIn("visualViewport", PANEL)

    def test_the_button_is_a_named_pictogram_of_the_top_bar_on_every_screen(self) -> None:
        """Desktop and phone share the same bubble icon in the top bar, never a second button in the tabs."""
        entry = PANEL.split("function chatUpdateEntry", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("inBar.setAttribute('aria-label', 'Pose une question');", entry)
        self.assertIn("inBar.title = 'Pose une question';", entry)
        self.assertIn("filters?.insertBefore(inBar,", entry)
        self.assertNotIn("getElementById('scene')", entry)
        self.assertNotIn("cx-open-tabs", entry)
        self.assertNotIn("rk-onglets", entry)
        css = (ROOT / "src" / "css" / "blocks" / "07g-section-chat.css").read_text(encoding="utf-8")
        self.assertNotIn("cx-open-tabs", css)
        for selector, body in re.findall(r"([^{}]*\.cx-open-bar[^{}]*)\{([^{}]*)\}", css):
            if "display: none" in body:
                self.assertIn(".cx-on", selector, selector)

    def test_the_marks_of_the_top_bar_have_no_outline(self) -> None:
        css = (ROOT / "src" / "css" / "blocks" / "95-verre.css").read_text(encoding="utf-8")
        rule = css.split(".rk-filtres > :is(.tk-pil, .rk-batt, .cx-open-bar) {", 1)[1].split("}", 1)[0]
        self.assertIn("border: 0;", rule)
        self.assertIn("background: transparent;", rule)

    @unittest.skipUnless(shutil.which("node"), "node absent")
    def test_the_forms_know_every_kind_and_field_of_the_server(self) -> None:
        self.assertEqual(run_js("Object.keys(CHAT_PROPOSALS)"), list(KIND_FIELDS))
        self.assertEqual(
            run_js("Object.entries(CHAT_FIELDS).map(([name, {max}]) => [name, max])"),
            [[name, limit] for name, limit in FIELD_MAX_CHARS.items()],
        )

    @unittest.skipUnless(shutil.which("node"), "node absent")
    def test_lines_are_grouped_by_kind(self) -> None:
        answer = "Un\ndeux\n\nTrois\n- a\n- b\n| x | y |\n|---|---|\n| 1 | 2 |"
        groups = [(group["kind"], len(group["lines"])) for group in run_js(f"chatLineGroups({json.dumps(answer)})")]
        self.assertEqual(groups, [("texte", 2), ("texte", 1), ("liste", 2), ("table", 3)])

    @unittest.skipUnless(shutil.which("node"), "node absent")
    def test_an_answer_is_cut_into_words_and_drawn_blocks(self) -> None:
        answer = "Avant\n:::barres Pas | pas\nlun. | 6\u202f200\nmar. | 5,5\n:::\nAprès\n:::suites\n- Et demain ?\n:::"
        parts = run_js(f"chatAnswerParts({json.dumps(answer)})")
        self.assertEqual([part["kind"] for part in parts], ["texte", "barres", "texte", "suites"])
        self.assertEqual(parts[1]["head"], "Pas | pas")
        points = run_js(f"chatPoints({json.dumps(parts[1]['lines'])})")
        self.assertEqual(points, [{"label": "lun.", "value": 6200}, {"label": "mar.", "value": 5.5}])
        self.assertEqual(run_js(f"chatFollowUps({json.dumps(answer)})"), ["Et demain ?"])

    @unittest.skipUnless(shutil.which("node"), "node absent")
    def test_a_block_being_written_waits_and_a_doubtful_chart_stays_out(self) -> None:
        unfinished = run_js(f"chatAnswerParts({json.dumps(':::suites' + chr(10) + 'Et dem')})")
        self.assertFalse(unfinished[0]["isClosed"])
        self.assertEqual(run_js(f"chatFollowUps({json.dumps(':::suites' + chr(10) + 'Et dem')})"), [])
        for lines in (["lun. | 3"], ["lun. | 3", "mar. | inconnu"], ["lun. | 3", "mar. |"], ["lun. | 3"] * 40):
            self.assertEqual(run_js(f"chatPoints({json.dumps(lines)})"), [])


if __name__ == "__main__":
    unittest.main()
