"""Day recap of the weekly programme: a lived day opens on what was done (03d1-program-day-recap.js, DayActivity)."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from build.health.shared import day_activity  # noqa: E402
from core.health_models import DayActivity  # noqa: E402

MODULE = "src/js/blocks/03d1-program-day-recap.js"


def run_node(body: str) -> None:
    """Run the recap module in a bare VM context with the given checks."""
    script = (
        r"""
const fs = require('fs');
const vm = require('vm');
const context = {
  rkMinutes: minutes => Math.round(minutes) + ' min',
  rkKm: km => String(km).replace('.', ',') + ' km',
  rkMmss: seconds => Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0'),
};
vm.createContext(context);
vm.runInContext(fs.readFileSync('"""
        + MODULE
        + r"""', 'utf8'), context);
"""
        + body
    )
    subprocess.run(["node", "-e", script], cwd=ROOT, check=True, capture_output=True, text=True)


class DayActivityTest(unittest.TestCase):
    def test_figures_come_from_the_session_with_pace_derived(self) -> None:
        activity = day_activity(
            {"type": "Course à pied", "nom": "Footing du soir", "duree_min": 35.4, "distance_km": 5.2, "fc_moy": 137.6}
        )
        self.assertEqual(activity.name, "Footing du soir")
        self.assertEqual(activity.pace_s, 408)
        self.assertEqual(activity.average_hr, 138)
        self.assertIsNone(activity.elevation_m)

    def test_wire_keys_are_french(self) -> None:
        wire = DayActivity("Soccer", "Football", 90, None, None, 147, 181, None).to_dict()
        self.assertEqual(wire["nom"], "Soccer")
        self.assertEqual(wire["duree_min"], 90)
        self.assertEqual(wire["fc_max"], 181)
        self.assertIsNone(wire["allure_s"])


class DayRecapScriptTest(unittest.TestCase):
    def test_only_lived_days_with_an_activity_open_a_recap(self) -> None:
        run_node(r"""
const past = {date: '2026-12-16', passe: true, faits: ['Course'], details: []};
const empty = {date: '2026-12-17', passe: true, faits: [], details: []};
const soccer = {date: '2026-12-15', passe: true, agenda: true, fait: true, faits: [], details: []};
const future = {date: '2026-12-19', passe: false, faits: ['Course'], details: []};
if (!context.rkProgramDayHasRecap(past) || context.rkProgramDayHasRecap(empty) ||
    !context.rkProgramDayHasRecap(soccer) || context.rkProgramDayHasRecap(future))
  throw new Error('wrong recap days');
const week = [soccer, past, empty, future];
if (context.rkProgramLatestDayKey(week) !== 'jour:2026-12-16') throw new Error('latest day');
if (context.rkProgramDayOfKey(week, 'jour:2026-12-15') !== soccer) throw new Error('key lookup');
if (context.rkProgramDayOfKey(week, 'Footing') !== null) throw new Error('session name is no day');
if (context.rkProgramLatestDayKey([empty, future]) !== null) throw new Error('empty week');
""")

    def test_activity_figures_skip_what_was_not_recorded(self) -> None:
        run_node(r"""
const figures = context.rkProgramActivityFigures({nom: 'Soccer', duree_min: 90, distance_km: null,
  allure_s: null, fc_moy: 147, fc_max: 181, denivele_m: null});
const labels = figures.map(figure => figure.label).join(',');
if (labels !== 'Durée,Cœur moyen,Cœur max') throw new Error(labels);
if (figures.some(figure => !figure.tint || !figure.tint.startsWith('d-')))
  throw new Error('missing data color tint');
if (new Set(figures.map(figure => figure.icon)).size !== figures.length)
  throw new Error('one pictogram twice');
const rows = context.rkProgramDayActivities({faits: ['Soccer'], details: [], agenda: true});
if (rows[0].title !== 'Soccer' || rows[0].detail !== 'Noté dans ton agenda') throw new Error('agenda row');
const run = context.rkProgramDayActivities({activites: [{nom: 'Footing', duree_min: 30,
  distance_km: 5, allure_s: 360}]});
if (run[0].detail !== '30 min · 5 km · 6:00/km') throw new Error(run[0].detail);
""")

    def test_lived_day_lists_its_figures_without_tiles(self) -> None:
        """One row per figure, beside the body map and never over it."""
        run_node(r"""
context.el = () => ({children: [], appendChild(child) { this.children.push(child); return child; }});
context.rkListRow = ({title, subtitle}) => title + ' | ' + subtitle;
context.rkSportIcon = () => 'rk-course';
context.rkProgramAppendMarkers = (list, markers) => markers.forEach(marker =>
  list.appendChild(marker.groupe + ' | ' + marker.sous + ' | ' + marker.tint));
const run = {nom: 'Footing', duree_min: 30, distance_km: 5, allure_s: 360};
const lines = day => context.rkProgramDayList(day, context.rkProgramDayActivities(day)).children.join('\n');
const figures = '30 min | Durée | d-duree\n5 km | Distance | d-distance\n6:00/km | Allure | d-allure';
const alone = lines({activites: [run]});
if (alone !== figures) throw new Error(alone);
const several = lines({activites: [run, {nom: 'Marche', duree_min: 20}]});
if (several !== figures + '\nFooting | 30 min · 5 km · 6:00/km\nMarche | 20 min') throw new Error(several);
const noted = lines({faits: ['Soccer'], details: [], agenda: true});
if (noted !== 'Soccer | Noté dans ton agenda') throw new Error(noted);
""")
        source = (ROOT / MODULE).read_text(encoding="utf-8")
        self.assertNotIn("rkKpiBanner", source)

    def test_programme_header_holds_its_title_alone(self) -> None:
        """No dates nor calendar button: the strip of days says the week."""
        source = (ROOT / "src/js/core/04-ranketta.js").read_text(encoding="utf-8")
        start = source.index("if (block.type === 'programme') {")
        header = source[start : source.index("if (block.type === 'analyse'", start)]
        self.assertIn("' de la semaine'", header)
        self.assertNotIn("header.appendChild", header)
        card = (ROOT / "src/js/blocks/03d-body-workouts.js").read_text(encoding="utf-8")
        self.assertNotIn("rkButton", card[card.index("function rkWorkoutProgram(") :])


if __name__ == "__main__":
    unittest.main()
