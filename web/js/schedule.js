/** The rhythm of a routine: the sentence that says it, and the form that changes it. */

import { actions, button, el, folded, list } from './dom.js';
import { checkRow, field } from './form.js';
import { capital, clock } from './format.js';
import { ui } from './ui.js';

const HOUR = 60; // in minutes, as everything here
const DAY = 24 * HOUR;
const MAX_HOURS = 12;
const ADDED_HOUR = '12:00';
const DAYS = ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche'];
const NAMED_DAYS = {
  '1,2,3,4,5,6,7': '',
  '1,2,3,4,5': 'du lundi au vendredi',
  '6,7': 'le week-end',
};
const MODES = {
  at: 'À heures fixes',
  every: 'À intervalle régulier',
  new: 'Quand il y a du nouveau',
};
const UNITS = [
  [DAY, 'jours'],
  [HOUR, 'heures'],
  [1, 'minutes'],
];

const enumerated = (items) => new Intl.ListFormat('fr', { type: 'conjunction' }).format(items);

function interval(minutes) {
  if (minutes === HOUR) return 'toutes les heures';
  if (minutes > DAY && minutes % DAY === 0) return `tous les ${minutes / DAY}\u00a0jours`;
  return minutes % HOUR === 0
    ? `toutes les ${minutes / HOUR}\u00a0h`
    : `toutes les ${minutes}\u00a0min`;
}

const daysText = (days) =>
  NAMED_DAYS[days.join(',')] ?? enumerated(days.map((day) => `le ${DAYS[day - 1]}`));

function windowText({ start, end }) {
  if (start && end) return `de ${clock(start)} à ${clock(end)}`;
  if (start) return `à partir de ${clock(start)}`;
  return end ? `jusqu’à ${clock(end)}` : '';
}

/** « Du lundi au vendredi à 7 h 30 et 18 h », « Toutes les 30 min, de 8 h à 20 h ». */
export function describe(schedule) {
  if (!schedule.active) return 'Seulement à la demande';
  if (!schedule.days.length) return 'Choisis au moins un jour';
  const days = daysText(schedule.days);
  if (schedule.mode === 'at') {
    if (!schedule.hours.some(Boolean)) return 'Choisis une heure';
    return capital(
      `${days || 'chaque jour'} à ${enumerated(schedule.hours.filter(Boolean).map(clock))}`,
    );
  }
  if (!(schedule.minutes > 0)) return 'Choisis une durée';
  const rhythm = interval(schedule.minutes);
  const start = schedule.mode === 'new' ? `quand il y a du nouveau, au plus ${rhythm}` : rhythm;
  return capital([start, days, windowText(schedule)].filter(Boolean).join(', '));
}

/** What a choice made at one touch starts from: every day, at any hour. */
const EVERY_DAY = { active: true, days: [1, 2, 3, 4, 5, 6, 7], start: '', end: '' };
export const everyMinutes = (minutes) => ({ ...EVERY_DAY, mode: 'every', minutes });
const ON_DEMAND = 'off';
const COMPOSED = 'composed';
const ADVISED = 'advised';
const FIXED_HOURS = [['07:30'], ['07:30', '18:30']];
/** What is short to say at the end of a line; the line itself then gives the hours. */
const SHORT = {
  [ON_DEMAND]: 'À la demande',
  '07:30': 'Une fois par jour',
  '07:30,18:30': 'Matin et soir',
};
const INTERVALS = [5, 15, 30, HOUR, 3 * HOUR, 6 * HOUR];

/** The usual rhythms, by a name that two equal rhythms share; the one the service advises is among them. */
function usualRhythms(advised) {
  const intervals = [...new Set([...INTERVALS, advised].filter(Boolean))].sort((a, b) => a - b);
  return new Map([
    ...intervals.map((minutes) => [`${minutes}`, everyMinutes(minutes)]),
    ...FIXED_HOURS.map((hours) => [hours.join(), { ...EVERY_DAY, mode: 'at', hours }]),
    [ON_DEMAND, { active: false }],
  ]);
}

