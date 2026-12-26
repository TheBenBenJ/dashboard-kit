#!/usr/bin/env python3
"""The remote of Musique keeps the newest liked track ready to play.

The first version started the like when the owner pressed Pause, and underlined the title with dashes. The real
functions run in node on a minimal page: what is shown, what the main button does, which covers are drawn. Offline.

python3 -I tests/test_music_likes_js.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
LIKES_JS = ROOT / "src" / "js" / "blocks" / "07c-music-likes.js"
DATES_JS = ROOT / "src" / "js" / "core" / "01a-dates.js"
MUSIC_JS = ROOT / "src" / "js" / "blocks" / "07-music.js"
DEVICES_JS = ROOT / "src" / "js" / "blocks" / "07d-music-devices.js"

# Just enough of a page for the remote: elements keep their children, text and attributes.
STUBS = """
const document = { hidden: false, addEventListener() {}, dispatchEvent() {} };
const localStorage = { getItem: () => null, setItem() {} };
const setInterval = () => 0;
const SYNC_ENABLED = true;
const createIcon = (name) => el('svg', name);
const rkHoldLoading = () => () => {};
const commands = [];
const answers = {};
const fetch = (url, options) => {
  if (options.body) commands.push(JSON.parse(options.body));
  return Promise.resolve({ ok: true, json: () => Promise.resolve(answers[url.split('?')[0]]) });
};
function el(tag, className, text) {
  const node = { tag, className: className || '', children: [], hidden: false, style: {}, text: text || '' };
  node.dataset = {};
  node.classList = { toggle() {}, add() {} };
  node.setAttribute = () => {};
  node.appendChild = (child) => { node.children.push(child); return child; };
  node.closest = () => null;
  Object.defineProperty(node, 'firstChild', { get: () => node.children[0] });
  Object.defineProperty(node, 'textContent', {
    get: () => node.text,
    set: (value) => { node.text = value; node.children = []; },
  });
  return node;
}
const rkButton = (text) => el('button', 'rk-btn', text);
const find = (node, className) =>
  node.className === className ? node : node.children.map((c) => find(c, className)).find(Boolean);
const settle = () => new Promise((resolve) => setTimeout(resolve, 5));
const likes = ['a', 'b', 'c'].map((id) => (
  { uri: 'spotify:track:' + id, titre: id.toUpperCase(), artistes: 'Artist', image: id + '.jpg', duree: 61000 }
));
"""

SCENARIO = """
(async () => {
  answers['/music/likes'] = { titres: likes };
  answers['/music/now-playing'] = STATE;
  answers['/music/command'] = { ok: true };
  const card = renderMusicPlayerBlock({});
  await settle();
  const title = find(card, 'mq-titre');
  const strip = find(card, 'mq-likes');
  find(card, 'mq-key grand').onclick();
  await settle();
  if (strip.children[0]) strip.children[0].onclick();
  await settle();
  console.log(JSON.stringify({
    caption: !title.children[0].hidden,
    title: title.children[1].text,
    titleClass: title.children[1].className,
    covers: strip.children.map((c) => c.children[1].text),
    commands,
  }));
  process.exit(0);
})();
"""


@unittest.skipUnless(shutil.which("node"), "node is needed")
class ReadyTrackTest(unittest.TestCase):
    """What the remote shows and sends, at rest, playing and paused."""

    def remote(self, state: dict[str, Any] | None) -> dict[str, Any]:
        """Draw the remote for `state`, press its main button, then its first cover."""
        code = STUBS + "".join(path.read_text(encoding="utf-8") for path in (DATES_JS, MUSIC_JS, LIKES_JS, DEVICES_JS))
        code += SCENARIO.replace("STATE", json.dumps(state))
        run = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_at_rest_the_newest_like_is_ready_and_the_older_ones_follow(self) -> None:
        for state in ({"actif": False, "joue": False}, None):
            with self.subTest(state=state):
                remote = self.remote(state)
                self.assertEqual((remote["caption"], remote["title"], remote["titleClass"]), (True, "A", ""))
                self.assertEqual(remote["covers"], ["B", "C"])
                self.assertEqual(
                    remote["commands"],
                    [
                        {"action": "lire", "uris": ["spotify:track:a", "spotify:track:b", "spotify:track:c"]},
                        {"action": "lire", "uris": ["spotify:track:b", "spotify:track:c"]},
                    ],
                )

    def test_the_main_button_pauses_what_plays_and_resumes_what_is_paused(self) -> None:
        for playing, action in ((True, "pause"), (False, "reprendre")):
            with self.subTest(playing=playing):
                remote = self.remote({"actif": True, "joue": playing, "titre": "Now", "artistes": "X", "duree": 9})
                self.assertEqual((remote["caption"], remote["title"]), (False, "Now"))
                self.assertEqual(remote["commands"][0], {"action": action})
                self.assertEqual(remote["covers"], ["A", "B", "C"])

    def test_the_liked_track_that_plays_is_not_repeated_under_the_remote(self) -> None:
        playing = {"actif": True, "joue": True, "titre": "B", "artistes": "X", "duree": 9, "uri": "spotify:track:b"}
        self.assertEqual(self.remote(playing)["covers"], ["A", "C"])


if __name__ == "__main__":
    unittest.main()
