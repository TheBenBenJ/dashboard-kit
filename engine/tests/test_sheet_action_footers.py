#!/usr/bin/env python3
"""Every sheet modal with action buttons puts them in the unified `.rk-f-pied` footer."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from parts import installed  # noqa: E402


def js_function(source: str, name: str) -> str:
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.M | re.S)
    if not match:
        raise AssertionError(f"Missing JS function: {name}")
    return match.group(0)


def js_table(source: str, name: str) -> str:
    match = re.search(rf"^const {name} = \{{.*?^\}};\n", source, re.M | re.S)
    if not match:
        raise AssertionError(f"Missing JS table: {name}")
    return match.group(0)


def css_rules(source: str, selector: str) -> list[str]:
    return re.findall(rf"(?:^|\s){re.escape(selector)} \{{([^}}]*)\}}", source)


class SheetActionFootersTest(unittest.TestCase):
    def test_rk_button_domain_renders_brand_logo_with_icon_fallback(self) -> None:
        brands = (ROOT / "src/js/core/01-brands.js").read_text(encoding="utf-8")
        components = (ROOT / "src/js/core/02-components.js").read_text(encoding="utf-8")
        script = (
            """
const FAVICON_SERVICE = 'https://example.test/?domain=';
const FAVICON_SIZE_PX = 128;
const GENERIC_FAVICON_MAX_WIDTH_PX = 16;
const BUTTON_CONFIRM_LABEL = 'Confirmer ?';
const BUTTON_CONFIRM_WINDOW_MS = 4000;
function makeNode(tag, cls, text) {
  const node = {
    tagName: tag.toUpperCase(),
    className: cls || '',
    childNodes: [],
    attrs: {},
    classList: {
      add(c) { node.className = (node.className + ' ' + c).trim(); },
      remove(c) { node.className = node.className.split(/\\s+/).filter((x) => x !== c).join(' '); },
      contains(c) { return node.className.split(/\\s+/).includes(c); },
    },
    get firstChild() { return node.childNodes[0] || null; },
    appendChild(child) { node.childNodes.push(child); return child; },
    insertBefore(child, ref) {
      const idx = ref ? node.childNodes.indexOf(ref) : -1;
      if (idx < 0) node.childNodes.push(child);
      else node.childNodes.splice(idx, 0, child);
      return child;
    },
    setAttribute(k, v) { node.attrs[k] = v; },
    addEventListener() {},
  };
  Object.defineProperty(node, 'textContent', {
    get() { return node._text || ''; },
    set(v) { node._text = String(v); node.childNodes = v ? [{ nodeType: 3, text: String(v) }] : []; },
  });
  if (text != null) node.textContent = text;
  return node;
}
const el = makeNode;
const createIcon = (name) => makeNode('svg', 'ico ' + name);
"""
            + js_table(brands, "RK_KEPT_LOGOS")
            + js_function(brands, "rkRenderBrandIcon")
            + js_function(brands, "rkImg")
            + js_function(brands, "rkApplyBrandBadge")
            + js_function(components, "rkButtonRunClick")
            + js_function(components, "rkButton")
            + """
