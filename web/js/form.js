/** The guide and the form of a provider, drawn from its manifest: no provider has a screen of its own. */

import { connectionsOf, store } from './api.js';
import { actions, button, el, folded, list, notify, row } from './dom.js';
import { typeset } from './format.js';
import { ui } from './ui.js';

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

/**
 * Copy what a node shows. Browsers offer the clipboard to HTTPS and to `localhost` only:
 * elsewhere, the selection is copied.
 */
async function copy(node) {
  try {
    await navigator.clipboard.writeText(node.textContent);
  } catch {
    window.getSelection().selectAllChildren(node);
    if (!document.execCommand('copy')) {
      notify('Le navigateur bloque la copie : le texte est sélectionné, copie-le au clavier.');
      return;
    }
  }
  notify('Copié.');
}

/** Whether an address only means the machine it is opened on. */
const isLocal = (address) => ['localhost', '127.0.0.1'].includes(new URL(address).hostname);

/** The address a phone sends to: this page's, unless it only means this machine. */
function inboxAddress() {
  const { origin } = window.location;
  return (isLocal(origin) ? store.state.address : `${origin}/`) + store.state.inbox;
}

const OUT_OF_REACH =
  'Cette adresse n’ouvre que sur cette machine : ton téléphone ne la joindra pas. Relance ' +
  '« ./install.sh --lan --name » suivi du nom ou de l’adresse IP de cette machine.';

/** What to change before a phone can send here; nothing once the dashboard is open to other devices. */
const reachable = (item) =>
  item.copy?.includes('{inbox}') &&
  isLocal(inboxAddress()) &&
  el('p', { class: 'kit-warning' }, typeset(OUT_OF_REACH));

/** The address another program has to be given, known only once the dashboard is installed. */
const toCopy = ({ copy: text }) =>
  text.replace('{callback}', store.state.callback).replace('{inbox}', inboxAddress());

/** A command or an address to paste elsewhere. */
function copied(text) {
  const shown = el('code', {}, text);
  return el(
    'div',
    { class: 'kit-command' },
    shown,
    button('Copier', () => copy(shown)),
  );
}

/** The page a step sends to. */
const linked = (item) =>
  actions(
    ui().rkButton(typeset(item.linkLabel || 'Ouvrir la page'), {
      href: item.link,
      target: '_blank',
    }),
  );

const step = (item) =>
  el(
    'li',
    {},
    el('p', {}, typeset(item.text)),
    item.copy && copied(toCopy(item)),
    reachable(item),
    item.link && linked(item),
  );

