#!/usr/bin/env python3
"""Where the Spotify remote plays (07d-music-devices.js): the real functions run in node on made-up answers. Offline.

python3 -I tests/test_music_devices_js.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEVICES_JS = ROOT / "src" / "js" / "blocks" / "07d-music-devices.js"

STUBS = """
const MUSIC_STATE = { device: null, chosenAt: 0, opening: null, openingContent: null, said: [] };
MUSIC_STATE.say = (text) => MUSIC_STATE.said.push(text);
const stored = {};
const localStorage = { getItem: (key) => stored[key], setItem: (key, value) => { stored[key] = value; } };
class Event {}
const document = { dispatchEvent() { MUSIC_STATE.said.push('(started)'); } };
const sent = [];
let replies = {};
const musicPostAction = (path, body) => {
  sent.push(body);
  return Promise.resolve(replies[body.action] || { ok: true });
};
const musicStartPlayback = (body) => musicPlayOnAppleTv(body);
const musicReadAfterCommand = () => {};
const player = (current, devices) => ({
  current, devices, likes: [{ uri: 'l1' }, { uri: 'l2' }], statusEl: {},
  deviceButton: { dataset: { nom: 'Apple TV' } },
});
const MAC = { id: 'mac1', nom: 'MacBook', type: 'Computer' };
const TV = { id: 'tv1', nom: 'Séjour', type: 'TV', apple_tv: true };
"""


@unittest.skipUnless(shutil.which("node"), "node is needed")
class DevicesTest(unittest.TestCase):
    """The choice of a device and the two steps of the Apple TV."""

    def run_js(self, body: str) -> Any:
        code = STUBS + DEVICES_JS.read_text(encoding="utf-8")
        code += f"(async () => {{ {body} }})().then((value) => console.log(JSON.stringify(value)));"
        run = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_choosing_the_apple_tv_opens_it_then_plays_the_ready_track(self) -> None:
        """The page used to select the Apple TV without ever starting the music."""
        result = self.run_js(
            "replies = { apple_tv: { ok: true, avant: ['mac1'] } };"
            "await musicMoveTo(player({ actif: false }, [MAC]), '__atv');"
            "return { sent, said: MUSIC_STATE.said, stored };"
        )
        self.assertEqual(
            result["sent"],
            [{"action": "apple_tv"}, {"uris": ["l1", "l2"], "action": "apple_tv_lire", "avant": ["mac1"]}],
        )
        self.assertEqual(result["said"][0], "Ouverture de Spotify sur l’Apple TV…")
        self.assertEqual(result["said"][-2:], ["", "(started)"])
        self.assertEqual(result["stored"], {"rk-mq-appareil": "__atv"})

    def test_what_plays_moves_there_and_a_second_start_replaces_the_first(self) -> None:
        sent = self.run_js(
            "MUSIC_STATE.device = '__atv';"
            "const first = musicPlayOnAppleTv({}); const second = musicPlayOnAppleTv({ uri: 'x' });"
            "await Promise.all([first, second]); return sent;"
        )
        self.assertEqual(sent, [{"action": "apple_tv"}, {"uri": "x", "action": "apple_tv_lire", "avant": []}])

    def test_a_failed_opening_stops_there_and_is_said(self) -> None:
        result = self.run_js(
            "replies = { apple_tv: { ok: false, erreur: 'non' } };"
            "const answer = await musicPlayOnAppleTv({}); return { answer, sent, said: MUSIC_STATE.said };"
        )
        self.assertEqual((len(result["sent"]), result["said"][-1], result["answer"]["ok"]), (1, "non", False))

    def followed(self, device: str | None, current: str, devices: str, chosen_at: str = "0") -> str:
        return self.run_js(
            f"MUSIC_STATE.device = {json.dumps(device)}; MUSIC_STATE.chosenAt = {chosen_at};"
            f"musicFollowDevice(player({current}, {devices})); return MUSIC_STATE.device;"
        )

    def test_the_choice_follows_what_plays_and_keeps_the_sleeping_apple_tv(self) -> None:
        self.assertEqual(self.followed("__atv", "{ joue: false }", "[MAC]"), "__atv")
        self.assertEqual(self.followed("__atv", "{ joue: true, appareil_id: 'mac1' }", "[MAC]"), "mac1")
        on_tv = "{ joue: true, appareil_id: 'tv1', appareil_apple_tv: true }"
        self.assertEqual(self.followed("mac1", on_tv, "[MAC, TV]"), "__atv")
        self.assertEqual(self.followed("gone", "{ joue: false }", "[MAC]"), "mac1")
        self.assertEqual(self.followed(None, "{ joue: false }", "[]"), None)

    def test_a_choice_just_made_is_not_undone_by_a_late_answer(self) -> None:
        late = "{ joue: true, appareil_id: 'mac1' }"
        self.assertEqual(self.followed("__atv", late, "[MAC]", "Date.now()"), "__atv")

    def test_the_sheet_lists_the_apple_tv_once_and_first(self) -> None:
        choices = self.run_js("return musicDeviceChoices([MAC, TV], { joue: true, appareil_id: 'tv1' });")
        self.assertEqual(
            [(choice["name"], choice["note"]) for choice in choices],
            [("Apple TV", "En lecture ici"), ("MacBook", "Ordinateur")],
        )


if __name__ == "__main__":
    unittest.main()
