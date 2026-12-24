/** The routines: what the AI writes and what the services are read for, each at the rhythm the person gives it. */

import { change, connectionsOf, post, provider, store } from './api.js';
import { actionButton, button, el, notify, sentence } from './dom.js';
import { checkRow } from './form.js';
import { capital, dayOf, hour, moment, today, typeset } from './format.js';
import { describe, scheduleForm } from './schedule.js';

const STATES = { done: 'Fait', nothing: 'Rien à signaler', failed: 'Échec' };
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

const near = (text) => (dayOf(text) === today() ? hour(text) : moment(text));

/** When an item last passed and when it will again. */
export function passes(item) {
  if (item.running) return 'En cours…';
  const [last] = item.runs;
  const isNow = item.next && Date.parse(item.next) <= Date.now();
  const coming = isNow ? 'dans un instant' : item.next && near(item.next);
  return [
    last && `Dernier\u00a0: ${near(last.at)}.`,
    coming && !preferences().paused && `Prochain\u00a0: ${coming}.`,
  ]
    .filter(Boolean)
    .join(' ');
}

function history(runs) {
  if (!runs.length) return null;
  const rows = runs.map((run) =>
    el(
      'li',
      { class: 'row' },
      el(
        'div',
        {},
        el('span', {}, capital(moment(run.at))),
        el(
          'small',
          { class: run.state === 'failed' ? 'failed' : '' },
          run.detail ? `${STATES[run.state]}\u00a0: ${typeset(run.detail)}` : STATES[run.state],
        ),
      ),
      el('time', {}, `${Math.max(1, Math.round(run.seconds))}\u00a0s`),
    ),
  );
  return el(
    'details',
    {},
    el('summary', {}, 'Derniers passages'),
    el('ul', { class: 'rows' }, rows),
  );
}

/** One line of a list: what it is, its rhythm, its passes, and the way to run or change it. */
function passRow(item, title, redraw, edit) {
  const run = actionButton(
    'Lancer',
    async () => {
      try {
        await change('/api/run', { id: item.id });
      } finally {
        redraw();
      }
    },
    { busy: 'En cours…' },
  );
  return el(
    'li',
    { class: 'row routine' },
    el(
      'div',
      {},
      el('strong', {}, title),
      el('span', {}, describe(item.schedule)),
      el('small', {}, passes(item)),
      item.error && el('small', { class: 'failed' }, sentence(item.error)),
    ),
    el('span', { class: 'actions' }, run.control, button('Modifier', edit)),
  );
}

/** A panel that shows either its list or one form. */
class Panel {
  constructor() {
    this.node = el('div', { class: 'panel' });
    this.show('list');
  }

  show(view, detail) {
    this.node.replaceChildren(...this[view](detail).filter(Boolean));
    if (view !== 'list') this.node.scrollIntoView({ block: 'nearest' });
  }

  back(text) {
    if (text) notify(text);
    this.show('list');
  }
}

/** The rhythm at which each connected service is read. */
export class ServicesPanel extends Panel {
  list() {
    const read = store.state.capabilities.filter((item) => item.data);
    const rows = read.flatMap(({ id, label }) =>
      connectionsOf(id).map((item) =>
        passRow(
          item,
          `${label}, ${item.name}`,
          () => this.show('list'),
          () => this.show('form', item),
        ),
      ),
    );
    return [
      rows.length ? el('ul', { class: 'rows' }, rows) : el('p', {}, 'Aucun service branché.'),
    ];
  }

  form(item) {
    const schedule = structuredClone(item.schedule);
    const save = actionButton(
      'Enregistrer',
      async () => {
        await change('/api/schedule', { id: item.id, schedule });
        this.back('Enregistré.');
      },
      { kind: 'main' },
    );
    const back = button('Retour', () => this.back());
    return [
      el('h3', {}, item.name),
      scheduleForm(schedule),
      el('div', { class: 'actions' }, save.control, back),
      save.message,
      history(item.runs),
    ];
  }
}

const field = (id, label, ...content) =>
  el('div', { class: 'field' }, el('label', { for: id }, label), content);

function group(label, rows, help = '') {
  return el(
    'div',
    { class: 'field', role: 'group', 'aria-label': label },
    el('b', {}, label),
    el('div', { class: 'checks' }, rows),
    help && el('p', { class: 'help' }, typeset(help)),
  );
}

