/*
 * Travel blocks (Google Maps history read live from GET /trips) and MS_PER_DAY.
 * Exports: the renderTrips*Block functions and MS_PER_DAY.
 * Depends on core/02-components.js and 04-car.js (hideEnclosingBlock, carRenderMap).
 */
const TRIP_NUDGE_DEG = 1e-5; /* about 1 m: keeps a one-point trace from having zero size */
const TRIPS_TILE_PX = 256; /* size of one map tile */
const TRIPS_MAP_WIDTH_PX = 560;
const TRIPS_MAP_HEIGHT_PX = 420;
const TRIPS_MAP_MARGIN_PX = 600; /* tiles loaded this far around the centre of the trace */
const TRIPS_MAP_MAX_ZOOM = 16;
const TRIPS_MAP_ZOOM_FLOOR = 3; /* the zoom search stops above this level */
const TRIPS_MIN_KM = 0.1; /* below this a mode is not listed */
const TRIPS_MODES_SHOWN = 5;
const TRIPS_STATS_WEEKS = 12; /* weeks in the mini bars and the « 30 j » view */
const TRIPS_WEEKS_SHOWN = 26;
const TRIPS_MONTHS_SHOWN = 24;
const TRIPS_PLACES_SHOWN = 12;
const TRIPS_IMPORT_RESET_MS = 5000; /* the import button goes back to « Importer » after this */
const TRIPS_SHORT_KM_LIMIT = 10;
const TRIPS_YEAR_LENGTH = 4;
const TRIPS_DEGREES_PER_HALF_TURN = 180;
const TRIPS_DEGREES_PER_TURN = 360;
const TRIPS_ONE_DECIMAL_FACTOR = 10; /* round(x * 10) / 10 keeps one decimal */
const TRIPS_STATS_WINDOWS = [
  { value: '7j', label: '7 j' },
  { value: '30j', label: '30 j' },
  { value: '12m', label: '12 mois' },
  { value: 'tout', label: 'Tout' },
]; /* the choices of rkMiniSegments */
const TRIPS_WEEKS_VIEWS = [
  { value: 'semaines', label: 'Semaines' },
  { value: 'mois', label: 'Mois' },
]; /* the choices of rkMiniSegments */
const MS_PER_DAY = 864e5;
/* Travel: the Google Maps history the owner emails themselves (collecte-deplacements.py), read live via GET
   /trips (summary) and GET /trips/day (one day): no location is written into brief.html. */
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
/**
 * Fetches GET /trips once at a time and hands the summary to every subscribed block.
 * @returns {Promise<void>} the shared request in flight
 */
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
/**
 * Registers a block to redraw on each travel summary.
 * @param {(data: object) => void} listener
 * @returns {void}
 */
function tripsSubscribe(listener) {
  TRIPS_STATE.subscribers.push(listener);
  if (TRIPS_STATE.data) listener(TRIPS_STATE.data);
  else tripsLoadState();
}
/**
 * Sends the chosen Google Maps export as-is and reports the outcome on the button and the status
 * line of the stats card.
 * @param {File} file - Timeline.json or a .zip
 * @param {HTMLElement} button - the import button
 * @param {HTMLElement} wrapper - the import control, to find the stats card from
 * @returns {void}
 */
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
/**
 * The « Importer » button sends the Google Maps export (Timeline.json, or a .zip) as-is to POST
 * /trips/import; email stays supported (collecte-deplacements.py).
 * @param {boolean} blue - true for the blue primary style
 * @returns {HTMLElement}
 */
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
/**
 * Builds a travel block shell redrawn on each summary; hidden outside the server.
 * @param {string} className - extra class of the card
 * @param {(card: HTMLElement, data: object) => void} fill
 * @returns {HTMLElement}
 */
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
/**
 * Formats a distance in km, with one decimal below 10 km.
 * @param {number|string|null} distance
 * @returns {string}
 */
