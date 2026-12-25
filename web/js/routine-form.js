/** The form of a routine the AI writes: what it reads, what it is asked, when, and where its answer goes. */

import { change, connectionsOf, post, provider, store } from './api.js';
import { actionButton, actions, el, list, notify } from './dom.js';
import { checkRow, field } from './form.js';
import { sheetPicture } from './looks.js';
import { history } from './passes.js';
import { scheduleForm } from './schedule.js';
import { ui } from './ui.js';

const SAVED = [
  'id',
  'name',
  'instruction',
  'reads',
  'schedule',
  'ai',
  'notify',
  'agenda_days',
  'fresh',
  'quiet',
  'home',
];

const preferences = () => store.state.preferences;

/** Lines with a switch under one name. */
export const group = (label, rows, help = '') =>
  field(null, label, el('div', { role: 'group', 'aria-label': label }, list(rows)), { help });

/** Adds or removes a value of one of the draft's lists. */
function ticker(draft, key, value, after = () => {}) {
  return (isOn) => {
    const others = draft[key].filter((item) => item !== value);
    draft[key] = isOn ? [...others, value] : others;
    after();
  };
}

/** Whether the terms of a service let an AI read its data. */
const isReadable = (connection) => !provider(connection.provider)?.forbids.includes('ai');

/** What to know about a capability before ticking it: nothing plugged in, or services closed to an AI. */
function readingDetail(services) {
  if (!services.length) return 'pas encore branché';
  const closed = services.filter((item) => !isReadable(item)).map((item) => item.name);
  return closed.length ? `sauf ${closed.join(', ')} : l’IA n’a pas le droit de le lire` : '';
}

/** What the routine reads: a whole capability, or only one of its services when there are several. */
function readsField(draft, redraw) {
  const known = store.state.capabilities.filter((item) => item.data);
  const isTouched = (item) =>
    [item.id, ...connectionsOf(item.id).map((c) => c.id)].some((id) => draft.reads.includes(id));
  const rows = known.flatMap((item) => {
    const services = connectionsOf(item.id);
    const readable = services.filter(isReadable);
    const isWhole = draft.reads.includes(item.id);
    const isClosed = services.length > 0 && !readable.length && !isWhole;
    const each = services.length > 1 && !isWhole ? readable : [];
    const tick = isClosed ? null : ticker(draft, 'reads', item.id, redraw);
    return [
      checkRow(item.label, isWhole, tick, readingDetail(services)),
      ...each.map((service) =>
        checkRow(
          `Seulement ${service.name}`,
          draft.reads.includes(service.id),
          ticker(draft, 'reads', service.id, redraw),
        ),
      ),
    ];
  });
  const shares = known.some((item) => item.private && isTouched(item));
  return group('Ce qu’elle lit', rows, shares && 'Mails et comptes sont envoyés à l’IA choisie.');
}

function agendaField(draft) {
  const calendars = ['calendar', ...connectionsOf('calendar').map((item) => item.id)];
  if (!calendars.some((id) => draft.reads.includes(id))) return null;
  const input = el('input', {
    id: 'routine-days',
    type: 'number',
    min: 1,
    max: 30,
    value: draft.agenda_days,
    oninput: (event) => {
      draft.agenda_days = Math.round(Number(event.target.value));
    },
  });
  return field('routine-days', 'Jours d’agenda lus, aujourd’hui compris', input);
}

/** The choice of an AI, when there is one to make. */
function aiField(draft) {
  const plugged = connectionsOf('ai');
  const isGone = draft.ai && !plugged.some((item) => item.id === draft.ai);
  if (plugged.length < 2 && !isGone) return null;
  const select = el(
    'select',
    {
      id: 'routine-ai',
      onchange: (event) => {
        draft.ai = event.target.value;
      },
    },
    el('option', { value: '' }, `Par défaut${plugged.length ? ` (${plugged[0].name})` : ''}`),
    isGone && el('option', { value: draft.ai }, 'Celle d’avant, débranchée'),
    plugged.map((item) => el('option', { value: item.id }, item.name)),
  );
  select.value = draft.ai;
  return field('routine-ai', 'IA', select);
}

