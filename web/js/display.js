/** What the person sees: the theme, the cards of the home page and the tabs. */

import { store } from './api.js';
import { arrangeList, ordered } from './arrange.js';
import { el } from './dom.js';
import { homeCards } from './home.js';

const THEMES = [
  ['', 'Comme l’appareil'],
  ['light', 'Clair'],
  ['dark', 'Sombre'],
];
const THEME_KEPT = 'dashboard-theme';

/** Applies the theme, kept in the browser so that the next opening starts with it. */
export function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(THEME_KEPT, theme);
  } catch {
    // Private browsing may refuse it: the theme then comes with the state, a moment later.
  }
}

/** The theme of the last visit, before the server has answered. */
export function restoreTheme() {
  try {
    document.documentElement.dataset.theme = localStorage.getItem(THEME_KEPT) || '';
  } catch {
    document.documentElement.dataset.theme = '';
  }
}

const field = (id, label, control) =>
  el('div', { class: 'field' }, el('label', { for: id }, label), control);

/** The theme and the length of the cards. */
export function appearance(save) {
  const { theme, home_rows: rows } = store.state.preferences;
  const themes = el(
    'select',
    { id: 'theme', onchange: (event) => save({ theme: event.target.value }) },
    THEMES.map(([value, label]) => el('option', { value }, label)),
  );
  themes.value = theme;
  const count = el('input', {
    id: 'home-rows',
    type: 'number',
    min: 1,
    max: 20,
    value: rows,
    onchange: (event) => save({ home_rows: Math.round(Number(event.target.value)) }),
  });
  return el(
    'div',
    { class: 'fields' },
    field('theme', 'Thème', themes),
    field('home-rows', 'Lignes par encart de l’accueil', count),
  );
}

/** The cards of the home page: their order and which are shown. */
export function homeChoices(save) {
  const { home_order: order, home_hidden: hidden } = store.state.preferences;
  const cards = homeCards();
  const known = cards.map((item) => item.id);
  const items = ordered(known, order).map((id) => ({
    id,
    label: cards.find((item) => item.id === id).label,
    shown: !hidden.includes(id),
  }));
  return arrangeList(items, (shown, others) =>
    save({ home_order: [...shown, ...others], home_hidden: others }),
  );
}

/** The tabs of the menu: their order and which are shown. */
export function tabChoices(save) {
  const { tabs } = store.state.preferences;
  const known = store.state.capabilities.filter((item) => item.tab);
  const items = ordered(
    known.map((item) => item.id),
    tabs,
  ).map((id) => ({
    id,
    label: known.find((item) => item.id === id).label,
    shown: tabs.includes(id),
  }));
  return arrangeList(items, (shown) => save({ tabs: shown }));
}
