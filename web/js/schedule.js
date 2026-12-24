/** The rhythm of a routine: the sentence that says it, and the form that changes it. */

import { button, el } from './dom.js';
import { checkRow } from './form.js';
import { capital, clock } from './format.js';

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

const list = (items) => new Intl.ListFormat('fr', { type: 'conjunction' }).format(items);

function interval(minutes) {
  if (minutes === HOUR) return 'toutes les heures';
  if (minutes > DAY && minutes % DAY === 0) return `tous les ${minutes / DAY}\u00a0jours`;
  return minutes % HOUR === 0
    ? `toutes les ${minutes / HOUR}\u00a0h`
    : `toutes les ${minutes}\u00a0min`;
}

const daysText = (days) =>
  NAMED_DAYS[days.join(',')] ?? list(days.map((day) => `le ${DAYS[day - 1]}`));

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
    return capital(`${days || 'chaque jour'} à ${list(schedule.hours.filter(Boolean).map(clock))}`);
  }
  if (!(schedule.minutes > 0)) return 'Choisis une durée';
  const rhythm = interval(schedule.minutes);
  const start = schedule.mode === 'new' ? `quand il y a du nouveau, au plus ${rhythm}` : rhythm;
  return capital([start, days, windowText(schedule)].filter(Boolean).join(', '));
}

const field = (id, label, ...content) =>
  el('div', { class: 'field' }, el('label', { for: id }, label), content);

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
      { class: 'inline' },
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
    rows,
    length < MAX_HOURS && el('div', { class: 'actions' }, button('Ajouter une heure', add)),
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
  return field(id('count'), label, el('div', { class: 'inline' }, count, units));
}

function daysField({ schedule, set }) {
  const toggles = DAYS.map((name, index) => {
    const day = index + 1;
    const toggle = el(
      'button',
      {
        type: 'button',
        class: 'day-toggle',
        'aria-label': name,
        'aria-pressed': String(schedule.days.includes(day)),
        onclick: () => {
          const others = schedule.days.filter((item) => item !== day);
          const isOn = others.length === schedule.days.length;
          set({ days: isOn ? [...others, day].sort() : others });
          toggle.setAttribute('aria-pressed', String(isOn));
        },
      },
      name[0].toUpperCase(),
    );
    return toggle;
  });
  return el(
    'div',
    { class: 'field', role: 'group', 'aria-label': 'Jours' },
    el('b', {}, 'Jours'),
    el('div', { class: 'days' }, toggles),
  );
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
  return el(
    'div',
    { class: 'field' },
    el('label', { for: id('start') }, 'Entre', el('small', {}, 'facultatif')),
    el(
      'div',
      { class: 'inline' },
      input('start', 'Pas avant'),
      el('span', {}, 'et'),
      input('end', 'Pas après'),
    ),
  );
}

function advanced({ schedule, id, set }) {
  const retry = el('input', {
    id: id('retry'),
    type: 'number',
    min: 0,
    value: schedule.retry,
    oninput: (event) => set({ retry: Math.round(Number(event.target.value)) }),
  });
  return el(
    'details',
    {},
    el('summary', {}, 'En cas de problème'),
    field(
      id('retry'),
      'Nouvel essai après un échec, en minutes',
      retry,
      el('p', { class: 'help' }, 'Cinq essais au plus. 0\u00a0: attendre le passage suivant.'),
    ),
    schedule.mode === 'at' &&
      checkRow('Rattraper un passage manqué, machine éteinte', schedule.catch_up, (event) =>
        set({ catch_up: event.target.checked }),
      ),
  );
}

let formsDrawn = 0;

/** The form of a rhythm. It changes `schedule` itself; `modes` are those the routine accepts. */
export function scheduleForm(schedule, modes = ['at', 'every']) {
  formsDrawn += 1; // two forms may be open on the same page: their fields need names of their own
  const prefix = `schedule-${formsDrawn}`;
  const node = el('div', { class: 'fields' });
  const said = el('p', { class: 'said', role: 'status' });
  const form = { schedule, id: (name) => `${prefix}-${name}` };
  form.set = (values) => {
    Object.assign(schedule, values);
    said.textContent = describe(schedule);
  };
  form.redraw = (values = {}, focused = '') => {
    form.set(values);
    const active = checkRow('Passage automatique', schedule.active, (event) =>
      form.redraw({ active: event.target.checked }),
    );
    const isFixed = schedule.mode === 'at';
    const details = schedule.active && [
      modeField(form, modes),
      isFixed ? hoursField(form) : intervalField(form),
      daysField(form),
      !isFixed && windowField(form),
    ];
    const shown = [active, ...(details || []), said, schedule.active && advanced(form)];
    node.replaceChildren(...shown.filter(Boolean));
    if (focused) document.getElementById(focused)?.focus();
  };
  form.redraw();
  return node;
}
