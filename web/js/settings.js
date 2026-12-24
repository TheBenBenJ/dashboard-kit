/** The settings: services, tabs, what the AI may read, and the account. */

import { change, post, store } from './api.js';
import { CapabilityPanel } from './connect.js';
import { actionButton, button, columns, el, notify } from './dom.js';
import { checkRow } from './form.js';

const preferences = () => store.state.preferences;

async function savePreferences(values, onChange) {
  try {
    await change('/api/preferences', values);
    onChange();
  } catch (error) {
    notify(error.message);
  }
}

function section(title, ...content) {
  return el('section', { class: 'card' }, el('h2', {}, title), content);
}

function servicesSections(onChange) {
  return store.state.capabilities.map((item) =>
    section(item.label, new CapabilityPanel(item.id, onChange).node),
  );
}

function moved(list, index, offset) {
  const copy = [...list];
  [copy[index], copy[index + offset]] = [copy[index + offset], copy[index]];
  return copy;
}

function tabsSection(redraw, onChange) {
  const { tabs } = preferences();
  const known = store.state.capabilities.filter((item) => item.tab);
  const ordered = [
    ...tabs.map((id) => known.find((item) => item.id === id)),
    ...known.filter((item) => !tabs.includes(item.id)),
  ].filter(Boolean);
  const save = (list) =>
    savePreferences({ tabs: list }, () => {
      onChange();
      redraw();
    });
  const rows = ordered.map((item) => {
    const index = tabs.indexOf(item.id);
    const toggle = (event) =>
      save(event.target.checked ? [...tabs, item.id] : tabs.filter((id) => id !== item.id));
    return el(
      'li',
      { class: 'row' },
      checkRow(item.label, index >= 0, toggle),
      index >= 0 &&
        el(
          'span',
          { class: 'actions' },
          button('Monter', () => save(moved(tabs, index, -1)), { disabled: index === 0 }),
          button('Descendre', () => save(moved(tabs, index, 1)), {
            disabled: index === tabs.length - 1,
          }),
        ),
    );
  });
  return section('Onglets', el('ul', { class: 'rows' }, rows));
}

function sharesSection(onChange) {
  const rows = store.state.capabilities
    .filter((item) => item.id !== 'ai')
    .map((item) => {
      const toggle = (event) => {
        const others = preferences().ai_shares.filter((id) => id !== item.id);
        const shares = event.target.checked ? [...others, item.id] : others;
        savePreferences({ ai_shares: shares }, onChange);
      };
      return checkRow(item.label, preferences().ai_shares.includes(item.id), toggle);
    });
  const hour = el('input', {
    id: 'summary-at',
    type: 'time',
    value: preferences().summary_at,
    onchange: (event) => savePreferences({ summary_at: event.target.value }, onChange),
  });
  return section(
    'Ce que l’IA peut lire',
    el('div', { class: 'checks' }, rows),
    el(
      'div',
      { class: 'field' },
      el('label', { for: 'summary-at' }, 'Résumé chaque jour à', el('small', {}, 'facultatif')),
      hour,
    ),
  );
}

function field(id, label, properties) {
  const input = el('input', { id, ...properties });
  return { input, node: el('div', { class: 'field' }, el('label', { for: id }, label), input) };
}

function accountSection(onChange, onSignOut) {
  const name = field('account-name', 'Prénom', {
    value: preferences().name,
    autocomplete: 'given-name',
    onchange: (event) => savePreferences({ name: event.target.value }, onChange),
  });
  const current = field('current-password', 'Mot de passe actuel', {
    type: 'password',
    autocomplete: 'current-password',
  });
  const next = field('new-password', 'Nouveau mot de passe', {
    type: 'password',
    autocomplete: 'new-password',
  });
  const save = actionButton('Changer le mot de passe', async () => {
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
    'Compte',
    name.node,
    current.node,
    next.node,
    el('div', { class: 'actions' }, save.control, leave),
    save.message,
  );
}

/** The settings screen. `onChange` redraws the menu, `onSignOut` goes back to the password. */
export function settingsScreen({ onChange, onSignOut }) {
  const node = el('div');
  const draw = () => {
    const choices = [tabsSection(draw, onChange), sharesSection(onChange)];
    const account = accountSection(onChange, onSignOut);
    node.replaceChildren(columns(servicesSections(onChange), [...choices, account]));
  };
  draw();
  return node;
}
