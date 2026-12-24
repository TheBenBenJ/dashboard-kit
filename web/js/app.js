/** The application: password, first installation, then the tabs. */

import { change, get, post, reload, SignedOut, store } from './api.js';
import { applyTheme, restoreTheme } from './display.js';
import { actionButton, button, el, notify } from './dom.js';
import { homeScreen, wide } from './home.js';
import { musicScreen } from './music.js';
import { bankScreen, calendarScreen, mailScreen, newsScreen } from './screens.js';
import { SETTINGS, settingsScreen } from './settings.js';
import { startWizard } from './wizard.js';

const RELOAD_MS = 60_000;
const HOME = 'accueil';
const SCREENS = {
  calendar: calendarScreen,
  mail: mailScreen,
  bank: bankScreen,
  news: newsScreen,
  music: musicScreen,
};
const root = document.getElementById('app');

function gate(title, fields, label, action) {
  const enter = actionButton(label, action, { kind: 'main' });
  const onsubmit = (event) => {
    event.preventDefault();
    enter.control.click();
  };
  const form = el('form', { class: 'stack', onsubmit }, fields, enter.control, enter.message);
  enter.control.type = 'button';
  root.replaceChildren(el('main', { class: 'gate' }, el('h1', {}, title), form));
  form.querySelector('input')?.focus();
}

function passwordField(label, autocomplete) {
  const input = el('input', { id: 'password', type: 'password', autocomplete, required: true });
  const send = el('input', {
    type: 'submit',
    class: 'hidden',
    tabindex: '-1',
    'aria-hidden': 'true',
  });
  return {
    input,
    node: el('div', { class: 'field' }, el('label', { for: 'password' }, label), input, send),
  };
}

/** First opening: the code of the terminal proves that the person owns the machine. */
function showClaim() {
  const given = new URLSearchParams(window.location.hash.slice(1)).get('code') || '';
  window.history.replaceState(null, '', '/');
  const code = el('input', { id: 'code', value: given, autocomplete: 'off', spellcheck: 'false' });
  const codeField = el(
    'div',
    { class: 'field' },
    el('label', { for: 'code' }, 'Code affiché dans le terminal'),
    code,
  );
  const password = passwordField('Choisis un mot de passe (8 caractères au moins)', 'new-password');
  gate('Installe ton Dashboard', [codeField, password.node], 'Commencer', async () => {
    await post('/api/claim', { code: code.value, password: password.input.value });
    await open();
  });
  if (given) password.input.focus();
}

function showLogin() {
  const password = passwordField('Mot de passe', 'current-password');
  gate('Dashboard', [password.node], 'Ouvrir', async () => {
    await post('/api/login', { password: password.input.value });
    await open();
  });
}

const tabs = () => store.state.preferences.tabs.filter((id) => SCREENS[id]);

/** The address after the sign #: a tab, and for the settings one of their pages. */
const address = () => window.location.hash.slice(1).split('/');

function currentTab() {
  const [wanted] = address();
  return wanted === SETTINGS || tabs().includes(wanted) ? wanted : HOME;
}

function navigation(current) {
  const label = (id) => store.state.capabilities.find((item) => item.id === id).label;
  const entries = [
    [HOME, 'Accueil'],
    ...tabs().map((id) => [id, label(id)]),
    [SETTINGS, 'Réglages'],
  ];
  return el(
    'nav',
    { class: 'tabs', 'aria-label': 'Onglets' },
    entries.map(([id, text]) =>
      el('a', { href: `#${id}`, 'aria-current': id === current ? 'page' : null }, text),
    ),
  );
}

function refreshButton() {
  const control = button('Actualiser', async () => {
    control.disabled = true;
    control.textContent = 'Lecture…';
    await change('/api/refresh').catch((error) => handle(error));
    draw();
  });
  return control;
}

function screenOf(id) {
  if (id === HOME) return homeScreen(draw);
  if (id === SETTINGS)
    return settingsScreen(address()[1] || '', { onChange: applyChoices, onSignOut: showLogin });
  return SCREENS[id]();
}

/** On a phone the menu is wider than the screen: the tab that is open must be in sight. */
const showCurrentTab = () =>
  root
    .querySelector('nav.tabs [aria-current]')
    ?.scrollIntoView({ block: 'nearest', inline: 'center' });

/** The settings change the menu and the theme while they stay on screen. */
function applyChoices() {
  applyTheme(store.state.preferences.theme);
  document.querySelector('nav.tabs')?.replaceWith(navigation(currentTab()));
  showCurrentTab();
}

function draw() {
  applyTheme(store.state.preferences.theme);
  const id = currentTab();
  const title = store.state.capabilities.find((item) => item.id === id)?.label || 'Réglages';
  const heading =
    id === HOME
      ? null
      : el('header', { class: 'title' }, el('h1', {}, title), id !== SETTINGS && refreshButton());
  root.replaceChildren(
    navigation(id),
    el('main', { class: 'screen' }, ...[heading, screenOf(id)].filter(Boolean)),
  );
  showCurrentTab();
}

function handle(error) {
  if (error instanceof SignedOut) showLogin();
  else notify(error.message);
}

const isMainShown = () => Boolean(document.querySelector('nav.tabs'));

/** New data is drawn unless the person is filling something in. */
async function follow() {
  if (document.hidden || !isMainShown() || currentTab() === SETTINGS) return;
  const before = JSON.stringify(store.state);
  try {
    await reload();
    if (isMainShown() && JSON.stringify(store.state) !== before) draw();
  } catch (error) {
    if (error instanceof SignedOut) showLogin();
  }
}

async function open() {
  await reload();
  if (store.state.preferences.ready) draw();
  else startWizard(root, draw);
}

async function boot() {
  try {
    const { state } = await get('/api/session');
    if (state === 'new') showClaim();
    else if (state === 'locked') showLogin();
    else await open();
  } catch (error) {
    root.replaceChildren(
      el(
        'main',
        { class: 'gate' },
        el('h1', {}, 'Dashboard'),
        el('p', {}, error.message),
        button('Réessayer', boot),
      ),
    );
  }
}

window.addEventListener('hashchange', () => {
  if (!isMainShown()) return;
  draw();
  window.scrollTo(0, 0);
});
wide.addEventListener('change', () => {
  if (isMainShown() && currentTab() === HOME) draw();
});
document.addEventListener('visibilitychange', follow);
setInterval(follow, RELOAD_MS);
restoreTheme();
boot();
