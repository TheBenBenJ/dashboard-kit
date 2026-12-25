/** The routines that act: what each depends on, what it would do, and how it is installed. */

import { change, connectionsOf, post, provider, store } from './api.js';
import { authorisationView, CapabilityPanel } from './connect.js';
import {
  actionButton,
  actions,
  button,
  el,
  heading,
  list,
  notify,
  reveal,
  row,
  sentence,
} from './dom.js';
import { field, fieldsView } from './form.js';
import { typeset } from './format.js';
import { lookOf, pictureOf, sheetPicture } from './looks.js';
import { history } from './passes.js';
import { group, NOBODY_TOLD, notifyRows } from './routine-form.js';
import { scheduleForm } from './schedule.js';
import { ui } from './ui.js';

const SAVED = ['id', 'chore', 'name', 'links', 'settings', 'schedule', 'notify'];
const STATES = {
  ready: 'Branché',
  consent: 'Attend ton autorisation',
  muted: 'Coupé dans Services',
};

export const choreOf = (id) => store.state.chores.find((item) => item.id === id);
const needOf = (choreId, key) => choreOf(choreId).needs.find((need) => need.key === key);

const connectionOf = (id) => store.state.connections.find((item) => item.id === id);

/** The services that could answer a need, in one line: « Spotify, serveur de musique ». */
const named = (need) => need.providers.map((id) => provider(id).name).join(', ');

/** What answers a need: the service chosen, else the first when the need is not optional. */
export const choiceOf = (need, link) =>
  need.choices.find((choice) => choice.id === link) ||
  (link || need.optional ? undefined : need.choices[0]);

/** Whether all that a chore depends on is there. */
export const isReady = (chore) =>
  chore.needs.every((need) => need.optional || choiceOf(need, '')?.state === 'ready');

/** What a chore still misses, for its line in the list of those to install. */
export function dependsOn(chore) {
  if (store.state.installed.some((item) => item.chore === chore.id))
    return 'Déjà installée. Une autre, réglée autrement, peut s’y ajouter.';
  const missing = chore.needs.filter((need) => !need.optional && !need.choices.length);
  if (!missing.length) return isReady(chore) ? 'Tout ce qu’il lui faut est branché.' : '';
  return missing.map((need) => `Il lui faut : ${need.label} (${named(need)}).`).join(' ');
}

/** The logo of the service a chore works on, else the pictogram of what it works on. */
export function pictureOfChore(chore, links = {}) {
  const [need] = chore.needs;
  const connection = connectionOf(choiceOf(need, links[need.key])?.id);
  return connection
    ? pictureOf(provider(connection.provider))
    : { picture: lookOf(need.capability).mark };
}

/** Plugs in what a need lacks, then goes back to the chore: only the services that can answer it are offered. */
class NeedPanel extends CapabilityPanel {
  get need() {
    return needOf(this.options.chore, this.options.need);
  }

  get choice() {
    return this.need.choices.find((item) => item.id === this.options.connection?.id);
  }

  accepts(id) {
    return this.need.providers.includes(id);
  }

  rest() {
    if (this.options.connection) return 'consent';
    return this.need.providers.length > 1 ? 'choose' : 'form';
  }

  show(view, details = { provider: provider(this.need.providers[0]) }) {
    super.show(view, details);
  }

  leave() {
    if (this.view === 'form' && this.rest() === 'choose') this.show('choose');
    else this.options.onDone();
  }

  wayBack() {
    return actions(button('Retour', () => this.options.onDone()));
  }

  finished(text) {
    notify(text);
    this.options.onDone();
  }

  /** A service already there that its site has to be asked more of. */
  consent() {
    const { connection } = this.options;
    const text = `${connection.name} te demandera ton accord pour : ${this.need.asks.join(', ')}.`;
    const { prepare } = provider(connection.provider);
    return [
      prepare && el('p', {}, typeset(prepare)),
      el('p', {}, typeset(text)),
      this.authorisation(connection),
      this.wayBack(),
    ];
  }

  authorisation(connection) {
    const { chore, need } = this.options;
    const isGranted = () =>
      needOf(chore, need).choices.some(
        (item) => item.id === connection.id && item.state !== 'consent',
      );
    return authorisationView(connection, () => this.finished('Accès accordé.'), {
      chore,
      isGranted,
    });
  }
}

/** What a chore did or would do, one line for each place it fills. */
const changesView = (changes) =>
  list(
    changes.map((item) =>
      row({ title: item.target, texts: [item.label, item.items.join(' · ')], picture: null }),
    ),
  );

/** The sheet of a chore: its dependencies first, then its settings, its trial and its rhythm. */
class ChoreForm {
  constructor(chore, installed, dismiss) {
    this.id = chore.id;
    this.installed = installed;
    this.dismiss = dismiss;
    this.draft = {
      id: '',
      name: '',
      links: {},
      notify: [],
      schedule: structuredClone(chore.schedule),
      ...structuredClone(installed ?? {}),
      chore: chore.id,
      settings: {
        ...Object.fromEntries(chore.fields.map((item) => [item.key, item.default])),
        ...installed?.settings,
      },
    };
    this.node = el('div', { class: 'kit-stack' });
    this.show();
  }

  get chore() {
    return choreOf(this.id);
  }

