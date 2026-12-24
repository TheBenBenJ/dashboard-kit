/** The guide and the form of a provider, drawn from its manifest: no provider has a screen of its own. */

import { connectionsOf, store } from './api.js';
import { button, el, icon, notify } from './dom.js';
import { typeset } from './format.js';

const CHECK = 'M9.5 17.6 4 12.1l1.9-1.9 3.6 3.6 8.6-8.6L20 7.1z';

/** Whether a field or a step applies to the values chosen (same rule as `is_visible` on the server). */
export function isVisible(when, values) {
  const known = { ...values, $install: store.state.install };
  return Object.entries(when).every(([key, accepted]) =>
    accepted.includes(String(known[key] ?? '')),
  );
}

const localised = (value) =>
  typeof value === 'string' ? value.replace('{local}', store.state.localHost) : value;

/** A mailbox already connected is the most likely one to read. */
const defaultOf = (field) =>
  field.type === 'connection'
    ? (connectionsOf(field.capability)[0]?.id ?? '')
    : structuredClone(field.default);

/** The values a form starts with: the saved ones, else the defaults. Secrets are never sent back. */
export function startingValues(provider, connection) {
  return Object.fromEntries(
    provider.fields.map((field) => [
      field.key,
      localised(connection?.settings[field.key] ?? defaultOf(field)),
    ]),
  );
}

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    notify('Copié.');
  } catch {
    notify('La copie est bloquée ici : sélectionne le texte.'); // plain HTTP from another device
  }
}

/** The address an application has to be given, known only once the dashboard is installed. */
const toCopy = (item) => item.copy.replace('{callback}', store.state.callback);

function step(item) {
  return el(
    'li',
    {},
    el('span', {}, typeset(item.text)),
    item.copy &&
      el(
        'div',
        { class: 'command' },
        el('code', {}, toCopy(item)),
        button('Copier', () => copy(toCopy(item))),
      ),
    item.link &&
      el(
        'a',
        { class: 'button plain', href: item.link, target: '_blank', rel: 'noopener noreferrer' },
        typeset(item.linkLabel || 'Ouvrir la page'),
      ),
  );
}

/** What to do outside the dashboard, step by step, for the values chosen. */
export function guideView(provider, values) {
  const { guide } = provider;
  const facts = [
    ['Durée', guide.duration],
    ['Coût', guide.cost],
    ['Il te faut', guide.needs],
  ].filter(([, text]) => text);
  return el(
    'section',
    { class: 'guide' },
    el(
      'dl',
      { class: 'facts' },
      facts.map(([label, text]) => el('div', {}, el('dt', {}, label), el('dd', {}, typeset(text)))),
    ),
    el('ol', { class: 'steps' }, guide.steps.filter((s) => isVisible(s.when, values)).map(step)),
    guide.limits.length > 0 &&
      el(
        'details',
        {},
        el('summary', {}, 'À savoir'),
        el(
          'ul',
          {},
          guide.limits.map((limit) => el('li', {}, typeset(limit))),
        ),
      ),
  );
}

/** Bank exports are often in the old Windows encoding: UTF-8 first, else that one. */
async function readFile(file) {
  const bytes = await file.arrayBuffer();
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes);
  } catch {
    return new TextDecoder('windows-1252').decode(bytes);
  }
}

function choices(field, context) {
  const boxes = field.options.map((option) => {
    const checked = context.values[field.key].includes(option.value);
    const onchange = (event) => {
      const others = context.values[field.key].filter((value) => value !== option.value);
      context.values[field.key] = event.target.checked ? [...others, option.value] : others;
    };
    return checkRow(option.label, checked, onchange);
  });
  return el('div', { class: 'checks', role: 'group', 'aria-label': field.label }, boxes);
}

/** A line to tick, with a drawn box; without `onchange` it only says why it cannot be ticked. */
export function checkRow(label, checked, onchange, detail = '') {
  return el(
    'label',
    { class: 'check' },
    el('input', { type: 'checkbox', checked, onchange, disabled: !onchange }),
    el('span', { class: 'box' }, icon(CHECK)),
    el('span', {}, label, detail && el('small', {}, detail)),
  );
}

function selection(field, context, id) {
  const options =
    field.type === 'connection'
      ? [
          { value: '', label: 'Une autre boîte' },
          ...connectionsOf(field.capability).map((c) => ({ value: c.id, label: c.name })),
        ]
      : field.options;
  const onchange = (event) => {
    context.values[field.key] = event.target.value;
    const chosen = options.find((option) => option.value === event.target.value);
    for (const [key, value] of Object.entries(chosen?.fill || {}))
      context.values[key] = localised(value);
    context.redraw(id);
  };
  const select = el(
    'select',
    { id, onchange },
    options.map((option) => el('option', { value: option.value }, option.label)),
  );
  select.value = context.values[field.key];
  return select;
}

function fileInput(field, context, id) {
  const onchange = async (event) => {
    const [file] = event.target.files;
    if (file) context.values[field.key] = await readFile(file);
  };
  return el('input', { id, type: 'file', accept: '.csv,.txt,text/csv', onchange });
}

const INPUT_TYPES = { secret: 'password', number: 'number', url: 'url' };

function textInput(field, context, id) {
  const saved = context.connection?.secretsSet.includes(field.key);
  const shared = {
    id,
    value: context.values[field.key] ?? '',
    placeholder: saved ? 'Déjà enregistré' : field.placeholder,
    autocomplete: field.type === 'secret' ? 'new-password' : 'off',
    spellcheck: 'false',
    oninput: (event) => {
      context.values[field.key] = event.target.value;
    },
  };
  if (field.type === 'textarea') return el('textarea', { ...shared, rows: 3 });
  const input = el('input', { ...shared, type: INPUT_TYPES[field.type] || 'text' });
  return field.type === 'secret' ? revealed(input) : input;
}

/** A secret being typed can be read again: a key is long, and pasted wrong without a sign. */
function revealed(input) {
  const toggle = button('Afficher', () => {
    const isHidden = input.type === 'password';
    input.type = isHidden ? 'text' : 'password';
    toggle.textContent = isHidden ? 'Masquer' : 'Afficher';
  });
  return el('div', { class: 'inline' }, input, toggle);
}

function control(field, context, id) {
  if (field.type === 'checks') return choices(field, context);
  if (field.type === 'select' || field.type === 'connection') return selection(field, context, id);
  return field.type === 'file' ? fileInput(field, context, id) : textInput(field, context, id);
}

/** What to know about the choice made, before testing it. */
function cautionOf(field, values) {
  const chosen = field.options.find((option) => option.value === values[field.key]);
  return chosen?.caution && el('p', { class: 'help' }, typeset(chosen.caution));
}

/** The visible fields. `context` holds the values, the connection being edited and `redraw`. */
export function fieldsView(provider, context) {
  return el(
    'div',
    { class: 'fields' },
    provider.fields
      .filter((field) => isVisible(field.when, context.values))
      .map((field) => {
        const id = `field-${provider.id}-${field.key}`;
        return el(
          'div',
          { class: 'field' },
          el(
            'label',
            { for: id },
            typeset(field.label),
            !field.required && el('small', {}, 'facultatif'),
          ),
          control(field, context, id),
          field.type === 'file' &&
            context.connection?.secretsSet.includes(field.key) &&
            el('p', { class: 'help' }, 'Vide : le fichier déjà importé reste en place.'),
          field.help && el('p', { class: 'help' }, typeset(field.help)),
          cautionOf(field, context.values),
        );
      }),
  );
}
