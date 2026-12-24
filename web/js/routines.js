/** The routines: what the AI writes and what the services are read for, each at the rhythm the person gives it. */

import { change, connectionsOf, post, provider, store } from './api.js';
import {
  actionButton,
  actions,
  button,
  card,
  columns,
  el,
  heading,
  list,
  notify,
  row,
  sentence,
} from './dom.js';
import { checkRow, field } from './form.js';
import { history, Panel, passes } from './passes.js';
import { describe, scheduleForm } from './schedule.js';
import { SyncPanel } from './sync.js';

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

/** The button of a routine: a pass now. The line then says how it went. */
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
  constructor() {
    super();
    this.show('list');
  }

  list() {
    const isAlone = !connectionsOf('ai').length;
    const rows = store.state.routines.map((item) =>
      row({
        picture: 'rk-horloge',
        title: item.name,
        texts: [describe(item.schedule), isAlone ? 'Attend une IA.' : passes(item)],
        failure: item.error && sentence(item.error),
        trailing: !isAlone && runButton(item, () => this.show('list')),
        onOpen: () => this.show('form', item),
      }),
    );
    return [
      isAlone && el('p', { class: 'note' }, 'Branche une IA dans Services pour les lancer.'),
      writerField(),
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

/** The screen of the routines: the reading of the services first, then what the AI writes. */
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
    const written = card('Routines de l’IA', new RoutinesPanel().node, {
      halo: 'lecture',
      mark: 'sparkles',
    });
    node.replaceChildren(columns([read], [written]));
  };
  draw();
  return node;
}
