/*
 * Voiture: the car over the map of where it is parked, its commands just under it, then one card
 * per subject. Télécommande > Voiture is the same top of page (04b-car-remote.js). What a card
 * cannot show opens in a sheet. Exports: carBuildHero(data, options) and
 * renderCarOverviewBlock(block), the latter used by 00-registry.js. Depends on 04-car.js (readings,
 * rows, sheets), 04b-car-remote.js (commands) and 01l-wealth.js (columns).
 */
/** Rows a card shows before the rest opens in a sheet: cards side by side end on the same line. */
const CAR_CARD_ROWS = { dues: 4, costs: 4, services: 3, documents: 3, charges: 4 };
/** Few cards share one row, as wide as the screen; more make two rows. */
const CAR_CARDS_PER_ROW = 3;
/** Trips drawn as columns, the last ones. */
const CAR_TRIP_COLUMNS = 5;
/** Site of a maker, by the first word of the car's name: whose logo stands beside it. */
const CAR_MAKER_SITES = {
  alfa: 'alfaromeo.fr',
  audi: 'audi.fr',
  bmw: 'bmw.fr',
  byd: 'byd.com',
  citroën: 'citroen.fr',
  citroen: 'citroen.fr',
  cupra: 'cupraofficial.fr',
  dacia: 'dacia.fr',
  ds: 'dsautomobiles.fr',
  fiat: 'fiat.fr',
  ford: 'ford.fr',
  honda: 'honda.fr',
  hyundai: 'hyundai.com',
  jeep: 'jeep.fr',
  kia: 'kia.com',
  mazda: 'mazda.fr',
  mercedes: 'mercedes-benz.fr',
  'mercedes-benz': 'mercedes-benz.fr',
  mg: 'mgmotor.fr',
  mini: 'mini.fr',
  nissan: 'nissan.fr',
  opel: 'opel.fr',
  peugeot: 'peugeot.fr',
  polestar: 'polestar.com',
  renault: 'renault.fr',
  seat: 'seat.fr',
  skoda: 'skoda.fr',
  smart: 'smart.com',
  suzuki: 'suzuki.fr',
  tesla: 'tesla.com',
  toyota: 'toyota.fr',
  volkswagen: 'volkswagen.fr',
  volvo: 'volvocars.com',
  vw: 'volkswagen.fr',
};

/**
 * Splits the name of the car: « Renault Clio E-Tech 145 » is a model, then its version.
 * @param {string} name
 * @returns {{ model: string, version: string }}
 */
function carSplitName(name) {
  const [, model, version] = name.match(/^(\S+ \S+)\s*(.*)$/) || [null, name, ''];
  return { model, version };
}

/**
 * Opens the lasting facts of the car, only the ones we have.
 * @param {object} data - GET /car
 * @param {string} name - the car's name
 * @returns {void}
 */
function openCarFactsModal(data, name) {
  const state = data.etat || {};
  const vehicle = (data.carnet || {}).vehicule || {};
  const { model, version } = carSplitName(name);
  const withUnit = (value, unit) => (value == null ? '' : carFormatNumber(value) + unit);
  const driven = state.km != null && vehicle.km_achat ? state.km - vehicle.km_achat : null;
  const bought = [
    vehicle.achat ? rkShortDate(vehicle.achat) : '',
    withUnit(vehicle.km_achat, ' km'),
    vehicle.vendeur,
  ];
  rkOpenSheetModal({
    title: model,
    subtitle: 'Voiture',
    fill: (body) => {
      rkSheetRows(
        body,
        [
          { label: 'Version', value: version },
          { label: 'Immatriculation', value: vehicle.immatriculation },
          { label: 'Compteur', value: withUnit(state.km, ' km') },
          { label: 'Depuis l’achat', value: withUnit(driven, ' km') },
          { label: 'Achat', value: bought.filter(Boolean).join(' · ') },
          { label: 'Santé de la batterie', value: withUnit(state.sante_batterie, ' %') },
          { label: 'Batterie 12 V', value: withUnit(state.batterie_12v, ' %') },
        ],
        { list: true }
      );
    },
  });
}

/**
 * The shield of the car's brand, cut out in the ink of the theme.
 * @param {string} brand - a kept logo, or the site of the brand
 * @returns {HTMLElement}
 */
