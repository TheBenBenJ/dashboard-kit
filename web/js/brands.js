/** One brand and all it can bring: iCloud holds mails, an agenda, files and notes. */

import { capability, engineSources, IN_ENGINE, provider, store } from './api.js';
import { dependsOn, openChore } from './chores.js';
import { CapabilityPanel, foundOnMachine } from './connect.js';
import { actionButton, actions, button, heading, list, row } from './dom.js';
import { lookOf } from './looks.js';

export const brand = (id) => store.state.brands.find((item) => item.id === id);
export const connectionsOfBrand = (id) => store.state.connections.filter((c) => c.brand === id);

/** Whether a choice of a form is this way of a brand. */
const matches = (way, { provider: id, settings }) =>
  way.provider === id &&
  Object.entries(way.settings).every(([key, value]) => settings[key] === value);

/** What the machine has of a brand and the dashboard does not use. */
export const foundOf = ({ ways }) =>
  foundOnMachine().filter((found) => ways.some((way) => matches(way, found)));

/** What a brand was begun with, by an agent or a search, and still misses. */
export const preparedOf = ({ ways }) =>
  store.state.prepared.filter((item) => ways.some((way) => matches(way, item)));

const labelOf = (id) => capability(id).label;

/** What the modules of the program use of a brand: the kit may still plug it in, for its own routines. */
const usedOf = (id) => engineSources().used[id] ?? [];

/** All that works of a brand without a connection of the kit, by its name on the page. */
export const engineLabels = (id) => [
  ...new Set([...(engineSources().brands[id] ?? []), ...usedOf(id).map(labelOf)]),
];

/** What some services or ways bring, each said once: « Mails, Agenda ». */
export const broughtBy = (items) =>
  [...new Set(items.map((item) => labelOf(item.capability)))].join(', ');

/** The panel of a brand, in its sheet: its services, and what else the same account brings. */
export class BrandPanel extends CapabilityPanel {
  constructor(id, dismiss) {
    super(id);
    this.dismiss = dismiss;
    this.show(this.rest(), this.first());
  }

  get brand() {
    return brand(this.id);
  }

  /** A brand that does one thing opens on its form: there is nothing to choose. */
  rest() {
    const { ways } = this.brand;
    const known = [foundOf(this.brand), preparedOf(this.brand), usedOf(this.id)];
    const isSimple = ways.length === 1 && !known.some((items) => items.length);
    return isSimple && !connectionsOfBrand(this.id).length ? 'form' : 'list';
  }

  first() {
    const [way] = this.brand.ways;
    return { provider: provider(way.provider), settings: way.settings };
  }

  show(view, details = view === 'form' ? this.first() : {}) {
    super.show(view, details);
  }

  /** The sheet already says the name of the brand. */
  formTitle(chosen) {
    return chosen.name !== this.brand.name && super.formTitle(chosen);
  }

  leave() {
    if (this.rest() === 'form') this.dismiss?.();
    else this.show('list');
  }

  list() {
    const plugged = connectionsOfBrand(this.id);
    const isPlugged = (way) =>
      plugged.some((item) => matches(way, { provider: item.provider, settings: item.settings }));
    const others = this.brand.ways.filter((way) => !isPlugged(way));
    const active = this.activeView();
    this.found = foundOf(this.brand);
    return [
      this.preparedView(),
      active,
      plugged.length > 0 && list(plugged.map((item) => this.pluggedRow(item))),
      this.foundView(),
      others.length > 0 && (active || plugged.length > 0) && heading(this.othersTitle(others)),
      others.length > 0 && list(others.map((way) => this.wayRow(way))),
      plugged.length > 0 &&
        others.length < this.brand.ways.length &&
        actions(button('Brancher un autre compte', () => this.show('choose'))),
      ...this.chores(),
    ];
  }

  /** What a module uses serves the module alone: the same thing is added for the routines of the kit. */
  othersTitle(others) {
    const used = usedOf(this.id);
    return others.every((way) => used.includes(way.capability)) ? 'Pour tes routines' : 'À ajouter';
  }

  activeView() {
    const rows = usedOf(this.id).map((id) =>
      row({ picture: lookOf(id).mark, title: labelOf(id), texts: [IN_ENGINE] }),
    );
    return rows.length > 0 && list(rows);
  }

  /** The routines that act on this service: what it allows, besides its screens. */
  chores() {
    const ids = new Set(this.brand.ways.map((way) => way.provider));
    const allowed = store.state.chores.filter((chore) =>
      chore.needs.some((need) => need.providers.some((id) => ids.has(id))),
    );
    if (!allowed.length) return [];
    const open = (chore) => {
      this.dismiss?.();
      openChore(chore);
    };
    const line = (chore) =>
      row({
        picture: 'rk-horloge',
        title: chore.name,
        texts: [chore.summary, dependsOn(chore)],
        onOpen: () => open(chore),
      });
    return [heading('Routines à installer'), list(allowed.map(line))];
  }

  /** Every way again, for a second account. */
  choose() {
    return [
      list(this.brand.ways.map((way) => this.wayRow({ ...way, like: '' }))),
      actions(button('Retour', () => this.show('list'))),
    ];
  }

  prepared() {
    return preparedOf(this.brand);
  }

  /** One of its services, named by what it brings: its brand is the title of the sheet. */
  pluggedRow(connection) {
    const label = labelOf(connection.capability);
    const isNamed = ![this.brand.name, provider(connection.provider).name].includes(
      connection.name,
    );
    return this.serviceRow(connection, {
      picture: lookOf(connection.capability).mark,
      logo: false,
      title: isNamed ? `${label}, ${connection.name}` : label,
    });
  }

  /** One thing the brand can bring. The access already given to a sister service serves again, in one touch. */
  wayRow(way) {
    const chosen = provider(way.provider);
    const twins = this.brand.ways.filter((item) => item.capability === way.capability);
    const { duration, cost } = chosen.guide;
    const add =
      way.like &&
      actionButton('Ajouter', () => this.plug({ ...way, name: this.brand.name }), {
        busy: 'Essai…',
      });
    if (add) keepToItself(add.control);
    return row({
      picture: lookOf(way.capability).mark,
      title: labelOf(way.capability),
      texts: [
        twins.length > 1 && chosen.name,
        add ? 'Avec l’accès que tu as déjà donné' : `${duration} · ${cost}`,
      ],
      trailing: add?.control,
      onOpen: () => this.show('form', { provider: chosen, settings: way.settings }),
    });
  }
}

/** The button of a line that opens something else: a touch on it is not one on the line. */
function keepToItself(control) {
  const { onclick } = control;
  control.onclick = (event) => {
    event.stopPropagation();
    onclick(event);
  };
}