/** What to do outside the dashboard, step by step, for the values chosen. */
export function guideView(provider, values) {
  const { guide } = provider;
  const facts = [
    ['Durée', guide.duration],
    ['Coût', guide.cost],
    ['Il te faut', guide.needs],
  ].filter(([, text]) => text);
  const steps = guide.steps.filter((item) => isVisible(item.when, values));
  const fact = ([label, text]) => el('div', {}, el('dt', {}, label), el('dd', {}, typeset(text)));
  return el(
    'section',
    { class: 'kit-stack' },
    el('dl', { class: 'kit-facts' }, facts.map(fact)),
    el('ol', { class: 'kit-steps' }, steps.map(step)),
    guide.limits.length > 0 &&
      folded(
        'À savoir',
        el(
          'ul',
          { class: 'kit-limits' },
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

/** Above this number, a list of choices opens on demand and says what is chosen. */
const CHOICES_IN_SIGHT = 5;

const chosenNames = (field, values) => {
  const chosen = field.options.filter((option) => values.includes(option.value));
  return chosen.map((option) => option.label).join(', ') || 'Aucun choix';
};

function choices(field, context) {
  const summary = el('summary', {}, chosenNames(field, context.values[field.key]));
  const rows = field.options.map((option) => {
    const isChosen = context.values[field.key].includes(option.value);
    return checkRow(option.label, isChosen, (isOn) => {
      const others = context.values[field.key].filter((value) => value !== option.value);
      context.values[field.key] = isOn ? [...others, option.value] : others;
      summary.textContent = chosenNames(field, context.values[field.key]);
    });
  });
  const group = el('div', { role: 'group', 'aria-label': field.label }, list(rows));
  return rows.length > CHOICES_IN_SIGHT ? el('details', {}, summary, group) : group;
}

/** A line with its switch; without `onChange` it only says why it cannot be turned on. */
export function checkRow(label, isOn, onChange, detail = '') {
  const toggle = ui().rkMiniSwitch({ on: isOn, label });
  toggle.disabled = !onChange;
  toggle.onclick = () => {
    const wanted = toggle.getAttribute('aria-checked') !== 'true';
    toggle.setOn(wanted);
    onChange(wanted);
  };
  return row({ title: label, texts: [detail], trailing: toggle });
}

/** A field with its name, and what to know about it. */
export function field(id, label, control, { help = '', isOptional = false } = {}) {
  return el(
    'div',
    { class: 'rk-ch' },
    el(
      'label',
      { class: 'rk-ch-l', for: id },
      typeset(label),
      isOptional && el('small', {}, 'facultatif'),
    ),
    control,
    [help]
      .flat()
      .filter(Boolean)
      .map((text) => el('p', { class: 'rk-ch-a' }, typeset(text))),
  );
}

function selection(field, context, id) {
  const options =
    field.type === 'connection'
      ? [
          { value: '', label: 'Une autre boîte' },
          ...connectionsOf(field.capability).map((c) => ({ value: c.id, label: c.name })),
        ]
      : [...(context.values[field.key] || field.required ? [] : [UNSAID]), ...field.options];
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
  return el('input', { id, type: 'file', accept: '.csv,.txt,.ofx,.qfx,text/csv', onchange });
}

const [MIN_ROWS, MAX_ROWS] = [3, 8];
const INPUT_TYPES = { secret: 'password', number: 'number', url: 'url', day: 'date', time: 'time' };
const UNITS = { money: '€', percent: '%' };
const UNSAID = { value: '', label: 'Non précisé' };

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
  if (field.type === 'textarea') {
    const lines = shared.value.split('\n').length;
    return el('textarea', { ...shared, rows: Math.min(Math.max(lines, MIN_ROWS), MAX_ROWS) });
  }
  const input = el('input', {
    ...shared,
    type: INPUT_TYPES[field.type] || 'text',
    inputmode: field.type in UNITS && 'decimal', // the comma of a French keyboard is refused by a number field
  });
  return field.type === 'secret' ? revealed(input) : input;
}

/** A secret being typed can be read again: a key is long, and pasted wrong without a sign. */
function revealed(input) {
  const toggle = button('Afficher', () => {
    const isHidden = input.type === 'password';
    input.type = isHidden ? 'text' : 'password';
    toggle.textContent = isHidden ? 'Masquer' : 'Afficher';
  });
  return el('div', { class: 'kit-inline' }, input, toggle);
}

function control(field, context, id) {
  if (field.type === 'checks') return choices(field, context);
  if (field.type === 'select' || field.type === 'connection') return selection(field, context, id);
  return field.type === 'file' ? fileInput(field, context, id) : textInput(field, context, id);
}

/** What to know about the choice made, before testing it. */
const cautionOf = (item, values) =>
  item.options.find((option) => option.value === values[item.key])?.caution;

/** The fields the steps depend on: « which watch? » comes before what to do with it. A chore has no steps. */
function leading(provider) {
  const steps = provider.guide?.steps ?? [];
  const deciding = new Set(steps.flatMap((item) => Object.keys(item.when || {})));
  return (item) => deciding.has(item.key);
}

/** The choices to make before reading the steps, if any. */
export function choicesView(provider, context) {
  const found = provider.fields.filter(leading(provider));
  return found.length > 0 && drawn(provider, context, found);
}

/** The other fields. `context` holds the values, the connection being edited and `redraw`. */
export function fieldsView(provider, context) {
  const isLeading = leading(provider);
  return drawn(
    provider,
    context,
    provider.fields.filter((item) => !isLeading(item)),
  );
}

function drawn(provider, context, fields) {
  const keepsFile = (item) =>
    item.type === 'file' && context.connection?.secretsSet.includes(item.key);
  return el(
    'div',
    { class: 'kit-fields' },
    fields
      .filter((item) => isVisible(item.when, context.values))
      .map((item) => {
        const id = `field-${provider.id}-${item.key}`;
        const kept = keepsFile(item) && 'Vide : le fichier déjà importé reste en place.';
        const unit = UNITS[item.type] || item.unit;
        return field(
          id,
          unit ? `${item.label} (${unit})` : item.label,
          control(item, context, id),
          {
            isOptional: !item.required,
            help: [kept, item.help, cautionOf(item, context.values)],
          },
        );
      }),
  );
}