function carBuildShield(brand) {
  const shield = el('i');
  shield.style.setProperty('--ecusson', 'url("' + rkRenderBrandIcon(brand) + '")');
  return shield;
}

/**
 * The logo of the maker, for a car whose shield the page does not keep; a car without it.
 * @param {string} name - the car's name, which starts with its maker
 * @returns {HTMLElement}
 */
function carBuildBrandPicture(name) {
  const picture = el('span', 'rk-li-pic');
  picture.appendChild(createIcon('voiture'));
  const maker = name.split(' ')[0].toLowerCase();
  if (Object.hasOwn(CAR_MAKER_SITES, maker))
    rkApplyBrandBadge(picture, name, { domain: CAR_MAKER_SITES[maker] });
  return picture;
}

/**
 * The name of the car beside the shield of its brand, in the ink of the theme; it opens the facts.
 * @param {object} data - GET /car
 * @param {string} name - the car's name
 * @returns {HTMLElement}
 */
function carBuildNameplate(data, name) {
  const vehicle = (data.carnet || {}).vehicule || {};
  const km = (data.etat || {}).km;
  const nameplate = el('div', 'vt-marque');
  nameplate.appendChild(
    RK_OWNER.voiture.marque ? carBuildShield(RK_OWNER.voiture.marque) : carBuildBrandPicture(name)
  );
  const text = el('div');
  text.appendChild(el('b', null, carSplitName(name).model));
  const line = [vehicle.immatriculation, km == null ? '' : carFormatNumber(km) + '\u00a0km'];
  text.appendChild(el('small', null, line.filter(Boolean).join(' · ')));
  nameplate.appendChild(text);
  nameplate.appendChild(createIcon('chevron'));
  rkMakeFocusableAction(nameplate, () => {
    openCarFactsModal(data, name);
  });
  return nameplate;
}

/**
 * The reserves in figures: electric in green, fuel in orange, red when it runs low. Each says its
 * range when there are two; a single one has it just above.
 * @param {object} state - `etat` of GET /car
 * @returns {HTMLElement|null} null when no level is known
 */
function carBuildReserves(state) {
  const low = state.carburant != null && state.carburant < CAR_FUEL_ALERT_PERCENT;
  const reserves = [
    {
      name: 'Batterie',
      level: state.batterie,
      range: state.autonomie_elec,
      color: '--rk-o-vert',
    },
    {
      name: 'Essence',
      level: state.carburant,
      range: state.autonomie_carburant,
      color: low ? '--rk-rouge' : '--rk-o-feu',
    },
  ].filter((reserve) => reserve.level != null);
  if (!reserves.length) return null;
  const row = el('div', 'vt-niveaux');
  reserves.forEach(({ name, level, range, color }) => {
    const cell = el('div');
    const label = el('span', null, name);
    const dot = el('i');
    dot.style.background = 'var(' + color + ')';
    label.prepend(dot);
    cell.appendChild(label);
    cell.appendChild(el('b', null, carFormatNumber(level) + ' %'));
    if (range != null && reserves.length > 1)
      cell.appendChild(el('small', null, carFormatNumber(range) + ' km'));
    row.appendChild(cell);
  });
  return row;
}

/**
 * The top of both screens: name, range, states and reserves over the map. Without a position the
 * card is compact; a kept reading, when the bridge stops responding, is dated and shows no live
 * state.
 * @param {object} data - GET /car
 * @param {{ name: string, action?: HTMLElement|null }} options - `action`: the button beside the name
 * @returns {HTMLElement}
 */
function carBuildHero(data, { name, action }) {
  const state = data.etat || {};
  const connected = data.connexion === 'ok' || data.connexion === 'service';
  const states = carBuildStateBadges(data, state, connected);
  carAppendReadingAge(states, state, connected);
  const head = el('div', 'vt-tete');
  head.appendChild(carBuildNameplate(data, name));
  if (action) head.appendChild(action);
  const info = el('div', 'vt-infos');
  [
    head,
    carBuildAutonomy(state),
    states.children.length ? states : null,
    carBuildReserves(state),
    carConnectionBadge(data),
  ]
    .filter(Boolean)
    .forEach((part) => {
      info.appendChild(part);
    });
  const map = state.lat != null ? carRenderMap(state) : null;
  return rkCard({
    part: 'voiture',
    halo: null,
    className: 'vt-heros' + (map ? '' : ' sans-plan'),
    bare: true,
    content: [map, info],
  });
}