function tripsFormatKm(distance) {
  const km = Number(distance || 0);
  return (
    (km < TRIPS_SHORT_KM_LIMIT ? formatNumber(km, 0, 1) : formatNumber(Math.round(km))) + ' km'
  );
}
/**
 * Projects a [lat, lon] point on the Web Mercator pixel grid of a zoom level.
 * @param {number[]} point - [latitude, longitude]
 * @param {number} zoom
 * @returns {{ x: number, y: number }}
 */
function tripsProjectPoint(point, zoom) {
  const worldSize = TRIPS_TILE_PX * Math.pow(2, zoom);
  const latRad = (point[0] * Math.PI) / TRIPS_DEGREES_PER_HALF_TURN;
  return {
    x: ((point[1] + TRIPS_DEGREES_PER_HALF_TURN) / TRIPS_DEGREES_PER_TURN) * worldSize,
    y: ((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2) * worldSize,
  };
}
/**
 * Reduces the x or y coordinates of projected points with Math.min or Math.max.
 * @param {Array<{ x: number, y: number }>} points
 * @param {'x'|'y'} axis
 * @param {(a: number, b: number) => number} pick
 * @returns {number}
 */
function tripsBound(points, axis, pick) {
  return points.reduce((best, point) => pick(best, point[axis]), points[0][axis]);
}
/**
 * Finds the deepest zoom at which the whole trace fits in the map box.
 * @param {number[][]} points - [latitude, longitude] pairs
 * @returns {number}
 */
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
/**
 * Lists the [x, y] tiles around the centre of the trace, the shape rkTileMap takes.
 * @param {number} centerX - centre in pixels
 * @param {number} centerY - centre in pixels
 * @param {number} zoom
 * @returns {number[][]}
 */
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
/**
 * Route map of a day, drawn like « Ta dernière sortie » (rkTileMap, 03e) and the Voiture map
 * (carRenderMap, 04): Esri grey tiles are read directly; an older day has no tiles on disk.
 * @param {number[][]} pts - the day's trace as [latitude, longitude] pairs
 * @param {HTMLElement} mapBox - the box the map is drawn in
 * @returns {HTMLElement|null} null when there is no trace
 */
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
/**
 * Reads the stats window kept in localStorage, falling back to 30 days.
 * @returns {string} one of the values of TRIPS_STATS_WINDOWS
 */
function tripsStoredWindow() {
  let windowKey = '30j';
  try {
    windowKey = localStorage.getItem('rk-dp-fenetre') || windowKey;
  } catch (error) {}
  if (!TRIPS_STATS_WINDOWS.some(({ value }) => value === windowKey)) windowKey = '30j';
  return windowKey;
}
/**
 * Builds the per-mode KPI banner, each cell with its last 12 weeks as mini bars.
 * @param {object} totals - the totals of the chosen window, by mode
 * @param {string[]} modes - the modes to show
 * @param {Array<object>} weeks - the last weekly summaries
 * @returns {HTMLElement}
 */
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
  /* inside its card: flat, hairlines only, never a framed tile (rule 5, charter « Chiffres ») */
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
/**
 * Fills the stats area for one window: the KPI banner, or a line saying there is no trip.
 * @param {HTMLElement} area
 * @param {object} data - GET /trips
 * @param {string} windowKey - a value of TRIPS_STATS_WINDOWS
 * @returns {void}
 */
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
/**
 * Fills the stats card: the window selector, the import button and the per-mode figures.
 * @param {HTMLElement} card
 * @param {object} data - GET /trips
 * @returns {void}
 */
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
/**
 * Block "Déplacements": totals by mode over 7 days, 30 days, 12 months or all time, counted up to
 * the last export day; each mode's cell shows its last 12 weeks.
 * @param {object} block - the block (unused: the content comes from GET /trips)
 * @returns {HTMLElement}
 */
function renderTripsStatsBlock(block) {
  return tripsCreateBlock('dp-chiffres', tripsFillStatsCard);
}
/**
 * Adds the "Comment importer" help panel to a card.
 * @param {HTMLElement} card
 * @returns {void}
 */
function tripsHelpPanel(card) {}
/**
 * Builds the header (title, arrows, date field) and body of the day card.
 * @param {HTMLElement} card
 * @returns {{ card: HTMLElement, title: HTMLElement, prev: HTMLElement, next: HTMLElement,
 *   field: HTMLInputElement, body: HTMLElement, current: object|null, loading: boolean }} the day
 *   view: its elements and its state (the day shown, whether a day is being fetched)
 */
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
/**
 * Fetches one day (the latest when `day` is empty) and shows it.
 * @param {object} view - see tripsBuildDayView
 * @param {string|null} day - an ISO date
 * @returns {void}
 */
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
/**
 * Writes the day title (weekday and date, then distance and number of places).
 * @param {HTMLElement} title
 * @param {object} data - one day of GET /trips/day
 * @param {{ visits: object[], trips: object[] }} lists - the day's places and trips
 * @returns {void}
 */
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
/**
 * Builds the row of a place visited during the day.
 * @param {object} visit - a visit of the day
 * @returns {HTMLElement}
 */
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
/**
 * Builds the row of a trip made during the day, its pictogram in the colour of its mode.
 * @param {object} trip - a trip of the day
 * @returns {HTMLElement}
 */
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
/**
 * Builds the places and trips of the day in time order.
 * @param {{ visits: object[], trips: object[] }} lists - the day's places and trips
 * @returns {HTMLElement}
 */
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
/**
 * Redraws the day card: header, route map, then the places and trips list.
 * @param {object} view - see tripsBuildDayView
 * @param {object|null} data - one day of GET /trips/day
 * @returns {void}
 */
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
/**
 * Block "Un jour": route map, then places and trips in time order; the arrows go to the previous
 * or next day with data, and the date field jumps to any day.
 * @param {object} block - the block (unused: the content comes from GET /trips/day)
 * @returns {HTMLElement}
 */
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
/**
 * Writes the x-axis labels of the weeks or months chart.
 * @param {Array<object>} rows - weekly or monthly summaries
 * @param {string} viewKey - `semaines` or `mois`
 * @returns {string[]}
 */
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
/**
 * Redraws the weeks chart in place of the previous one (the card element is replaced).
 * @param {{ card: HTMLElement, view: string }} state - the current card and the chosen view
 * @param {object} block - the block definition, for its title
 * @param {object} data - GET /trips
 * @returns {void}
 */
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
/**
 * Block "Semaines": kilometres per week (last 26) or per month (last 24), stacked by mode, as the
 * bar chart of the other sections (blocBarres).
 * @param {object} block - the block definition (`titre`)
 * @returns {HTMLElement}
 */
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
/**
 * Fills the sheet of a frequent place: its figures and its map.
 * @param {HTMLElement} body - the sheet body
 * @param {object} place - a place of GET /trips
 * @returns {void}
 */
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
/**
 * Opens the sheet of a frequent place: its figures and its map.
 * @param {string} name - the place name
 * @param {object} place - a place of GET /trips
 * @returns {void}
 */
function tripsOpenPlaceSheet(name, place) {
  rkOpenSheetModal({
    title: name,
    subtitle: 'Lieu fréquent',
    fill: (body) => {
      tripsFillPlaceSheet(body, place);
    },
  });
}
/**
 * Builds the row of a frequent place: name, city and visits, time spent on the right.
 * @param {object} place - a place of GET /trips
 * @returns {HTMLElement}
 */
function tripsBuildPlaceRow(place) {
  const name = place.nom || (place.ville ? 'Lieu à ' + place.ville : 'Lieu sans nom');
  return rkListRow({
    /* the house of the Home tab: `maison` is the Remote's light bulb */ picture:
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
/**
 * Block "Lieux": the most visited places; the sheet shows dates and map.
 * @param {object} block - the block (unused: the content comes from GET /trips)
 * @returns {HTMLElement}
 */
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
