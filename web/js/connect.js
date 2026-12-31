/** Plugs a service in: choose the provider, follow its guide, test, save, and authorise when its site asks for it. */

import {
  announce,
  capability,
  change,
  connectionsOf,
  engineBrandsOf,
  IN_ENGINE,
  post,
  provider,
  reload,
  store,
} from './api.js';
import {
  actionButton,
  actions,
  button,
  el,
  folded,
  heading,
  list,
  notify,
  reveal,
  row,
  sentence,
} from './dom.js';
import { choicesView, field, fieldsView, guideView, startingValues } from './form.js';
import { when } from './format.js';
import { pictureOf } from './looks.js';
import { openPart } from './parts.js';
import { everyMinutes, rhythmSelect } from './schedule.js';
import { ui } from './ui.js';

const AUTHORISATION_POLL_MS = 3000;

function statusOf(connection) {
  if (!connection.authorised) return 'À autoriser';
  if (connection.muted) return 'Coupé';
  if (connection.error) return '';
  const { feed } = provider(connection.provider);
  if (feed === 'written')
    return `Écrit dans l’écran « ${capability(connection.capability).label} »`;
  if (feed === 'sent')
    return connection.collected
      ? `Dernier envoi, ${when(connection.collected)}`
      : 'Attend le premier envoi. Touche pour revoir les étapes.';
  return connection.collected ? `À jour, ${when(connection.collected)}` : 'Branché';
}

const isAuthorised = (id) => store.state.connections.find((item) => item.id === id)?.authorised;

/** Waits for the access granted in the other window; stops when the panel leaves the screen. */
function watchAuthorisation(node, isGranted, onDone) {
  const timer = setInterval(async () => {
    if (!node.isConnected) {
      clearInterval(timer);
      return;
    }
    await reload().catch(() => {});
    if (isGranted()) {
      clearInterval(timer);
      onDone();
      announce();
    }
  }, AUTHORISATION_POLL_MS);
}

/**
 * Sends the person to the site of a service, then waits for its answer. A `chore` asks for more than the screens do:
 * `isGranted` then says whether all of it was given.
 */
export function authorisationView(
  connection,
  onDone,
  { chore = '', isGranted = () => isAuthorised(connection.id) } = {},
) {
  const address = el('input', {
    type: 'url',
    id: 'oauth-address',
    placeholder: 'http://127.0.0.1…',
    autocomplete: 'off',
  });
  const node = el('section', { class: 'kit-stack' });
  const open = actionButton(
    'Autoriser',
    async () => {
      const page = window.open('', '_blank'); // opened at once, or the browser would block it
      try {
        const { url } = await post('/api/authorise', { id: connection.id, chore });
        if (page) {
          page.opener = null;
          page.location = url;
        } else window.location = url;
      } catch (error) {
        page?.close();
        throw error;
      }
      watchAuthorisation(node, isGranted, onDone);
      return 'Accepte l’accès dans la page qui vient de s’ouvrir.';
    },
    { kind: 'main' },
  );
  const paste = actionButton('Valider', async () => {
    await change('/api/authorise/finish', { address: address.value });
    onDone();
  });
  const label = 'Copie son adresse dans la barre du navigateur et colle-la ici';
  node.append(
    actions(open.control),
    open.message,
    folded(
      'La page finale ne s’ouvre pas ?',
      field('oauth-address', label, address),
      actions(paste.control),
      paste.message,
    ),
  );
  return node;
}

/** What the machine has, before it is searched: undefined, or nothing when no provider of the capability can tell. */
const unsearched = (id) =>
  store.state.providers.some((item) => item.capability === id && item.detects) ? undefined : [];

/** What was found on the machine since the page opened, by capability: a screen drawn again does not search again. */
const searched = new Map();

/** Searches the machine for a capability, once. */
export async function searchMachine(id) {
  if (!searched.has(id) && unsearched(id) === undefined) {
    const answer = await post('/api/detect', { capability: id }).catch(() => ({ found: [] }));
    searched.set(id, answer.found);
  }
  return searched.get(id) ?? [];
}

/** All that was found so far. */
export const foundOnMachine = () => [...searched.values()].flat();

/** Takes out what has just been plugged in. */
function forgetFound(found) {
  for (const [id, items] of searched) if (items.includes(found)) searched.delete(id);
}

/** The panel of one capability: its services, and the way to add, change or remove one. */
export class CapabilityPanel {
  constructor(id, options = {}) {
    this.id = id;
    this.options = options; // `onChange`, called once something was plugged in or changed
    this.found = searched.get(id) ?? unsearched(id);
    this.node = el('div', { class: 'kit-stack' });
    this.show(this.rest());
  }

  /** The view a panel comes back to. */
  rest() {
    return connectionsOf(this.id).length ? 'list' : 'choose';
  }

