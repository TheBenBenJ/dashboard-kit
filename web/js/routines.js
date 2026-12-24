/** The routines: what the AI writes and what the services are read for, each at the rhythm the person gives it. */

import { change, connectionsOf, post, provider, store } from './api.js';
import {
  actionButton,
  actions,
  button,
  card,
  columns,
  el,
  folded,
  heading,
  list,
  notify,
  row,
  sentence,
} from './dom.js';
import { checkRow, field } from './form.js';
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
  const rows = runs.map((run) => {
    const isFailed = run.state === 'failed';
    return row({
      title: capital(moment(run.at)),
      texts: [isFailed ? '' : STATES[run.state]],
      failure: isFailed ? typeset([STATES.failed, run.detail].filter(Boolean).join(' : ')) : '',
      trailing: el('small', {}, `${Math.max(1, Math.round(run.seconds))}\u00a0s`),
    });
  });
  return folded('Derniers passages', list(rows));
}

/** One line of a list: what it is, its rhythm, its passes; a touch opens it, « Lancer » makes a pass now. */
function passRow(item, title, redraw, edit) {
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
  return row({
    picture: 'rk-horloge',
    title,
    texts: [describe(item.schedule), passes(item)],
    failure: item.error && sentence(item.error),
    trailing: run.control,
    onOpen: edit,
  });
}

/** A panel that shows either its list or one form. */
class Panel {
  constructor() {
    this.node = el('div', { class: 'kit-stack' });
    this.show('list');
  }

  show(view, detail) {
    this.node.toggleAttribute('data-open', view !== 'list');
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
    return [rows.length ? list(rows) : el('p', { class: 'note' }, 'Aucun service branché.')];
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
      heading(item.name),
      scheduleForm(schedule),
      actions(save.control, back),
      save.message,
      history(item.runs),
    ];
  }
}

/** Lines with a switch under one name. */
const group = (label, rows, help = '') =>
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

function outputField(draft) {
  const set = (key) => (isOn) => {
    draft[key] = isOn;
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
      isAlone && el('p', { class: 'note' }, 'Branche une IA dans Services pour les lancer.'),
      rows.length > 0 && list(rows),
      actions(button('Ajouter une routine', () => this.show('choose'))),
    ];
  }

  choose() {
    const choice = (template) =>
      row({
        picture: 'sparkles',
        title: template.name || 'Une routine à toi',
        texts: [template.summary, template.name && describe(template.schedule)],
        onOpen: () => this.show('form', { ...template, id: '', runs: [] }),
      });
    return [list(store.state.templates.map(choice)), actions(button('Retour', () => this.back()))];
  }

  form(item) {
    const draft = structuredClone(item);
    draft.home = !preferences().home_hidden.includes(item.id);
    const reads = el('div', { class: 'kit-fields' });
    const drawReads = () =>
      reads.replaceChildren(...[readsField(draft, drawReads), agendaField(draft)].filter(Boolean));
    drawReads();
    return [
      heading(item.id ? item.name : 'Nouvelle routine'),
      el(
        'div',
        { class: 'kit-fields' },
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
      { class: 'kit-stack' },
      actions(controls),
      save.message,
      attempt.message,
      remove?.message,
      answer,
    );
  }
}

/** The screen of the routines: whether they pass, those the AI writes, and the reading of the services. */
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
    const written = card('Écrites par l’IA', new RoutinesPanel().node, {
      halo: 'lecture',
      mark: 'sparkles',
    });
    const read = card('Lecture des services', new ServicesPanel().node, {
      halo: 'meteo',
      mark: 'refresh',
    });
    const rhythm = card('Rythme', active, { halo: 'rappels', mark: 'rk-horloge' });
    node.replaceChildren(columns([rhythm, written], [read]));
  };
  draw();
  return node;
}
