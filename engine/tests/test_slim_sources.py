#!/usr/bin/env python3
"""build/slim_sources.py takes comments and indentation out of the served code, and nothing else.

python3 -I tests/test_slim_sources.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from build.assemble import collect_sources  # noqa: E402
from build.slim_sources import slim_css, slim_js  # noqa: E402

TRICKY_JS = r"""
/** A comment that goes. */
const out = [];
  // so does this one, with a quote: don't
  out.push('/* kept */', "// kept", 'it\'s // kept');
  out.push(`a line
    // kept: inside a template
    ${[1, 2].map((n) => `${n}/* kept */ ${{ a: '}' }.a}`).join('//')}
  /* kept */`);
  out.push(/[/*"'`]+/.test('*'), 'a/b'.replace(/\//g, '//'), 12 / 4 / 1); // stays: it shares its line
  /* before code */ out.push('after');
  const half = (out.length) / 2; const text = `${half}`; out.push(text / 1);
console.log(JSON.stringify(out));
"""


class SlimSourcesTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_the_slim_code_says_the_same(self) -> None:
        def run(code: str) -> object:
            return json.loads(subprocess.run(["node", "-e", code], check=True, capture_output=True, text=True).stdout)

        slim = slim_js(TRICKY_JS)
        self.assertNotIn("A comment that goes", slim)
        self.assertNotIn("don't", slim)
        self.assertEqual(run(slim), run(TRICKY_JS))

    def test_code_the_scanner_cannot_read_is_left_as_it_is(self) -> None:
        for source in ("  // note\n  const a = `never closed;\n", "  /* never closed\n", "  const a = 'open\n"):
            self.assertEqual(slim_js(source), source)

    def test_css_keeps_what_is_between_quotes(self) -> None:
        css = (
            '/* note */\n.a {\n  content: "/* kept */";\n  color: red; /* note */\n}\n\n'
            ".b::after {\n  content: '  ';\n}\n"
        )
        self.assertEqual(
            slim_css(css), ".a {\ncontent: \"/* kept */\";\ncolor: red; \n}\n.b::after {\ncontent: '  ';\n}"
        )

    def test_the_real_sources_are_understood_and_much_lighter(self) -> None:
        source = collect_sources(ROOT / "src" / "js", ".js")
        slim = slim_js(source)
        self.assertLess(len(slim), 0.85 * len(source), "slim_js gave the source back: a construct it cannot read")


if __name__ == "__main__":
    unittest.main()