  show() {
    const { chore, draft } = this;
    const name = el('input', {
      id: 'chore-name',
      value: draft.name,
      placeholder: typeset(chore.name),
      autocomplete: 'off',
      oninput: (event) => {
        draft.name = event.target.value;
      },
    });
    const told = notifyRows(draft);
    const parts = [
      el('section', {}, heading('Ce qu’il lui faut'), this.needs()),
      this.settings(),
      this.controls(),
      el('section', {}, heading('Ce qu’elle fait'), this.effects()),
      scheduleForm(draft.schedule),
      group('Quand elle a fait quelque chose', told, !told.length && NOBODY_TOLD),
      field('chore-name', 'Nom', name, { isOptional: true }),
      this.installed?.changes.length > 0 &&
        el('section', {}, heading('La dernière fois'), changesView(this.installed.changes)),
      history(this.installed?.runs ?? []),
    ];
    this.node.replaceChildren(...parts.filter(Boolean));
  }

  effects() {
    return el(
      'ul',
      { class: 'kit-limits' },
      this.chore.effects.map((text) => el('li', {}, typeset(text))),
    );
  }

  /** The settings are drawn again alone: choosing one may show another, or a word of caution. */
  settings() {
    const area = el('div', {});
    const draw = (focused) => {
      const context = { values: this.draft.settings, redraw: draw };
      area.replaceChildren(fieldsView(this.chore, context));
      if (focused) document.getElementById(focused)?.focus();
    };
    draw();
    return this.chore.fields.length > 0 && area;
  }

  needs() {
    return el(
      'div',
      { class: 'kit-stack' },
      list(this.chore.needs.map((need) => this.needRow(need))),
      this.chore.needs.map((need) => [this.choicesOf(need), this.refusedOf(need)]),
    );
  }

  /** One dependency: the service that answers it, or the way to plug one in. */
  needRow(need) {
    const choice = choiceOf(need, this.draft.links[need.key]);
    const connection = connectionOf(choice?.id);
    if (!connection) {
      const plug = () => this.plug(need);
      return row({
        picture: lookOf(need.capability).mark,
        title: need.label,
        texts: [!need.choices.length && named(need), need.optional && 'Facultatif'],
        trailing: !need.choices.length && button('Brancher', plug),
      });
    }
    const ask = () => this.plug(need, connection);
    return row({
      ...pictureOf(provider(connection.provider)),
      title: connection.name,
      texts: [STATES[choice.state]],
      trailing: choice.state === 'consent' && button('Autoriser', ask),
    });
  }

  /** The choice of a service, when several can do it. */
  choicesOf(need) {
    if (need.choices.length < (need.optional ? 1 : 2)) return null;
    const id = `need-${need.key}`;
    const select = el(
      'select',
      {
        id,
        onchange: (event) => {
          this.draft.links[need.key] = event.target.value;
          this.show();
        },
      },
      need.optional && el('option', { value: '' }, 'Sans'),
      need.choices.map((item) => el('option', { value: item.id }, connectionOf(item.id).name)),
    );
    select.value = choiceOf(need, this.draft.links[need.key])?.id ?? '';
    return field(id, need.label, select);
  }

  /** The services of the person that cannot do it, and why: they would look for them in the list. */
  refusedOf(need) {
    if (need.choices.length) return null;
    return need.refused.map((item) =>
      el(
        'p',
        { class: 'note' },
        typeset(sentence(`${item.name} ne convient pas : ${item.reason}`)),
      ),
    );
  }

  /** Another panel takes the place of the form, which comes back as it was left. */
  plug(need, connection) {
    const known = new Set(connectionsOf(need.capability).map((item) => item.id));
    const onDone = () => {
      const added = connectionsOf(need.capability).find((item) => !known.has(item.id));
      if (added) this.draft.links[need.key] = added.id;
      this.show();
      reveal(this.node);
    };
    const options = { chore: this.id, need: need.key, connection, onDone };
    this.node.replaceChildren(new NeedPanel(need.capability, options).node);
  }

  payload() {
    return Object.fromEntries(SAVED.map((key) => [key, this.draft[key]]));
  }

  done(text) {
    notify(text);
    this.dismiss();
  }

  controls() {
    const { installed } = this;
    const found = el('div', { role: 'status' });
    const attempt = actionButton(
      'Essayer',
      async () => {
        found.replaceChildren();
        const { changes } = await post('/api/chores/try', this.payload());
        if (!changes.length) return 'Rien à faire pour l’instant.';
        found.replaceChildren(heading('Ce qu’elle ferait'), changesView(changes));
        return 'Rien n’a été changé : c’est un essai.';
      },
      { busy: 'Essai en cours…' },
    );
    const save = actionButton(
      installed ? 'Enregistrer' : 'Installer',
      async () => {
        await change('/api/chores/save', this.payload());
        this.done(installed ? 'Enregistré.' : 'Installée.');
      },
      { kind: 'main' },
    );
    const remove =
      installed &&
      actionButton('Désinstaller', async () => {
        if (!window.confirm(`Désinstaller « ${installed.name} » ? Ce qu’elle a fait reste.`))
          return;
        await change('/api/chores/delete', { id: installed.id });
        this.done('Désinstallée.');
      });
    return el(
      'div',
      { class: 'kit-stack' },
      actions([save.control, attempt.control, remove?.control]),
      save.message,
      attempt.message,
      remove?.message,
      found,
    );
  }
}

/** Opens a chore: to install it, or as it was installed. */
export function openChore(chore, installed) {
  const [{ capability }] = chore.needs;
  ui().rkOpenSheetModal({
    title: typeset(installed?.name ?? chore.name),
    subtitle: typeset(chore.summary),
    picture: sheetPicture(capability),
    halo: lookOf(capability).halo,
    fill: (area, dismiss) => area.append(new ChoreForm(chore, installed, dismiss).node),
  });
}
