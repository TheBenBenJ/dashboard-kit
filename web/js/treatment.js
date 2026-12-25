/** The medicines, written in the page: the sheet of each one, and the form that adds or changes it. */

import { change } from './api.js';
import { actionButton, actions, button, el, list, notify } from './dom.js';
import { field } from './form.js';
import { typeset } from './format.js';
import { sheetPicture } from './looks.js';
import { listsOf, sourceOf } from './papers.js';
import { ui } from './ui.js';

const CAPABILITY = 'treatment';
const ADDRESS = '/treatments';
const FIRST_ADDRESS = '/api/records/change'; // makes the list when there is none yet
const HALO = 'traitement';
const UNITS = [
  'comprimé',
  'gélule',
  'sachet',
  'goutte',
  'dose',
  'bouffée',
  'ampoule',
  'injection',
  'patch',
  'application',
];
const COUNT_HELP = 'Compte ce qui reste après la prise d’aujourd’hui.';
const AS_NEEDED = '';
const RHYTHMS = [
  { value: '1', label: 'par jour' },
  { value: '7', label: 'par semaine' },
  { value: '30', label: 'par mois' },
  { value: AS_NEEDED, label: 'au besoin' },
];

const id = (key) => `medicine-${key}`;
const shown = (number) => (number ?? '').toString().replace('.', ',');

const text = (key, value, properties = {}) =>
  el('input', { id: id(key), value: value ?? '', autocomplete: 'off', ...properties });

/** A quantity: the comma of a French keyboard is accepted, which a number field refuses in some browsers. */
const quantity = (key, value) => text(key, shown(value), { inputmode: 'decimal' });

function select(key, options, value) {
  const choices = options.map((option) => el('option', { value: option.value }, option.label));
  const node = el('select', { id: id(key) }, choices);
  node.value = value;
  return node;
}

/** The gestures of a sheet: each one is sent, then the sheet closes and says what was done. */
const gesture = (label, close, { body, done, kind, address = ADDRESS }) =>
  actionButton(
    label,
    async () => {
      await change(address, body());
      close();
      notify(done);
    },
    { kind, busy: 'Enregistrement…' },
  );

const openSheet = (title, subtitle, fill) =>
  ui().rkOpenSheetModal({
    title,
    subtitle,
    picture: sheetPicture(CAPABILITY),
    halo: HALO,
    fill: (area, close) => {
      const content = el('div', { class: 'kit-stack' });
      area.append(content);
      fill(content, close);
    },
  });

/** What is known of a medicine, and how much of it is left. */
export function openMedicine(med) {
  openSheet(med.nom, 'Traitement', (area, close) => {
    const left = quantity('left', med.saisie.left);
    const count = gesture('Enregistrer', close, {
      body: () => ({ action: 'count', id: med.id, left: left.value }),
      done: 'Enregistré.',
      kind: 'main',
    });
    const box = gesture(`Ajouter une boîte (${med.boite})`, close, {
      body: () => ({ action: 'box', id: med.id }),
      done: 'Boîte ajoutée.',
    });
    const source = sourceOf(CAPABILITY, med.saisie.paper);
    ui().rkSheetRows(area, med.lignes);
    area.append(
      ...(source ? [list([source])] : []),
      field(id('left'), `Il t’en reste (${med.unite}s)`, left, { help: COUNT_HELP }),
      actions(
        count.control,
        med.boite && box.control,
        button('Modifier', () => editMedicine(med)),
      ),
      count.message,
      box.message,
    );
  });
}

/** The unit of a medicine written elsewhere may be one the form does not offer. */
const unitOptions = (unit) =>
  [...new Set([unit, ...UNITS].filter(Boolean))].map((value) => ({ value, label: value }));

/** The controls of the form, by the key the server expects. */
function controlsFor(known) {
  const until = (key) => text(key, known[key], { type: 'date' });
  const rhythm = known.amount ? String(known.period) : AS_NEEDED;
  return {
    name: text('name', known.name),
    usage: text('usage', known.usage, { placeholder: 'Le matin, avec un verre d’eau' }),
    unit: select('unit', unitOptions(known.unit), known.unit || UNITS[0]),
    amount: quantity('amount', known.amount),
    period: select('period', RHYTHMS, rhythm),
    left: quantity('left', known.left),
    box: quantity('box', known.box),
    prescriber: text('prescriber', known.prescriber, { placeholder: 'Dr Martin' }),
    until: until('until'),
    stops: until('stops'),
  };
}

const written = (controls) => ({
  ...Object.fromEntries(Object.entries(controls).map(([key, control]) => [key, control.value])),
  period: Number(controls.period.value) || null,
});

/** « Tu en prends »: a quantity and its rhythm, or as needed, which has no quantity. */
function rhythmField({ amount, period }) {
  period.setAttribute('aria-label', 'Rythme');
  const follow = () => {
    amount.hidden = period.value === AS_NEEDED;
  };
  period.addEventListener('change', follow);
  follow();
  return field(id('amount'), 'Tu en prends', el('div', { class: 'kit-inline' }, amount, period));
}

function fieldsOf(controls) {
  const optional = (key, label, help = '') =>
    field(id(key), label, controls[key], { isOptional: true, help });
  return el(
    'div',
    { class: 'kit-fields' },
    field(id('name'), 'Nom du médicament', controls.name),
    field(id('unit'), 'Forme', controls.unit),
    rhythmField(controls),
    optional('left', 'Il t’en reste', COUNT_HELP),
    optional('box', 'Une boîte en contient'),
    optional('usage', 'Comment le prendre'),
    optional('prescriber', 'Médecin'),
    optional('until', 'Ordonnance valable jusqu’au'),
    optional('stops', 'Fin du traitement', 'Vide si tu le prends sans date de fin.'),
  );
}

/** Adds a medicine, or changes one. */
export function editMedicine(med = null) {
  const known = med?.saisie ?? { amount: 1, period: 1 };
  openSheet(med ? med.nom : 'Ajouter un médicament', 'Traitement', (area, close) => {
    const controls = controlsFor(known);
    const owners = listsOf(CAPABILITY).map((item) => ({ value: item.id, label: item.name }));
    const owner = select('list', owners, owners[0]?.value);
    const save = gesture('Enregistrer', close, {
      address: med ? ADDRESS : FIRST_ADDRESS,
      body: () => ({
        action: 'save',
        capability: CAPABILITY,
        id: med?.id,
        list: owner.value,
        medicine: written(controls),
      }),
      done: med ? 'Enregistré.' : 'Médicament ajouté.',
      kind: 'main',
    });
    const remove = actionButton('Supprimer', async () => {
      if (!window.confirm(typeset(`Supprimer « ${med.nom} » de ta liste ?`))) return;
      await change(ADDRESS, { action: 'remove', id: med.id });
      close();
      notify('Supprimé.');
    });
    area.append(
      fieldsOf(controls),
      ...(!med && owners.length > 1 ? [field(id('list'), 'Dans la liste', owner)] : []),
      actions(save.control, med && remove.control),
      save.message,
      remove.message,
    );
  });
}
