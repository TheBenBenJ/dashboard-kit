/** The application: password, first installation, then the page. */

import { get, post, reload, SignedOut, store } from './api.js';
import { actionButton, button, el, notify } from './dom.js';
import { plugScreens } from './screens.js';
import { startPage } from './ui.js';
import { startWizard } from './wizard.js';

const root = document.getElementById('app');

/** The password and the installation take the whole window; the page is there but not shown. */
const setGate = (isShut) => document.documentElement.classList.toggle('kit-gate', isShut);

function gate(title, fields, label, action) {
  setGate(true);
  const enter = actionButton(label, action, { kind: 'main' });
  const onsubmit = (event) => {
    event.preventDefault();
    enter.control.click();
  };
  const form = el('form', { class: 'kit-stack', onsubmit }, fields, enter.control, enter.message);
  root.replaceChildren(el('main', { class: 'kit-gate-card' }, el('h1', {}, title), form));
  form.querySelector('input')?.focus();
}

function passwordField(label, autocomplete) {
  const input = el('input', { id: 'password', type: 'password', autocomplete, required: true });
  // Return sends a form only when it holds a submit button.
  const send = el('input', { type: 'submit', hidden: true, tabindex: '-1' });
  const name = el('label', { class: 'rk-ch-l', for: 'password' }, label);
  return { input, node: el('div', { class: 'rk-ch' }, name, input, send) };
}

/** First opening: the code of the terminal proves that the person owns the machine. */
function showClaim() {
  const given = new URLSearchParams(window.location.hash.slice(1)).get('code') || '';
  window.history.replaceState(null, '', window.location.pathname);
  const code = el('input', { id: 'code', value: given, autocomplete: 'off', spellcheck: 'false' });
  const codeField = el(
    'div',
    { class: 'rk-ch' },
    el('label', { class: 'rk-ch-l', for: 'code' }, 'Code affiché dans le terminal'),
    code,
  );
  const password = passwordField('Choisis un mot de passe (8 caractères au moins)', 'new-password');
  gate('Installe ton Dashboard', [codeField, password.node], 'Commencer', async () => {
    await post('/api/claim', { code: code.value, password: password.input.value });
    await open(true);
  });
  if (given) password.input.focus();
}

function showLogin() {
  const password = passwordField('Mot de passe', 'current-password');
  gate('Dashboard', [password.node], 'Ouvrir', async () => {
    await post('/api/login', { password: password.input.value });
    await open(true);
  });
}

async function showPage() {
  const data = await get('/brief-data.json');
  root.replaceChildren();
  setGate(false);
  plugScreens();
  startPage(data);
}

/** Another program shows the day: these screens are then only the settings of the Dashboard. */
const goToDay = () => window.location.replace('/');

/** `isEntering`: the person has just given their password, or was led here from the day to give it. */
async function open(isEntering) {
  await reload();
  const hasDay = window.KIT_BASE !== '';
  if (store.state.preferences.ready) return hasDay && isEntering ? goToDay() : showPage();
  setGate(true);
  const end = () => (hasDay ? goToDay() : showPage().catch((error) => notify(error.message)));
  return startWizard(root, end);
}

async function boot() {
  try {
    const { state } = await get('/api/session');
    if (state === 'new') showClaim();
    else if (state === 'locked') showLogin();
    else await open(false);
  } catch (error) {
    if (error instanceof SignedOut) showLogin();
    else showFailure(error);
  }
}

function showFailure(error) {
  setGate(true);
  const again = button('Réessayer', boot);
  const words = el('p', { class: 'note' }, error.message);
  root.replaceChildren(
    el('main', { class: 'kit-gate-card' }, el('h1', {}, 'Dashboard'), words, again),
  );
}

boot();