/**
 * A subject card: its title, its main figure on the right, its rows.
 * @param {{ part: string, title: string, side?: string|HTMLElement|null,
 *   content: HTMLElement|Array<HTMLElement|null> }} options - a text on the right is the main figure
 * @returns {HTMLElement}
 */
function carBuildSubjectCard({ part, title, side, content }) {
  const figure = typeof side === 'string' ? el('span', 'vt-total', side) : side;
  return rkCard({ part, halo: null, title, side: figure, content });
}

/**
 * « À prévoir »: the due dates, the next one first; one to check opens its sheet.
 * @param {object} data - GET /car
 * @returns {HTMLElement|null} null when nothing is planned, unless they are typed here (`saisie`)
 */
function carBuildDuesCard(data) {
  const dues = carSortedDues(data);
  if (!dues.length && !data.saisie) return null;
  const content = dues.length
    ? rkShortList({
        items: dues,
        build: carBuildDueRow,
        limit: CAR_CARD_ROWS.dues,
        more: 'Toutes les échéances',
        title: 'À prévoir',
      })
    : rkEmptyState('Contrôle technique, assurance, révision : rien de noté pour l’instant.');
  const side = data.saisie ? rkButton('Ajouter', { onClick: openCarAddDueModal }) : null;
  return carBuildSubjectCard({ part: 'prevoir', title: 'À prévoir', side, content });
}

/**
 * « Chaque mois »: the month's total, then one row per cost with its logo.
 * @param {Array<object>} costs - `couts` of GET /car
 * @returns {HTMLElement|null} null without a cost
 */
function carBuildCostsCard(costs) {
  if (!costs.length) return null;
  const cents = costs.reduce(
    (sum, cost) => sum + Math.round(Number(cost.montant || 0) * CAR_CENTS_PER_EURO),
    0
  );
  const content = rkShortList({
    items: costs,
    build: carBuildCostRow,
    limit: CAR_CARD_ROWS.costs,
    more: 'Tous les coûts',
    title: 'Chaque mois',
  });
  const side = carFormatEuros(cents / CAR_CENTS_PER_EURO);
  return carBuildSubjectCard({ part: 'couts', title: 'Chaque mois', side, content });
}

/**
 * The rows of a history, the latest first.
 * @param {Array<object>} items - oldest first, as the bridge gives them
 * @param {(item: object) => HTMLElement} build
 * @returns {HTMLElement}
 */
function carBuildHistoryList(items, build) {
  const list = el('ul', 'rk-liste');
  items
    .slice()
    .reverse()
    .forEach((item) => {
      list.appendChild(build(item));
    });
  return list;
}

/**
 * « Tes trajets »: the last ones as columns, green without petrol, orange with. The sheet lists them,
 * then the charges.
 * @param {Array<object>} trips - `trajets` of GET /car, oldest first
 * @param {Array<object>} charges - `charges` of GET /car, oldest first
 * @returns {HTMLElement|null} null without a trip
 */
function carBuildTripsCard(trips, charges) {
  if (!trips.length) return null;
  const shown = trips.slice(-CAR_TRIP_COLUMNS);
  const distance = shown.reduce((sum, trip) => sum + Number(trip.distance || 0), 0);
  const chart = buildWealthChart(
    'rk-o-vert',
    shown.map((trip) => ({
      label: RK_DAYS_SHORT[new Date(carToIsoDate(trip.start_at)).getDay()],
      value: Number(trip.distance || 0),
      text: carFormatNumber(trip.distance),
      color: trip.consumption_fuel_km ? 'rk-o-feu' : null,
      main: true,
    }))
  );
  const title = charges.length ? 'Trajets et charges' : 'Tes trajets';
  const more = rkMoreList({
    label: title,
    title,
    fill: (body) => {
      body.appendChild(carBuildHistoryList(trips, carBuildTripRow));
      if (!charges.length) return;
      const heading = el('div', 'rk-col-t');
      heading.appendChild(el('b', null, 'Tes charges'));
      body.appendChild(heading);
      body.appendChild(carBuildHistoryList(charges, carBuildChargeRow));
    },
  });
  return carBuildSubjectCard({
    part: 'trajets',
    title: 'Tes trajets',
    side: carFormatNumber(distance) + ' km',
    content: [chart, more],
  });
}

