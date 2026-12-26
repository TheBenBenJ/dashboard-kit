const CAR_CARD_ROWS = { dues: 4, costs: 4, services: 3, documents: 3, charges: 4 };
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
    carBuildBrandPicture(name)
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
function carBuildCardRow(cards) {
  const known = cards.filter(Boolean);
  if (!known.length) return null;
  const row = el('div', 'vt-rang');
  known.forEach((card) => {
    row.appendChild(card);
  });
  return row;
}
