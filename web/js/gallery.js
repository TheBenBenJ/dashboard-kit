/** All the services as squares, by brand: those plugged in, those the machine has, and all that can be added. */

import { store } from './api.js';
import { BrandPanel, broughtBy, connectionsOfBrand, foundOf, preparedOf } from './brands.js';
import { searchMachine } from './connect.js';
import { card, el } from './dom.js';
import { logoOf, lookOf } from './looks.js';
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

function square(item, { isPlugged = false, text = broughtBy(item.ways) } = {}) {
  const logo = el('span', { class: 'kit-carre-logo' }, logoOf(item, item.ways[0].capability));
  if (!isPlugged) logo.append(el('i', { class: 'kit-carre-plus' }, '+'));
  const label = `${isPlugged ? 'Ouvrir' : 'Brancher'} ${item.name}`;
  return el(
    'button',
    {
      type: 'button',
      class: 'kit-carre',
      'aria-label': label,
      title: item.name,
      onclick: () => openBrand(item),
    },
    logo,
    el('strong', {}, item.name),
    el('small', {}, text),
  );
}

const squares = (items) => el('div', { class: 'kit-carres' }, items);

/** Each brand goes where the person will look for it first. */
function sorted() {
  const groups = { begun: [], plugged: [], found: [], left: [] };
  for (const item of store.state.brands) {
    if (preparedOf(item).length) groups.begun.push(item);
    else if (connectionsOfBrand(item.id).length) groups.plugged.push(item);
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

const pluggedIn = (item) => ({ isPlugged: true, text: stateOf(connectionsOfBrand(item.id)) });

/** The gallery. What the machine has takes a moment to be known: its squares then move up, and what is typed stays. */
export function gallery() {
  const others = new Others();
  const above = el('div', { class: 'kit-stack' });
  const draw = () => {
    const { begun, plugged, found, left } = sorted();
    const cards = [
      part('À compléter', begun, { halo: 'rappels', mark: 'rk-horloge' }),
      part('Branchés', plugged, { halo: 'agenda', mark: 'prise' }, pluggedIn),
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
