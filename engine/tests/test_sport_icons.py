"""Each sport session wears the same pictogram on every screen: runner, footsteps, dumbbell, ball.

python3 -I tests/test_sport_icons.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

JS = Path(__file__).resolve().parents[1] / "src" / "js"


def _js_function(path: str, name: str) -> str:
    match = re.search(rf"^function {name}\(.*?^}}\n", (JS / path).read_text(encoding="utf-8"), re.S | re.M)
    if not match:
        raise AssertionError(f"missing JS function {name}")
    return match.group(0)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class SportIconsTest(unittest.TestCase):
    def _eval(self, expression: str) -> object:
        script = "\n".join(
            [
                _js_function("core/05-viz.js", "rkSportIcon"),
                _js_function("blocks/03d1-program-day-recap.js", "rkProgramDayHasRecap"),
                _js_function("blocks/03d1-program-day-recap.js", "rkProgramDayIcon"),
                f"console.log(JSON.stringify({expression}));",
            ]
        )
        return json.loads(subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True).stdout)

    def test_each_sport_has_its_pictogram(self) -> None:
        names = ["Fractionné", "Course 5 km", "Marche 3 km", "Randonnée", "Football", "V\u00e9lo 8 km", "Tennis", None]
        icons = self._eval(f"{json.dumps(names)}.map((name) => rkSportIcon('cardio', name))")
        self.assertEqual(icons, ["rk-course", "rk-course", "rk-pas", "rk-pas", "ballon", "velo", "tennis", "rk-course"])
        self.assertEqual(self._eval("rkSportIcon('muscu', 'Séance Push')"), "rk-halt")

    def test_programme_days_show_a_walk_on_rest_days_and_a_runner_on_runs(self) -> None:
        days = {
            "rest": {"seance": None, "cat": None},
            "past rest": {"passe": True, "faits": [], "details": []},
            "run": {"seance": "Compétition", "cat": "cardio"},
            "run turned into a walk": {"seance": "Fractionné", "cat": "cardio", "adapte": {"forme": "marche"}},
            "strength": {"seance": "Pull", "cat": "muscu"},
            "done walk": {"passe": True, "cat": "cardio", "faits": ["Marche 3 km"]},
            "done run": {"passe": True, "cat": "cardio", "faits": ["Course 5 km"], "adapte": {"forme": "marche"}},
            "football": {"agenda": True, "seance": "Soccer", "cat": "cardio"},
        }
        icons = self._eval(f"{json.dumps(list(days.values()))}.map(rkProgramDayIcon)")
        self.assertEqual(
            dict(zip(days, icons, strict=True)),
            {
                "rest": "rk-pas",
                "past rest": "rk-pas",
                "run": "rk-course",
                "run turned into a walk": "rk-pas",
                "strength": "rk-halt",
                "done walk": "rk-pas",
                "done run": "rk-course",
                "football": "ballon",
            },
        )

    def test_cardio_and_strength_pictograms_carry_their_sport_class(self) -> None:
        source = (JS / "core/00-dom-utils.js").read_text(encoding="utf-8")
        colors = re.search(r"^const ICON_SPORT_CLASSES = .*$", source, re.M).group(0)
        script = f"""
        const SVG_NAMESPACE = '';
        const document = {{ createElementNS: () => ({{ setAttribute(key, value) {{ this[key] = value; }} }}) }};
        const getIconBody = () => ({{ viewBox: '', className: 'ico', markup: '' }});
        {colors}
        {_js_function("core/00-dom-utils.js", "createIcon")}
        console.log(JSON.stringify(['rk-course', 'rk-halt', 'rk-pas'].map((name) => createIcon(name).class)));
        """
        result = subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(result.stdout), ["ico ico-cardio", "ico ico-muscu", "ico"])
        css = (JS.parent / "css/blocks/03-fitness.css").read_text(encoding="utf-8")
        for sport in ("cardio", "muscu"):
            rule = rf"\.ico-{sport}:not\(\.ag-ev \.ico\) \{{\s+color: var\(--rk-sport-{sport}\);"
            self.assertRegex(css, rule)
            self.assertIn(f"--rk-sc-{sport}: var(--rk-sport-{sport});", css)

    def test_the_runner_is_a_filled_pictogram(self) -> None:
        source = (JS / "core/00-dom-utils.js").read_text(encoding="utf-8")
        filled = source[source.index("const FILLED_ICONS = {") :]
        self.assertRegex(filled, r"'rk-course':\n\s+'<path d=\"M120,56a32")


if __name__ == "__main__":
    unittest.main()
