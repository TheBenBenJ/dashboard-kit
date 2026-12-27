// The pure rules of the page: node --test tests/page.test.mjs
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { Script } from 'node:vm';
import { store } from '../web/js/api.js';
import { ordered } from '../web/js/arrange.js';
import { sentence } from '../web/js/dom.js';
import { isVisible, startingValues } from '../web/js/form.js';
import { addDays, dayOf, degrees, hour, moment, plural, today, typeset } from '../web/js/format.js';
import { describe } from '../web/js/schedule.js';

const ROOT = new URL('../', import.meta.url);

store.state = {
  install: 'docker',
  localHost: 'host.docker.internal',
  preferences: { timezone: 'Europe/Paris' },
  connections: [{ id: 'box-1', capability: 'mail' }],
};

const cases = JSON.parse(readFileSync(new URL('visibility.json', import.meta.url), 'utf8'));

test('a field is visible by the same rule as on the server', () => {
  for (const { when, values, visible } of cases)
    assert.equal(isVisible(when, values), visible, JSON.stringify({ when, values }));
});

test('a step can depend on the kind of installation', () => {
  assert.equal(isVisible({ $install: ['docker'] }, {}), true);
  assert.equal(isVisible({ $install: ['native'] }, {}), false);
});

test('a form starts with what is saved, else with the defaults of this machine', () => {
  const fields = [
    { key: 'url', type: 'url', default: 'http://{local}:11434/v1' },
    { key: 'mailbox', type: 'connection', capability: 'mail', default: '' },
    { key: 'days', type: 'number', default: 7 },
  ];
  assert.deepEqual(startingValues({ fields }), {
    url: 'http://host.docker.internal:11434/v1',
    mailbox: 'box-1',
    days: 7,
  });
  const saved = { settings: { url: 'http://nas/v1', mailbox: '', days: 3 } };
  assert.deepEqual(startingValues({ fields }, saved), saved.settings);
});

test('days and hours are those of the person, not of the browser', () => {
  assert.equal(dayOf('2026-12-24T23:30:00Z'), '2026-12-25');
  assert.equal(hour('2026-12-24T08:00:00Z'), '9\u00a0h');
  assert.equal(hour('2026-12-24T08:05:00Z'), '9\u00a0h\u00a005');
  assert.equal(addDays('2026-12-31', 1), '2027-01-01');
  assert.equal(addDays('2026-03-29', -1), '2026-03-28');
});

test('texts follow French typography', () => {
  assert.equal(
    typeset("Appuie sur « Tester » : l'outil"),
    'Appuie sur «\u00a0Tester\u00a0»\u00a0: l\u2019outil',
  );
  assert.equal(
    typeset('coiffeur à 18 h, 8 heures, 30 %'),
    'coiffeur à 18\u00a0h, 8 heures, 30\u00a0%',
  );
  assert.equal(sentence('il manque : Ville'), 'Il manque\u00a0: Ville.');
  assert.equal(sentence(''), '');
  assert.equal(plural(1, 'mail', 'mails'), '1\u00a0mail');
  assert.equal(degrees(-0.4), '0°');
});

test('a rhythm is said in one sentence', () => {
  const usual = {
    mode: 'every',
    active: true,
    minutes: 30,
    hours: ['07:30'],
    days: [1, 2, 3, 4, 5, 6, 7],
    start: '',
    end: '',
  };
  const said = (changes) => describe({ ...usual, ...changes }).replaceAll('\u00a0', ' ');
  const weekdays = [1, 2, 3, 4, 5];
  assert.equal(said({}), 'Toutes les 30 min');
  assert.equal(said({ minutes: 60 }), 'Toutes les heures');
  assert.equal(said({ minutes: 180, start: '08:00' }), 'Toutes les 3 h, à partir de 8 h');
  assert.equal(said({ minutes: 1440 }), 'Toutes les 24 h');
  assert.equal(said({ minutes: 2880 }), 'Tous les 2 jours');
  assert.equal(said({ mode: 'at' }), 'Chaque jour à 7 h 30');
  assert.equal(
    said({ mode: 'at', hours: ['07:30', '18:00'], days: weekdays }),
    'Du lundi au vendredi à 7 h 30 et 18 h',
  );
  assert.equal(said({ mode: 'at', days: [1, 4] }), 'Le lundi et le jeudi à 7 h 30');
  assert.equal(
    said({ mode: 'new', days: [6, 7], start: '08:00', end: '20:00' }),
    'Quand il y a du nouveau, au plus toutes les 30 min, le week-end, de 8 h à 20 h',
  );
  assert.equal(said({ active: false }), 'Seulement à la demande');
  assert.equal(said({ days: [] }), 'Choisis au moins un jour');
  assert.equal(said({ minutes: Number.NaN }), 'Choisis une durée');
  assert.equal(said({ mode: 'at', hours: [''] }), 'Choisis une heure');
});

