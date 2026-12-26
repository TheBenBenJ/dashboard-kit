#!/usr/bin/env python3
"""A ticked market reminder stays ticked when the quote moves.

The tick was kept under the title, which holds the day's percentage: a new quote made a new, unticked line. Runs the
tile builder, the Google Tasks keys and `navTodoAddStandaloneCheckbox` (in node with a tiny DOM stand-in). Offline.

python3 -I tests/test_market_reminder_tick.py
"""

from __future__ import annotations

import datetime
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.google_reminders import lines_from_brief  # noqa: E402
from write_brief_parts.context import RunContext  # noqa: E402
from write_brief_parts.day_data import build_tiles  # noqa: E402

NAV_JS = ROOT / "src" / "js" / "core" / "03-nav.js"
MORNING = datetime.datetime(2026, 12, 23, 10, 0)

STUB = """
const node = () => ({ classList: { toggle() {} }, setAttribute() {}, appendChild() {} });
const el = node;
const storage = {};
const readStorage = (key) => storage[key] || null;
const writeStorage = (key, value) => { storage[key] = value; };
const navTodoRecount = () => {};
const document = { addEventListener() {}, dispatchEvent() {} };
class CustomEvent {}
"""


def market_tile(change_pct: float, now: datetime.datetime = MORNING, symbol: str = "CW8.PA") -> dict[str, Any]:
    """The home tile of a holding that moved by `change_pct` on the day of `now`."""
    ctx = RunContext(now=now, config={}, cache={}, previous_day={})
    quote = {"symbole": symbol, "var_jour_pct": change_pct, "horodatage": now.isoformat()}
    with mock.patch.object(RunContext, "read_json", return_value={"cours": [quote]}):
        (tile,) = build_tiles(ctx, None, [], [])
    return tile


def google_target(tile: dict[str, Any], day: str = "2026-12-23") -> str:
    """The shared tick the Google Tasks sync reads and writes for a tile."""
    (line,) = lines_from_brief({"date": day, "tuiles": [tile]})
    return line.target


class MarketReminderTickTest(unittest.TestCase):
    """The tick follows the holding and the day, not the percentage."""

    def test_same_key_when_the_quote_moves(self) -> None:
        before, after = market_tile(12.3), market_tile(12.9)
        self.assertNotEqual(before["titre"], after["titre"])
        self.assertEqual(before["cle"], after["cle"])
        self.assertEqual(google_target(before), google_target(after))

    def test_another_holding_or_day_alerts_again(self) -> None:
        keys = {
            market_tile(12.3)["cle"],
            market_tile(12.3, symbol="BTC-EUR")["cle"],
            market_tile(12.3, now=MORNING + datetime.timedelta(days=1))["cle"],
        }
        self.assertEqual(len(keys), 3)

    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_the_page_keeps_the_tick_after_a_refresh(self) -> None:
        match = re.search(
            r"^function navTodoAddStandaloneCheckbox\(.*?^}$",
            NAV_JS.read_text(encoding="utf-8"),
            re.MULTILINE | re.DOTALL,
        )
        assert match is not None
        before, after = market_tile(12.3), market_tile(12.9)
        script = (
            STUB
            + match.group(0)
            + f"""
const todo = {{ brief: {{ date: '2026-12-23' }} }};
const first = navTodoAddStandaloneCheckbox(todo, node(), {json.dumps(before)});
first.checked = true;
first.onchange();
const second = navTodoAddStandaloneCheckbox(todo, node(), {json.dumps(after)});
console.log(JSON.stringify({{ checked: second.checked, keys: Object.keys(storage) }}));
"""
        )
        output = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(output), {"checked": True, "keys": [google_target(after)]})


if __name__ == "__main__":
    unittest.main()
