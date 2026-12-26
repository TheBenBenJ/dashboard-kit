#!/usr/bin/env python3
"""Investissement and Patrimoine follow the prices without a new page.

Runs `src/js/blocks/02h2-live-worth.js` in node on small stand-ins. Offline, fictional amounts.

python3 -I tests/test_live_worth.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
LIVE_WORTH_JS = ROOT / "src" / "js" / "blocks" / "02h2-live-worth.js"

STUBS_JS = """
const INVEST_PERCENT = 100, LIVE_MARKETS_POLL_MS = 15000, WEALTH_INVESTED_NAME = 'Placements';
const formatEuros = value => value + ' €';
const rkParseNumber = text => parseFloat(text.replace(/ /g, ''));
const rkStatusBadge = () => ({});
const liveSetText = (node, text) => { node.textContent = text; };
const liveFlashText = liveSetText;
let watch = null;
const rkWatchLive = options => { watch = options; };
const text = textContent => ({ textContent });
const net = text('135 000 €'), note = text("110 000 € hors biens d'usage"), amount = text('11 000 €');
const row = { querySelector: () => amount };
const card = {
  querySelector: selector => ({ '.bk-gros b': net, '.note': note, '.rk-cadre-t': { appendChild() {} } })[selector],
  querySelectorAll: () => [null, row],
};
const section = { querySelector: () => card };
const assets = () => [
  { name: 'Appartement', amount: 100000 },
  { name: 'Placements', amount: 11000, value: '11 000 €', text: '11 000 € en bourse' },
];
"""


@unittest.skipUnless(shutil.which("node"), "node is needed")
class LiveWorthTest(unittest.TestCase):
    """What a reading changes on the page."""

    def _run(self, code: str) -> Any:
        """The JSON printed by a script that sees the module."""
        script = STUBS_JS + LIVE_WORTH_JS.read_text(encoding="utf-8") + code
        done = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, check=True, timeout=20)
        return json.loads(done.stdout)

    def test_the_net_worth_moves_with_the_investments_and_never_drifts(self) -> None:
        out = self._run("""
const list = assets();
followWealth(section, list);
const seen = [11250.4, 10900, null, 10900].map(placements => {
  watch.draw({ placements });
  return [amount.textContent, net.textContent, note.textContent];
});
console.log(JSON.stringify({ seen, pace: watch.everyMs, sheet: [list[1].value, list[1].text] }));
""")
        low = ["10900 €", "134900 €", "109900 € hors biens d'usage"]
        self.assertEqual(out["seen"], [["11250 €", "135250 €", "110250 € hors biens d'usage"], low, low, low])
        self.assertEqual((out["pace"], out["sheet"]), (15000, ["10900 €", "10900 € en bourse"]))

    def test_without_investments_nothing_is_followed(self) -> None:
        out = self._run("""
followWealth(section, undefined);
followWealth(section, [{ name: 'Appartement' }]);
console.log(JSON.stringify(watch));
""")
        self.assertIsNone(out)

    def test_the_gain_follows_the_price_and_the_cost_stays(self) -> None:
        out = self._run("""
const held = { valeur: 1100, plus_value: 100, dernier: 11, var_jour_pct: 0 };
const plan = { dernier: 5 };
applyLiveQuote(held, { dernier: 12, var_jour_pct: 9, valeur: 1200 });
applyLiveQuote(plan, { dernier: 6, var_jour_pct: 20, valeur: null });
console.log(JSON.stringify([held, plan]));
""")
        self.assertEqual(
            out,
            [
                {"valeur": 1200, "plus_value": 200, "dernier": 12, "var_jour_pct": 9, "plus_value_pct": 20},
                {"dernier": 6, "var_jour_pct": 20},
            ],
        )

    def test_the_ring_says_the_same_total_as_the_card(self) -> None:
        out = self._run("""
const investSigned = (value, digits, unit) => value.toFixed(digits) + ' ' + unit;
const center = text('4970 €'), gain = text(''), etf = text('3700 €');
const legend = { querySelector: selector => (selector === '.rk-an-nm' ? text('ETF') : etf) };
const ring = {
  querySelector: selector => (selector === '.rk-an-c1' ? center : gain), querySelectorAll: () => [legend],
};
const held = [{ classe: 'ETF', valeur: 3000 }, { classe: 'ETF', valeur: 800 }, { classe: 'Crypto', valeur: 900 }];
updateLiveAllocation(ring, { value: 4700, gainPercent: 1.5 }, held);
console.log(JSON.stringify([center, gain, etf].map(node => node.textContent)));
""")
        self.assertEqual(out, ["4700 €", "1.50 %", "3800 €"])


if __name__ == "__main__":
    unittest.main()
