const CAR_CARD_ROWS = { dues: 4, costs: 4, services: 3, documents: 3, charges: 4 };
const CAR_CARDS_PER_ROW = 3;
const CAR_TRIP_COLUMNS = 5;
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
function carSplitName(name) {
  const [, model, version] = name.match(/^(\S+ \S+)\s*(.*)$/) || [null, name, ''];
  return { model, version };
}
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
function carBuildShield(brand) {
  const shield = el('i');
  shield.style.setProperty('--ecusson', 'url("' + rkRenderBrandIcon(brand) + '")');
  return shield;
}
function carBuildBrandPicture(name) {
  const picture = el('span', 'rk-li-pic');
  picture.appendChild(createIcon('voiture'));
  const maker = name.split(' ')[0].toLowerCase();
  if (Object.hasOwn(CAR_MAKER_SITES, maker))
    rkApplyBrandBadge(picture, name, { domain: CAR_MAKER_SITES[maker] });
  return picture;
}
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
function carBuildSubjectCard({ part, title, side, content }) {
  const figure = typeof side === 'string' ? el('span', 'vt-total', side) : side;
  return rkCard({ part, halo: null, title, side: figure, content });
}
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
function carBuildCardRow(cards) {
  const known = cards.filter(Boolean);
  if (!known.length) return null;
  const row = el('div', 'vt-rang');
  known.forEach((card) => {
    row.appendChild(card);
  });
  return row;
}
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
