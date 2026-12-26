const CAR_MS_PER_DAY = 864e5;
const CAR_MAP_ZOOM = 15;
const CAR_MAP_TILE_SIZE_PX = 256;
const CAR_MAP_TILES_LEFT = 2;
const CAR_MAP_TILES_ABOVE = 2;
const CAR_FUEL_ALERT_PERCENT = 15;
const CAR_UNDATED_SORT_DAYS = -1e6;
const CAR_MINUTES_PER_HOUR = 60;
const CAR_ISO_DATE_LENGTH = 10;
const CAR_NOON_HOUR = 12;
const CAR_DEGREES_PER_HALF_TURN = 180;
const CAR_DEGREES_PER_TURN = 360;
const CAR_CENTS_PER_EURO = 100;
const CAR_REVISION_PATTERN = /^révision/i;
const CAR_DUE_PICTOS = {
  ct: 'vt-cle',
  revision: 'vt-cle',
  assurance: 'rk-bouclier',
  garantie: 'papiers',
};
const CAR_DUE_WORDS = [
  { pattern: /contrôle|révision|vidange|pneu|courroie|frein/i, picto: 'vt-cle' },
  { pattern: /assur/i, picto: 'rk-bouclier' },
  { pattern: /garantie|carte grise|vignette/i, picto: 'papiers' },
];
const CAR_COST_PICTOS = [
  { pattern: /assur/i, picto: 'rk-bouclier' },
  { pattern: /emprunt|crédit/i, picto: 'euro' },
  { pattern: /carburant/i, picto: 'rk-carburant' },
  { pattern: /borne|recharge/i, picto: 'rk-eclair' },
];
function carFormatDuration(iso) {
  const match = /^PT(?:(\d+)H)?(?:(\d+)M)?/.exec(iso || '');
  if (!match) return null;
  const [, hours, minutes] = match;
  if (!hours && !minutes) return null;
  return rkMinutes(+(hours || 0) * CAR_MINUTES_PER_HOUR + +(minutes || 0));
}
function formatDay(dateText) {
  const isoDate = toIsoDate(dateText);
  return isNaN(new Date(isoDate)) ? '' : rkShortDate(isoDate, 'date');
}
function formatMoment(dateText) {
  const isoDate = toIsoDate(dateText);
  return isNaN(new Date(isoDate)) ? '' : rkShortDate(isoDate);
}
function carFormatNumber(value) {
  return value == null ? '—' : formatNumber(Math.round(value));
}
function carFormatEuros(amount) {
  return formatNumber(amount, Number(amount) % 1 ? 2 : 0) + ' €';
}
function carDoorsSummary(state) {
  const doors = state && state.portes;
  if (!doors || !doors.length) return null;
  return doors.indexOf('Locked') >= 0 || doors.indexOf('SuperLocked') >= 0
    ? 'Verrouillée'
    : 'Déverrouillée';
}
function carChargeSummary(state) {
  if (!state) return '';
  if (state.charge === 'InProgress')
    return (
      'En charge' +
      (carFormatDuration(state.charge_reste)
        ? ', encore ' + carFormatDuration(state.charge_reste)
        : '')
    );
  if (state.charge === 'Finished' && state.branchee) return 'Charge terminée';
  if (state.branchee) return 'Branchée';
  return 'Débranchée';
}
function hideEnclosingBlock(element, hide) {
  setTimeout(() => {
    const enclosingBlock = element.closest && element.closest('.bloc');
    if (enclosingBlock) enclosingBlock.style.display = hide ? 'none' : '';
  }, 0);
}
function carWithBrandLogo(row, text) {
  rkApplyBrandBadge(row.querySelector('.rk-li-pic'), text);
  return row;
}
function toIsoDate(dateText) {
  return String(dateText || '').replace(/^(\d{4}-\d{2}-\d{2}) /, '$1T');
}
function carFormatWhen(dateText) {
  const shortDate = rkShortDate(toIsoDate(dateText));
  return shortDate ? shortDate + ' · ' + rkShortDate(toIsoDate(dateText), 'rel') : '';
}
function carMapLink(position) {
  return 'https://maps.apple.com/?q=' + position.lat + ',' + position.lon;
}
function carBuildMapTiles(tileX, tileY) {
  const firstTileX = Math.floor(tileX);
  const firstTileY = Math.floor(tileY);
  const tiles = el('div', 'vt-carte-t');
  for (let dy = -CAR_MAP_TILES_ABOVE; dy <= CAR_MAP_TILES_ABOVE; dy++)
    for (let dx = -CAR_MAP_TILES_LEFT; dx <= CAR_MAP_TILES_LEFT; dx++) {
      const image = el('img');
      image.alt = '';
      image.loading = 'lazy';
      image.src =
        'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/' +
        'World_Light_Gray_Base/MapServer/tile/' +
        CAR_MAP_ZOOM +
        '/' +
        (firstTileY + dy) +
        '/' +
        (firstTileX + dx);
      image.style.left = (dx + CAR_MAP_TILES_LEFT) * CAR_MAP_TILE_SIZE_PX + 'px';
      image.style.top = (dy + CAR_MAP_TILES_ABOVE) * CAR_MAP_TILE_SIZE_PX + 'px';
      tiles.appendChild(image);
    }
  tiles.style.transform =
    'translate(calc(-' +
    ((tileX - firstTileX + CAR_MAP_TILES_LEFT) * CAR_MAP_TILE_SIZE_PX).toFixed(1) +
    'px + 0px),calc(-' +
    ((tileY - firstTileY + CAR_MAP_TILES_ABOVE) * CAR_MAP_TILE_SIZE_PX).toFixed(1) +
    'px + 0px))';
  return tiles;
}
function carRenderMap(position, options) {
  options = options || {};
  const tileCount = Math.pow(2, CAR_MAP_ZOOM);
  const latRad = (position.lat * Math.PI) / CAR_DEGREES_PER_HALF_TURN;
  const tileX = ((position.lon + CAR_DEGREES_PER_HALF_TURN) / CAR_DEGREES_PER_TURN) * tileCount;
  const tileY = ((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2) * tileCount;
  const link = el('a', 'vt-carte' + (options.point ? ' point' : ''));
  link.href = options.lien || carMapLink(position);
  link.target = '_blank';
  link.rel = 'noopener';
  link.setAttribute('aria-label', options.aide || 'Voir la position sur la carte');
  link.appendChild(carBuildMapTiles(tileX, tileY));
  const marker = el('i', 'vt-repere');
  if (!options.point) marker.appendChild(createIcon('voiture'));
  link.appendChild(marker);
  if (!options.point) link.appendChild(el('span', 'vt-carte-l', 'Voir sur la carte'));
  return link;
}
function carBuildAutonomy(state) {
  if (state.autonomie_elec == null && state.autonomie_carburant == null) return null;
  const autonomy = el('div', 'vt-auto');
  autonomy.appendChild(
    el(
      'b',
      null,
      carFormatNumber((state.autonomie_elec || 0) + (state.autonomie_carburant || 0)) + ' km'
    )
  );
  autonomy.appendChild(el('span', null, 'd’autonomie'));
  return autonomy;
}
function carBuildStateBadges(data, state, connected) {
  const states = el('div', 'vt-etats');
  if (!connected) return states;
  const isCharging = state.charge === 'InProgress';
  const doors = carDoorsSummary(state);
  if (isCharging || state.branchee)
    states.appendChild(rkStatusBadge(carChargeSummary(state), isCharging ? 'vert' : null));
  if (doors) states.appendChild(rkStatusBadge(doors, doors === 'Verrouillée' ? 'vert' : 'ambre'));
  if (state.clim === 'Enabled')
    states.appendChild(rkStatusBadge('Climatisation en marche', 'bleu'));
  if ((data.alertes || []).some((alert) => alert.active !== false))
    states.appendChild(rkStatusBadge('Alerte du véhicule', 'rouge'));
  return states;
}
function carAppendReadingAge(states, state, connected) {
  if (!state.releve) return;
  const age = Date.now() - new Date(toIsoDate(state.releve)).getTime();
  if (!connected || age > CAR_MS_PER_DAY)
    states.appendChild(rkStatusBadge('Relevé le ' + carFormatWhen(state.releve)));
}
function carDaysUntil(iso) {
  const now = new Date();
  return Math.round(
    (new Date(String(iso).slice(0, CAR_ISO_DATE_LENGTH) + 'T12:00:00') -
      new Date(now.getFullYear(), now.getMonth(), now.getDate(), CAR_NOON_HOUR)) /
      CAR_MS_PER_DAY
  );
}
function carRevisionDue(revision, daysLeft) {
  let nextDate = null;
  if (daysLeft != null) {
    nextDate = new Date();
    nextDate.setDate(nextDate.getDate() + daysLeft);
    nextDate =
      nextDate.getFullYear() +
      '-' +
      ('0' + (nextDate.getMonth() + 1)).slice(-2) +
      '-' +
      ('0' + nextDate.getDate()).slice(-2);
  }
  return {
    titre: 'Révision',
    date: nextDate,
    km: revision.mileageBeforeMaintenance,
    pic: 'vt-cle',
  };
}
function carDuePicto(due) {
  const told = CAR_DUE_WORDS.find(({ pattern }) => pattern.test(due.titre));
  return due.pic || CAR_DUE_PICTOS[due.id] || (told ? told.picto : 'rk-horloge');
}
function carMergeRevision(dues, announced) {
  const index = dues.findIndex((due) => CAR_REVISION_PATTERN.test(due.titre));
  if (index < 0) {
    dues.push(announced);
    return;
  }
  const dates = [dues[index].date, announced.date].filter(Boolean).sort();
  dues[index] = { ...dues[index], date: dates[0] || null, km: announced.km, pic: announced.pic };
}
function carSortedDues(data) {
  const revision = data.revision || {};
  const daysLeft =
    revision.daysBeforeMaintenance != null
      ? revision.daysBeforeMaintenance
      : revision.daysBeforeMaintenace;
  const dues = ((data.carnet || {}).echeances || []).slice();
  if (daysLeft != null || revision.mileageBeforeMaintenance != null)
    carMergeRevision(dues, carRevisionDue(revision, daysLeft));
  const rank = (due) => (due._j == null ? CAR_UNDATED_SORT_DAYS : due._j);
  return dues
    .map((due) => Object.assign({}, due, { _j: due.date ? carDaysUntil(due.date) : null }))
    .sort((first, second) => rank(first) - rank(second));
}
function carBuildServiceRow(service) {
  return carWithBrandLogo(
    rkListRow({
      picture: 'vt-cle',
      title: service.objet,
      subtitle: [
        service.date ? rkShortDate(service.date) : '',
        service.garage,
        service.a_verifier ? 'à\u00a0vérifier' : '',
      ]
        .filter(Boolean)
        .join(' · '),
      trailing:
        service.montant != null ? el('b', 'vt-montant', carFormatEuros(service.montant)) : null,
      onOpen: () => {
        openCarServiceModal(service);
      },
    }),
    service.garage
  );
}
