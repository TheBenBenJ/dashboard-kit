/** What the kit adds to the page: its settings screens, the sources of each card, and the way out. */

import { capability, changes, connectionsOf, get, post, provider, reload, store } from './api.js';
import { CapabilityPanel } from './connect.js';
import { displayScreen } from './display.js';
import { el, notify } from './dom.js';
import { lookOf, sheetPicture } from './looks.js';
import { editNote, openNote } from './notes.js';
import { openRecord, papersCard, recordsOf, waysToFill } from './parts.js';
import { routinesScreen } from './routines.js';
import { servicesScreen } from './services.js';
import { SyncPanel } from './sync.js';
import { editMedicine, openMedicine } from './treatment.js';
import { kit, openScreen, ui } from './ui.js';

/** The page keeps its own copy of what it says about the person. */
export function refreshProfile() {
  const { name, logos } = store.state.preferences;
  Object.assign(kit().profile, { name, logos, title: name && `de ${name}` });
}

let asked = 0;
let drawn = '';

/**
 * The page is drawn again at once, although somebody is using it: the change is theirs. Two changes
 * in a row cross each other: only the last one is drawn, with what both left. Without an answer,
 * the page tries again by itself.
 */
async function refreshPage() {
  asked += 1;
  const turn = asked;
  const { version } = await get('/status');
  if (turn !== asked || version === drawn) return;
  const data = await get('/brief-data.json');
  if (turn !== asked) return;
  drawn = version;
  window.DashboardPage.redraw(data);
}

/** What feeds a card: its services, each with its switch, and the way to plug another one in. */
async function openSources(id) {
  await reload().catch((error) => notify(error.message));
  const { label } = capability(id);
  ui().rkOpenSheetModal({
    title: 'Choisir les sources',
    subtitle: label,
    picture: sheetPicture(id),
    halo: lookOf(id).halo,
    fill: (area) => area.append(new CapabilityPanel(id).node),
  });
}

/** How often the services of a card are read. */
async function openRhythm(id) {
  await reload().catch((error) => notify(error.message));
  ui().rkOpenSheetModal({
    title: 'Fréquence de synchronisation',
    subtitle: capability(id).label,
    picture: sheetPicture(id),
    halo: lookOf(id).halo,
    fill: (area) => area.append(new SyncPanel(id).node),
  });
}

/** A screen nothing feeds yet: what to plug in. */
function emptyScreen({ besoin: id, attente: isWaiting }) {
  const { label } = capability(id);
  const isPlugged = connectionsOf(id).length > 0;
  if (recordsOf(id)) return emptyPart(id, label);
  const text = isWaiting
    ? 'Tes services sont branchés, mais ils n’ont encore rien donné.'
    : 'Aucun service branché pour l’instant.';
  const plug = ui().rkButton(isPlugged ? 'Voir les sources' : 'Brancher un service', {
    primary: !isPlugged,
    onClick: () => openSources(id),
  });
  return ui().rkCard({
    title: label,
    halo: lookOf(id).halo,
    mark: lookOf(id).mark,
    content: [ui().rkEmptyState(text), el('div', { class: 'kit-actions' }, plug)],
  });
}

/** The same for a part made of records: a document or a few words fill it. */
function emptyPart(id, label) {
  const others = store.state.providers.some(
    (item) => item.capability === id && !item.records.length,
  );
  const plug = others && ui().rkButton('Brancher un service', { onClick: () => openSources(id) });
  return ui().rkCard({
    title: label,
    halo: lookOf(id).halo,
    mark: lookOf(id).mark,
    content: [
      ui().rkEmptyState('Importe un document, ou écris une première fiche.'),
      el('div', { class: 'kit-actions' }, ...waysToFill(id, { isFirst: true }), plug || ''),
    ],
  });
}

/** The services in use that ask to be named next to their data. */
function creditsOf(id) {
  const plugged = connectionsOf(id).filter((connection) => !connection.muted);
  const credits = plugged.map((connection) => provider(connection.provider).credit).filter(Boolean);
  return [...new Map(credits.map((credit) => [credit.name, credit])).values()];
}

/** Whether what a card shows is only written in the page. */
function isWritten(id) {
  const plugged = connectionsOf(id);
  return plugged.length > 0 && plugged.every((item) => provider(item.provider).feed === 'written');
}

async function signOut() {
  await post('/api/logout').catch(() => {});
  window.location.reload();
}

/** Whether something is being chosen or typed in a screen: it is not drawn again under the fingers. */
const isInUse = (host) =>
  host.querySelector('[data-open]') !== null ||
  [...host.querySelectorAll('input[type=password]')].some((input) => input.value);

/** What a screen is drawn from; the next passes move with the clock, not with a change. */
const snapshot = () =>
  JSON.stringify(store.state, (key, value) => (key === 'next' ? undefined : value));

/**
 * Gives the field being typed in its cursor back: the page takes a screen out and puts it back when it draws itself.
 * Returns what to call in between, when the field has already lost it.
 */
function cursorKeeper(host) {
  let typed = null;
  host.addEventListener('focusin', (event) => {
    typed = event.target;
  });
  // Left by the person, a field is forgotten at once; taken out by the page, it is known until it is back.
  host.addEventListener('focusout', () =>
    queueMicrotask(() => {
      if (document.activeElement !== typed) typed = null;
    }),
  );
  return () => {
    const field = typed;
    if (field && document.activeElement !== field)
      queueMicrotask(() => field.focus({ preventScroll: true }));
  };
}

/**
 * A screen of the settings. The page draws itself again whenever its data changes, even while the person is away
 * creating an application on another site: the screen stays the same element, and what is typed in it stays too.
 */
function kept(screen) {
  const host = el('div', { class: 'kit-ecran' });
  const keepCursor = cursorKeeper(host);
  let drawn = '';
  const draw = () => {
    drawn = snapshot();
    host.replaceChildren(screen());
  };
  const follow = () => {
    if (drawn && drawn !== snapshot() && !isInUse(host)) draw();
  };
  const refresh = () =>
    reload()
      .then(follow)
      .catch((error) => notify(error.message));
  changes.addEventListener('change', () => setTimeout(follow)); // once the panel that made it is done
  // A slow device tells that the screen left and came back in one go: the last word counts.
  new IntersectionObserver((told) => told.at(-1).isIntersecting && refresh()).observe(host);
  return () => {
    keepCursor();
    if (drawn) refresh();
    else draw();
    return host;
  };
}

export function plugScreens() {
  refreshProfile();
  Object.assign(kit(), {
    creditsOf,
    editMedicine,
    editNote,
    isWritten,
    openMedicine,
    openNote,
    openRecord,
    openRhythm,
    openSources,
    signOut,
  });
  Object.assign(kit().screens, {
    vide: emptyScreen,
    documents: papersCard,
    services: kept(servicesScreen),
    routines: kept(routinesScreen),
    affichage: kept(displayScreen),
  });
  kit().openScreen = openScreen;
  changes.addEventListener('change', () => refreshPage().catch(() => {}));
}
