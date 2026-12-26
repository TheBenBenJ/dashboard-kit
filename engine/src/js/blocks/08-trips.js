const TRIP_NUDGE_DEG = 1e-5;
const TRIPS_TILE_PX = 256;
const TRIPS_MAP_WIDTH_PX = 560;
const TRIPS_MAP_HEIGHT_PX = 420;
const TRIPS_MAP_MARGIN_PX = 600;
const TRIPS_MAP_MAX_ZOOM = 16;
const TRIPS_MAP_ZOOM_FLOOR = 3;
const TRIPS_MIN_KM = 0.1;
const TRIPS_MODES_SHOWN = 5;
const TRIPS_STATS_WEEKS = 12;
const TRIPS_WEEKS_SHOWN = 26;
const TRIPS_MONTHS_SHOWN = 24;
const TRIPS_PLACES_SHOWN = 12;
const TRIPS_IMPORT_RESET_MS = 5000;
const TRIPS_SHORT_KM_LIMIT = 10;
const TRIPS_YEAR_LENGTH = 4;
const TRIPS_DEGREES_PER_HALF_TURN = 180;
const TRIPS_DEGREES_PER_TURN = 360;
const TRIPS_ONE_DECIMAL_FACTOR = 10;
const TRIPS_STATS_WINDOWS = [
  { value: '7j', label: '7 j' },
  { value: '30j', label: '30 j' },
  { value: '12m', label: '12 mois' },
  { value: 'tout', label: 'Tout' },
];
const TRIPS_WEEKS_VIEWS = [
  { value: 'semaines', label: 'Semaines' },
  { value: 'mois', label: 'Mois' },
];
const MS_PER_DAY = 864e5;
const BYTES_PER_MB = 1048576;
const BYTES_PER_GB = 1073741824;
const TEN_GB_IN_BYTES = 10737418240;
const SYS_MS_PER_SECOND = 1000;
const SYS_FAST_POLL_WINDOW_MS = 300000;
const SYS_RELOAD_AFTER_LAUNCH_MS = 700;
const SYS_BUTTON_RESET_MS = 4000;
const SYS_GAUGE_MAX_PERCENT = 100;
const TRIP_MODES = {
  voiture: { icon: 'voiture', color: 'rk-bleu' },
  marche: { icon: 'rk-pas', color: 'rk-su-marche' },
  course: { icon: 'rk-course', color: 'rk-c-orange' },
  velo: { icon: 'velo', color: 'rk-o-ciel' },
  transports: { icon: 'dp-train', color: 'rk-o-tele' },
  avion: { icon: 'dp-avion', color: 'rk-t3' },
  autre: { icon: 'rk-route', color: 'rk-t4' },
};
const TRIP_MODE_ORDER = ['voiture', 'marche', 'course', 'velo', 'transports', 'avion', 'autre'];
const TRIP_MODE_NAMES = {
  voiture: 'Voiture',
  marche: 'Marche',
  course: 'Course',
  velo: 'Vélo',
  transports: 'Transports',
  avion: 'Avion',
  autre: 'Autre',
};
ICONS['dp-train'] =
  '<rect width="16" height="16" x="4" y="3" rx="2"/><path d="M4 11h16"/>' +
  '<path d="M12 3v8"/><path d="m8 19-2 3"/><path d="m18 22-2-3"/><path d="M8 15h.01"/>' +
  '<path d="M16 15h.01"/>';
ICONS['dp-avion'] =
  '<path d="M17.8 19.2 16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8' +
  ' 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2' +
  ' 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2z"/>';
