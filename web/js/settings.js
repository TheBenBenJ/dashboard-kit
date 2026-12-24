/** The settings: services, routines, display and account, each on its page. */

import { change, post, store } from './api.js';
import { CapabilityPanel } from './connect.js';
import { appearance, homeChoices, tabChoices } from './display.js';
import { actionButton, button, columns, el, notify } from './dom.js';
import { checkRow } from './form.js';
import { RoutinesPanel, ServicesPanel } from './routines.js';

/** Address of the settings, and of their pages: `#reglages/routines`. */
export const SETTINGS = 'reglages';
const PAGES = [
  ['', 'Services'],
  ['routines', 'Routines'],
  ['affichage', 'Affichage'],
  ['compte', 'Compte'],
];

const section = (title, ...content) =>
  el('section', { class: 'card' }, el('h2', {}, title), content);

function servicesPage({ onChange }) {
  const cards = store.state.capabilities.map((item) =>
    section(item.label, new CapabilityPanel(item.id, onChange).node),
  );
  return columns(
    cards.filter((_, index) => index % 2 === 0),
    cards.filter((_, index) => index % 2 === 1),
  );
}

function routinesPage({ save, redraw }) {
  const { paused } = store.state.preferences;
  const isOn = checkRow(
    'Passages automatiques',
    !paused,
    async (event) => {
      await save({ paused: !event.target.checked });
      redraw();
    },
    paused ? 'En pause\u00a0: rien ne passe tant que tu ne lances rien.' : '',
  );
  return el(
    'div',
    { class: 'stack' },
    el('section', { class: 'card' }, isOn),
    columns(
      [section('Écrites par l’IA', new RoutinesPanel().node)],
      [section('Lecture des services', new ServicesPanel().node)],
    ),
  );
}

function displayPage({ save, redraw }) {
  const saveAndDraw = async (values) => {
    await save(values);
    redraw();
  };
  return columns(
    [section('Apparence', appearance(save)), section('Onglets', tabChoices(saveAndDraw))],
    [section('Accueil', homeChoices(saveAndDraw))],
  );
}

function field(id, label, properties) {
  const input = el('input', { id, ...properties });
  return { input, node: el('div', { class: 'field' }, el('label', { for: id }, label), input) };
}

function zoneField(save) {
  const { timezone } = store.state.preferences;
  const zones = [...new Set([timezone, ...Intl.supportedValuesOf('timeZone')])];
  const select = el(
    'select',
    { id: 'timezone', onchange: (event) => save({ timezone: event.target.value }) },
    zones.map((zone) => el('option', { value: zone }, zone.replaceAll('_', ' '))),
  );
  select.value = timezone;
  return el('div', { class: 'field' }, el('label', { for: 'timezone' }, 'Fuseau horaire'), select);
}

function passwordSection(onSignOut) {
  const current = field('current-password', 'Mot de passe actuel', {
    type: 'password',
    autocomplete: 'current-password',
  });
  const next = field('new-password', 'Nouveau mot de passe', {
    type: 'password',
    autocomplete: 'new-password',
  });
  const apply = actionButton('Changer le mot de passe', async () => {
    const body = { current: current.input.value, password: next.input.value };
    await post('/api/password', body);
    current.input.value = '';
    next.input.value = '';
    return 'Mot de passe changé. Les autres appareils sont déconnectés.';
  });
  const leave = button('Se déconnecter', async () => {
    await post('/api/logout').catch(() => {});
    onSignOut();
  });
  return section(
    'Accès',
    current.node,
    next.node,
    el('div', { class: 'actions' }, apply.control, leave),
    apply.message,
  );
}

function accountPage({ save, onSignOut }) {
  const name = field('account-name', 'Prénom', {
    value: store.state.preferences.name,
    autocomplete: 'given-name',
    onchange: (event) => save({ name: event.target.value }),
  });
  return columns([section('Toi', name.node, zoneField(save))], [passwordSection(onSignOut)]);
}

const DRAWN = {
  '': servicesPage,
  routines: routinesPage,
  affichage: displayPage,
  compte: accountPage,
};

/** The settings screen, on one of its pages. `onChange` follows a change, `onSignOut` goes back to the password. */
export function settingsScreen(page, { onChange, onSignOut }) {
  const shown = DRAWN[page] ? page : '';
  const save = async (values) => {
    try {
      await change('/api/preferences', values);
      onChange();
    } catch (error) {
      notify(error.message);
    }
  };
  const content = el('div');
  const redraw = () => content.replaceChildren(DRAWN[shown]({ save, redraw, onChange, onSignOut }));
  redraw();
  const links = PAGES.map(([id, label]) =>
    el(
      'a',
      { href: `#${SETTINGS}${id && `/${id}`}`, 'aria-current': id === shown ? 'page' : null },
      label,
    ),
  );
  return el(
    'div',
    { class: 'stack' },
    el('nav', { class: 'pages', 'aria-label': 'Réglages' }, links),
    content,
  );
}