/** The name of a rhythm among the usual ones, `COMPOSED` when it is one of a kind. */
function nameOf(schedule, usual) {
  if (!schedule.active) return ON_DEMAND;
  const isPlain = schedule.days.length === DAYS.length && !schedule.start && !schedule.end;
  const name = schedule.mode === 'at' ? schedule.hours.join() : `${schedule.minutes}`;
  return isPlain && usual.has(name) ? name : COMPOSED;
}

/** The sentence of a rhythm that its choice alone does not say. */
export const detailOf = (schedule, advised) =>
  schedule.active &&
  (schedule.mode === 'at' || nameOf(schedule, usualRhythms(advised)) === COMPOSED)
    ? describe(schedule)
    : '';

/**
 * The rhythm at one touch. `onPick` receives what to change in the schedule; `onCompose` opens the whole form, and
 * without it a composed rhythm can only be kept. Without a `schedule`, the choice is made for several services: nothing
 * is chosen yet, and `onPick` receives null for the rhythm each one advises.
 */
export function rhythmSelect({ id, label, schedule, advised, onPick, onCompose }) {
  const usual = usualRhythms(advised);
  const current = schedule ? nameOf(schedule, usual) : '';
  const isOffered = onCompose || current === COMPOSED;
  const others = [...usual.keys()].filter((name) => name !== `${advised}`);
  const choice = (name) => el('option', { value: name }, SHORT[name] ?? describe(usual.get(name)));
  const select = el(
    'select',
    {
      id,
      'aria-label': label,
      onclick: (event) => event.stopPropagation(), // the line around it opens the whole form
      onchange: () => {
        const { value } = select;
        if (value === COMPOSED) onCompose?.();
        else if (value) onPick(value === ADVISED ? null : usual.get(value));
      },
    },
    !schedule && [
      el('option', { value: '' }, 'Choisir…'),
      el('option', { value: ADVISED }, 'Conseillée pour chacun'),
    ],
    advised && el('optgroup', { label: 'Conseillé pour ce service' }, choice(`${advised}`)),
    el('optgroup', { label: advised ? 'Autres' : 'Pour tous' }, others.map(choice)),
    isOffered && el('option', { value: COMPOSED }, 'Personnalisée…'),
  );
  select.value = current;
  return select;
}

function modeField({ schedule, id, redraw }, modes) {
  const onchange = (event) => redraw({ mode: event.target.value }, id('mode'));
  const select = el(
    'select',
    { id: id('mode'), onchange },
    modes.map((mode) => el('option', { value: mode }, MODES[mode])),
  );
  select.value = schedule.mode;
  return field(id('mode'), 'Rythme', select);
}

function hoursField({ schedule, id, set, redraw }) {
  const { length } = schedule.hours;
  const rows = schedule.hours.map((value, index) =>
    el(
      'div',
      { class: 'kit-inline' },
      el('input', {
        id: id(`hour-${index}`),
        type: 'time',
        value,
        required: true,
        'aria-label': `Heure de passage ${index + 1}`,
        onchange: (event) => set({ hours: schedule.hours.with(index, event.target.value) }),
      }),
      length > 1 && button('Retirer', () => redraw({ hours: schedule.hours.toSpliced(index, 1) })),
    ),
  );
  const add = () =>
    redraw({ hours: [...schedule.hours, ADDED_HOUR] }, id(`hour-${schedule.hours.length}`));
  return field(
    id('hour-0'),
    length > 1 ? 'Heures' : 'Heure',
    el(
      'div',
      { class: 'kit-stack' },
      rows,
      length < MAX_HOURS && actions(button('Ajouter une heure', add)),
    ),
  );
}