/** Adds or removes a value of one of the draft's lists. */
function ticker(draft, key, value, after = () => {}) {
  return (event) => {
    const others = draft[key].filter((item) => item !== value);
    draft[key] = event.target.checked ? [...others, value] : others;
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
      checkRow(item.label, isWhole, tick, typeset(readingDetail(services))),
      ...each.map((service) => {
        const isRead = draft.reads.includes(service.id);
        const row = checkRow(
          `Seulement ${service.name}`,
          isRead,
          ticker(draft, 'reads', service.id, redraw),
        );
        row.classList.add('nested');
        return row;
      }),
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

function outputField(draft) {
  const set = (key) => (event) => {
    draft[key] = event.target.checked;
  };
  const services = connectionsOf('notify');
  return group(
    'Le résultat',
    [
      checkRow('Sur l’accueil', draft.home, set('home')),
      ...services.map((item) =>
        checkRow(
          `En notification, ${item.name}`,
          draft.notify.includes(item.id),
          ticker(draft, 'notify', item.id),
        ),
      ),
      checkRow('Se taire s’il n’y a rien à signaler', draft.quiet, set('quiet')),
      checkRow('Relire les services juste avant', draft.fresh, set('fresh')),
    ],
    !services.length && 'Pour le recevoir sur ton téléphone, branche un service de notification.',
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

/** The routines the AI writes. */
export class RoutinesPanel extends Panel {
  list() {
    const rows = store.state.routines.map((item) =>
      passRow(
        item,
        item.name,
        () => this.show('list'),
        () => this.show('form', item),
      ),
    );
    const isAlone = !connectionsOf('ai').length;
    return [
      isAlone && el('p', { class: 'failed' }, 'Branche une IA dans Services pour les lancer.'),
      rows.length > 0 && el('ul', { class: 'rows' }, rows),
      el(
        'div',
        { class: 'actions' },
        button('Ajouter une routine', () => this.show('choose')),
      ),
    ];
  }

  choose() {
    const choice = (template) =>
      el(
        'li',
        {},
        el(
          'button',
          {
            type: 'button',
            class: 'choice',
            onclick: () => this.show('form', { ...template, id: '', runs: [] }),
          },
          el('strong', {}, template.name || 'Une routine à toi'),
          el('span', {}, typeset(template.summary)),
          template.name && el('small', {}, describe(template.schedule)),
        ),
      );
    return [
      el('ul', { class: 'choices' }, store.state.templates.map(choice)),
      el(
        'div',
        { class: 'actions' },
        button('Retour', () => this.back()),
      ),
    ];
  }

  form(item) {
    const draft = structuredClone(item);
    draft.home = !preferences().home_hidden.includes(item.id);
    const reads = el('div', { class: 'fields' });
    const drawReads = () =>
      reads.replaceChildren(...[readsField(draft, drawReads), agendaField(draft)].filter(Boolean));
    drawReads();
    return [
      el('h3', {}, item.id ? item.name : 'Nouvelle routine'),
      el(
        'div',
        { class: 'fields' },
        textFields(draft),
        reads,
        aiField(draft),
        scheduleForm(draft.schedule, ['at', 'every', 'new']),
        outputField(draft),
      ),
      this.formActions(draft),
      history(item.runs),
    ];
  }

  formActions(draft) {
    const payload = () => Object.fromEntries(SAVED.map((key) => [key, draft[key]]));
    const answer = el('p', { class: 'summary answer', role: 'status' });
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
        this.back('Enregistré.');
      },
      { kind: 'main' },
    );
    const remove =
      draft.id &&
      actionButton('Supprimer', async () => {
        if (!window.confirm(`Supprimer « ${draft.name} » et ses textes ?`)) return;
        await change('/api/routines/delete', { id: draft.id });
        this.back('Supprimé.');
      });
    const back = button('Retour', () => this.back());
    const controls = [save.control, attempt.control, remove?.control, back];
    return el(
      'div',
      { class: 'stack' },
      el('div', { class: 'actions' }, controls),
      save.message,
      attempt.message,
      remove?.message,
      answer,
    );
  }
}
