/** Plugs a service in: choose the provider, follow its guide, test, save, and authorise when its site asks for it. */

import { capability, change, connectionsOf, post, provider, reload, store } from './api.js';
import { actionButton, button, el, notify, sentence } from './dom.js';
import { fieldsView, guideView, startingValues } from './form.js';
import { typeset, when } from './format.js';

const AUTHORISATION_POLL_MS = 3000;

function statusOf(connection) {
  if (!connection.authorised) return 'À autoriser';
  if (connection.error) return sentence(connection.error);
  return connection.collected ? `À jour, ${when(connection.collected)}` : 'Branché';
}

/** Waits for the access granted in the other window; stops when the panel leaves the screen. */
function watchAuthorisation(node, id, onDone) {
  const timer = setInterval(async () => {
    if (!node.isConnected) {
      clearInterval(timer);
      return;
    }
    const state = await reload().catch(() => store.state);
    if (state.connections.find((item) => item.id === id)?.authorised) {
      clearInterval(timer);
      onDone();
    }
  }, AUTHORISATION_POLL_MS);
}

function authorisationView(connection, onDone) {
  const address = el('input', {
    type: 'url',
    id: 'oauth-address',
    placeholder: 'http://127.0.0.1…',
    autocomplete: 'off',
  });
  const node = el('section', { class: 'authorise' });
  const open = actionButton(
    'Autoriser',
    async () => {
      const page = window.open('', '_blank'); // opened at once, or the browser would block it
      try {
        const { url } = await post('/api/authorise', { id: connection.id });
        if (page) {
          page.opener = null;
          page.location = url;
        } else window.location = url;
      } catch (error) {
        page?.close();
        throw error;
      }
      watchAuthorisation(node, connection.id, onDone);
      return 'Accepte l’accès dans la page qui vient de s’ouvrir.';
    },
    { kind: 'main' },
  );
  const paste = actionButton('Valider', async () => {
    await change('/api/authorise/finish', { address: address.value });
    onDone();
  });
  node.append(
    el('div', { class: 'actions' }, open.control),
    open.message,
    el(
      'details',
      {},
      el('summary', {}, 'La page finale ne s’ouvre pas ?'),
      el(
        'div',
        { class: 'field' },
        el(
          'label',
          { for: 'oauth-address' },
          'Copie son adresse dans la barre du navigateur et colle-la ici',
        ),
        address,
        el('div', { class: 'actions' }, paste.control),
        paste.message,
      ),
    ),
  );
  return node;
}

/** The panel of one capability: its services, and the way to add, change or remove one. */
export class CapabilityPanel {
  constructor(id, onChange = () => {}) {
    this.id = id;
    this.onChange = onChange;
    this.node = el('div', { class: 'panel' });
    this.show(connectionsOf(id).length ? 'list' : 'choose');
  }

  show(view, details = {}) {
    this.details = details;
    const views = { list: () => this.list(), choose: () => this.choose(), form: () => this.form() };
    this.node.replaceChildren(...views[view]().filter(Boolean));
  }

  finished(text) {
    if (text) notify(text);
    this.show(connectionsOf(this.id).length ? 'list' : 'choose');
    this.onChange();
  }

  list() {
    const rows = connectionsOf(this.id).map((connection) =>
      el(
        'li',
        { class: 'row' },
        el(
          'div',
          {},
          el('strong', {}, connection.name),
          el('small', { class: connection.error ? 'failed' : '' }, statusOf(connection)),
        ),
        button(connection.authorised ? 'Modifier' : 'Autoriser', () =>
          this.show('form', { provider: provider(connection.provider), connection }),
        ),
      ),
    );
    const add = capability(this.id).multiple ? 'Ajouter un autre' : 'Changer';
    return [
      el('ul', { class: 'rows' }, rows),
      el(
        'div',
        { class: 'actions' },
        button(add, () => this.show('choose')),
      ),
    ];
  }

  choose() {
    const rows = store.state.providers
      .filter((item) => item.capability === this.id)
      .map((item) =>
        el(
          'li',
          {},
          el(
            'button',
            {
              type: 'button',
              class: 'choice',
              onclick: () => this.show('form', { provider: item }),
            },
            el('strong', {}, typeset(item.name)),
            el('span', {}, typeset(item.summary)),
            el('small', {}, typeset(`${item.guide.duration} · ${item.guide.cost}`)),
          ),
        ),
      );
    const back =
      connectionsOf(this.id).length > 0 &&
      el(
        'div',
        { class: 'actions' },
        button('Retour', () => this.show('list')),
      );
    return [el('ul', { class: 'choices' }, rows), back];
  }

  form() {
    const { provider: chosen, connection } = this.details;
    const values = startingValues(chosen, connection);
    const name = el('input', {
      id: 'connection-name',
      value: connection?.name || '',
      placeholder: chosen.name,
      autocomplete: 'off',
    });
    const context = { values, connection, redraw: (id) => draw(id) };
    const draft = () => ({
      provider: chosen.id,
      id: connection?.id || '',
      name: name.value,
      settings: context.values,
    });
    const body = el('div', { class: 'stack' });
    const draw = (focused) => {
      body.replaceChildren(guideView(chosen, values), fieldsView(chosen, context));
      if (focused) document.getElementById(focused)?.focus();
    };
    draw();
    return [
      el('h3', {}, typeset(chosen.name)),
      body,
      this.nameField(name),
      this.formActions(chosen, connection, draft),
    ];
  }

  nameField(input) {
    return (
      capability(this.id).multiple &&
      el(
        'div',
        { class: 'field' },
        el(
          'label',
          { for: 'connection-name' },
          'Nom de cette connexion',
          el('small', {}, 'facultatif'),
        ),
        input,
      )
    );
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
    const back = button('Retour', () =>
      this.show(connection || connectionsOf(this.id).length ? 'list' : 'choose'),
    );
    const controls = [save.control, !waiting && test.control, remove?.control, back];
    return el(
      'div',
      { class: 'stack' },
      el('div', { class: 'actions' }, controls),
      test.message,
      save.message,
      remove?.message,
      waiting && connection && authorisationView(connection, () => this.finished('Accès accordé.')),
    );
  }

  async save(chosen, draft) {
    const { id } = await change('/api/connections/save', draft);
    const connection = store.state.connections.find((item) => item.id === id);
    if (connection.authorised) this.finished('Enregistré.');
    else this.show('form', { provider: chosen, connection });
    return '';
  }
}