function intervalField({ schedule, id, set }) {
  let [unit] = UNITS.find(([size]) => schedule.minutes % size === 0);
  const count = el('input', {
    id: id('count'),
    type: 'number',
    min: 1,
    value: schedule.minutes / unit,
    oninput: () => apply(),
  });
  const units = el(
    'select',
    {
      'aria-label': 'Unité',
      onchange: (event) => {
        unit = Number(event.target.value);
        apply();
      },
    },
    UNITS.toReversed().map(([size, name]) => el('option', { value: size }, name)),
  );
  units.value = String(unit);
  const apply = () => set({ minutes: Math.round(Number(count.value) * unit) });
  const label = schedule.mode === 'new' ? 'Au plus un passage toutes les' : 'Toutes les';
  return field(id('count'), label, el('div', { class: 'kit-inline' }, count, units));
}

/** The days as the segments of the page, several of them on at once. */
function daysField({ schedule, set }) {
  const segments = ui().rkMiniSegments(
    DAYS.map((name, index) => ({ value: index + 1, label: name[0].toUpperCase() })),
    null,
    () => {},
    { label: 'Jours', className: 'kit-days' },
  );
  const buttons = [...segments.children];
  const show = () =>
    buttons.forEach((toggle, index) => {
      toggle.setAttribute('aria-pressed', String(schedule.days.includes(index + 1)));
    });
  buttons.forEach((toggle, index) => {
    const day = index + 1;
    toggle.setAttribute('aria-label', DAYS[index]);
    toggle.onclick = () => {
      const others = schedule.days.filter((item) => item !== day);
      set({ days: others.length === schedule.days.length ? [...others, day].sort() : others });
      show();
    };
  });
  show();
  return field(null, 'Jours', segments);
}

function windowField({ schedule, id, set }) {
  const input = (key, label) =>
    el('input', {
      id: id(key),
      type: 'time',
      value: schedule[key],
      'aria-label': label,
      onchange: (event) => set({ [key]: event.target.value }),
    });
  const hours = el(
    'div',
    { class: 'kit-inline' },
    input('start', 'Pas avant'),
    el('span', {}, 'et'),
    input('end', 'Pas après'),
  );
  return field(id('start'), 'Entre', hours, { isOptional: true });
}

function advanced({ schedule, id, set }) {
  const retry = el('input', {
    id: id('retry'),
    type: 'number',
    min: 0,
    value: schedule.retry,
    oninput: (event) => set({ retry: Math.round(Number(event.target.value)) }),
  });
  const caught = checkRow(
    'Rattraper un passage manqué, machine éteinte',
    schedule.catch_up,
    (isOn) => set({ catch_up: isOn }),
  );
  return folded(
    'En cas de problème',
    field(id('retry'), 'Nouvel essai après un échec, en minutes', retry, {
      help: 'Cinq essais au plus. 0 : attendre le passage suivant.',
    }),
    schedule.mode === 'at' && list([caught]),
  );
}

let formsDrawn = 0;

/** The form of a rhythm. It changes `schedule` itself; `modes` are those the routine accepts. */
export function scheduleForm(schedule, modes = ['at', 'every']) {
  formsDrawn += 1; // two forms may be open on the same page: their fields need names of their own
  const prefix = `schedule-${formsDrawn}`;
  const node = el('div', { class: 'kit-fields' });
  const said = el('p', { class: 'note', role: 'status' });
  const form = { schedule, id: (name) => `${prefix}-${name}` };
  form.set = (values) => {
    Object.assign(schedule, values);
    said.textContent = describe(schedule);
  };
  form.redraw = (values = {}, focused = '') => {
    form.set(values);
    const active = checkRow('Passage automatique', schedule.active, (isOn) =>
      form.redraw({ active: isOn }),
    );
    const isFixed = schedule.mode === 'at';
    const details = schedule.active && [
      modeField(form, modes),
      isFixed ? hoursField(form) : intervalField(form),
      daysField(form),
      !isFixed && windowField(form),
    ];
    const shown = [list([active]), ...(details || []), said, schedule.active && advanced(form)];
    node.replaceChildren(...shown.filter(Boolean));
    if (focused) document.getElementById(focused)?.focus();
  };
  form.redraw();
  return node;
}
