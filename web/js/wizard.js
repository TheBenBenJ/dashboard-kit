/** The first installation: who you are, what you want to see, then one service after the other. */

import { capability, change, connectionsOf, store } from './api.js';
import { CapabilityPanel } from './connect.js';
import { actionButton, button, el } from './dom.js';
import { checkRow } from './form.js';
import { typeset } from './format.js';
import { RoutinesPanel } from './routines.js';

const ALWAYS_OFFERED = ['weather', 'ai', 'notify']; // they are no tab: they complete the others

const browserZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || 'Europe/Paris';

/** Draws the assistant in `root`; `onDone` is called once the dashboard is ready. */
export function startWizard(root, onDone) {
  const chosen = new Set(store.state.preferences.tabs);
  let position = 0;

  const pages = () => {
    const tabs = store.state.capabilities.filter((item) => chosen.has(item.id));
    const services = [...tabs, ...ALWAYS_OFFERED.map(capability)];
    const asked = services.map((item) => () => servicePage(item));
    const routines = connectionsOf('ai').length ? [routinesPage] : [];
    return [welcome, tabsPage, ...asked, ...routines, readyPage];
  };

  const go = (offset) => {
    position += offset;
    draw();
    window.scrollTo(0, 0);
  };

  function frame(title, content, actions) {
    const count = pages().length;
    const done = `${Math.round(((position + 1) / count) * 100)}%`;
    return el(
      'main',
      { class: 'wizard' },
      el('div', { class: 'progress', 'aria-hidden': 'true' }, el('i', { style: `width:${done}` })),
      el('small', {}, `Étape ${position + 1} sur ${count}`),
      el('h1', {}, typeset(title)),
      content,
      el(
        'div',
        { class: 'actions end' },
        position > 0 && button('Précédent', () => go(-1)),
        actions,
      ),
    );
  }

  function welcome() {
    const name = el('input', {
      id: 'name',
      value: store.state.preferences.name,
      autocomplete: 'given-name',
    });
    const next = actionButton(
      'Continuer',
      async () => {
        await change('/api/preferences', { name: name.value, timezone: browserZone() });
        go(1);
      },
      { kind: 'main' },
    );
    const field = el('div', { class: 'field' }, el('label', { for: 'name' }, 'Ton prénom'), name);
    return frame('Bienvenue', el('div', { class: 'stack' }, field, next.message), next.control);
  }

  function tabsPage() {
    const rows = store.state.capabilities
      .filter((item) => item.tab)
      .map((item) =>
        checkRow(item.label, chosen.has(item.id), (event) => {
          if (event.target.checked) chosen.add(item.id);
          else chosen.delete(item.id);
        }),
      );
    const next = actionButton(
      'Continuer',
      async () => {
        const tabs = store.state.capabilities.filter((item) => chosen.has(item.id));
        await change('/api/preferences', { tabs: tabs.map((item) => item.id) });
        go(1);
      },
      { kind: 'main' },
    );
    const content = el(
      'div',
      { class: 'stack' },
      el('div', { class: 'checks' }, rows),
      next.message,
    );
    return frame('Que veux-tu voir ?', content, next.control);
  }

  function servicePage(item) {
    const actions = el('span', { class: 'actions' });
    const drawActions = () => {
      const ready = connectionsOf(item.id).length > 0;
      actions.replaceChildren(
        button(ready ? 'Continuer' : 'Plus tard', () => go(1), { kind: ready ? 'main' : 'plain' }),
      );
    };
    drawActions();
    return frame(item.question, new CapabilityPanel(item.id, drawActions).node, actions);
  }

  function routinesPage() {
    const next = button('Continuer', () => go(1), { kind: 'main' });
    return frame('Que doit faire ton IA ?', new RoutinesPanel().node, next);
  }

  function readyPage() {
    const rows = store.state.connections.map((connection) =>
      el(
        'li',
        { class: 'row' },
        el(
          'div',
          {},
          el('strong', {}, connection.name),
          el('small', {}, capability(connection.capability).label),
        ),
      ),
    );
    const finish = actionButton(
      'Ouvrir mon Dashboard',
      async () => {
        await change('/api/preferences', { ready: true });
        onDone();
      },
      { kind: 'main' },
    );
    const content = el(
      'div',
      { class: 'stack' },
      rows.length
        ? el('ul', { class: 'rows' }, rows)
        : el('p', {}, 'Aucun service branché pour l’instant.'),
      finish.message,
    );
    return frame('C’est prêt', content, finish.control);
  }

  function draw() {
    root.replaceChildren(pages()[position]());
  }

  draw();
}
