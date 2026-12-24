// The pure rules of the page: node --test tests/page.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { store } from '../web/js/api.js';
import { sentence } from '../web/js/dom.js';
import { isVisible, startingValues } from '../web/js/form.js';
import { addDays, dayOf, degrees, hour, plural, typeset } from '../web/js/format.js';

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
  assert.equal(sentence('il manque : Ville'), 'Il manque\u00a0: Ville.');
  assert.equal(sentence(''), '');
  assert.equal(plural(1, 'mail', 'mails'), '1\u00a0mail');
  assert.equal(degrees(-0.4), '0°');
});
