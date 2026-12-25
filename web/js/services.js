/** The services, seen by brand or by what they feed. */

import { store } from './api.js';
import { CapabilityPanel } from './connect.js';
import { card, columns, el } from './dom.js';
import { gallery } from './gallery.js';
import { lookOf } from './looks.js';
import { ui } from './ui.js';

const VIEWS = [
  { value: 'brands', label: 'Par service' },
  { value: 'parts', label: 'Par rubrique' },
];
let chosen = VIEWS[0].value; // until the page is left

/** One card per thing the dashboard shows, with what feeds it. */
function parts() {
  const cards = store.state.capabilities.map((item) =>
    card(item.label, new CapabilityPanel(item.id).node, lookOf(item.id)),
  );
  return columns(
    cards.filter((_, index) => index % 2 === 0),
    cards.filter((_, index) => index % 2 === 1),
  );
}

export function servicesScreen() {
  const place = el('div');
  const draw = () => place.replaceChildren(chosen === 'brands' ? gallery() : parts());
  const views = ui().rkMiniSegments(
    VIEWS,
    chosen,
    (value) => {
      chosen = value;
      draw();
    },
    { label: 'Voir les services' },
  );
  draw();
  return el('div', { class: 'kit-stack' }, el('div', {}, views), place);
}
