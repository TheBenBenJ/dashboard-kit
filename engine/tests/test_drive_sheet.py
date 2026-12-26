#!/usr/bin/env python3
"""Exercise the Drive sheet's product rows with quantities and missing prices."""

from __future__ import annotations

import json
import re
import subprocess
import unittest
from pathlib import Path


class DriveSheetTest(unittest.TestCase):
    def test_product_rows_keep_each_name_quantity_and_line_price(self) -> None:
        source = (Path(__file__).resolve().parent.parent / "src/js/blocks/01f-groceries-drive.js").read_text()
        match = re.search(r"^function driveSheetProductRows\(products\) \{.*?^\}", source, re.M | re.S)
        self.assertIsNotNone(match)
        script = (
            """
const el = (tag, cls, text) => ({tag, cls, text, children: [], appendChild(node) { this.children.push(node); }});
const rkListRow = (options) => options;
const driveFormatEuros = (value) => `${value} EUR`;
"""
            + match.group(0)
            + """
console.log(JSON.stringify(driveSheetProductRows([['Long product', 2, 3.5], ['Other', 1, null]])));
"""
        )
        result = json.loads(subprocess.check_output(["node", "-e", script], text=True))
        rows = result["children"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["title"], "2 × Long product")
        self.assertEqual(rows[0]["trailing"]["text"], "7 EUR")
        self.assertEqual(rows[1]["title"], "Other")
        self.assertEqual(rows[1]["trailing"]["text"], "prix inconnu")


if __name__ == "__main__":
    unittest.main()
