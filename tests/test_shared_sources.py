"""The styles and components of the settings are those of `engine/`: a copy misses the corrections made there."""

from __future__ import annotations

import ast
import hashlib
import re
import unittest
from pathlib import Path

from kit.page.assembly import BLOCKS, SEAMS, WEB, page_script, page_style, shared_files

ROOT = WEB.parent
ENGINE = ROOT / "engine"
SMALL_LINES = 6  # under that, two functions look alike by chance
ALIKE = 0.6  # share of the lines of a function found in one of the program
# What the kit lays out otherwise on purpose, from the styles of the program.
CHANGED_SELECTORS = {"html", ":root body.rk .hs-row.cartes"}
STATEMENT = re.compile(r"^(?:export )?(?:async )?function (\w+)[^\n]*\n(?:[ )\]}][^\n]*\n|\n)*", re.MULTILINE)


def _lines(code: str) -> set[str]:
    """The lines that say something, without their comments."""
    kept = (line.strip() for line in re.sub(r"/\*.*?\*/|//.*", "", code, flags=re.DOTALL).splitlines())
    return {line for line in kept if len(line) > SMALL_LINES}


def _selectors(style: str) -> set[str]:
    bare = re.sub(r"/\*.*?\*/", "", style, flags=re.DOTALL)
    heads = (" ".join(head.split()) for head in re.findall(r"([^{};]+)\{", bare))
    return {head for head in heads if not head.startswith("@")}


class OneSource(unittest.TestCase):
    """Nothing of the program is written a second time around it."""

    def test_no_file_of_the_program_is_kept_twice(self) -> None:
        def prints(folder: Path) -> dict[str, Path]:
            files = (path for path in folder.rglob("*") if path.is_file() and path.stat().st_size)
            return {hashlib.sha256(path.read_bytes()).hexdigest(): path for path in files}

        ours, theirs = prints(WEB), prints(ENGINE)
        self.assertEqual([str(ours[mark]) for mark in ours.keys() & theirs.keys()], [])

    def test_no_file_of_the_page_takes_the_place_of_one_of_the_program(self) -> None:
        names = {path.name for kind in ("css", "js") for path in shared_files(kind)}
        found = [path for path in WEB.rglob("*") if path.name in names]
        self.assertEqual(found, [])
        self.assertFalse((WEB / "page").exists())

    def test_no_component_is_written_again(self) -> None:
        theirs = [
            _lines(part[0]) for path in shared_files("js") for part in STATEMENT.finditer(path.read_text("utf-8"))
        ]
        copies = []
        for path in sorted(WEB.rglob("*.js")):
            for part in STATEMENT.finditer(path.read_text(encoding="utf-8")):
                lines = _lines(part[0])
                if len(lines) >= SMALL_LINES and max(len(lines & other) for other in theirs) / len(lines) > ALIKE:
                    copies.append(f"{path.name}: {part[1]}")
        self.assertEqual(copies, [])

    def test_no_style_of_a_component_is_corrected_here(self) -> None:
        theirs = set().union(*(_selectors(path.read_text(encoding="utf-8")) for path in shared_files("css")))
        ours = _selectors((WEB / "kit.css").read_text(encoding="utf-8"))
        self.assertEqual((ours & theirs) - CHANGED_SELECTORS, set())


class Assembly(unittest.TestCase):
    """What the page takes from the program."""

    def test_a_component_comes_as_it_is_in_the_program(self) -> None:
        source = (ENGINE / "src/js/core/02-components.js").read_text(encoding="utf-8")
        body = source[source.index("function rkListRow(") :].partition("\n}\n")[0]
        self.assertIn(body, page_script())
        for path in shared_files("css"):
            if "BASE64" not in (style := path.read_text(encoding="utf-8")):
                self.assertIn(style, page_style())

    def test_a_seam_replaces_a_name_of_the_program(self) -> None:
        names = re.findall(r"^(?:async )?(?:function|const|let) (\w+)", page_script(), re.MULTILINE)
        self.assertEqual(len(names), len(set(names)))
        self.assertIn("const PUBLIE = false;", page_script())

    def test_the_screens_the_kit_does_not_have_stay_out(self) -> None:
        for name in ("renderTripsDayBlock", "renderProgramBlock", "renderMusicPlayerBlock"):
            self.assertNotIn(name, page_script())

    def test_every_seam_is_loaded(self) -> None:
        self.assertEqual({path.stem for path in (WEB / "seams").glob("*.js")}, set(SEAMS))

    def test_every_block_the_kit_sends_is_drawn(self) -> None:
        sent = set()
        for path in (ROOT / "kit" / "page").glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Dict):
                    sent |= {
                        value.value
                        for key, value in zip(node.keys, node.values, strict=True)
                        if isinstance(key, ast.Constant) and key.value == "type" and isinstance(value, ast.Constant)
                    }
        seams = "".join(path.read_text(encoding="utf-8") for path in (WEB / "seams").glob("*.js"))
        drawn = BLOCKS | set(re.findall(r"BLOCK_RENDERERS\.(\w+) =", seams))
        self.assertEqual(sent - drawn, {"echeancier"})  # inside a loan, which draws it (`kitLoanLinks`)


if __name__ == "__main__":
    unittest.main()