  /** A view the person asked for: its top comes under their eyes. */
  show(view, details = {}) {
    if (details.provider?.records.length) return openPart(details.provider.capability);
    const isFirst = this.view === undefined;
    this.draw(view, details);
    if (!isFirst) reveal(this.node);
  }

  draw(view, details = {}) {
    this.view = view;
    this.details = details;
    this.node.toggleAttribute('data-open', view !== this.rest());
    this.node.replaceChildren(...this[view]().filter(Boolean));
  }

  /** Out of a form, without a change. */
  leave() {
    this.show(this.rest());
  }

  /** Back to the services. What the machine has is searched again, unless what is left of it is given. */
  finished(text, found = unsearched(this.id)) {
    this.found = found;
    if (found) searched.set(this.id, found);
    else searched.delete(this.id);
    if (text) notify(text);
    this.show(this.rest());
    this.options.onChange?.();
  }

  /** Whether a provider has its place in this panel. */
  accepts() {
    return true;
  }

  /** Asks what the machine already has, then draws again the view that waits for it: nobody asked, the page stays put. */
  async search() {
    this.found = null;
    this.found = await searchMachine(this.id);
    if (this.view !== 'form') this.draw(this.view);
  }

  /** What the machine already has: one touch tests it and plugs it in. */
  foundView() {
    if (this.found === undefined) this.search();
    const offers = this.found?.filter((item) => this.accepts(item.provider)) ?? [];
    if (!offers.length) return null;
    const messages = [];
    const rows = offers.map((found) => {
      const plug = found.caution
        ? { control: button('Régler', () => this.show('form', this.formOf(found))) }
        : actionButton('Brancher', () => this.plug(found), { busy: 'Essai en cours…' });
      messages.push(plug.message);
      return row({
        ...pictureOf(provider(found.provider)),
        title: found.name,
        texts: [found.detail],
        trailing: plug.control,
      });
    });
    return el('section', {}, heading('Déjà sur cette machine'), list(rows), messages);
  }

  prepared() {
    return store.state.prepared.filter(
      (item) => item.capability === this.id && this.accepts(item.provider),
    );
  }

  /** What works without a connection of the kit: it is said, or it would look unplugged. */
  activeView() {
    const rows = engineBrandsOf(this.id).map(({ name, domain }) =>
      row({ ...pictureOf({ domain, capability: this.id }), title: name, texts: [IN_ENGINE] }),
    );
    return rows.length > 0 && list(rows);
  }

  /** What an agent began for the person: the form opens with what is known, and says what is missing. */
  preparedView() {
    const waiting = this.prepared();
    if (!waiting.length) return null;
    const rows = waiting.map((item) => {
      const lacks = item.missing.length ? `Il manque : ${item.missing.join(', ')}.` : '';
      const open = () =>
        this.show('form', {
          provider: provider(item.provider),
          settings: item.settings,
          prepared: item,
        });
      return row({
        ...pictureOf(provider(item.provider)),
        title: item.name,
        texts: [lacks, item.note],
        trailing: button('Compléter', open),
      });
    });
    return el('section', {}, heading('À compléter'), list(rows));
  }

  formOf(found, failure = '') {
    return { provider: provider(found.provider), settings: found.settings, failure };
  }

  /**
   * Tests what was found, then saves it. When it does not answer, its form opens with the reason and the steps.
   * A slow model takes minutes: a form opened meanwhile stays, and the result is only said.
   */
  async plug(found) {
    const { like } = found;
    const draft = { provider: found.provider, settings: found.settings, like };
    try {
      await post('/api/test', draft);
    } catch (error) {
      const failure = `${found.name} ne répond pas encore. ${sentence(error.message)}`;
      if (this.view === 'form') notify(failure);
      else this.show('form', this.formOf(found, failure));
      return;
    }
    await change('/api/connections/save', draft);
    forgetFound(found);
    const left = this.found?.filter((item) => item !== found);
    const text = `${found.name} est branché.`;
    if (this.view === 'form') {
      this.found = left;
      notify(text);
    } else this.finished(text, left);
  }

  /** One service plugged in: a touch opens its settings, its switch leaves it out of the screens. */
  serviceRow(connection, { title = '', ...picture } = {}) {
    const chosen = provider(connection.provider);
    const toggle = ui().rkMiniSwitch({ on: !connection.muted, label: connection.name });
    toggle.onclick = async (event) => {
      event.stopPropagation(); // the line itself opens the settings
      const isMuted = !connection.muted;
      toggle.setOn(!isMuted);
      await change('/api/connections/mute', { id: connection.id, muted: isMuted }).catch((error) =>
        notify(error.message),
      );
      this.finished('');
    };
    return row({
      ...pictureOf(chosen),
      ...picture,
      title: title || connection.name,
      texts: [!title && connection.name !== chosen.name && chosen.name, statusOf(connection)],
      failure: connection.error && !connection.muted ? sentence(connection.error) : '',
      trailing: capability(connection.capability).data ? toggle : null,
      onOpen: () => this.show('form', { provider: chosen, connection }),
    });
  }

