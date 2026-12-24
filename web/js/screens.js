/** What the kit adds to the page: its settings screens, the sources of each card, and the way out. */

import { capability, connectionsOf, post, provider, reload, store } from './api.js';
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

/** The page reads its data again: something was plugged in, changed or taken away. */
export const refreshPage = () => window.rkProbe?.();

/** What feeds a card: its services, each with its switch, and the way to plug another one in. */
async function openSources(id) {
  await reload().catch((error) => notify(error.message));
  const { label } = capability(id);
  ui().rkOpenSheetModal({
    title: 'Choisir les sources',
    subtitle: label,
    picture: sheetPicture(id),
    halo: lookOf(id).halo,
    fill: (area) => area.append(new CapabilityPanel(id, refreshPage).node),
  });
}

/** A screen nothing feeds yet: what to plug in. */
function emptyScreen(host, { besoin: id, attente: isWaiting }) {
  const { label } = capability(id);
  const isPlugged = connectionsOf(id).length > 0;
  const text = isWaiting
    ? 'Tes services sont branchés, mais ils n’ont encore rien donné.'
    : 'Aucun service branché pour l’instant.';
  host.append(
    ui().rkCard({
      title: label,
      halo: lookOf(id).halo,
      mark: lookOf(id).mark,
      content: [
        ui().rkEmptyState(text),
        el(
          'div',
          { class: 'kit-actions' },
          ui().rkButton(isPlugged ? 'Voir les sources' : 'Brancher un service', {
            primary: !isPlugged,
            onClick: () => openSources(id),
          }),
        ),
      ],
    }),
  );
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

/** Draws a screen of the kit from a fresh state: the page keeps it for a while. */
const drawn = (screen) => (host) => {
  host.append(screen());
  reload()
    .then(() => host.replaceChildren(screen()))
    .catch((error) => notify(error.message));
};

export function plugScreens() {
  refreshProfile();
  Object.assign(kit(), { creditsOf, openSources, signOut });
  Object.assign(kit().screens, {
    vide: emptyScreen,
    services: drawn(servicesScreen),
    routines: drawn(routinesScreen),
    affichage: drawn(displayScreen),
  });
  kit().openScreen = openScreen;
}
