/** All that fills the dashboard, as squares: the brands plugged in, the person's documents, then all that can be added. */

import { engineSources, store } from './api.js';
import {
  BrandPanel,
  broughtBy,
  connectionsOfBrand,
  engineLabels,
  foundOf,
  preparedOf,
} from './brands.js';
import { searchMachine } from './connect.js';
import { card, el } from './dom.js';
import { logoOf, lookOf } from './looks.js';
import { holds, openPart, recordsOf } from './parts.js';
import { ui } from './ui.js';

/** What a square says of the services of a brand: what they bring, unless one of them needs the person. */
function stateOf(services) {
  if (services.some((item) => !item.authorised)) return 'À autoriser';
  if (services.some((item) => item.error && !item.muted)) return 'Ne répond pas';
  return services.every((item) => item.muted) ? 'Coupé' : broughtBy(services);
}

function openBrand(item) {
  const [{ capability }] = item.ways;
  ui().rkOpenSheetModal({
    title: item.name,
    subtitle: broughtBy(item.ways),
    picture: el('i', { class: 'rk-li-pic kit-fiche-logo' }, logoOf(item, capability)),
    halo: lookOf(capability).halo,
    fill: (area, dismiss) => area.append(new BrandPanel(item.id, dismiss).node),
  });
}

/** A brand the program reads itself: the kit would read it a second time. */
function openEngineBrand(item, labels) {
  const [{ capability }] = item.ways;
  ui().rkOpenSheetModal({
    title: item.name,
    subtitle: labels.join(', '),
    picture: el('i', { class: 'rk-li-pic kit-fiche-logo' }, logoOf(item, capability)),
    halo: lookOf(capability).halo,
    fill: (area, dismiss) =>
      area.append(
        el(
          'div',
          { class: 'kit-stack' },
          el(
            'p',
            { class: 'note' },
            'Déjà configuré directement dans le moteur du Dashboard : il reste actif et à jour ici. ' +
              'Ne le rebranche pas dans le kit tant que le moteur le lit lui-même, pour éviter deux collectes ' +
              'ou un conflit de jeton.',
          ),
          el('div', {}, ui().rkButton('Fermer', { primary: true, onClick: dismiss })),
        ),
      ),
  });
}

/** One square: a picture, a name, what it says, and a « + » when there is something to add. */
function tile({ name, picture, text, verb, isNew, onOpen }) {
  const logo = el('span', { class: 'kit-carre-logo' }, picture);
  if (isNew) logo.append(el('i', { class: 'kit-carre-plus' }, '+'));
  return el(
    'button',
    {
      type: 'button',
      class: 'kit-carre',
      'aria-label': `${verb} ${name}`,
      title: name,
      onclick: onOpen,
    },
    logo,
    el('strong', {}, name),
    el('small', {}, text),
  );
}

const square = (item, { isPlugged = false, text = broughtBy(item.ways) } = {}) =>
  tile({
    name: item.name,
    picture: logoOf(item, item.ways[0].capability),
    text,
    verb: isPlugged ? 'Ouvrir' : 'Brancher',
    isNew: !isPlugged,
    onOpen: () => openBrand(item),
  });

/** A part the person fills with their documents: there is no service to plug in. */
function partSquare({ id, label }) {
  const hasRecords = store.state.connections.some((item) => item.capability === id && item.records);
  const fromEngine = engineSources().parts[id];
  const isNew = !hasRecords && !fromEngine;
  return tile({
    name: label,
    picture: logoOf({ name: label }, id),
    text: hasRecords ? holds(id) : fromEngine || holds(id),
    verb: isNew ? 'Remplir' : 'Ouvrir',
    isNew,
    onOpen: () => openPart(id),
  });
}

const squares = (items) => el('div', { class: 'kit-carres' }, items);

/** Each brand goes where the person will look for it first. */
function sorted() {
  const groups = { begun: [], plugged: [], engine: [], found: [], left: [] };
  for (const item of store.state.brands) {
    if (preparedOf(item).length) groups.begun.push(item);
    else if (connectionsOfBrand(item.id).length) groups.plugged.push(item);
    else if (engineLabels(item.id).length) groups.engine.push(item);
    else if (foundOf(item).length) groups.found.push(item);
    else groups.left.push(item);
  }
  return groups;
}

const plain = (text) =>
  text
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase();

/** The brands not plugged in, and a field that finds one by its name or by what it brings. */
class Others {
  constructor() {
    this.items = [];
    this.asked = '';
    this.grid = squares([]);
    this.nothing = el('p', { class: 'note', hidden: true }, 'Aucun service à ce nom.');
    const onInput = (text) => {
      this.asked = plain(text);
      this.draw();
    };
    const search = ui().rkSearchField({ label: 'Chercher un service', onInput });
    this.node = card('À brancher', [search, this.grid, this.nothing], {
      halo: 'reglages',
      mark: 'prise',
    });
  }

  show(items) {
    this.items = items;
    this.draw();
  }

  draw() {
    const isAsked = (item) => plain(`${item.name} ${broughtBy(item.ways)}`).includes(this.asked);
    const found = this.items.filter(isAsked);
    this.grid.replaceChildren(...found.map((item) => square(item)));
    this.nothing.hidden = found.length > 0;
  }
}

/** Some squares under a title, or nothing. */
const part = (title, items, look, options = () => ({})) =>
  items.length > 0 && card(title, squares(items.map((item) => square(item, options(item)))), look);

/** The parts made from what the person brings. */
function filledByHand() {
  const parts = store.state.capabilities.filter((item) => recordsOf(item.id));
  const look = { halo: 'fichiers', mark: 'papiers' };
  return (
    parts.length > 0 && card('À partir de tes documents', squares(parts.map(partSquare)), look)
  );
}

const pluggedIn = (item) => ({ isPlugged: true, text: stateOf(connectionsOfBrand(item.id)) });

const inEngine = (item) => {
  const labels = engineLabels(item.id);
  const isRead = item.id in engineSources().brands;
  return tile({
    name: item.name,
    picture: logoOf(item, item.ways[0].capability),
    text: labels.join(', '),
    verb: 'Voir',
    isNew: false,
    onOpen: () => (isRead ? openEngineBrand(item, labels) : openBrand(item)),
  });
};

const engineCard = (items) =>
  items.length > 0 &&
  card('Actifs dans le moteur', squares(items.map(inEngine)), { halo: 'agenda', mark: 'prise' });

/** The gallery. What the machine has takes a moment to be known: its squares then move up, and what is typed stays. */
export function gallery() {
  const others = new Others();
  const above = el('div', { class: 'kit-stack' });
  const draw = () => {
    const { begun, plugged, engine, found, left } = sorted();
    const cards = [
      part('À compléter', begun, { halo: 'rappels', mark: 'rk-horloge' }),
      part('Branchés', plugged, { halo: 'agenda', mark: 'prise' }, pluggedIn),
      engineCard(engine),
      filledByHand(),
      part('Déjà sur cette machine', found, { halo: 'lecture', mark: 'sparkles' }),
    ];
    above.replaceChildren(...cards.filter(Boolean));
    above.hidden = !above.childElementCount;
    others.show(left);
    return found.length;
  };
  const known = draw();
  Promise.all(store.state.capabilities.map((item) => searchMachine(item.id))).then(() => {
    if (sorted().found.length !== known) draw();
  });
  return el('div', { class: 'kit-stack' }, above, others.node);
}
