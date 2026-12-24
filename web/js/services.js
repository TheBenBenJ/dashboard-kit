/** The services: one card per thing the dashboard shows, with what feeds it. */

import { store } from './api.js';
import { CapabilityPanel } from './connect.js';
import { card, columns } from './dom.js';
import { lookOf } from './looks.js';
import { refreshPage } from './screens.js';

export function servicesScreen() {
  const cards = store.state.capabilities.map((item) =>
    card(item.label, new CapabilityPanel(item.id, refreshPage).node, lookOf(item.id)),
  );
  return columns(
    cards.filter((_, index) => index % 2 === 0),
    cards.filter((_, index) => index % 2 === 1),
  );
}
