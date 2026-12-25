/** The screen of the routines: what the services are read for, what the AI writes and what acts by itself. */

import { change, changes, connectionsOf, store } from './api.js';
import { choreOf, dependsOn, openChore, pictureOfChore } from './chores.js';
import { actionButton, card, columns, el, heading, list, notify, row, sentence } from './dom.js';
import { checkRow, field } from './form.js';
import { passes } from './passes.js';
import { openRoutine } from './routine-form.js';
import { describe } from './schedule.js';
import { SyncPanel } from './sync.js';

const preferences = () => store.state.preferences;

/**
 * Which AI may read by itself what the page shows, to sort the mails and write the summary of the day. Nobody by
 * default: these data leave for the AI without being asked each time.
 */
function writerField() {
  const plugged = connectionsOf('ai');
  if (!store.state.program || !plugged.length) return null;
  const onchange = (event) =>
    change('/api/preferences', { writer: event.target.value }).catch((error) =>
      notify(error.message),
    );
  const select = el(
    'select',
    { id: 'writer', onchange },
    el('option', { value: '' }, 'Aucune'),
    plugged.map((item) => el('option', { value: item.id }, item.name)),
  );
  select.value = preferences().writer;
  return field('writer', 'IA qui trie les mails et résume la journée', select, {
    help: 'Tes mails et tes chiffres du jour lui sont envoyés à chaque passage.',
  });
}

/** The button of a line: a pass now. The line then says how it went. */
function runButton(item, redraw) {
  const run = actionButton(
    'Lancer',
    async () => {
      try {
        await change('/api/run', { id: item.id });
      } finally {
        redraw(); // the line says why it failed
      }
    },
    { busy: 'En cours…' },
  );
  const { onclick } = run.control;
  run.control.onclick = (event) => {
    event.stopPropagation(); // the line itself opens the form
    onclick(event);
  };
  return run.control;
}

/** One routine of the person: its rhythm, its last pass, its next one. */
const line = (item, options, redraw) =>
  row({
    title: item.name,
    texts: [describe(item.schedule), passes(item)],
    failure: item.error && sentence(item.error),
    trailing: runButton(item, redraw),
    ...options,
  });

/** All that the person has, whatever makes it work. */
function mine() {
  const node = el('div', { class: 'kit-stack' });
  const draw = () => {
    const isAlone = !connectionsOf('ai').length;
    const acting = store.state.installed.map((item) => {
      const chore = choreOf(item.chore);
      const onOpen = () => openChore(chore, item);
      return chore && line(item, { ...pictureOfChore(chore, item.links), onOpen }, draw);
    });
    const written = store.state.routines.map((item) => {
      const waits = isAlone && {
        texts: [describe(item.schedule), 'Attend une IA.'],
        trailing: null,
      };
      return line(item, { picture: 'rk-horloge', ...waits, onOpen: () => openRoutine(item) }, draw);
    });
    const parts = [
      isAlone &&
        written.length > 0 &&
        el(
          'p',
          { class: 'note' },
          'Branche une IA dans Services pour lancer celles qu’elle écrit.',
        ),
      writerField(),
      list([...acting, ...written]),
    ];
    node.replaceChildren(...parts.filter(Boolean));
  };
  draw();
  return node;
}

/** What can be added: the routines that act, with what they depend on, then those the AI writes and nobody has yet. */
function toInstall() {
  const acting = store.state.chores.map((chore) =>
    row({
      ...pictureOfChore(chore),
      title: chore.name,
      texts: [chore.summary, dependsOn(chore)],
      onOpen: () => openChore(chore),
    }),
  );
  const names = new Set(store.state.routines.map((item) => item.name));
  const written = store.state.templates
    .filter((template) => !names.has(template.name))
    .map((template) =>
      row({
        picture: 'sparkles',
        title: template.name || 'Une routine à toi',
        texts: [template.summary, template.name && describe(template.schedule)],
        onOpen: () => openRoutine({ ...template, id: '', runs: [] }),
      }),
    );
  return list([...acting, ...written]);
}

/** The routines alone, for the assistant of the first installation: drawn again after each change. */
export function routinesPanel() {
  const node = el('div', { class: 'kit-stack' });
  const draw = () => node.replaceChildren(mine(), heading('À installer'), toInstall());
  changes.addEventListener('change', () => node.isConnected && draw());
  draw();
  return node;
}

/** The routines at work and all that can be added, then how often the services are read. */
export function routinesScreen() {
  const node = el('div', { class: 'kit-stack' });
  const save = async (isOn) => {
    await change('/api/preferences', { paused: !isOn }).catch((error) => notify(error.message));
    draw();
  };
  const draw = () => {
    const { paused } = preferences();
    const detail = paused ? 'En pause : rien ne passe tant que tu ne lances rien.' : '';
    const active = list([checkRow('Passages automatiques', !paused, save, detail)]);
    const read = card('Synchronisation', [active, new SyncPanel().node], {
      halo: 'meteo',
      mark: 'refresh',
    });
    const present = card('Tes routines', mine(), { halo: 'lecture', mark: 'rk-horloge' });
    const others = card('À installer', toInstall(), { halo: 'agenda', mark: 'sparkles' });
    node.replaceChildren(columns([present, others], [read]));
  };
  draw();
  return node;
}
