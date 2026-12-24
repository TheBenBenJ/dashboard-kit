/** What the kit adds to the page: its settings screens, the sources of each card, and the way out. */

import { capability, changes, connectionsOf, post, provider, reload, store } from './api.js';
import { CapabilityPanel } from './connect.js';
import { displayScreen } from './display.js';
import { el, notify } from './dom.js';
import { lookOf, sheetPicture } from './looks.js';
import { routinesScreen } from './routines.js';
import { servicesScreen } from './services.js';
import { kit, openScreen, ui } from './ui.js';

/** The page keeps its own copy of what it says about the person. */
export function refreshProfile() {
  const { name, logos } = store.state.preferences;
  Object.assign(kit().profile, { name, logos, title: name && `de ${name}` });
}

/** The page reads its data again at once, although somebody is using it: the change is theirs. */
function refreshPage() {
  window.RK_AWAIT_UPDATE = Date.now();
  window.rkProbe?.();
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

/** A screen nothing feeds yet: what to plug in. */
function emptyScreen({ besoin: id, attente: isWaiting }) {
  const { label } = capability(id);
  const isPlugged = connectionsOf(id).length > 0;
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

/** The services in use that ask to be named next to their data. */
function creditsOf(id) {
  const plugged = connectionsOf(id).filter((connection) => !connection.muted);
  const credits = plugged.map((connection) => provider(connection.provider).credit).filter(Boolean);
  return [...new Map(credits.map((credit) => [credit.name, credit])).values()];
}

async function signOut() {
  await post('/api/logout').catch(() => {});
  window.location.reload();
}

/** Whether something is being chosen or typed in a screen: it is not drawn again under the fingers. */
const isInUse = (host) =>
  host.querySelector('[data-open]') !== null ||
  [...host.querySelectorAll('input[type=password]')].some((input) => input.value);

/**
 * A screen of the settings. The page draws itself again whenever its data changes, even while the person is away
 * creating an application on another site: the screen stays the same element, and what is typed in it stays too.
 */
function kept(screen) {
  const host = el('div', { class: 'kit-ecran' });
  let drawn = '';
  const draw = () => {
    drawn = JSON.stringify(store.state);
    host.replaceChildren(screen());
  };
  const refresh = () =>
    reload()
      .then(() => {
        if (!isInUse(host) && drawn !== JSON.stringify(store.state)) draw();
      })
      .catch((error) => notify(error.message));
  new IntersectionObserver(([entry]) => entry.isIntersecting && refresh()).observe(host);
  return () => {
    if (drawn) refresh();
    else draw();
    return host;
  };
}

export function plugScreens() {
  refreshProfile();
  Object.assign(kit(), { creditsOf, openSources, signOut });
  Object.assign(kit().screens, {
    vide: emptyScreen,
    services: kept(servicesScreen),
    routines: kept(routinesScreen),
    affichage: kept(displayScreen),
  });
  kit().openScreen = openScreen;
  changes.addEventListener('change', refreshPage);
}