/**
 * « Tes charges », only while no trip is known: otherwise they are in the sheet of the trips.
 * @param {Array<object>} charges - `charges` of GET /car, oldest first
 * @returns {HTMLElement|null} null without a charge
 */
function carBuildChargesCard(charges) {
  if (!charges.length) return null;
  const content = rkShortList({
    items: charges.slice().reverse(),
    build: carBuildChargeRow,
    limit: CAR_CARD_ROWS.charges,
    more: 'Toutes les charges',
    title: 'Tes charges',
  });
  return carBuildSubjectCard({ part: 'charges', title: 'Tes charges', content });
}

/**
 * « Carnet d’entretien »: the last services, and the button that notes one.
 * @param {Array<object>} services - `carnet.entretiens` of GET /car
 * @returns {HTMLElement}
 */
function carBuildLogbookCard(services) {
  const latestFirst = services
    .slice()
    .sort((first, second) => String(second.date).localeCompare(String(first.date)));
  const content = services.length
    ? rkShortList({
        items: latestFirst,
        build: carBuildServiceRow,
        limit: CAR_CARD_ROWS.services,
        more: 'Tout le carnet',
        title: 'Carnet d’entretien',
      })
    : rkEmptyState('Rien de noté pour l’instant.');
  const side = rkButton('Ajouter', { onClick: openCarAddServiceModal });
  return carBuildSubjectCard({ part: 'carnet', title: 'Carnet d’entretien', side, content });
}

/**
 * « Papiers »: one row per document, which opens it.
 * @param {Array<object>} docs - `documents` of GET /car
 * @returns {HTMLElement|null} null without a document
 */
function carBuildDocumentsCard(docs) {
  if (!docs.length) return null;
  const content = rkShortList({
    items: carDocumentEntries(docs),
    build: carBuildDocumentRow,
    limit: CAR_CARD_ROWS.documents,
    more: 'Tous les papiers',
    title: 'Papiers',
  });
  return carBuildSubjectCard({ part: 'papiers', title: 'Papiers', content });
}

/**
 * Cards side by side, as many columns as there are cards.
 * @param {Array<HTMLElement|null>} cards - null for a subject without data
 * @returns {HTMLElement|null} null when no card remains
 */
function carBuildCardRow(cards) {
  const known = cards.filter(Boolean);
  if (!known.length) return null;
  const row = el('div', 'vt-rang');
  known.forEach((card) => {
    row.appendChild(card);
  });
  return row;
}

/**
 * Fills the Voiture screen: the car, its commands, then its subjects.
 * @param {HTMLElement} page
 * @param {object} data - GET /car
 * @param {{ name: string, refresh: { timer: number|null } }} options
 * @returns {void}
 */
function carFillOverview(page, data, options) {
  const trips = data.trajets || [];
  const charges = data.charges || [];
  carFillTop(page, data, options);
  const followed = [
    carBuildDuesCard(data),
    carBuildCostsCard(data.couts || []),
    trips.length ? carBuildTripsCard(trips, charges) : carBuildChargesCard(charges),
  ].filter(Boolean);
  const kept = [
    carBuildLogbookCard((data.carnet || {}).entretiens || []),
    carBuildDocumentsCard(data.documents || []),
  ].filter(Boolean);
  const isOneRow = followed.length + kept.length <= CAR_CARDS_PER_ROW;
  (isOneRow ? [[...followed, ...kept]] : [followed, kept])
    .map(carBuildCardRow)
    .filter(Boolean)
    .forEach((row) => {
      page.appendChild(row);
    });
}

/**
 * Block "voiture_tete": the whole Voiture screen, redrawn on each reading.
 * @param {object} block - its title is the name of the car
 * @returns {HTMLElement}
 */
function renderCarOverviewBlock(block) {
  const refresh = { timer: null };
  const page = carCreateBlock(
    'vt-page',
    (container, data) => {
      container.classList.remove('carte');
      carFillOverview(container, data, { name: block.titre || 'Voiture', refresh });
    },
    {
      explains: true,
      guess: [
        { cards: [[4]] },
        { tiles: 6, perRow: 3 },
        { cards: [[4], [4], [4]] },
        { cards: [[3], [3]] },
      ],
    }
  );
  page.classList.add('pat');
  return page;
}
