/** What the person sees, and who they are: the look, the home page, the menu, the account. */

import { askProgram, change, post, store } from './api.js';
import { arrangeList, ordered } from './arrange.js';
import {
  actionButton,
  actions,
  button,
  card,
  columns,
  el,
  list,
  notify,
  row,
  sentence,
} from './dom.js';
import { checkRow, field } from './form.js';
import { refreshProfile } from './screens.js';
import { kit, ui } from './ui.js';

/** What the home page shows for each capability, and the tasks, which no service feeds. */
const HOME_CARDS = {
  weather: 'Météo',
  mail: 'Mails dans les rappels',
  news: 'Photos de l’actu',
  bank: 'Budget et comptes',
  health: 'Santé',
  treatment: 'Traitement',
  notes: 'Notes',
  files: 'Fichiers',
  music: 'Musique',
  tasks: 'Tâches',
};

const preferences = () => store.state.preferences;

function lookCard(save) {
  const logos = checkRow(
    'Logos des marques',
    preferences().logos,
    (isOn) => save({ logos: isOn }),
    'Demandés à Google, qui voit alors les noms des sites : banques, magasins, expéditeurs.',
  );
  return card('Apparence', list([logos]), { halo: 'lecture', mark: 'rk-oeil' });
}

/** The parts of the home page, then the answers of the routines in the order wanted. */
function homeCard(save) {
  const { home_order: order, home_hidden: hidden } = preferences();
  const routines = store.state.routines;
  const labels = Object.fromEntries(routines.map((item) => [item.id, item.name]));
  const answers = ordered(Object.keys(labels), order).map((id) => ({
    id,
    label: labels[id],
    shown: !hidden.includes(id),
  }));
  const parts = Object.entries(HOME_CARDS).map(([id, label]) =>
    checkRow(label, !hidden.includes(id), (isOn) =>
      save({ home_hidden: isOn ? hidden.filter((item) => item !== id) : [...hidden, id] }),
    ),
  );
  const others = hidden.filter((id) => !labels[id]);
  const arranged = arrangeList(answers, (shown, off) =>
    save({ home_order: [...shown, ...off], home_hidden: [...others, ...off] }),
  );
  if (store.state.program && !answers.length) return null; // the program has its own home page
  return card('Accueil', [!store.state.program && list(parts), answers.length > 0 && arranged], {
    halo: 'agenda',
    mark: 'accueil',
  });
}

/** A screen of the program: whether the menu leads to it, and its own settings, which open in its page. */
function screenRow(screen, onChange) {
  const toggle = ui().rkMiniSwitch({ on: screen.montre, label: screen.titre });
  toggle.onclick = () => onChange(!screen.montre);
  const settings = button('Régler', () => window.location.assign(`/#regler-${screen.id}`));
  settings.setAttribute('aria-label', `Régler ${screen.titre}`);
  return row({
    title: screen.titre,
    texts: [screen.vide && 'Rien à montrer pour l’instant'],
    trailing: [screen.reglable && settings, !screen.vide && toggle].filter(Boolean),
  });
}

/** The screens of the program that shows the day: it says which ones it has, and draws its page again. */
function programMenuCard() {
  const content = el('div');
  const draw = (screens) =>
    content.replaceChildren(
      list(screens.map((screen) => screenRow(screen, show(screen, screens)))),
    );
  const show = (screen, screens) => async (isOn) => {
    try {
      await askProgram('/screens', { id: screen.id, montre: isOn });
      draw(screens.map((item) => (item === screen ? { ...item, montre: isOn } : item)));
    } catch (error) {
      notify(error.message);
      draw(screens);
    }
  };
  askProgram('/screens')
    .then(({ ecrans }) => draw(ecrans))
    .catch((error) => content.replaceChildren(sentence(error.message)));
  return card('Écrans du menu', content, { halo: 'meteo', mark: 'rk-bouclier' });
}

function menuCard(save) {
  if (store.state.program) return programMenuCard();
  const { tabs } = preferences();
  const items = store.state.capabilities
    .filter((item) => item.tab && item.id !== 'calendar')
    .map(({ id, label }) => ({ id, label, shown: tabs.includes(id) }));
  const content = arrangeList(items, (shown) => save({ tabs: ['calendar', ...shown] }), {
    isSorted: false,
  });
  return card('Écrans du menu', content, { halo: 'meteo', mark: 'rk-bouclier' });
}

function zoneField(save) {
  const { timezone } = preferences();
  const zones = [...new Set([timezone, ...Intl.supportedValuesOf('timeZone')])];
  const select = el(
    'select',
    { id: 'timezone', onchange: (event) => save({ timezone: event.target.value }) },
    zones.map((zone) => el('option', { value: zone }, zone.replaceAll('_', ' '))),
  );
  select.value = timezone;
  return field('timezone', 'Fuseau horaire', select);
}

function personCard(save) {
  const name = el('input', {
    id: 'account-name',
    value: preferences().name,
    autocomplete: 'given-name',
    onchange: (event) => save({ name: event.target.value }),
  });
  return card('Toi', [field('account-name', 'Prénom', name), zoneField(save)], {
    halo: 'rappels',
    mark: 'tk-moi',
  });
}

function accessCard() {
  const password = (id, autocomplete) => el('input', { id, type: 'password', autocomplete });
  const current = password('current-password', 'current-password');
  const next = password('new-password', 'new-password');
  const apply = actionButton('Changer le mot de passe', async () => {
    await post('/api/password', { current: current.value, password: next.value });
    current.value = '';
    next.value = '';
    return 'Mot de passe changé. Les autres appareils sont déconnectés.';
  });
  const fields = [
    field('current-password', 'Mot de passe actuel', current),
    field('new-password', 'Nouveau mot de passe', next),
  ];
  const leave = button('Se déconnecter', () => kit().signOut());
  return card('Accès', [...fields, actions(apply.control, leave), apply.message], {
    halo: 'taches',
    mark: 'vt-cle',
  });
}

export function displayScreen() {
  const node = el('div');
  const save = async (values) => {
    await change('/api/preferences', values).catch((error) => notify(error.message));
    refreshProfile();
    draw();
  };
  const draw = () =>
    node.replaceChildren(
      columns([homeCard(save), lookCard(save)], [menuCard(save), personCard(save), accessCard()]),
    );
  draw();
  return node;
}