/** The services that can carry a message, each with its switch. */
export const notifyRows = (draft) =>
  connectionsOf('notify').map((item) =>
    checkRow(
      `En notification, ${item.name}`,
      draft.notify.includes(item.id),
      ticker(draft, 'notify', item.id),
    ),
  );

export const NOBODY_TOLD =
  'Pour le recevoir sur ton téléphone, branche un service de notification.';

function outputField(draft) {
  const set = (key) => (isOn) => {
    draft[key] = isOn;
  };
  const told = notifyRows(draft);
  return group(
    'Le résultat',
    [
      checkRow('Sur l’accueil', draft.home, set('home')),
      ...told,
      checkRow('Se taire s’il n’y a rien à signaler', draft.quiet, set('quiet')),
      checkRow('Relire les services juste avant', draft.fresh, set('fresh')),
    ],
    !told.length && NOBODY_TOLD,
  );
}

function textFields(draft) {
  const keep = (key) => (event) => {
    draft[key] = event.target.value;
  };
  return [
    field(
      'routine-name',
      'Nom',
      el('input', {
        id: 'routine-name',
        value: draft.name,
        autocomplete: 'off',
        oninput: keep('name'),
      }),
    ),
    field(
      'routine-instruction',
      'Consigne',
      el('textarea', {
        id: 'routine-instruction',
        rows: 5,
        value: draft.instruction,
        placeholder: 'Dis à l’IA ce que tu veux lire, et sous quelle forme.',
        oninput: keep('instruction'),
      }),
    ),
  ];
}

/** The whole form, in a sheet: `done` closes it with a word. */
function drawForm(item, done) {
  const draft = structuredClone(item);
  draft.home = !preferences().home_hidden.includes(item.id);
  const reads = el('div', { class: 'kit-fields' });
  const drawReads = () =>
    reads.replaceChildren(...[readsField(draft, drawReads), agendaField(draft)].filter(Boolean));
  drawReads();
  return [
    el(
      'div',
      { class: 'kit-fields' },
      textFields(draft),
      reads,
      aiField(draft),
      scheduleForm(draft.schedule, ['at', 'every', 'new']),
      outputField(draft),
    ),
    formActions(draft, done),
    history(item.runs),
  ];
}

/** Try, save, delete. The answer of a trial is written under the buttons. */
function formActions(draft, done) {
  const payload = () => Object.fromEntries(SAVED.map((key) => [key, draft[key]]));
  const answer = el('p', { class: 'kit-answer', role: 'status' });
  const attempt = actionButton(
    'Essayer',
    async () => {
      answer.textContent = '';
      answer.textContent = (await post('/api/routines/try', payload())).text;
    },
    { busy: 'L’IA écrit…' },
  );
  const save = actionButton(
    'Enregistrer',
    async () => {
      await change('/api/routines/save', payload());
      done('Enregistré.');
    },
    { kind: 'main' },
  );
  const remove =
    draft.id &&
    actionButton('Supprimer', async () => {
      if (!window.confirm(`Supprimer « ${draft.name} » et ses textes ?`)) return;
      await change('/api/routines/delete', { id: draft.id });
      done('Supprimé.');
    });
  const controls = [save.control, attempt.control, remove?.control];
  return el(
    'div',
    { class: 'kit-stack' },
    actions(controls),
    save.message,
    attempt.message,
    remove?.message,
    answer,
  );
}
/** Opens a routine, or a template to start from (which has no id). */
export function openRoutine(item) {
  ui().rkOpenSheetModal({
    title: item.id ? item.name : 'Nouvelle routine',
    picture: sheetPicture('ai'),
    halo: 'lecture',
    fill: (area, dismiss) => {
      const done = (text) => {
        notify(text);
        dismiss();
      };
      area.append(el('div', { class: 'kit-stack' }, drawForm(item, done)));
    },
  });
}
