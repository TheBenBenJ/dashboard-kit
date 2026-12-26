#!/usr/bin/env python3
"""Scenes of the Télécommande are tiles of the same shape as the accessories.

A scene launched in one touch and a pair « Allumer / Éteindre » are drawn by `homeBuildTile`, the drawing of an
accessory card, inside the same `.maison-accs` grid; the one-touch scene's button covers the tile the way the
accessory's switch does. A lock reads « verrouillée / déverrouillée ». The builders run in node over a small DOM
stand-in. Offline: reads the sources only.

python3 -I tests/test_home_scene_tiles.py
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

HOME_JS = ROOT / "src" / "js" / "blocks" / "05-home-control.js"
GLASS_CSS = ROOT / "src" / "css" / "blocks" / "95-verre.css"
CSS_BLOCKS = ROOT / "src" / "css" / "blocks"
REMOTE_CSS = CSS_BLOCKS / "05a-remote.css"
REMOTE_JS = ROOT / "src" / "js" / "blocks" / "05a-remote-overview.js"

# A DOM element as the builders use it: class list, dataset, children, text and attributes.
DOM_STUB = """
class FakeClassList {
  constructor(node) { this.node = node; }
  get items() { return this.node.className.split(' ').filter(Boolean); }
  contains(name) { return this.items.includes(name); }
  add(name) { if (!this.contains(name)) this.node.className = this.items.concat(name).join(' '); }
  remove(name) { this.node.className = this.items.filter((item) => item !== name).join(' '); }
  toggle(name, on) { if (on) this.add(name); else this.remove(name); }
}
const document = {
  createElement(tag) {
    const node = { tag, className: '', dataset: {}, children: [], attributes: {}, textContent: '' };
    node.classList = new FakeClassList(node);
    node.appendChild = (child) => node.children.push(child);
    node.setAttribute = (key, value) => { node.attributes[key] = value; };
    node.style = { setProperty(key, value) { this[key] = value; } };
    return node;
  },
};
const createIcon = (name) => ({ icon: name });
const rkMiniSwitch = () => el('button', 'maison-switch');
const localStorage = { setItem() {} };
const homeLaunch = () => {};
const homeFeedback = () => {};
const homeDeviceIcon = () => ({ icon: 'maison' });
const SYNC_ENABLED = true;
const BUTTON_CONFIRM_LABEL = 'Confirmer ?';
const BUTTON_CONFIRM_WINDOW_MS = 4000;
"""
FUNCTIONS = (
    "el",
    "homeNormalize",
    "homeComparableName",
    "homeSceneStyle",
    "homeAccessoryIcon",
    "homeRemember",
    "homeBuildSwitch",
    "homeBuildTile",
    "homeLaunchButton",
    "homeBuildSceneChip",
    "homeBuildSceneToggle",
    "homeBuildAccessoryCard",
    "homeApplyStates",
    "homeShowUnread",
    "homeReadStates",
    "homeFileShortcut",
    "homeReadNames",
    "homeGroupShortcuts",
    "homeBuildSceneRow",
    "homeBuildScenesSection",
    "homeBuildShortcutTile",
    "homeBuildOtherSection",
    "homeSectionTitle",
    "homeStartGameMode",
    "renderGameModeBlock",
)
OBJECT_CONSTANTS = ("HOME_OBJECTS", "HOME_SCENE_TONES", "HOME_LOCK_WORDS")
ARRAY_CONSTANTS = ("HOME_ACCESSORY_PICTOS",)
LINE_CONSTANTS = ("HOME_IDLE_LINE", "HOME_UNREAD_LINE", "HOME_SCENES_PER_ROW", "HOME_SCENES_TWO_ABREAST")
CONTROLS_JS = ROOT / "src" / "js" / "core" / "02d-controls.js"
DOM_UTILS_JS = ROOT / "src" / "js" / "core" / "00-dom-utils.js"


def _js_function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _js_const(source: str, name: str) -> str:
    """The declaration of a top-level JavaScript constant: one line, or an object or a list closed at column 0."""
    match = re.search(rf"^const {name} = (?:\{{[^\n]*\}};|\{{.*?^\}};|\[.*?^\];|.*?;)\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no constant {name}")
    return match.group(0)


def _builders() -> str:
    """The Télécommande's tile builders with what they need, ready for node."""
    home = HOME_JS.read_text(encoding="utf-8")
    dom = DOM_UTILS_JS.read_text(encoding="utf-8")
    parts = [DOM_STUB, _js_function(CONTROLS_JS.read_text(encoding="utf-8"), "rkEmptyState")]
    parts += [_js_const(home, name) for name in OBJECT_CONSTANTS + ARRAY_CONSTANTS + LINE_CONSTANTS]
    parts += [_js_function(dom if name == "el" else home, name) for name in FUNCTIONS]
    return "".join(parts)


