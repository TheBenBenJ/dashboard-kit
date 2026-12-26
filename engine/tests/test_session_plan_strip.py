"""Exercise the planned-session strip using the real JavaScript renderer."""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path


class SessionPlanStripTest(unittest.TestCase):
    def test_fitness_overview_and_watch_metrics_precede_the_activity_pair(self) -> None:
        root = Path(__file__).resolve().parents[1]
        script = r"""
const fs = require('fs'), vm = require('vm'), assert = require('node:assert/strict');
const source = fs.readFileSync('src/js/core/04-ranketta.js', 'utf8');
const pick = name => {
  const start = source.indexOf('function ' + name + '(');
  assert.ok(start >= 0);
  return source.slice(start, source.indexOf('\n}', start) + 2);
};
const context = {
  window: {}, RK_CHECKERBOARD_MIN_WIDTH_PX: 1100, RK_KPI_HEALTH_LABEL: 'Âge physique',
  RK_KPI_RACES_LABEL: '5 km et semi',
  rkKpiBanner: items => items,
};
vm.createContext(context);
const parts = source.slice(source.indexOf('const RK_FITNESS_PARTS = ['),
  source.indexOf('/**', source.indexOf('const RK_FITNESS_FOLLOW_UP_TITLE')));
context.overviewPart = (title, rows) => (rows.length ? [title, ...rows] : []);
vm.runInContext(parts + ['rkTitleFitnessParts','rkFitnessFigures','rkLayoutFitness'].map(pick).join('\n'), context);
const kpis = (...labels) => ({type:'kpis',items:labels.map(libelle => ({libelle}))});
const forecast = kpis('Séance du jour','Créneau pour courir','Course, 4 semaines','Entraînement, 7 jours');
const watch = kpis('VO2max','Âge physique','10 km selon Garmin','5 km et semi');
watch.items[0].serie = [47,48];
const theme = {id:'forme', blocs:[forecast, {type:'analyse'}, watch]};
function layout(width, data, types) {
  context.window.innerWidth = width;
  const nodes = [];
  function node(type) {
    return {
      type, dataset: type === 'rk-damier' ? {} : {type}, matches: () => true,
      remove(){ if(nodes.includes(this)) nodes.splice(nodes.indexOf(this),1); },
      replaceChildren(items){ this.items = items; },
      before(other){ other.remove(); nodes.splice(nodes.indexOf(this),0,other); },
      append(...children){ children.forEach(child => child.remove()); this.inner = children; },
    };
  }
  context.el = (_,name) => node(name);
  nodes.push(...types.split(',').map(node));
  context.rkLayoutFitness({
    get children() { return nodes; },
    append(...items){ items.forEach(item => { if (item.remove) item.remove(); nodes.push(item); }); },
    querySelector: selector => nodes.find(item => selector.includes('"'+item.type+'"')),
    querySelectorAll: () => nodes.filter(item => item.type === 'kpis'),
    prepend(item){ item.remove(); nodes.unshift(item); },
  }, data);
  return nodes;
}
const blocks = 'kpis,analyse,kpis,programme,sortie,sortie_lecture,coeur_facile,note,calendrier,deux,deux';
const order = nodes => nodes.map(n => n.type || n).join(',');
const desktop = layout(1440,theme,blocks);
assert.equal(order(desktop),'analyse,kpis,Ta dernière séance,rk-damier,'
  + 'Ta semaine,programme,coeur_facile,Ton suivi,calendrier,deux,deux,note');
assert.equal(order(desktop[3].inner),'sortie,sortie_lecture');
assert.equal(desktop[1].items.map(i=>i.libelle).join('|'),
  'VO2max|Âge physique|10 km selon Garmin|5 km et semi', 'the weather stays in the reading above');
assert.equal(desktop[1].items[0],watch.items[0]);
assert.equal(order(layout(390,theme,blocks)),'analyse,kpis,Ta dernière séance,sortie,sortie_lecture,'
  + 'Ta semaine,programme,coeur_facile,Ton suivi,calendrier,deux,deux,note');
const partial = layout(1440,{blocs:[kpis('VO2max','Course, 4 semaines')]},'kpis,analyse,programme,activite');
assert.equal(order(partial),'analyse,kpis,Ta dernière séance,activite,Ta semaine,programme');
assert.equal(partial[1].items.length,1);
assert.equal(partial[1].items[0].libelle,'VO2max');
assert.equal(order(layout(390,{blocs:[kpis('Séance du jour')]},'kpis,analyse,programme')),
  'analyse,Ta semaine,programme');
"""
        subprocess.run(["node", "-e", script], cwd=root, check=True, text=True)

    def test_kpi_scenes_paint_the_echoed_backdrops(self) -> None:
        root = Path(__file__).resolve().parents[1]
        script = r"""
const fs = require('fs'), vm = require('vm');
const source = fs.readFileSync('src/js/core/04-ranketta.js', 'utf8');
const start = source.indexOf('function rkKpiApplyScene(');
const end = source.indexOf('\n}\n', start);
if (start < 0 || end < 0) throw new Error('scene missing');
const painted = [];
const context = {
  RK_KPI_HEALTH_LABEL: 'Âge physique',
  RK_KPI_RACES_LABEL: '5 km et semi', briefs: [{semaine: {meteo: {}}}], dayIndex: 0,
  rkRenderBrandIcon: (domain) => 'icon:' + domain,
  rkPaintBackdrop: (cell, url, options) => painted.push([cell.name, url, options.logo]),
  rkPaintGlow: (cell, brand) => painted.push([cell.name, 'glow:' + brand]),
};
vm.createContext(context);
vm.runInContext(source.slice(start, end + 3), context);
const cell = (name) => ({name, dataset: {}});
const age = cell('age'), training = cell('training'), other = cell('other');
context.rkKpiApplyScene(age, {libelle: 'Âge physique'}, 'sante');
context.rkKpiApplyScene(training, {libelle: 'Entraînement, 7 jours'}, 'forme');
context.rkKpiApplyScene(other, {libelle: 'Entraînement, 7 jours'}, 'sante');
context.rkKpiApplyScene(cell('races'), {libelle: '5 km et semi'}, 'forme');
if (JSON.stringify(painted) !== JSON.stringify([['age', 'glow:apple-health'], ['races', 'glow:strava']]))
  throw new Error('painted: ' + JSON.stringify(painted));
"""
        subprocess.run(["node", "-e", script], cwd=root, check=True, capture_output=True, text=True)

    def test_heart_is_drawn_as_an_organ(self) -> None:
        root = Path(__file__).resolve().parents[1]
        script = r"""
const fs = require('fs'), vm = require('vm');
const source = fs.readFileSync('src/js/blocks/03d-body-workouts.js', 'utf8');
const start = source.indexOf("const RK_BODY_HEART_PARTS = [");
const end = source.indexOf('\n}\n', source.indexOf('function rkBodyHeart('));
if (start < 0 || end < 0) throw new Error('heart missing');
const node = (tag) => ({tag, attrs: {}, style: {}, children: [],
  setAttribute(k, v) { this.attrs[k] = v; }, appendChild(c) { this.children.push(c); }});
const context = {RK_BODY_SVG_NS: 'svg', document: {createElementNS: (ns, tag) => node(tag)}};
vm.createContext(context);
vm.runInContext(source.slice(start, end + 3), context);
const heart = context.rkBodyHeart();
if (heart.tag !== 'g' || heart.attrs.class !== 'coeur') throw new Error('heart group: ' + heart.tag);
const fills = heart.children.map((part) => part.style.fill);
if (heart.children.length < 6 || !heart.children.every((part) => part.tag === 'path' && part.attrs.d))
  throw new Error('parts: ' + heart.children.length);
if (!fills.includes('var(--coeur)') || !fills.some((fill) => /color-mix/.test(fill || '')))
  throw new Error('tones: ' + fills.join(','));
if (!heart.children.some((part) => part.style.fill === 'none' && part.style.stroke))
  throw new Error('groove missing');
if (source.includes('M12 21s-8-5.2-8-11')) throw new Error('the heart pictogram is back');
"""
        subprocess.run(["node", "-e", script], cwd=root, check=True, capture_output=True, text=True)

    def test_anatomy_strip_and_mobile_single_view_body_map(self) -> None:
        root = Path(__file__).resolve().parents[1]
        css = (root / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        tiers = css.split(":root body.rk .rk-prog-sport .rk-program-tiers {", 1)[1].split("}", 1)[0]
        self.assertIn("grid-template-columns: repeat(3, minmax(0, 1fr));", tiers)
        self.assertIn("grid-template-areas: 'days session body';", tiers)
        days = css.split(":root body.rk .rk-seg.rk-week-days {", 1)[1].split("}", 1)[0]
        self.assertIn("flex-direction: column;", days)
        mobile = css.split("@container (max-width: 700px) {", 1)[1]
        self.assertIn("grid-template-areas: 'days' 'session';", mobile)
        self.assertIn("flex-direction: row;", mobile)
        behind = mobile.split(":root body.rk .rk-program-tiers > .rk-program-body {", 1)[1].split("}", 1)[0]
        self.assertIn("grid-area: session;", behind)
        self.assertIn("pointer-events: none;", behind)
        stage = mobile.split(".rk-program-body .rk-program-map {", 1)[1].split("}", 1)[0]
        self.assertIn("position: absolute;", stage)
        self.assertNotIn("rk-program-flip", css)
        stable = css.split(":root body.rk .rk-cadre[data-type='programme'] .rk-prog-sport {", 1)[1].split("}", 1)[0]
        self.assertIn("position: relative;", stable)
        self.assertIn("flex-direction: column;", stable)
        self.assertIn(".rk-program-measure {", css)
        actions = css.split(":root body.rk .rk-prog-sport .rk-sc-act {\n  margin-top: auto;", 1)
        self.assertEqual(len(actions), 2)
        sheet_zone = css.split(":root body.rk .rk-fiche-corps .rk-f-zone.rk-prog-sport {", 1)[1].split("}", 1)[0]
        self.assertIn("padding: 0 !important;", sheet_zone)
        self.assertNotIn(".rk-program-strip", css)
        self.assertFalse((root / "src/css/blocks/96-program-anatomy.css").exists())

    def test_run_steps_use_the_plan_and_instructions_in_order(self) -> None:
        root = Path(__file__).resolve().parents[1]
        script = r"""
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync('src/js/blocks/03d-body-workouts.js', 'utf8');
const pick = (name) => {
  const start = source.indexOf('function ' + name + '(');
  const end = source.indexOf('\n}\n', start);
  if (start < 0 || end < 0) throw new Error(name + ' missing');
  return source.slice(start, end + 3);
};
const dates = {};
vm.createContext(dates);
vm.runInContext(fs.readFileSync('src/js/core/01a-dates.js', 'utf8'), dates);
const context = {
  rkProgramSegmentLength: minutes => dates.rkDuration(minutes * 60, {precise: true}).replace(/\u00a0/g, ' '),
  rkProgramHeartMarker: () => ({nom: 'sous 140 bpm', sous: 'zone 2'}),
  rkProgramCardioMarkers: () => [],
};
vm.createContext(context);
vm.runInContext([
  'rkProgramSameEffort',
  'rkProgramSamePause',
  'rkProgramCollapseIntervals',
  'rkProgramIntervalRecovery',
  'rkProgramSingleStep',
  'rkProgramRunSteps',
].map(pick).join('\n'), context);
const steps = context.rkProgramRunSteps({plan: {segments: [{t: 'continu', min: 60}]},
  exercices: [{groupe: 'Allure', nom: '6:34'}, {groupe: 'Récupération', nom: '15 min de gainage'},
    {groupe: 'But', nom: 'selon les sensations'}]});
if (steps.length !== 3 || steps[0].groupe !== 'Courir' || steps[0].nom !== '1 h' ||
    steps[0].sous !== 'sous 140 bpm · zone 2' || steps[1].sous !== '15 min de gainage' ||
    steps[2].sous !== 'selon les sensations')
  throw new Error(JSON.stringify(steps));
if (steps[0].tint !== 'coeur' || steps[1].icon !== 'rk-halt' || steps[2].icon !== 'rk-drapeau')
  throw new Error('step pictograms: ' + JSON.stringify(steps));

const intervals = context.rkProgramRunSteps({
  plan: {
    seuil: 145,
    segments: [
      {t: 'echauffement', min: 15, label: 'Échauffement', bpm: [null, 145]},
      {t: 'bloc', min: 5.5, label: '1 km', bpm: [160, 170]},
      {t: 'pause', min: 2.5, label: '2 min 30', bpm: [null, 145]},
      {t: 'bloc', min: 5.5, label: '1 km', bpm: [160, 170]},
      {t: 'pause', min: 2.5, label: '2 min 30', bpm: [null, 145]},
      {t: 'bloc', min: 5.5, label: '1 km', bpm: [160, 170]},
      {t: 'calme', min: 10, label: 'Retour au calme', bpm: [null, 145]},
    ],
  },
  exercices: [
    {groupe: 'Allure', nom: '5:40 min/km'},
    {groupe: 'Récupération', nom: '2 min 30 au trot'},
    {groupe: 'But', nom: 'Vitesse et économie de course'},
  ],
});
if (intervals.length !== 4) throw new Error('expected 4 grouped steps, got ' + JSON.stringify(intervals));
if (intervals[0].groupe !== 'Échauffement' || intervals[0].nom !== '15 min' || intervals[0].icon !== 'rk-flamme')
  throw new Error('warm-up: ' + JSON.stringify(intervals[0]));
if (intervals[1].groupe !== '3 × 1 km' || intervals[1].nom !== '5:40/km' ||
    intervals[1].sous !== '160–170 bpm · récup 2 min 30 au trot' || intervals[1].icon !== 'rk-eclair')
  throw new Error('interval group: ' + JSON.stringify(intervals[1]));
if (intervals[2].groupe !== 'Retour au calme' || intervals[2].nom !== '10 min' || intervals[2].icon !== 'rk-vent')
  throw new Error('cool-down: ' + JSON.stringify(intervals[2]));
if (intervals[3].groupe !== 'But' || intervals[3].icon !== 'rk-drapeau')
  throw new Error('goal: ' + JSON.stringify(intervals[3]));
if (JSON.stringify(intervals).includes('2.5 min') || JSON.stringify(intervals).includes('5.5 min'))
  throw new Error('decimal minutes leaked: ' + JSON.stringify(intervals));
"""
        subprocess.run(["node", "-e", script], cwd=root, check=True, capture_output=True, text=True)

    def test_badge_names_the_day_when_there_is_no_status(self) -> None:
        root = Path(__file__).resolve().parents[1]
        script = r"""
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync('src/js/blocks/03d-body-workouts.js', 'utf8');
const start = source.indexOf('function rkProgramBadge(');
const end = source.indexOf('\n}\n', start);
if (start < 0 || end < 0) throw new Error('badge missing');
const context = {rkStatusBadge: (text, tone) => ({text, tone})};
vm.createContext(context);
vm.runInContext(source.slice(start, end + 3), context);
const day = context.rkProgramBadge({text: '', tone: ''}, {jour: 'samedi'});
const status = context.rkProgramBadge({text: 'Aujourd’hui', tone: 'bleu'}, {jour: 'jeudi'});
const none = context.rkProgramBadge({text: '', tone: ''}, undefined);
if (day.text !== 'Samedi' || status.text !== 'Aujourd’hui' || none !== null)
  throw new Error('badge: ' + JSON.stringify([day, status, none]));
"""
        subprocess.run(["node", "-e", script], cwd=root, check=True, capture_output=True, text=True)

    def test_run_body_shows_the_heart_strongly_and_the_legs_lightly(self) -> None:
        root = Path(__file__).resolve().parents[1]
        script = r"""
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync('src/js/blocks/03d-body-workouts.js', 'utf8');
const start = source.indexOf('function rkProgramRunBody(');
const end = source.indexOf('\n}\n', start);
if (start < 0 || end < 0) throw new Error('run body missing');
const node = (tag, cls, text) => ({tag, cls, text, style: {}, children: [],
  appendChild(child) { this.children.push(child); },
  insertBefore(child) { this.children.unshift(child); },
  get firstChild() { return this.children[0]; }});
const context = {
  el: node, RK_BODY_HEART_COLOR: 'var(--coeur)',
  RK_PROGRAM_RUN_LEG_MUSCLES: ['quadriceps', 'hamstrings', 'calves'],
  document: {createTextNode: text => ({text})},
  rkBodyDiagram: options => ({diagram: options}),
  rkBodyLegend: (primary, secondary) => Object.assign(node('div', 'leg'), {secondary}),
};
vm.createContext(context);
vm.runInContext(source.slice(start, end + 3), context);
const visual = node('div');
context.rkProgramRunBody(visual);
const diagram = visual.children.find(child => child.diagram).diagram;
const legend = visual.children.find(child => child.cls === 'leg');
if (!diagram.heart || diagram.primary.length || diagram.secondary[0] !== 'quadriceps')
  throw new Error('diagram: ' + JSON.stringify(diagram));
if (legend.children[0].children[1].text !== 'Cœur') throw new Error('heart chip missing');
"""
        subprocess.run(["node", "-e", script], cwd=root, check=True, capture_output=True, text=True)

    def test_strength_anatomy_syncs_exercise_focus_gear_and_sheet(self) -> None:
        root = Path(__file__).resolve().parents[1]
        script = r"""
const fs = require('fs');
const vm = require('vm');
const mainSource = fs.readFileSync('src/js/blocks/03d-body-workouts.js', 'utf8');
const anatomySource = fs.readFileSync('src/js/blocks/03d2-program-anatomy.js', 'utf8');
const pick = (src, name) => {
  const start = src.indexOf('function ' + name + '(');
  const end = src.indexOf('\n}\n', start);
  if (start < 0 || end < 0) throw new Error(name + ' missing');
  return src.slice(start, end + 3);
};
const node = (tag, cls, text) => ({
  tag, cls, textContent: text || '', text: text || '', children: [], attrs: {}, dataset: {},
  classList: {
    set: new Set(),
    toggle(name, force) {
      const has = force === undefined ? !this.set.has(name) : Boolean(force);
      if (has) this.set.add(name); else this.set.delete(name);
    },
    contains(name) { return this.set.has(name); },
    add(name) { this.set.add(name); },
    remove() {},
  },
  setAttribute(k, v) { this.attrs[k] = String(v); },
  getAttribute(k) { return this.attrs[k] ?? null; },
  hasAttribute(k) { return k in this.attrs; },
  appendChild(child) { this.children.push(child); },
  prepend(child) { this.children.unshift(child); },
  replaceChildren(...items) { this.children = items; },
  get firstChild() { return this.children[0]; },
});
let openedSheet = null;
const context = {
  el: node, SYNC_ENABLED: false, RK_PROGRAM_MUSCLES_PER_ROW: 2,
  RK_BODY_MUSCLE_MAP: { chest: 'f', lats: 'b', biceps: 'f' },
  RK_PROGRAM_RUN_LEG_MUSCLES: ['quadriceps'],
  rkProgramStatusLabel: () => ({ text: '' }), rkProgramMarkSelected() {},
  rkProgramSubtitle: () => '', rkSessionHeader: () => node('header'),
  rkProgramBadge: () => null, rkProgramDayOfKey: () => null,
  rkMinutes: m => m + ' min',
  createIcon: name => node('svg', name),
  rkBodyStates: (primary) => ({
    f: primary.includes('chest') ? { chest: 1 } : {},
    b: primary.includes('lats') ? { lats: 1 } : {},
  }),
  rkListRow: options => Object.assign(node('li', 'rk-li'), { options }),
  rkButton: (label, options) => Object.assign(node('button', 'rk-btn', label), { options }),
  rkOpenSheetModal: options => {
    openedSheet = options;
    const body = node('div', 'body');
    options.fill(body);
    openedSheet.body = body;
  },
  rkBodyDiagram: options => Object.assign(node('div', 'rk-corps'), { diagram: options }),
  rkBodyLegend: () => node('legend'),
  programAppendActions() {},
};
vm.createContext(context);
vm.runInContext([
  pick(mainSource, 'rkProgramShow'),
  pick(anatomySource, 'rkProgramRenderSession'),
  pick(mainSource, 'rkProgramFillVisual'),
  pick(mainSource, 'rkProgramOpenBodySheet'),
  pick(anatomySource, 'rkProgramHeading'),
  pick(anatomySource, 'rkProgramActionBar'),
  pick(anatomySource, 'rkProgramExerciseMap'),
  pick(anatomySource, 'rkProgramBodyView'),
  pick(anatomySource, 'rkProgramStrengthContent'),
].join('\n'), context);
const session = {
  nom: 'Full', cat: 'muscu',
  muscles: { principaux: ['chest'], secondaires: ['biceps'] },
  exercices: [
    { nom: 'Rowing', muscles: ['dos'], cles: ['lats'], materiel: 'Haltères' },
    { nom: 'Planche', muscles: ['abdos'], cles: [], materiel: '' },
  ],
};
const ctx = {
  selectedName: '', groupEl: node('div'), mapEl: node('div', 'rk-program-body'),
  byName: { Full: session }, stateOf: {}, week: [],
};
context.rkProgramShow(ctx, 'Full');
const layout = ctx.groupEl.children.find(child => child.cls === 'rk-program-anatomy');
const map = ctx.mapEl.children.find(child => child.cls === 'rk-program-map');
if (layout.children.some(child => child.cls === 'rk-program-map'))
  throw new Error('body map must sit in its own tier, not beside the list');
const list = layout.children[0].children.find(child => child.tag === 'ul');
if (!map || map.children[0].diagram.primary[0] !== 'chest') throw new Error('inline body map missing');
const row = list.children[0];
if (row.getAttribute('aria-pressed') !== 'false') throw new Error('exercise should be selectable');
if (list.children[1].hasAttribute('aria-pressed')) throw new Error('unmapped exercise should not toggle map');
row.options.onOpen();
if (row.getAttribute('aria-pressed') !== 'true') throw new Error('exercise focus not active');
if (map.children[0].diagram.primary[0] !== 'lats') throw new Error('body map did not follow exercise');
if (!map.classList.contains('back')) throw new Error('back view should activate for lats');
const actions = ctx.groupEl.children.find(child => child.cls === 'rk-sc-act');
const gear = actions.children.find(child => child.textContent === 'Matériel');
if (!gear) throw new Error('gear button missing');
gear.options.onClick(gear);
if (gear.textContent !== 'Muscles' || row.options.subtitle.textContent !== 'Haltères')
  throw new Error('gear toggle failed');
const sheetBtn = actions.children.find(child => child.textContent === 'Face / dos');
sheetBtn.options.onClick();
if (!openedSheet || openedSheet.title !== 'Muscles travaillés' || openedSheet.subtitle !== 'Rowing')
  throw new Error('sheet should show focused exercise: ' + JSON.stringify(openedSheet));
row.options.onOpen();
if (row.getAttribute('aria-pressed') !== 'false' || map.children[0].diagram.primary[0] !== 'chest')
  throw new Error('second click did not restore full session muscles');
"""
        subprocess.run(["node", "-e", script], cwd=root, check=True, capture_output=True, text=True)

    def test_anatomy_strip_selection_and_adapted_cardio(self) -> None:
        root = Path(__file__).resolve().parents[1]
        script = r"""
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync('src/js/blocks/03d2-program-anatomy.js', 'utf8');
const pick = name => {
  const start = source.indexOf('function ' + name + '(');
  const end = source.indexOf('\n}\n', start);
  if (start < 0 || end < 0) throw new Error(name + ' missing');
  return source.slice(start, end + 3);
};
const node = (tag, cls, text) => ({
  tag, cls, textContent: text || '', text: text || '', children: [],
  appendChild(c) { this.children.push(c); },
  replaceChildren(...items) { this.children = items; },
  classList: { toggle() {}, add() {}, contains() { return false; } },
  setAttribute() {},
});
const context = {
  el: node,
  RK_BODY_MUSCLE_MAP: { quadriceps: 'f' },
  RK_PROGRAM_RUN_LEG_MUSCLES: ['quadriceps'],
  RK_PROGRAM_REST_LABEL: 'Repos', RK_PROGRAM_REST_KEY_PREFIX: 'repos:',
  rkProgramDayHasRecap: day => Boolean(day.recap),
  rkProgramDayIcon: () => 'icon',
  rkProgramDayKey: day => 'day:' + day.date,
  rkProgramDayActivities: day => [{ title: day.recap }],
  rkProgramLatestDayKey: () => 'day:2026-12-20',
  rkMinutes: m => m + ' min',
  rkBodyStates: () => ({ f: { quadriceps: 1 }, b: {} }),
  rkBodyDiagram: opts => Object.assign(node('div', 'rk-corps'), { opts }),
  rkListRow: options => Object.assign(node('li', 'rk-li'), { options }),
  rkButton: (label, options) => Object.assign(node('button', 'rk-btn', label), { options }),
  rkProgramAppendMarkers: (list) => list.appendChild(node('li', 'step')),
  rkProgramRunSteps: () => [],
  rkProgramRunSheet: () => {},
  rkStatusBadge: (text, tone) => ({ text, tone: tone || null }),
  rkSessionHeader: (opts) => opts,
  rkProgramBadge: () => null,
  rkProgramSubtitle: () => '',
  pacingUpdate: (text) => text,
};
vm.createContext(context);
vm.runInContext([
  'rkProgramStartingKey', 'rkProgramDaySelectable', 'rkProgramDayItems', 'rkProgramHeading',
  'rkProgramBodyView', 'rkProgramCardioContent',
].map(pick).join('\n'), context);
const week = [
  { date: '2026-12-21', jour: 'lun', num: 21, auj: true, seance: 'Fractionné', adapte: { forme: 'marche' } },
  { date: '2026-12-22', jour: 'mar', num: 22, agenda: true, seance: 'Soccer' },
  { date: '2026-12-23', jour: 'mer', num: 23, seance: 'Séance Full body' },
  { date: '2026-12-24', jour: 'jeu', num: 24 },
];
const ctx = {
  week,
  byName: { Fractionné: { nom: 'Fractionné' }, 'Séance Full body': { nom: 'Séance Full body' } },
  stateOf: {
    Fractionné: { date: '2026-12-21' },
    'Séance Full body': { date: '2026-12-23' },
  },
};
const items = context.rkProgramDayItems(ctx);
if (items.map(i => i.label).join(',') !== 'Marche,Soccer,Full body,Repos')
  throw new Error('day items: ' + JSON.stringify(items));
if (items.map(i => Boolean(i.disabled)).join(',') !== 'false,true,false,true')
  throw new Error('only planned or lived days open: ' + JSON.stringify(items));
if (items[0].day !== 'Lun.' || items[0].num !== '21' || items[3].value !== 'repos:2026-12-24')
  throw new Error('day labels: ' + JSON.stringify(items[0]) + JSON.stringify(items[3]));
if (context.rkProgramStartingKey(ctx, 'Fractionné') !== 'Fractionné')
  throw new Error('starting key should pick planned session');
const view = {
  session: { nom: 'Fractionné', detail: '5 × 1000 m', plan: { total_min: 63 } },
  category: 'cardio', list: node('ul'), mapHost: node('div'), actions: node('div'),
};
const heading = context.rkProgramHeading(
  { nom: 'Fractionné', detail: '5 × 1000 m', plan: { total_min: 63 } },
  'cardio',
  { adapte: { forme: 'marche', raison: 'À ménager', ton: 'rouge', texte: 'Pas de course aujourd’hui.' } },
  { text: '' }
);
if (heading.badge !== null)
  throw new Error('adapted session must not display an A menager badge: ' + JSON.stringify(heading.badge));
context.rkProgramCardioContent(view, {
  adapte: { forme: 'marche', etat: 'Marche', texte: 'Pas de course aujourd’hui : marche douce.' },
});
if (view.list.children[0].options.title !== 'Aujourd’hui')
  throw new Error('adapted run should show calm guidance row first');
if (view.list.children[1].options.title !== 'Plan initial · Fractionné')
  throw new Error('adapted run must expose initial plan row');
"""
        subprocess.run(["node", "-e", script], cwd=root, check=True, capture_output=True, text=True)

    def test_session_subtitle_only_tells_when_it_was_last_done(self) -> None:
        root = Path(__file__).resolve().parents[1]
        script = r"""
const fs = require('fs'), vm = require('vm'), assert = require('node:assert/strict');
const source = fs.readFileSync('src/js/blocks/03d-body-workouts.js', 'utf8');
const start = source.indexOf('function rkProgramSubtitle('), end = source.indexOf('\n}', start);
assert.ok(start >= 0 && end >= 0);
const context = {rkShortDate: (date) => date};
vm.createContext(context);
vm.runInContext(source.slice(start, end + 2), context);
const subtitle = (session, category) => context.rkProgramSubtitle(
  {detail: 'Tout le corps en une séance', duree_type: 50, ...session}, category);
const last = {date: '2026-10-02', duree_min: 41, distance_km: 7};
assert.equal(subtitle({derniere: last}, 'muscu'), 'Dernière fois : 2026-10-02');
assert.equal(subtitle({derniere_cat: last}, 'muscu'), 'Dernière muscu : 2026-10-02');
assert.equal(subtitle({derniere_cat: last}, 'cardio'), 'Dernière course : 2026-10-02');
assert.equal(subtitle({}, 'muscu'), '');
"""
        subprocess.run(["node", "-e", script], cwd=root, check=True, capture_output=True, text=True)

    def test_structured_run_shows_three_kpi_cases(self) -> None:
        root = Path(__file__).resolve().parents[1]
        script = r"""
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync('src/js/blocks/03d-body-workouts.js', 'utf8');
const pick = name => {
  const start = source.indexOf('function ' + name + '(');
  const end = source.indexOf('\n}\n', start);
  if (start < 0 || end < 0) throw new Error(name + ' missing');
  return source.slice(start, end + 3);
};
const dates = {};
vm.createContext(dates);
vm.runInContext(fs.readFileSync('src/js/core/01a-dates.js', 'utf8'), dates);
const context = {
  rkProgramSegmentLength: minutes => dates.rkDuration(minutes * 60, {precise: true}).replace(/\u00a0/g, ' '),
  RK_PROGRAM_FULL_PERCENT: 100,
  RK_PROGRAM_PACE_SCALE_S: {quickest: 300, slowest: 600},
  RK_WATCH_DEFAULT_ZONE_FLOORS_BPM: [101, 121, 141, 161, 181],
  rkMmss: s => Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'),
  rkMiniProgress: pct => ({gauge: 'progress', pct}),
  rkMiniBars: (values, options) => ({values, options}),
  rkProgramPaceScale: range => ({range}),
  rkProgramZoneBars: () => ({bars: 'default'}),
  rkWatchZone: () => 'zone 4',
};
vm.createContext(context);
vm.runInContext(['rkProgramSessionKpis'].map(pick).join('\n'), context);
const figures = context.rkProgramSessionKpis({
  zone_s: [340, 340],
  zones_fc: [101, 121, 141, 161, 181],
  plan: {
    total_min: 63,
    bpm_bloc: [160, 170],
    segments: [
      {t: 'echauffement', min: 15},
      {t: 'bloc', min: 5.5},
      {t: 'pause', min: 2.5},
      {t: 'bloc', min: 5.5},
      {t: 'pause', min: 2.5},
      {t: 'bloc', min: 5.5},
      {t: 'pause', min: 2.5},
      {t: 'bloc', min: 5.5},
      {t: 'pause', min: 2.5},
      {t: 'bloc', min: 5.5},
      {t: 'calme', min: 10},
    ],
  },
});
if (figures.length !== 3) throw new Error('expected 3 KPIs, got ' + figures.length);
if (figures[0].libelle !== 'Durée' || figures[0].valeur !== '1 h 03' || figures[0].note !== '28 min bloc')
  throw new Error('duration: ' + JSON.stringify(figures[0]));
if (figures[1].libelle !== 'Allure' || figures[1].valeur !== '5:40' || figures[1].viz.gauge !== 'progress')
  throw new Error('pace: ' + JSON.stringify(figures[1]));
if (figures[2].libelle !== 'Cœur' || figures[2].valeur !== '160–170' || figures[2].viz.options.position !== 3)
  throw new Error('hr: ' + JSON.stringify(figures[2]));
const steadyFigures = context.rkProgramSessionKpis({
  zone_s: [394, 461],
  plan: {total_min: 45, seuil: 145, segments: [{t: 'continu', min: 45}]},
});
if (steadyFigures.length !== 3) throw new Error('steady run should share the same 3 KPIs');
if (steadyFigures[0].valeur !== '45 min' || steadyFigures[0].note !== 'en continu')
  throw new Error('steady duration: ' + JSON.stringify(steadyFigures[0]));
if (steadyFigures[1].valeur !== '6:34–7:41' || steadyFigures[1].note !== 'min / km')
  throw new Error('steady pace: ' + JSON.stringify(steadyFigures[1]));
if (steadyFigures[2].libelle !== 'Cœur' || steadyFigures[2].valeur !== 'sous 145')
  throw new Error('steady hr: ' + JSON.stringify(steadyFigures[2]));
if (context.rkProgramSessionKpis({plan: {segments: [{t: 'continu', min: 45}]}}).length !== 0)
  throw new Error('missing total_min should return no KPIs');
"""
        subprocess.run(["node", "-e", script], cwd=root, check=True, capture_output=True, text=True)

    def test_pace_and_zone_gauges_of_a_run(self) -> None:
        root = Path(__file__).resolve().parents[1]
        script = r"""
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync('src/js/blocks/03d-body-workouts.js', 'utf8');
const pick = name => {
  const start = source.indexOf('function ' + name + '(');
  const end = source.indexOf('\n}\n', start);
  if (start < 0 || end < 0) throw new Error(name + ' missing');
  return source.slice(start, end + 3);
};
const context = {
  RK_PROGRAM_PACE_SCALE_S: {quickest: 300, slowest: 600},
  RK_WATCH_DEFAULT_ZONE_FLOORS_BPM: [101, 121, 141, 161, 181],
  rkMmss: seconds => Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0'),
  rkMiniRange: (value, low, high, options) => ({gauge: 'range', value, low, high, options}),
  rkMiniBars: (values, options) => ({values, options}),
};
vm.createContext(context);
vm.runInContext(['rkProgramPaceScale', 'rkProgramZoneBars'].map(pick).join('\n'), context);
const session = {zone_s: [394, 461], plan: {total_min: 60, seuil: 140}};
const pace = context.rkProgramPaceScale(session.zone_s);
if (pace.gauge !== 'range' || pace.low !== 394 || pace.high !== 461 ||
    pace.options.trackMin !== 300 || pace.options.trackMax !== 600 ||
    pace.options.leftText !== '5:00' || pace.options.rightText !== '10:00') throw new Error('pace gauge');
if (context.rkProgramZoneBars(session).options.position !== 1) throw new Error('140 bpm is in zone 2');
"""
        subprocess.run(["node", "-e", script], cwd=root, check=True, capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