const btn = rkButton('Ouvrir dans WhatsApp', {
  icon: 'mail',
  domain: 'whatsapp.com',
  href: 'https://wa.me/33600000000',
  target: '_blank',
});
const badge = btn.childNodes[0];
const img = badge.childNodes[0];
const beforeErr = {
  tag: btn.tagName,
  badgeClass: badge.className,
  imgSrc: img.src,
  href: btn.href,
  target: btn.target,
  rel: btn.rel,
};
img.onerror();
const afterErr = {
  badgeClass: badge.className,
  fallbackClass: badge.childNodes[0] && badge.childNodes[0].className,
};
console.log(JSON.stringify({ beforeErr, afterErr }));
"""
        )
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True, timeout=30)
        data = json.loads(result.stdout)
        self.assertEqual(data["beforeErr"]["tag"], "A")
        self.assertIn("rk-btn-ic", data["beforeErr"]["badgeClass"])
        self.assertIn("rk-a-logo", data["beforeErr"]["badgeClass"])
        self.assertIn("__WHATSAPP_LOGO_BASE64__", data["beforeErr"]["imgSrc"])
        self.assertEqual(data["beforeErr"]["rel"], "noopener")
        self.assertNotIn("rk-a-logo", data["afterErr"]["badgeClass"])
        self.assertEqual(data["afterErr"]["fallbackClass"], "ico mail")

    def test_item_sheet_uses_unified_footer_not_body_action_list(self) -> None:
        source = (ROOT / "src/js/blocks/01a-items-agenda.js").read_text(encoding="utf-8")
        actions = js_function(source, "itemsBuildSheetActions")
        sheet = js_function(source, "openItemSheet")
        self.assertNotIn("bk-acts", actions)
        self.assertIn("rkButton", actions)
        order = [actions.index(name) for name in ("appendChild(mute)", "itemsDoneLabel(item, isDone)")]
        self.assertEqual(order, sorted(order))
        self.assertIn("footer:", sheet)

    def test_an_item_with_nothing_to_do_is_hidden_not_done(self) -> None:
        # « des fois il y a le bouton c'est fait alors qu'il n'y a rien à faire »
        source = (ROOT / "src/js/blocks/01a-items-agenda.js").read_text(encoding="utf-8")
        items = [
            {"action": "Payer la facture.", "priorite": "haute"},
            {"action": "Rien à faire.", "priorite": "moyenne"},
            {"priorite": "moyenne"},
            {"action": "Suivre l'envoi", "priorite": "basse"},
        ]
        script = (
            js_function(source, "itemsAction")
            + js_function(source, "itemsDoneLabel")
            + f"\nconst items = {json.dumps(items)};"
            + "\nconsole.log(JSON.stringify(items.map((i) => [itemsDoneLabel(i, false), itemsDoneLabel(i, true)])));"
        )
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True, timeout=30)
        hidden = ["Masquer", "Remettre dans la liste"]
        self.assertEqual(json.loads(result.stdout), [["C’est fait", "Remettre à faire"], hidden, hidden, hidden])

    def test_a_footer_action_takes_the_hover_of_the_rows(self) -> None:
        css = (ROOT / "src/css/blocks/91-row-hover.css").read_text(encoding="utf-8")
        action = ".rk-f-pied > .rk-btn:not(.bleu):is(:hover, :focus-visible)"
        self.assertIn(action + "::before {", css)
        rule = css.split(".rk-lect-pan > " + action + " {", 1)[1].split("}", 1)[0]
        self.assertIn("box-shadow: none !important", rule)

    def test_every_action_sheet_passes_footer_to_rk_open_sheet_modal(self) -> None:
        cases = [
            ("src/js/blocks/01a-items-agenda.js", "openItemSheet"),
            ("src/js/blocks/01c-budget.js", "openEnvelopeModal"),
            ("src/js/blocks/01c-budget.js", "openBudgetExpenseSheet"),
            ("src/js/blocks/01d-bank-tables-bets.js", "openBankTxModal"),
            ("src/js/blocks/01d-bank-tables-bets.js", "openBetModal"),
            ("src/js/blocks/01f-groceries-drive.js", "openDriveModal"),
            ("src/js/blocks/02g-reminder-days.js", "reminderOpenSheet"),
            ("src/js/blocks/02g-reminder-days.js", "groceryOpenPlanning"),
            ("src/js/blocks/03a-pacing-day.js", "openPacingJournalModal"),
            ("src/js/blocks/03b-modals-treatments-recovery.js", "pacingAlertSheet"),
            ("src/js/blocks/03b-modals-treatments-recovery.js", "pacingMedSheet"),
            ("src/js/blocks/04-car.js", "openCarDeadlineModal"),
            ("src/js/blocks/04-car.js", "openCarServiceModal"),
            ("src/js/blocks/04c-car-notes.js", "openCarAddServiceModal"),
            ("src/js/blocks/04c-car-notes.js", "openCarAddDueModal"),
            ("src/js/blocks/05b-todo-sheets.js", "openTodoMailModal"),
            ("src/js/blocks/06-notes.js", "openNoteModal"),
            ("addons/admin/js/09-diagrams.js", "openDiagramComponentModal"),
            ("addons/admin/js/09-diagrams.js", "openDiagramEdgeModal"),
            ("addons/admin/js/10-system.js", "openSystemModal"),
            ("addons/admin/js/10b-cloud-login.js", "cloudLoginOpenSheet"),
            ("addons/admin/js/10b-system-updates.js", "openSystemUpdateModal"),
            ("addons/admin/js/11-tickets.js", "openNewTicketModal"),
            ("addons/admin/js/12-notifications.js", "openNotifSendModal"),
            ("addons/admin/js/12-notifications.js", "openIssueModal"),
            ("src/js/core/04-ranketta.js", "rkOpenContextModal"),
        ]
        for rel_path, fn_name in installed(cases):
            with self.subTest(file=rel_path, fn=fn_name):
                source = (ROOT / rel_path).read_text(encoding="utf-8")
                body = js_function(source, fn_name)
                self.assertIn("rkOpenSheetModal(", body)
                self.assertRegex(body, r"\bfooter\b")
                self.assertNotIn("el('div', 'rk-fiche-act'", body)

    def test_empty_sheet_footer_is_hidden_in_css(self) -> None:
        css = (ROOT / "src/css/blocks/90-overrides.css").read_text(encoding="utf-8")
        self.assertIn("body.rk .rk-f-pied:empty", css)

    def test_home_indicator_is_cleared_once_by_the_panel(self) -> None:
        css = (ROOT / "src/css/blocks/90-overrides.css").read_text(encoding="utf-8")
        for selector in ("body.rk .rk-f-pied", "body.rk .rk-fiche .rk-fiche-corps"):
            rules = css_rules(css, selector)
            self.assertTrue(rules, selector)
            for rule in rules:
                self.assertNotIn("safe-area-inset-bottom", rule, selector)
        panel = "".join(css_rules(css, "body.rk .rk-fiche .rk-lect-pan:is(.sy-large, .tk-large)"))
        self.assertIn("safe-area-inset-bottom", panel)

    def test_footer_actions_are_rows_and_the_primary_one_a_full_button_at_the_end(self) -> None:
        css = (ROOT / "src/css/blocks/90-overrides.css").read_text(encoding="utf-8")
        self.assertIn("flex-direction: column", css_rules(css, "body.rk .rk-f-pied")[0])
        self.assertIn("background: transparent", css_rules(css, "body.rk .rk-f-pied")[0])
        row = css_rules(css, ":root body.rk .rk-f-pied > .rk-btn:not(.bleu)")[0]
        for declaration in ("background: none !important", "border-radius: 0 !important", "min-height: 50px"):
            self.assertIn(declaration, row)
        self.assertIn("order: 1", css_rules(css, ":root body.rk .rk-f-pied > .rk-btn.bleu")[0])

    def test_no_pictogram_nor_logo_on_the_buttons_of_a_footer(self) -> None:
        """No pictogram on a button."""
        cases = [
            ("01a-items-agenda.js", "itemsBuildSheetActions"),
            ("01c-budget.js", "buildBudgetHideButton"),
            ("01d-bank-tables-bets.js", "openBankTxModal"),
            ("01d-bank-tables-bets.js", "betBuildSheetFooter"),
            ("01f-groceries-drive.js", "openDriveModal"),
            ("03b-modals-treatments-recovery.js", "pacingAlertFooter"),
            ("03b-modals-treatments-recovery.js", "pacingMedStockFooter"),
            ("04-car.js", "carBuildServiceFooter"),
            ("05b-todo-sheets.js", "todoMailActions"),
            ("06-notes.js", "openNoteModal"),
        ]
        for name, function in cases:
            with self.subTest(function=function):
                body = js_function((ROOT / "src/js/blocks" / name).read_text(encoding="utf-8"), function)
                self.assertNotRegex(body, r"\b(icon|domain):")

    def test_no_pictogram_on_the_text_buttons_of_the_pages(self) -> None:
        cases = [
            ("07-music.js", "musicSuggestionRow", "rkButton('Ajouter', {"),
            ("03b-modals-treatments-recovery.js", "pacingPharmacyPhone", "rkButton('Appeler', {"),
            ("03c-cardio-dossier.js", None, "rkButton('Cœur à allure facile', {"),
        ]
        for name, function, call in cases:
            with self.subTest(call=call):
                source = (ROOT / "src/js/blocks" / name).read_text(encoding="utf-8")
                body = js_function(source, function) if function else source
                options = body.split(call, 1)[1].split("})", 1)[0]
                self.assertNotRegex(options, r"\b(icon|domain):")

    def test_phone_sheet_floats_off_every_edge(self) -> None:
        css = (ROOT / "src/css/blocks/90-overrides.css").read_text(encoding="utf-8")
        panel = css_rules(css, "body.rk .rk-fiche .rk-lect-pan:is(.sy-large, .tk-large)")[0]
        self.assertIn("width: calc(100% - 16px)", panel)
        self.assertIn("border-radius: var(--r-xl);", panel)

    def test_form_rows_have_no_block_no_arrows(self) -> None:
        css = (ROOT / "src/css/blocks/90-overrides.css").read_text(encoding="utf-8")
        rows = "body.rk .rk-fiche-corps ul.rk-liste.rk-f-form"
        self.assertIn("background: none", css_rules(css, rows)[0])
        self.assertIn("appearance: textfield", css_rules(css, "body.rk input[type='number']")[0])
        budget = (ROOT / "src/js/blocks/01c-budget.js").read_text(encoding="utf-8")
        self.assertIn("rk-f-form", js_function(budget, "fillEnvelopeModal"))

    def test_no_line_between_the_rows_of_a_sheet(self) -> None:
        css = (ROOT / "src/css/blocks/90-overrides.css").read_text(encoding="utf-8")
        for selector in ("body.rk .rk-fiche-dl", "body.rk .rk-fiche-dl .rk-f-kv", "body.rk .rk-f-cell"):
            self.assertNotIn("border", css_rules(css, selector)[0])
        self.assertNotIn(".rk-f-cell:nth-child", css)

    def test_sheet_lists_have_no_inner_card_box_and_no_nested_card(self) -> None:
        """No card inside a sheet: lists sit flush on its surface."""
        overrides = (ROOT / "src/css/blocks/90-overrides.css").read_text(encoding="utf-8")
        list_css = (ROOT / "src/css/core/07-list.css").read_text(encoding="utf-8")
        self.assertIn("background: none", css_rules(overrides, "body.rk .rk-fiche-corps ul.rk-liste")[0])
        home_lists = ":root body.rk .rk-fiche-corps :is(.afaire, .sem-jour) > :is(ul, ol)"
        self.assertIn("background: none", css_rules(list_css, home_lists)[0])
        stand = js_function((ROOT / "src/js/blocks/14-stand.js").read_text(encoding="utf-8"), "standFillSettings")
        self.assertNotIn("rkCard(", stand)
        reminder_src = (ROOT / "src/js/blocks/02g-reminder-days.js").read_text(encoding="utf-8")
        reminder = js_function(reminder_src, "reminderOpenSheet")
        self.assertNotIn("carte ", reminder)

    def test_every_choice_picker_sheet_uses_rk_choice_list(self) -> None:
        """Choice pickers use rkChoiceList, never rkListRow with chevrons."""
        cases = [
            ("src/js/blocks/01i-budget-refunds.js", "openBudgetRefundPicker", "rkChoiceList("),
            ("src/js/blocks/01c-budget.js", "fillBudgetMonthPicker", "rkChoiceList("),
            ("src/js/blocks/01c-budget.js", "fillBudgetCategoryPicker", "rkChoiceList("),
            ("src/js/blocks/07d-music-devices.js", "musicOpenDevices", "rkChoiceList("),
            ("addons/admin/js/10a1-workflows.js", "workflowOpenChooser", "rkChoiceRow("),
        ]
        for rel_path, fn_name, expected in installed(cases):
            with self.subTest(file=rel_path, fn=fn_name):
                body = js_function((ROOT / rel_path).read_text(encoding="utf-8"), fn_name)
                self.assertIn(expected, body)
                self.assertNotIn("bk-acts", body)
                self.assertNotIn("bk-pick", body)
                if fn_name != "fillBudgetCategoryPicker":
                    self.assertNotIn("rkListRow(", body)

    def test_mute_label_elides_before_a_vowel(self) -> None:
        source = (ROOT / "src/js/blocks/01a-items-agenda.js").read_text(encoding="utf-8")
        pattern = re.search(r"^const ITEMS_ELIDED_START = .*$", source, re.M)
        self.assertIsNotNone(pattern)
        script = (
            pattern.group(0)
            + js_function(source, "itemsMuteLabel")
            + "console.log(JSON.stringify(['Estelle', 'Élodie', 'Marie', 'Yann'].map(itemsMuteLabel)));"
        )
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True, timeout=30)
        self.assertEqual(
            json.loads(result.stdout),
            [
                "Ne plus me parler d\u2019Estelle",
                "Ne plus me parler d\u2019Élodie",
                "Ne plus me parler de Marie",
                "Ne plus me parler de Yann",
            ],
        )


if __name__ == "__main__":
    unittest.main()
