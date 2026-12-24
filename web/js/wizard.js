/** The first installation: who you are, what you want to see, then one service after the other. */

import { capability, change, connectionsOf, store } from './api.js';
import { CapabilityPanel } from './connect.js';
import { actionButton, button, el, list, row } from './dom.js';
import { checkRow, field } from './form.js';
import { typeset } from './format.js';
import { lookOf } from './looks.js';
import { RoutinesPanel } from './routines.js';
import { SyncPanel } from './sync.js';
import { ui } from './ui.js';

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
    const isRead = store.state.capabilities.some(
      (item) => item.data && connectionsOf(item.id).length,
    );
    const rhythm = isRead ? [rhythmPage] : [];
    const routines = connectionsOf('ai').length ? [routinesPage] : [];
    return [welcome, tabsPage, ...asked, ...rhythm, ...routines, readyPage];
  };

  const go = (offset) => {
    position += offset;
    draw();
    window.scrollTo(0, 0);
  };

  function frame(title, content, controls) {
    const count = pages().length;
    const done = `${Math.round(((position + 1) / count) * 100)}%`;
    return el(
      'main',
      { class: 'kit-wizard' },
      el(
        'div',
        { class: 'kit-progress', 'aria-hidden': 'true' },
        el('i', { style: `width:${done}` }),
      ),
      el('p', { class: 'note' }, `Étape ${position + 1} sur ${count}`),
      el('h1', {}, typeset(title)),
      ui().rkCard({ halo: 'agenda', content }),
      el(
        'div',
        { class: 'kit-actions kit-end' },
        position > 0 && button('Précédent', () => go(-1)),
        controls,
      ),
    );
  }

  function welcome() {
    let { logos } = store.state.preferences;
    const name = el('input', {
      id: 'name',
      value: store.state.preferences.name,
      autocomplete: 'given-name',
    });
    const next = actionButton(
      'Continuer',
      async () => {
        await change('/api/preferences', { name: name.value, timezone: browserZone(), logos });
        go(1);
      },
      { kind: 'main' },
    );
    const shown = checkRow(
      'Logos des marques',
      logos,
      (isOn) => {
        logos = isOn;
      },
      'Demandés à Google, qui voit alors les noms des sites : banques, magasins, expéditeurs.',
    );
    const content = [field('name', 'Ton prénom', name), list([shown]), next.message];
    return frame('Bienvenue', el('div', { class: 'kit-stack' }, content), next.control);
  }

  function tabsPage() {
    const rows = store.state.capabilities
      .filter((item) => item.tab)
      .map((item) =>
        checkRow(item.label, chosen.has(item.id), (isOn) => {
          if (isOn) chosen.add(item.id);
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
    const content = el('div', { class: 'kit-stack' }, list(rows), next.message);
    return frame('Que veux-tu voir ?', content, next.control);
  }

  function servicePage(item) {
    const place = el('span');
    const drawNext = () => {
      const isReady = connectionsOf(item.id).length > 0;
      const label = isReady ? 'Continuer' : 'Plus tard';
      place.replaceChildren(button(label, () => go(1), { kind: isReady ? 'main' : 'plain' }));
    };
    drawNext();
    return frame(item.question, new CapabilityPanel(item.id, drawNext).node, place);
  }

  function rhythmPage() {
    const next = button('Continuer', () => go(1), { kind: 'main' });
    return frame('À quelle fréquence les relire ?', new SyncPanel().node, next);
  }

  function routinesPage() {
    const next = button('Continuer', () => go(1), { kind: 'main' });
    return frame('Que doit faire ton IA ?', new RoutinesPanel().node, next);
  }

  function readyPage() {
    const rows = store.state.connections.map((connection) =>
      row({
        picture: lookOf(connection.capability).mark,
        title: connection.name,
        texts: [capability(connection.capability).label],
      }),
    );
    const finish = actionButton(
      'Ouvrir mon Dashboard',
      async () => {
        await change('/api/preferences', { ready: true });
        onDone();
      },
      { kind: 'main' },
    );
    const empty = el('p', { class: 'note' }, 'Aucun service branché pour l’instant.');
    const content = el(
      'div',
      { class: 'kit-stack' },
      rows.length ? list(rows) : empty,
      finish.message,
    );
    return frame('C’est prêt', content, finish.control);
  }

  function draw() {
    root.replaceChildren(pages()[position]());
  }

  draw();
}