def _shape(code: str) -> object:
    """Runs the builders and `code`, which prints one JSON value."""
    result = subprocess.run(["node", "-e", _builders() + code], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class SceneTilesTest(unittest.TestCase):
    """Scenes and accessories come out of the same tile builder, in the same grid."""

    def test_scenes_are_accessory_tiles_in_the_accessory_grid(self) -> None:
        code = """
const home = { remembered: {}, sceneListeners: [] };
const row = homeBuildSceneRow(home, [
  { name: 'Bonne nuit', meta: { libelle: 'Bonne nuit', picto: 'lune' } },
  { name: 'Allumer Cinéma', meta: { groupe: 'Cinéma', etat: 'on', picto: 'tv' } },
  { name: 'Éteindre Cinéma', meta: { groupe: 'Cinéma', etat: 'off', picto: 'tv' } },
]);
console.log(JSON.stringify({
  grid: row.className,
  tiles: row.children.map((tile) => tile.className),
  tones: row.children.map((tile) => tile.dataset.obj),
  controls: row.children.map((tile) => tile.children[1].className),
  lines: row.children.map((tile) => tile.children[0].children[1].children[1].textContent),
}));
"""
        shape = _shape(code)
        self.assertEqual(shape["grid"], "maison-accs")
        self.assertEqual(shape["tiles"], ["maison-acc-carte scene-maison", "maison-acc-carte scene-maison"])
        self.assertEqual(shape["tones"], ["nuit", "tele"])
        self.assertEqual(shape["controls"], ["maison-lancer", "maison-switch"])
        self.assertEqual(shape["lines"], ["", ""])

    def test_scenes_fill_even_rows_beside_no_title(self) -> None:
        code = """
const home = { remembered: {}, sceneListeners: [] };
const draw = (count) => {
  const scenes = Array.from({ length: count }, (_, index) => ({ name: 'Scène ' + index }));
  const row = homeBuildScenesSection(home, scenes);
  return [row.children.length, row.style['--scenes'], row.classList.contains('nombreuses')];
};
console.log(JSON.stringify([4, 6, 9, 13].map(draw)));
"""
        self.assertEqual(_shape(code), [[4, "4", False], [6, "6", True], [9, "5", True], [13, "5", True]])

    def test_an_accessory_uses_the_same_tile(self) -> None:
        code = """
const home = { remembered: {}, sceneListeners: [], deviceStates: {} };
const card = homeBuildAccessoryCard(home, { nom: 'Lampe TV', categorie: 'lampe', on: 'a', off: 'b' });
const tile = homeBuildTile({ picto: 'x', title: 'Lampe TV', line: 'Lampe' }).card;
console.log(JSON.stringify([card.className, card.children[0].className, tile.className]));
"""
        self.assertEqual(_shape(code), ["maison-acc-carte", "tete", "maison-acc-carte"])

    def test_a_lock_reads_locked_or_unlocked(self) -> None:
        code = """
const home = { remembered: { 'acc:Serrure': 'on' }, sceneListeners: [], deviceStates: {} };
const lock = { nom: 'Serrure', categorie: 'serrure', on: 'Verrouiller Serrure', off: 'Déverrouiller Serrure' };
const card = homeBuildAccessoryCard(home, lock);
const line = card.children[0].children[1].children[1];
const shown = [line.textContent];
card.children[1].setState('off');
shown.push(line.textContent);
console.log(JSON.stringify(shown));
"""
        self.assertEqual(_shape(code), ["Verrouillée", "Déverrouillée"])

    def test_a_tile_at_rest_is_its_name_alone(self) -> None:
        """The switches say no more than they must."""
        code = """
const home = { remembered: { 'acc:Lampe': 'on', 'scene:Cinéma': 'on' }, sceneListeners: [], deviceStates: {} };
const lineOf = (card) => card.children[0].children[1].children[1].textContent;
const lamp = homeBuildAccessoryCard(home, { nom: 'Lampe', categorie: 'lampe', on: 'a', off: 'b' });
const shown = [lineOf(lamp), lineOf(homeBuildSceneToggle(home, { group: 'Cinéma', on: 'a', off: 'b' }))];
home.deviceStates.Lampe({});
shown.push(lineOf(lamp));
console.log(JSON.stringify({ shown, title: homeSectionTitle('prise', 'Séjour').children.length }));
"""
        self.assertEqual(_shape(code), {"shown": ["", "", "Pas de réponse"], "title": 2})

    def _silent_house(self, remembered: dict[str, str], answer: str, read: tuple[str, ...] = ("A",)) -> object:
        """The line and the look of a lamp the house reads, one it never does, and a scene that follows the first."""
        code = """
const home = { remembered: REMEMBERED, sceneListeners: [], deviceStates: {} };
home.read = homeReadNames({ lus: READ });
const accessory = (name, state) => ({ genre: 'accessoire', accessoire: name, piece: 'Salon', etat: state });
const { rooms } = homeGroupShortcuts({
  raccourcis: [{ nom: 'Allumer A' }, { nom: 'Allumer B' }],
  index: { raccourcis: {
    'Allumer A': accessory('A', 'on'),
    'Allumer B': accessory('B', 'on'),
    'État A': { genre: 'etat', accessoire: 'A' },
    'État B': { genre: 'etat', accessoire: 'B' },
  } },
});
const cards = [
  homeBuildAccessoryCard(home, rooms.Salon.A),
  homeBuildAccessoryCard(home, rooms.Salon.B),
  homeBuildSceneToggle(home, { group: 'Cinéma', on: 'a', off: 'b', suit: { A: 'on' } }),
];
const look = () => cards.map((card) => [card.children[0].children[1].children[1].textContent, card.className]);
const answers = [ANSWER, Promise.resolve({ json: () => ({ etat: { accessoires: { A: { etat: 'on' } } } }) })];
const rkFetchJson = () => answers.shift();
homeReadStates(home);
home.reading.then(() => {
  const silent = look();
  homeReadStates(home);
  return home.reading.then(() => console.log(JSON.stringify([silent, look()])));
});
"""
        for name, value in (("REMEMBERED", json.dumps(remembered)), ("READ", json.dumps(read)), ("ANSWER", answer)):
            code = code.replace(name, value)
        return _shape(code)

    def test_a_silent_house_is_not_a_house_switched_off(self) -> None:
        """A lamp whose relay does not answer is not shown as off."""
        tile, scene = "maison-acc-carte", "maison-acc-carte scene-maison"
        mute = [["Pas de réponse", f"{tile} muet"], ["", tile], ["Pas de réponse", f"{scene} muet"]]
        lit = [["", f"{tile} on"], ["", tile], ["", f"{scene} on"]]
        for answer in ("Promise.resolve({ json: () => ({ etat: null }) })", "Promise.reject(new Error('down'))"):
            with self.subTest(answer=answer):
                self.assertEqual(self._silent_house({}, answer), [mute, lit])

    def test_what_the_house_never_reads_stays_a_plain_tile(self) -> None:
        """A lamp the house never reads does not say « Pas de réponse »."""
        shown = self._silent_house({}, "Promise.resolve({ json: () => ({ etat: null }) })", read=())
        plain = ["", "maison-acc-carte"]
        self.assertEqual(shown[0], [plain, plain, ["", "maison-acc-carte scene-maison"]])

    def test_what_the_device_remembers_stays_while_the_house_is_silent(self) -> None:
        shown = self._silent_house({"acc:A": "on", "scene:Cinéma": "on"}, "Promise.reject(new Error('down'))")
        self.assertEqual([look for _, look in shown[0]], [look for _, look in shown[1]])
        self.assertEqual(shown[0][0], ["", "maison-acc-carte on"])

    def test_other_shortcuts_use_the_same_switch_tile(self) -> None:
        code = """
const section = homeBuildOtherSection({}, ['Éteindre PC Gaming'], true);
const grid = section.children[1];
const tile = grid.children[0];
console.log(JSON.stringify({
  grid: grid.className,
  tile: tile.className,
  btn: tile.children[1].className,
  title: tile.children[0].children[1].children[0].textContent,
  line: tile.children[0].children[1].children[1].textContent,
}));
"""
        self.assertEqual(
            _shape(code),
            {
                "grid": "maison-accs",
                "tile": "maison-acc-carte",
                "btn": "maison-lancer",
                "title": "Éteindre PC Gaming",
                "line": "",
            },
        )

    def test_game_mode_is_a_switch_tile_with_two_click_confirmation(self) -> None:
        code = """
const calls = [];
globalThis.fetch = (url, opts) => {
  calls.push({ url, method: opts.method });
  return Promise.resolve({ json: () => Promise.resolve({ ok: true, message: 'Redémarrage vers Windows.' }) });
};
const block = renderGameModeBlock({});
const grid = block.children[0];
const tile = grid.children[0];
const subtitle = tile.children[0].children[1].children[1];
const button = tile.children[1];
const feedback = block.children[1];
const before = {
  grid: grid.className,
  tile: tile.className,
  tone: tile.dataset.obj,
  btn: button.className,
  sub: subtitle.textContent,
};
button.onclick();
const armed = { sub: subtitle.textContent, scene: tile.classList.contains('scene-maison'), calls: calls.length };
button.onclick();
Promise.resolve().then(() => Promise.resolve()).then(() => {
  console.log(JSON.stringify({
    before,
    armed,
    after: { on: tile.classList.contains('on'), sub: subtitle.textContent, feedback: feedback.textContent, calls },
  }));
});
"""
        result = _shape(code)
        self.assertEqual(
            result["before"],
            {
                "grid": "maison-accs",
                "tile": "maison-acc-carte",
                "tone": "tele",
                "btn": "maison-lancer",
                "sub": "",
            },
        )
        self.assertEqual(result["armed"], {"sub": "Confirmer ?", "scene": True, "calls": 0})
        self.assertEqual(
            result["after"],
            {
                "on": True,
                "sub": "En route",
                "feedback": "Redémarrage vers Windows.",
                "calls": [{"url": "/game-mode", "method": "POST"}],
            },
        )


@unittest.skipUnless(shutil.which("node"), "node is needed")
class AccessoryPictoTest(unittest.TestCase):
    """Two accessories of one room never share a pictogram (design system, « Télécommande et Voiture »)."""

    def test_the_living_room_pictos_differ(self) -> None:
        code = """
const labels = ['TV', 'Apple TV', 'Ambilight', 'Ambilight Modes', 'Lampe TV', 'Clim de la 208', 'Charge de la 208'];
console.log(JSON.stringify(labels.map((libelle) => homeAccessoryIcon({ libelle, picto: 'tv' }))));
"""
        pictos = _shape(code)
        self.assertEqual(pictos, ["tv", "telecommande", "rk-aura", "sparkles", "rk-lampadaire", "vt-clim", "rk-eclair"])
        self.assertEqual(len(set(pictos)), len(pictos))


@unittest.skipUnless(shutil.which("node"), "node is needed")
class RemoteLayoutTest(unittest.TestCase):
    """The PC stands under the rooms and the long list of batteries faces both."""

    def _columns(self, types: list[str]) -> object:
        """The type of each card of the grid, a list for a column of cards."""
        code = """
const wrappers = {};
TYPES.forEach((type) => {
  const card = el('div', 'rk-cadre');
  card.dataset.type = type;
  card.querySelector = () => null;
  wrappers[type] = { card, remove() {} };
});
const page = [];
const section = {
  insertBefore: (node) => page.push(node),
  querySelector(selector) {
    const wrapper = wrappers[selector.match(/data-type="(\\w+)"/)[1]];
    return wrapper && selector.endsWith('> *') ? wrapper.card : wrapper;
  },
};
remoteOverview(section);
const name = (node) => node.dataset.type || node.children.map(name);
console.log(JSON.stringify(name(page[0].children[0])));
"""
        return _shape(REMOTE_JS.read_text(encoding="utf-8") + code.replace("TYPES", json.dumps(types)))

    def test_the_batteries_face_the_rooms_and_the_pc(self) -> None:
        self.assertEqual(self._columns(["maison", "batteries", "mode_jeu"]), [["maison", "mode_jeu"], "batteries"])

    def test_a_missing_card_leaves_the_others_in_place(self) -> None:
        self.assertEqual(self._columns(["maison", "batteries"]), [["maison"], "batteries"])
        self.assertEqual(self._columns(["maison", "mode_jeu"]), [["maison", "mode_jeu"]])


class SceneTileStyleTest(unittest.TestCase):
    """The one-touch scene's button covers its tile; the old scene pill is gone."""

    def test_the_launch_button_covers_the_tile(self) -> None:
        css = GLASS_CSS.read_text(encoding="utf-8")
        rule = re.search(r":root body\.rk \.maison-acc-carte > button\.maison-lancer \{([^}]*)\}", css)
        self.assertIsNotNone(rule)
        for declaration in ("position: absolute", "inset: 0", "opacity: 0"):
            with self.subTest(declaration=declaration):
                self.assertIn(declaration, rule.group(1))

    def test_no_tile_stretches_to_fill_the_shorter_column(self) -> None:
        """The switches keep their height beside a long list of batteries."""
        css = re.sub(r"/\*.*?\*/", "", REMOTE_CSS.read_text(encoding="utf-8"), flags=re.S)
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            if ".tl-scenes" in selector or not re.search(r"\.maison-(corps|section|accs)|\.bt-anneaux", selector):
                continue
            with self.subTest(selector=selector.strip()):
                self.assertNotRegex(body, r"flex(-grow)?: *1|grid-auto-rows: *1fr|height: *100%")

    def test_no_scene_pill_or_legacy_shortcut_tile_is_left(self) -> None:
        sources = [HOME_JS] + page_files("css")
        for path in sources:
            text = path.read_text(encoding="utf-8")
            for legacy in ("maison-scene", "maison-tuile", "maison-grille"):
                with self.subTest(path=path.name, legacy=legacy):
                    self.assertNotIn(legacy, text)


if __name__ == "__main__":
    unittest.main()