ICONS.deplacements = ICONS.trajet;
const TRIPS_STATE = {
  data: null,
  pending: null,
  subscribers: [],
};
function tripsLoadState() {
  if (TRIPS_STATE.pending) return TRIPS_STATE.pending;
  TRIPS_STATE.pending = fetch('/trips', { cache: 'no-store' })
    .then((response) => response.json())
    .then((data) => {
      TRIPS_STATE.data = data;
      TRIPS_STATE.subscribers.forEach((listener) => {
        try {
          listener(data);
        } catch (error) {
          console.error(error);
        }
      });
    })
    .catch(() => {})
    .then(() => {
      TRIPS_STATE.pending = null;
    });
  return TRIPS_STATE.pending;
}
function tripsSubscribe(listener) {
  TRIPS_STATE.subscribers.push(listener);
  if (TRIPS_STATE.data) listener(TRIPS_STATE.data);
  else tripsLoadState();
}
function tripsUploadFile(file, button, wrapper) {
  button.disabled = true;
  button.textContent = 'Envoi…';
  const statsCard = wrapper.closest('.dp-chiffres');
  const status = statsCard && statsCard.querySelector('.dp-statut');
  fetch('/trips/import', {
    method: 'POST',
    headers: {
      'X-Dashboard': '1',
      'Content-Type': 'application/octet-stream',
      'X-Nom': encodeURIComponent(file.name),
    },
    body: file,
  })
    .then((response) =>
      response
        .json()
        .catch(() => ({ ok: false, erreur: 'Réponse illisible (' + response.status + ')' }))
    )
    .then((result) => {
      button.disabled = false;
      button.textContent = result.ok ? 'Importé' : 'Échec';
      if (status)
        status.textContent = result.ok ? result.bilan || '' : result.erreur || 'Pas importé';
      if (result.ok) {
        TRIPS_STATE.data = null;
        tripsLoadState();
      }
      setTimeout(() => {
        button.textContent = 'Importer';
      }, TRIPS_IMPORT_RESET_MS);
    })
    .catch(() => {
      button.disabled = false;
      button.textContent = 'Échec';
      if (status) status.textContent = 'Serveur injoignable';
    });
}
function tripsImportFile(blue) {
  const wrapper = el('span', 'dp-import');
  const field = el('input');
  const button = rkButton('Importer', {
    primary: blue,
    onClick: () => {
      field.click();
    },
  });
  field.type = 'file';
  field.accept = '.json,.zip,application/json,application/zip';
  field.hidden = true;
  field.onchange = () => {
    const file = field.files && field.files[0];
    if (!file) return;
    tripsUploadFile(file, button, wrapper);
    field.value = '';
  };
  wrapper.appendChild(button);
  wrapper.appendChild(field);
  return wrapper;
}
function tripsCreateBlock(className, fill) {
  const card = el('div', 'carte ' + className);
  if (!SYNC_ENABLED) {
    hideEnclosingBlock(card, true);
    return card;
  }
  const settle = rkHoldLoading(card, { key: 'trajets:' + className, guess: [{ rows: 5 }] });
  tripsSubscribe((data) => {
    settle(true);
    card.textContent = '';
    fill(card, data);
  });
  return card;
}
function tripsFormatKm(distance) {
  const km = Number(distance || 0);
  return (
    (km < TRIPS_SHORT_KM_LIMIT ? formatNumber(km, 0, 1) : formatNumber(Math.round(km))) + ' km'
  );
}
function tripsProjectPoint(point, zoom) {
  const worldSize = TRIPS_TILE_PX * Math.pow(2, zoom);
  const latRad = (point[0] * Math.PI) / TRIPS_DEGREES_PER_HALF_TURN;
  return {
    x: ((point[1] + TRIPS_DEGREES_PER_HALF_TURN) / TRIPS_DEGREES_PER_TURN) * worldSize,
    y: ((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2) * worldSize,
  };
}
function tripsBound(points, axis, pick) {
  return points.reduce((best, point) => pick(best, point[axis]), points[0][axis]);
}
function tripsFitZoom(points) {
  let zoom = TRIPS_MAP_MAX_ZOOM;
  for (; zoom > TRIPS_MAP_ZOOM_FLOOR; zoom--) {
    const projected = points.map((point) => tripsProjectPoint(point, zoom));
    if (
      tripsBound(projected, 'x', Math.max) - tripsBound(projected, 'x', Math.min) <=
        TRIPS_MAP_WIDTH_PX &&
      tripsBound(projected, 'y', Math.max) - tripsBound(projected, 'y', Math.min) <=
        TRIPS_MAP_HEIGHT_PX
    )
      break;
  }
  return zoom;
}
function tripsTilesAround(centerX, centerY, zoom) {
  const maxIndex = Math.pow(2, zoom) - 1;
  const tiles = [];
  for (
    let x = Math.max(0, Math.floor((centerX - TRIPS_MAP_MARGIN_PX) / TRIPS_TILE_PX));
    x <= Math.min(maxIndex, Math.floor((centerX + TRIPS_MAP_MARGIN_PX) / TRIPS_TILE_PX));
    x++
  )
    for (
      let y = Math.max(0, Math.floor((centerY - TRIPS_MAP_MARGIN_PX) / TRIPS_TILE_PX));
      y <= Math.min(maxIndex, Math.floor((centerY + TRIPS_MAP_MARGIN_PX) / TRIPS_TILE_PX));
      y++
    )
      tiles.push([x, y]);
  return tiles;
}
function tripsRenderMap(pts, mapBox) {
  if (!pts.length) return null;
  if (pts.length === 1) pts = [pts[0], [pts[0][0] + TRIP_NUDGE_DEG, pts[0][1] + TRIP_NUDGE_DEG]];
  const zoom = tripsFitZoom(pts);
  const projected = pts.map((point) => tripsProjectPoint(point, zoom));
  const centerX = (tripsBound(projected, 'x', Math.max) + tripsBound(projected, 'x', Math.min)) / 2;
  const centerY = (tripsBound(projected, 'y', Math.max) + tripsBound(projected, 'y', Math.min)) / 2;
  const tilesUrl = 'https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_';
  return rkTileMap(
    pts,
    {
      z: zoom,
      tuiles: tripsTilesAround(centerX, centerY, zoom),
      couches: {
        sombre: [
          ['Dark_Gray_Base', 'jpg'],
          ['Dark_Gray_Reference', 'png'],
        ],
        clair: [
          ['Light_Gray_Base', 'jpg'],
          ['Light_Gray_Reference', 'png'],
        ],
      },
      adresse: ([layerName], tileZoom, x, y) =>
        tilesUrl + layerName + '/MapServer/tile/' + tileZoom + '/' + y + '/' + x,
      attribution: '© Esri, HERE, Garmin, OpenStreetMap',
    },
    mapBox
  );
}
function tripsStoredWindow() {
  let windowKey = '30j';
  try {
    windowKey = localStorage.getItem('rk-dp-fenetre') || windowKey;
  } catch (error) {}
  if (!TRIPS_STATS_WINDOWS.some(({ value }) => value === windowKey)) windowKey = '30j';
  return windowKey;
}
function tripsBuildModeBanner(totals, modes, weeks) {
  const banner = rkKpiBanner(
    modes.map((mode) => ({
      libelle: TRIP_MODE_NAMES[mode],
      valeur: tripsFormatKm(totals[mode].km),
      note:
        totals[mode].n +
        ' trajet' +
        (totals[mode].n > 1 ? 's' : '') +
        ' · ' +
        rkMinutes(totals[mode].min),
      ico: TRIP_MODES[mode].icon,
      sans_visuel: true,
    })),
    'deplacements'
  );
  banner.classList.add('plat');
  [].forEach.call(banner.querySelectorAll('.rk-kpi'), (cell, index) => {
    const mode = modes[index];
    const miniBars = rkMiniBars(
      weeks.map((week) => week.km[mode] || 0),
      { count: TRIPS_STATS_WEEKS }
    );
    cell.style.setProperty('--t', 'var(--' + TRIP_MODES[mode].color + ')');
    if (miniBars) {
      miniBars.title = '12 dernières semaines';
      cell.appendChild(miniBars);
    }
  });
  return banner;
}
function tripsShowStats(area, data, windowKey) {
  area.textContent = '';
  const totals = (data.totaux || {})[windowKey] || {};
  const modes = TRIP_MODE_ORDER.filter((mode) => totals[mode] && totals[mode].km >= TRIPS_MIN_KM)
    .sort((first, second) => totals[second].km - totals[first].km)
    .slice(0, TRIPS_MODES_SHOWN);
  if (!modes.length) {
    area.appendChild(rkEmptyState('Aucun trajet sur cette période.'));
    return;
  }
  const weeks = (data.semaines || []).slice(-TRIPS_STATS_WEEKS);
  area.appendChild(tripsBuildModeBanner(totals, modes, weeks));
}
function tripsFillStatsCard(card, data) {
  let windowKey = tripsStoredWindow();
  const bar = el('div', 'dp-barre');
  const segments = el('div', 'rk-seg');
  const area = el('div', 'dp-zone');
  const right = el('div', 'dp-droite');
  card.appendChild(bar);
  if (!(data.jours || []).length) {
    bar.appendChild(
      rkEmptyState('Aucun historique pour l’instant : importe l’export de Google Maps.')
    );
    bar.appendChild(tripsImportFile(true));
    card.appendChild(el('div', 'note dp-statut'));
    tripsHelpPanel(card);
    return;
  }
  bar.appendChild(segments);
  if (data.dernier)
    right.appendChild(rkStatusBadge('Jusqu’au ' + rkShortDate(data.dernier, 'date')));
  right.appendChild(tripsImportFile(false));
  bar.appendChild(right);
  card.appendChild(el('div', 'note dp-statut'));
  card.appendChild(area);
  rkMiniSegments(
    TRIPS_STATS_WINDOWS,
    windowKey,
    (value) => {
      windowKey = value;
      try {
        localStorage.setItem('rk-dp-fenetre', windowKey);
      } catch (error) {}
      tripsShowStats(area, data, windowKey);
    },
    { into: segments }
  );
  tripsShowStats(area, data, windowKey);
  tripsHelpPanel(card);
}
function renderTripsStatsBlock(block) {
  return tripsCreateBlock('dp-chiffres', tripsFillStatsCard);
}
function tripsHelpPanel(card) {}
function tripsBuildDayView(card) {
  const head = el('div', 'ag-tete');
  const title = el('div', 'ag-titre');
  const nav = el('div', 'ag-nav');
  const [prev, next] = rkStepButtons({
    labels: ['Jour précédent', 'Jour suivant'],
    onStep: (step) => {
      const day = view.current && (step < 0 ? view.current.precedent : view.current.suivant);
      if (day) tripsGoToDay(view, day);
    },
  });
  const tools = el('div', 'ag-outils');
  const field = el('input', 'dp-champ');
  const body = el('div', 'dp-corps');
  field.type = 'date';
  field.setAttribute('aria-label', 'Aller au jour');
  nav.append(prev, next);
  head.appendChild(title);
  head.appendChild(nav);
  tools.appendChild(field);
  head.appendChild(tools);
  card.appendChild(head);
  card.appendChild(body);
  const view = { card, title, prev, next, field, body, current: null, loading: false };
  return view;
}
function tripsGoToDay(view, day) {
  const settle = view.current
    ? () => {}
    : rkHoldLoading(view.card, { key: 'trajets:jour', guess: [{ rows: 7 }] });
  view.loading = true;
  fetch('/trips/day' + (day ? '?d=' + day : ''), { cache: 'no-store' })
    .then((response) => response.json())
    .then((data) => {
      settle(true);
      tripsShowDay(view, data);
    })
    .catch(() => settle(false))
    .then(() => {
      view.loading = false;
    });
}
function tripsFillDayTitle(title, data, lists) {
  let km = 0;
  const { visits, trips } = lists;
  Object.keys(data.km || {}).forEach((mode) => {
    km += data.km[mode];
  });
  title.textContent = '';
  const label = rkShortDate(data.date, 'jour');
  title.appendChild(el('b', null, label));
  title.appendChild(
    el(
      'span',
      null,
      [
        trips.length ? tripsFormatKm(km) : 'Aucun trajet',
        visits.length ? visits.length + ' lieu' + (visits.length > 1 ? 'x' : '') : null,
      ]
        .filter(Boolean)
        .join(' · ')
    )
  );
}
function tripsBuildVisitRow(visit) {
  return rkListRow({
    picture:
      visit.type === 'domicile' ? 'maison' : visit.type === 'travail' ? 'freelance' : 'rk-epingle',
    title: visit.nom || (visit.ville ? 'Lieu à ' + visit.ville : 'Lieu sans nom'),
    subtitle: [
      rkShortDate(visit.t0, 'heure') + ' – ' + rkShortDate(visit.t1, 'heure'),
      visit.nom && visit.ville ? visit.ville : null,
    ]
      .filter(Boolean)
      .join(' · '),
    trailing: el('b', 'vt-montant', rkMinutes(visit.min)),
  });
}
function tripsBuildTripRow(trip) {
  const modeDef = TRIP_MODES[trip.mode] || TRIP_MODES.autre;
  const icon = createIcon(modeDef.icon);
  icon.style.color = 'var(--' + modeDef.color + ')';
  return rkListRow({
    picture: icon,
    title: TRIP_MODE_NAMES[trip.mode] || 'Trajet',
    subtitle:
      rkShortDate(trip.t0, 'heure') +
      ' – ' +
      rkShortDate(trip.t1, 'heure') +
      ' · ' +
      rkMinutes(trip.min),
    trailing: el('b', 'vt-montant', tripsFormatKm(trip.km)),
  });
}
function tripsBuildDayTimeline(lists) {
  const list = el('ul', 'rk-liste');
  const { visits, trips } = lists;
  const rows = visits
    .map((visit) => ({ time: visit.t0, kind: 'visit', item: visit }))
    .concat(trips.map((trip) => ({ time: trip.t0, kind: 'trip', item: trip })))
    .sort((first, second) => (first.time < second.time ? -1 : first.time > second.time ? 1 : 0));
  rows.forEach(({ kind, item }) => {
    list.appendChild(kind === 'visit' ? tripsBuildVisitRow(item) : tripsBuildTripRow(item));
  });
  if (!rows.length)
    list.appendChild(
      rkEmptyState('Que des points GPS ce jour-là, sans lieu ni trajet reconnu.', 'li')
    );
  return list;
}
function tripsShowDay(view, data) {
  const { card, title, prev, next, field, body } = view;
  if (!data || !data.date) {
    hideEnclosingBlock(card, true);
    return;
  }
  view.current = data;
  hideEnclosingBlock(card, false);
  const lists = { visits: data.visites || [], trips: data.trajets || [] };
  tripsFillDayTitle(title, data, lists);
  prev.disabled = !data.precedent;
  next.disabled = !data.suivant;
  field.value = data.date;
  if (TRIPS_STATE.data && TRIPS_STATE.data.premier) {
    field.min = TRIPS_STATE.data.premier;
    field.max = TRIPS_STATE.data.dernier;
  }
  body.textContent = '';
  const mapBox = el('div', 'rk-so-map dp-carte');
  const map = (data.trace || []).length ? tripsRenderMap(data.trace, mapBox) : null;
  if (map) {
    mapBox.appendChild(map);
    body.appendChild(mapBox);
  }
  body.classList.toggle('sans-carte', !map);
  body.appendChild(tripsBuildDayTimeline(lists));
}
function renderTripsDayBlock(block) {
  const card = el('div', 'carte dp-jour');
  if (!SYNC_ENABLED) {
    hideEnclosingBlock(card, true);
    return card;
  }
  const view = tripsBuildDayView(card);
  view.field.onchange = () => {
    if (/^\d{4}-\d{2}-\d{2}$/.test(view.field.value)) tripsGoToDay(view, view.field.value);
  };
  tripsGoToDay(view, null);
  tripsSubscribe((data) => {
    if (!view.current && !view.loading && (data.jours || []).length) tripsGoToDay(view, null);
  });
  return card;
}
function tripsWeekCategories(rows, viewKey) {
  return rows.map((row) => {
    if (viewKey === 'mois') {
      const monthDate = new Date(row.mois + '-15T12:00:00'),
        label = RK_MONTHS_SHORT[monthDate.getMonth()];
      return monthDate.getMonth() === 0
        ? label + ' ' + String(monthDate.getFullYear()).slice(2)
        : label;
    }
    return rkShortDate(row.lundi, 'axe');
  });
}
function tripsDrawWeeks(state, block, data) {
  const rows =
    state.view === 'mois'
      ? (data.mois || []).slice(-TRIPS_MONTHS_SHOWN)
      : (data.semaines || []).slice(-TRIPS_WEEKS_SHOWN);
  const modes = TRIP_MODE_ORDER.filter((mode) =>
    rows.some((row) => (row.km[mode] || 0) >= TRIPS_MIN_KM)
  );
  if (!rows.length || !modes.length) {
    hideEnclosingBlock(state.card, true);
    return;
  }
  const chart = renderBarsBlock({
    titre: block.titre,
    unite: 'km',
    empile: true,
    categories: tripsWeekCategories(rows, state.view),
    series: modes.map((mode) => ({
      nom: TRIP_MODE_NAMES[mode],
      couleur: TRIP_MODES[mode].color,
      valeurs: rows.map(
        (row) =>
          Math.round((row.km[mode] || 0) * TRIPS_ONE_DECIMAL_FACTOR) / TRIPS_ONE_DECIMAL_FACTOR
      ),
    })),
  });
  chart.classList.add('dp-sem');
  if (state.card.classList.contains('rk-panneau')) chart.classList.add('rk-panneau');
  const heading = chart.querySelector(':scope > h4');
  if (heading) heading.remove();
  const segments = rkMiniSegments(
    TRIPS_WEEKS_VIEWS,
    state.view,
    (value) => {
      state.view = value;
      try {
        localStorage.setItem('rk-dp-vue', state.view);
      } catch (error) {}
      tripsDrawWeeks(state, block, data);
    },
    { className: 'dp-vue' }
  );
  chart.insertBefore(segments, chart.firstChild);
  if (state.card.parentNode) state.card.parentNode.replaceChild(chart, state.card);
  state.card = chart;
}
function renderTripsWeeksBlock(block) {
  const state = { card: el('div', 'carte graphe dp-sem'), view: 'semaines' };
  if (!SYNC_ENABLED) {
    hideEnclosingBlock(state.card, true);
    return state.card;
  }
  try {
    state.view = localStorage.getItem('rk-dp-vue') || state.view;
  } catch (error) {}
  const settle = rkHoldLoading(state.card, { key: 'trajets:semaines', guess: [{ rows: 4 }] });
  tripsSubscribe((data) => {
    settle(true);
    tripsDrawWeeks(state, block, data);
  });
  return state.card;
}
function tripsFillPlaceSheet(body, place) {
  rkSheetRows(body, [
    { label: 'Visites', value: String(place.visites) },
    { label: 'Temps passé', value: rkMinutes(place.min) },
    {
      label: 'Première visite',
      value: rkShortDate(place.premiere, 'date'),
    },
    {
      label: 'Dernière visite',
      value: rkShortDate(place.derniere, 'date'),
    },
    { label: 'Ville', value: place.ville },
  ]);
  body.appendChild(
    carRenderMap(
      { lat: place.lat, lon: place.lon },
      { point: true, aide: 'Voir le lieu sur la carte' }
    )
  );
}
function tripsOpenPlaceSheet(name, place) {
  rkOpenSheetModal({
    title: name,
    subtitle: 'Lieu fréquent',
    fill: (body) => {
      tripsFillPlaceSheet(body, place);
    },
  });
}
function tripsBuildPlaceRow(place) {
  const name = place.nom || (place.ville ? 'Lieu à ' + place.ville : 'Lieu sans nom');
  return rkListRow({
     picture:
      place.type === 'domicile' ? 'accueil' : place.type === 'travail' ? 'freelance' : 'rk-epingle',
    title: name,
    subtitle: [
      place.nom && place.ville ? place.ville : null,
      formatNumber(place.visites) + ' visite' + (place.visites > 1 ? 's' : ''),
      place.derniere.slice(0, TRIPS_YEAR_LENGTH) < String(new Date().getFullYear())
        ? 'jusqu’en ' + place.derniere.slice(0, TRIPS_YEAR_LENGTH)
        : null,
    ]
      .filter(Boolean)
      .join(' · '),
    trailing: el('b', 'vt-montant', rkMinutes(place.min)),
    onOpen: () => {
      tripsOpenPlaceSheet(name, place);
    },
  });
}
function renderTripsPlacesBlock(block) {
  return tripsCreateBlock('dp-lieux', (card, data) => {
    const places = (data.lieux || []).slice(0, TRIPS_PLACES_SHOWN);
    const list = el('ul', 'rk-liste dp-lieux-l');
    hideEnclosingBlock(card, !places.length);
    const cutoffYear = new Date().getFullYear() - 3;
    const isHistoric = (place) =>
      !!place.derniere && Number(String(place.derniere).slice(0, TRIPS_YEAR_LENGTH)) < cutoffYear;
    const current = places.filter((place) => !isHistoric(place));
    const historic = places.filter(isHistoric);
    const shown = current.length ? current : places;
    shown.forEach((place) => {
      list.appendChild(tripsBuildPlaceRow(place));
    });
    card.appendChild(list);
    if (current.length && historic.length) {
      card.appendChild(
        rkMoreList({
          label: 'Anciens lieux',
          value: String(historic.length),
          title: 'Anciens lieux',
          fill: (area) => {
            const older = el('ul', 'rk-liste dp-lieux-l');
            older.append(...historic.map(tripsBuildPlaceRow));
            area.appendChild(older);
          },
        })
      );
    }
  });
}
function sysCreateBlock(className, fill, { key, guess, explains = false, isDrawnLater = false }) {
  const card = el('div', 'carte ' + className);
  if (!SYNC_ENABLED) {
    if (explains)
      card.appendChild(
        rkEmptyState(
          'Le système se lit depuis le serveur (adresse en :8765), ' +
            'sur le Mac ou l’iPhone par Tailscale.'
        )
      );
    else hideEnclosingBlock(card, true);
    return card;
  }
  const settle = rkHoldLoading(card, { key, guess });
  sysSubscribe(card, (data) => {
    if (!data.available || !isDrawnLater) settle(data.available);
    if (!data.available) {
      card.textContent = '';
      if (explains)
        card.appendChild(rkEmptyState('Registre des routines absent sur cette machine.'));
      else hideEnclosingBlock(card, true);
      return;
    }
    fill(card, data, settle);
  });
  return card;
}
function sysReconcileChildren(box, nodes) {
  nodes.forEach((node, index) => {
    if (box.children[index] !== node) box.insertBefore(node, box.children[index] || null);
  });
  while (box.children.length > nodes.length) box.removeChild(box.lastChild);
}
function sysFormatGb(bytes) {
  return bytes == null
    ? '—'
    : formatNumber(bytes / BYTES_PER_GB, 0, bytes < TEN_GB_IN_BYTES ? 1 : 0) + ' Go';
}
function sysFormatMb(bytes) {
  return bytes < BYTES_PER_GB ? Math.round(bytes / BYTES_PER_MB) + ' Mo' : sysFormatGb(bytes);
}
function sysLabelBadge(routine) {
  let badge = SYS_STATES[routine.status] || SYS_STATES.unknown;
  if (routine.status === 'ok' && routine.kind === 'mac' && !routine.next)
    badge = { label: 'Actif', tone: 'vert' };
  if (routine.status === 'waiting' && routine.kind === 'boot')
    badge = { label: 'Au prochain démarrage' };
  return badge;
}
function sysRoutineRepos(routine) {
  return routine.repo == null ? [] : [].concat(routine.repo);
}
function sysLayerLabel(data, routine) {
  if (routine.where === 'mac') return 'Sur le Mac';
  const layer = (data.layers || []).filter((candidate) => candidate.id === routine.layer)[0];
  return layer ? layer.label : '';
}
function sysRenderGauge(percent, tone, color) {
  const gauge = el('div', 'vt-jauge sy-jauge');
  const track = el('div', 'p');
  const fill = el('i');
  fill.style.width = Math.max(0, Math.min(SYS_GAUGE_MAX_PERCENT, percent || 0)) + '%';
  if (tone) fill.dataset.ton = tone;
  if (color) gauge.style.setProperty('--sy-c', 'var(--' + color + ')');
  track.appendChild(fill);
  gauge.appendChild(track);
  return gauge;
}
function sysFormatValue(text, tone) {
  return tone ? rkStatusBadge(text, tone) : el('b', 'vt-montant', text);
}
function sysStatusTone(value, amber, red) {
  return value == null ? null : value >= red ? 'rouge' : value >= amber ? 'ambre' : null;
}
function sysTriggerAction(routine, button, note) {
  if (button.disabled) return;
  const label = button.textContent;
  button.disabled = true;
  button.textContent = 'Lancement…';
  fetch('/system/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ id: routine.id }),
  })
    .then((response) =>
      response
        .json()
        .catch(() => ({ ok: false, erreur: 'Réponse illisible (' + response.status + ')' }))
    )
    .then((result) => {
      button.textContent = result.ok ? 'Lancé' : 'Échec';
      if (note)
        note.textContent = result.ok
          ? routine.label +
            (result.deja ? ' : déjà en cours' : ' : lancement demandé') +
            ', le résultat s’affiche ici.'
          : result.erreur || 'Lancement refusé.';
      if (result.ok) {
        SYS_STATE.lastLaunchAt = Date.now();
        SYS_STATE.fastPollUntil = SYS_STATE.lastLaunchAt + SYS_FAST_POLL_WINDOW_MS;
        setTimeout(sysLoadState, SYS_RELOAD_AFTER_LAUNCH_MS);
      }
    })
    .catch(() => {
      button.textContent = 'Échec';
      if (note) note.textContent = 'Serveur injoignable, réessaie.';
    })
    .then(() => {
      setTimeout(() => {
        button.disabled = false;
        button.textContent = label;
      }, SYS_BUTTON_RESET_MS);
    });
}
const SYS_STATUS_DOTS = {
  ok: 'Réussie',
  failed: 'En échec',
  running: 'En cours',
  skipped: 'Rien à faire à ce passage',
  waiting: 'À venir',
};
function sysFlowInfo(flow) {
  const { routine, data, workflow, run, steps } = flow;
  let info = '';
  const failed = workflow.some((step) => (steps[step.id] || {}).state === 'failed');
  const running = workflow.some((step) => (steps[step.id] || {}).state === 'running');
  if (running && run.time)
    info = 'en cours depuis ' + rkDuration((data.now || Date.now() / SYS_MS_PER_SECOND) - run.time);
  else if (run.time)
    info =
      (run.source === 'deploy' ? 'dernière mise en production ' : 'dernier passage ') +
      rkWhen(run.time);
  if (routine.status === 'failed' && !failed) info = 'dernier passage en échec, étape inconnue';
  return info;
}
function sysBuildFlowStep(step, stepState, data) {
  const item = el('li', 'sy-et');
  const dot = el('i', 'sy-pt');
  const place = el('small', 'sy-lieu');
  if (stepState.state) {
    item.dataset.etat = stepState.state;
    dot.title = SYS_STATUS_DOTS[stepState.state] || '';
  }
  item.appendChild(dot);
  item.appendChild(el('b', null, step.label));
  if (SYS_LOCATION_LOGOS[step.where]) {
    const image = rkImg(SYS_LOCATION_LOGOS[step.where]);
    image.onerror = () => {
      image.replaceWith(createIcon('cloud'));
    };
    place.appendChild(image);
  } else place.appendChild(createIcon(SYS_LOCATIONS[step.where] || 'activite'));
  place.appendChild(document.createTextNode((data.places || {})[step.where] || step.where));
  item.appendChild(place);
  if (stepState.state === 'failed') {
    item.appendChild(rkStatusBadge('Échec', 'rouge'));
    if (stepState.detail) item.appendChild(el('small', 'sy-et-x', stepState.detail));
  }
  return item;
}
function sysRenderFlow(routine, data) {
  const workflow = routine.workflow || [];
  if (!workflow.length) return null;
  const run = routine.run || {};
  const steps = run.steps || {};
  const box = el('div', 'sy-flux-b');
  const head = el('div', 'rk-jr-t');
  const stepList = el('ol', 'sy-flux');
  const info = sysFlowInfo({ routine, data, workflow, run, steps });
  head.appendChild(el('h3', null, 'Étapes'));
  if (info) head.appendChild(el('small', null, info));
  box.appendChild(head);
  workflow.forEach((step) => {
    stepList.appendChild(sysBuildFlowStep(step, steps[step.id] || {}, data));
  });
  box.appendChild(stepList);
  return box;
}
function sysAiSummaryRows(routine) {
  if (!(routine.ai || []).length) return '';
  const list = el('ul', 'sy-dd-l');
  routine.ai.forEach((model) => {
    const item = el('li');
    const span = el('span');
    item.appendChild(sysAiBrand(model.engine, sysFormatModel(model)));
    span.appendChild(el('b', null, sysFormatModel(model)));
    if (model.role) span.appendChild(document.createTextNode(' : ' + model.role));
    item.appendChild(span);
    list.appendChild(item);
  });
  return list;
}
const SYS_DEPLOY_RESULTS = {
  ok: { label: 'Réussi', tone: 'vert' },
  failed: { label: 'Échec', tone: 'rouge' },
  baseline: { label: 'Point de départ' },
};
function sysDeployState(repoState) {
  if (!repoState) return { label: 'Pas encore déployé' };
  return SYS_DEPLOY_RESULTS[repoState.result] || { label: 'Inconnu' };
}
function sysRenderDeployments(routine, data) {
  const repoNames = sysRoutineRepos(routine);
  if (!repoNames.length) return '';
  const byRepo = {};
  const list = el('ul', 'sy-dd-l');
  ((data.deploy || {}).repos || []).forEach((repoState) => {
    byRepo[repoState.repo] = repoState;
  });
  repoNames.forEach((name) => {
    const repoState = byRepo[name];
    const item = el('li');
    const { label: stateLabel, tone: stateTone } = sysDeployState(repoState);
    item.appendChild(
      el(
        'span',
        null,
        [
          name,
          repoState ? repoState.commit : '',
          repoState && repoState.time ? rkDayWhen(repoState.time) : '',
        ]
          .filter(Boolean)
          .join(' · ')
      )
    );
    item.appendChild(rkStatusBadge(stateLabel, stateTone));
    list.appendChild(item);
  });
  return list;
}