  list() {
    const rows = connectionsOf(this.id).map((connection) => this.serviceRow(connection));
    const add = capability(this.id).multiple ? 'Ajouter une source' : 'Changer de source';
    return [
      this.preparedView(),
      this.activeView(),
      list(rows),
      actions(button(add, () => this.show('choose'))),
      this.foundView(),
    ];
  }

  choose() {
    const found = this.foundView();
    if (!this.found) return [el('p', { class: 'note' }, 'Recherche sur cette machine…')];
    const rows = store.state.providers
      .filter((item) => item.capability === this.id && this.accepts(item.id))
      .map((item) =>
        row({
          ...pictureOf(item),
          title: item.name,
          texts: [item.summary, `${item.guide.duration} · ${item.guide.cost}`],
          onOpen: () => this.show('form', { provider: item }),
        }),
      );
    const prepared = this.preparedView();
    const active = this.activeView();
    const others = (prepared || active || found) && heading('Brancher autre chose');
    return [prepared, active, found, others, list(rows), this.wayBack()];
  }

  /** Out of the choice of a service, when there is somewhere to go back to. */
  wayBack() {
    return connectionsOf(this.id).length > 0 && actions(button('Retour', () => this.show('list')));
  }

  form() {
    const { provider: chosen, connection, settings, failure, prepared } = this.details;
    const values = { ...startingValues(chosen, connection), ...settings };
    const name = el('input', {
      id: 'connection-name',
      value: connection?.name || prepared?.name || '',
      placeholder: chosen.name,
      autocomplete: 'off',
    });
    const context = { values, connection, redraw: (id) => draw(id) };
    let schedule = null; // unless another rhythm is chosen, the one it has
    const rhythm = rhythmSelect({
      id: 'connection-rhythm',
      label: 'Fréquence de synchronisation',
      schedule: connection?.schedule ?? everyMinutes(chosen.refresh_minutes),
      advised: connection?.advised ?? chosen.refresh_minutes,
      onPick: (values) => {
        schedule = { ...connection?.schedule, ...values };
      },
    });
    const draft = () => ({
      schedule,
      provider: chosen.id,
      id: connection?.id || '',
      prepared: prepared?.id || '',
      name: name.value,
      settings: context.values,
    });
    const body = el('div', { class: 'kit-stack' });
    const reason = failure && el('p', { class: 'note kit-failed', role: 'status' }, failure);
    const draw = (focused) => {
      const parts = [
        !focused && reason, // another choice: the reason no longer applies
        choicesView(chosen, context),
        guideView(chosen, values),
        fieldsView(chosen, context),
      ];
      body.replaceChildren(...parts.filter(Boolean));
      if (focused) document.getElementById(focused)?.focus();
    };
    draw();
    return [
      this.formTitle(chosen),
      body,
      capability(chosen.capability).multiple &&
        field('connection-name', 'Nom de cette connexion', name, { isOptional: true }),
      capability(chosen.capability).data &&
        chosen.feed === 'read' &&
        field('connection-rhythm', 'Fréquence de synchronisation', rhythm),
      this.formActions(chosen, connection, draft),
    ];
  }

  formTitle(chosen) {
    return heading(chosen.name);
  }

  formActions(chosen, connection, draft) {
    const waiting = chosen.oauth && !connection?.authorised;
    const test = actionButton('Tester', async () => (await post('/api/test', draft())).message, {
      busy: 'Test en cours…',
    });
    const save = actionButton('Enregistrer', () => this.save(chosen, draft()), {
      kind: waiting && connection ? 'plain' : 'main',
      busy: 'Enregistrement…',
    });
    const remove =
      connection &&
      actionButton('Débrancher', async () => {
        if (!window.confirm(`Débrancher « ${connection.name} » et effacer ses données ?`)) return;
        await change('/api/connections/delete', { id: connection.id });
        this.finished('Débranché.');
      });
    const { prepared } = this.details;
    const drop =
      prepared &&
      actionButton('Retirer', async () => {
        await change('/api/prepared/delete', { id: prepared.id });
        this.finished('Retiré.');
      });
    const back = button('Retour', () => this.leave());
    const controls = [save.control, !waiting && test.control, (remove || drop)?.control, back];
    return el(
      'div',
      { class: 'kit-stack' },
      actions(controls),
      test.message,
      save.message,
      (remove || drop)?.message,
      waiting && connection && this.authorisation(connection),
    );
  }

  authorisation(connection) {
    return authorisationView(connection, () => this.finished('Accès accordé.'));
  }

  async save(chosen, draft) {
    const { id } = await change('/api/connections/save', draft);
    const connection = store.state.connections.find((item) => item.id === id);
    if (connection.authorised) this.finished('Enregistré.');
    else this.show('form', { provider: chosen, connection });
    return '';
  }
}