test('a pass is said with its day', () => {
  const at = (day) => moment(`${day}T12:00:00Z`);
  assert.match(at(today()), /^aujourd’hui à /);
  assert.match(at(addDays(today(), 1)), /^demain à /);
});

test('the order chosen comes first, what it does not name follows', () => {
  const known = ['weather', 'day', 'calendar', 'mail'];
  assert.deepEqual(ordered(known, []), known);
  assert.deepEqual(ordered(known, ['mail', 'gone', 'day']), ['mail', 'day', 'weather', 'calendar']);
});

/** The scripts of the page as the server puts them together. */
const command =
  'import sys; from kit.page.assembly import page_script; sys.stdout.write(page_script())';
const page = execFileSync('python3', ['-c', command], { cwd: ROOT, encoding: 'utf8' });

test('the scripts of the page and the seams make one valid script', () => {
  assert.doesNotThrow(() => new Script(page));
  assert.match(page, /window\.DashboardPage = \{/);
});

test('the page uses every name the seams declare', () => {
  for (const file of readdirSync(new URL('web/seams/', ROOT))) {
    const seam = readFileSync(new URL(`web/seams/${file}`, ROOT), 'utf8');
    for (const [, name] of seam.matchAll(/^(?:const|let|(?:async )?function) (\w+)/gm)) {
      const uses = page.match(new RegExp(`\\b${name}\\b`, 'g'));
      assert.ok(uses.length > 1, `${file} declares ${name}, which nothing uses`);
    }
  }
});

test('lists inside a sheet stay flush without an inner card', () => {
  const styleCommand =
    'import sys; from kit.page.assembly import page_style; sys.stdout.write(page_style())';
  const style = execFileSync('python3', ['-c', styleCommand], {
    cwd: ROOT,
    encoding: 'utf8',
  }).replace(/\/\*[\s\S]*?\*\//g, '');
  const lastRule = (selector) => {
    const rules = [...style.matchAll(/([^{}]+)\{([^{}]*)\}/g)];
    const hit = rules.filter(([, head]) =>
      head
        .split(/,(?![^(]*\))/)
        .map((part) => part.trim())
        .includes(selector),
    );
    assert.ok(hit.length > 0, `missing rule for ${selector}`);
    return hit.at(-1)[2];
  };
  const listRule = lastRule('body.rk .rk-fiche-corps ul.rk-liste');
  assert.match(listRule, /background:\s*none\b/);
  assert.match(listRule, /border-radius:\s*0\b/);
  assert.match(listRule, /overflow:\s*visible\b/);
  const rowRule = lastRule('body.rk .rk-fiche-corps ul.rk-liste > .rk-li');
  assert.match(rowRule, /padding:\s*10px 0\b/);
  const hoverRule = lastRule('body.rk .rk-fiche-corps ul.rk-liste > .rk-li.ouvrable');
  assert.match(hoverRule, /--li-x:\s*0px\b/);
  const agendaRule = lastRule(
    ':root body.rk .rk-fiche-corps :is(.afaire, .sem-jour) > :is(ul, ol)',
  );
  assert.match(agendaRule, /background:\s*none\b/);
  assert.match(agendaRule, /border-radius:\s*0\b/);
});
