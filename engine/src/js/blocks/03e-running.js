// Latest run block: route map, figures, training effect and heart-rate zones (Garmin), and the
// kilometre-by-kilometre splits (Strava). Exports renderRunBlock and renderActivityBlock (see the
// registry) and rkTileMap (also drawn by 08-trips.js); rkLargeRouteMap, rkHeartRateZones, rkSplits
// and rkRunSeries are used inside this file. Depends on rkSessionHeader, rkKpiBanner, rkMiniShare,
// rkOpenSheetModal (core); the run data comes from build/health/running.py.

/** Size of the route map drawn without tiles, in its SVG viewBox units. */
const ROUTE_MAP_VIEWBOX_WIDTH = 320;
const ROUTE_MAP_VIEWBOX_HEIGHT = 220;
/** Margin between the route and the edge of the map, in viewBox units. */
const ROUTE_MAP_VIEWBOX_MARGIN = 16;
/** Radius of the start and end dots of the route, in px. */
const ROUTE_DOT_RADIUS_PX = 5;
/** Span given to a route with no width or no height, in degrees, so that its scale stays finite. */
const ROUTE_MIN_SPAN_DEG = 1e-5;
/** Half a turn in degrees (π radians): degrees to radians, and the longitude offset of Mercator. */
const ROUTE_HALF_TURN_DEG = 180;
/** A full turn of longitude, in degrees: the width of the Web Mercator world. */
const ROUTE_FULL_TURN_DEG = 360;
/** A split shorter than this is noise (a stop or a sprint to a finish line): in metres. */
const MIN_SPLIT_METRES = 300;
const SECONDS_PER_MINUTE = 60;
/** Narrowest pace range of the run curve, in seconds per km: below it the curve is too flat. */
const MIN_PACE_RANGE_S = 90;
/** Tile size of the base map, in px (the grey Esri tiles are 256 px). */
const MAP_TILE_PX = 256;
/** Size assumed for a map box that is not laid out yet, in px. */
const TILE_MAP_FALLBACK_WIDTH_PX = 400;
const TILE_MAP_FALLBACK_HEIGHT_PX = 300;
/** The view spans the route times this ratio, so that the route keeps a margin around it. */
const TILE_MAP_VIEW_PADDING_RATIO = 1.18;
/** Smallest side of the view, in world px at the map's zoom: a short route is not zoomed more. */
const TILE_MAP_MIN_VIEW_WORLD_PX = 80;

/**
 * Framing of a route in the fixed viewBox: the scale that fits it inside the margins and the
 * offsets that centre it. Longitudes shrink by cos(latitude) so that the shape keeps its
 * proportions.
 * @param {number[][]} latLngs Route points as [latitude, longitude].
 * @returns {{minLat: number, minLng: number, cosLat: number, scale: number, offsetX: number,
 *   offsetY: number}} The frame read by runMapProject.
 */
function runMapFrame(latLngs) {
  const lats = latLngs.map(([lat]) => lat);
  const lngs = latLngs.map(([, lng]) => lng);
  const minLat = Math.min.apply(null, lats);
  const maxLat = Math.max.apply(null, lats);
  const minLng = Math.min.apply(null, lngs);
  const maxLng = Math.max.apply(null, lngs);
  const cosLat = Math.cos((((minLat + maxLat) / 2) * Math.PI) / ROUTE_HALF_TURN_DEG);
  const spanX = (maxLng - minLng) * cosLat || ROUTE_MIN_SPAN_DEG;
  const spanY = maxLat - minLat || ROUTE_MIN_SPAN_DEG;
  const margin = ROUTE_MAP_VIEWBOX_MARGIN;
  const scale = Math.min(
    (ROUTE_MAP_VIEWBOX_WIDTH - 2 * margin) / spanX,
    (ROUTE_MAP_VIEWBOX_HEIGHT - 2 * margin) / spanY
  );
  return {
    minLat,
    minLng,
    cosLat,
    scale,
    offsetX: (ROUTE_MAP_VIEWBOX_WIDTH - spanX * scale) / 2,
    offsetY: (ROUTE_MAP_VIEWBOX_HEIGHT - spanY * scale) / 2,
  };
}

/**
 * Position of a route point in the fixed viewBox, rounded to the tenth the path is written with.
 * @param {Object} frame Result of runMapFrame.
 * @param {number[]} latLng Point as [latitude, longitude].
 * @returns {{x: string, y: string}} Coordinates as SVG attribute text (north at the top).
 */
function runMapProject(frame, [lat, lng]) {
  return {
    x: ((lng - frame.minLng) * frame.cosLat * frame.scale + frame.offsetX).toFixed(1),
    y: (ROUTE_MAP_VIEWBOX_HEIGHT - ((lat - frame.minLat) * frame.scale + frame.offsetY)).toFixed(1),
  };
}

/**
 * Route of a run as a map: over the base-map tiles when the run has some (never on the published
 * page, which does not receive them), else as a plain line framed in a fixed viewBox.
 * @param {string} polyline Encoded polyline of the route.
 * @param {Object|null} mapData Base map of the run (`z`, `tuiles`, `couches`...), or null.
 * @param {HTMLElement|null} box Box the map goes in: the tiles need it to follow its size.
 * @returns {SVGSVGElement|null} The route, or null for a route of fewer than two points.
 */
function rkLargeRouteMap(polyline, mapData, box) {
  const latLngs = decodePolyline(polyline);
  if (latLngs.length < 2) return null;
  if (mapData && mapData.tuiles && mapData.tuiles.length && box && !PUBLIE)
    return rkTileMap(latLngs, mapData, box);
  const frame = runMapFrame(latLngs);
  const pathData = latLngs
    .map((latLng, i) => {
      const point = runMapProject(frame, latLng);
      return (i ? 'L' : 'M') + point.x + ',' + point.y;
    })
    .join(' ');
  const routeSvg = svg('svg', {
    viewBox: '0 0 ' + ROUTE_MAP_VIEWBOX_WIDTH + ' ' + ROUTE_MAP_VIEWBOX_HEIGHT,
    class: 'rk-so-carte',
  });
  routeSvg.appendChild(svg('path', { d: pathData, class: 'ombre' }));
  routeSvg.appendChild(svg('path', { d: pathData, class: 'ligne' }));
  const startPoint = runMapProject(frame, latLngs[0]);
  const endPoint = runMapProject(frame, latLngs[latLngs.length - 1]);
  routeSvg.appendChild(
    svg('circle', { cx: startPoint.x, cy: startPoint.y, r: ROUTE_DOT_RADIUS_PX, class: 'dep' })
  );
  routeSvg.appendChild(
    svg('circle', { cx: endPoint.x, cy: endPoint.y, r: ROUTE_DOT_RADIUS_PX, class: 'arr' })
  );
  return routeSvg;
}

/**
 * Web Mercator position of a point at the map's zoom, in world px (the tiles' own grid).
 * @param {number[]} latLng Point as [latitude, longitude].
 * @param {number} worldSize Side of the whole world at this zoom, in px.
 * @returns {{x: number, y: number}} Position in world px.
 */
function runTileProject([lat, lng], worldSize) {
  const latRad = (lat * Math.PI) / ROUTE_HALF_TURN_DEG;
  return {
    x: ((lng + ROUTE_HALF_TURN_DEG) / ROUTE_FULL_TURN_DEG) * worldSize,
    y: ((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2) * worldSize,
  };
}

/**
 * Bounding box and centre of the projected route, which the view is fitted around.
 * @param {Array<{x: number, y: number}>} projected Route in world px.
 * @returns {{minX: number, maxX: number, minY: number, maxY: number, centerX: number,
 *   centerY: number}} Bounds in world px.
 */
function runTileBounds(projected) {
  const xs = projected.map((point) => point.x);
  const ys = projected.map((point) => point.y);
  const minX = Math.min.apply(null, xs);
  const maxX = Math.max.apply(null, xs);
  const minY = Math.min.apply(null, ys);
  const maxY = Math.max.apply(null, ys);
  return { minX, maxX, minY, maxY, centerX: (minX + maxX) / 2, centerY: (minY + maxY) / 2 };
}

/**
 * One base-map tile: from Esri when the map data gives an `adresse` (08-trips.js), else from the
 * tiles downloaded by collecte-cartes.py and served on /map-tiles/.
 * @param {Object} mapData Map data (`z`, optional `adresse`).
 * @param {string[]} layer Wire pair [layer name, file extension].
 * @param {number[]} tileXY Wire pair [tile x, tile y] at the map's zoom.
 * @returns {SVGImageElement} The tile image.
 */
function runTileImage(mapData, layer, [tileX, tileY]) {
  const tile = svg('image', {
    x: tileX * MAP_TILE_PX,
    y: tileY * MAP_TILE_PX,
    width: MAP_TILE_PX,
    height: MAP_TILE_PX,
  });
  const [layerName, extension] = layer;
  tile.setAttribute(
    'href',
    mapData.adresse
      ? mapData.adresse(layer, mapData.z, tileX, tileY)
      : 'map-tiles/' + layerName + '/' + mapData.z + '/' + tileX + '/' + tileY + '.' + extension
  );
  return tile;
}

/**
 * One background SVG per theme (dark, light), hidden by CSS via data-theme, under the route SVG:
 * WebKit applies neither filters nor masking reliably to an inner <g>.
 * @param {Object} mapData Map data (`couches` by theme, `tuiles`).
 * @returns {SVGSVGElement[]} The backgrounds, in the order of the themes.
 */
function runTileBackgrounds(mapData) {
  return Object.keys(mapData.couches || {}).map((theme) => {
    const bgSvg = svg('svg', {
      class: 'rk-so-carte plan fond ' + theme,
      preserveAspectRatio: 'xMidYMid slice',
    });
    (mapData.couches[theme] || []).forEach((layer) => {
      mapData.tuiles.forEach((tileXY) => {
        bgSvg.appendChild(runTileImage(mapData, layer, tileXY));
      });
    });
    return bgSvg;
  });
}

/**
 * Start or end dot of the route over the tiles; its radius is set again by runTileFitView.
 * @param {{x: number, y: number}} point Position in world px.
 * @param {string} className `dep` (start) or `arr` (end).
 * @returns {SVGCircleElement} The dot.
 */
function runTileDot(point, className) {
  return svg('circle', {
    cx: point.x.toFixed(1),
    cy: point.y.toFixed(1),
    r: ROUTE_DOT_RADIUS_PX,
    class: className,
  });
}

/**
 * Fits the view to the box: the route plus a margin, widened to the box's ratio, with dots kept
 * at ROUTE_DOT_RADIUS_PX on screen. Runs again on every resize, since the box follows the layout.
 * @param {{box: HTMLElement, bounds: Object, routeSvg: SVGSVGElement,
 *   backgrounds: SVGSVGElement[], startDot: SVGCircleElement, endDot: SVGCircleElement}} view
 *   The map's elements and the route bounds (runTileBounds).
 */
function runTileFitView({ box, bounds, routeSvg, backgrounds, startDot, endDot }) {
  const boxWidth = box.clientWidth || TILE_MAP_FALLBACK_WIDTH_PX;
  const boxHeight = box.clientHeight || TILE_MAP_FALLBACK_HEIGHT_PX;
  const ratio = boxWidth / boxHeight;
  let viewWidth = Math.max(
    (bounds.maxX - bounds.minX) * TILE_MAP_VIEW_PADDING_RATIO,
    TILE_MAP_MIN_VIEW_WORLD_PX
  );
  let viewHeight = Math.max(
    (bounds.maxY - bounds.minY) * TILE_MAP_VIEW_PADDING_RATIO,
    TILE_MAP_MIN_VIEW_WORLD_PX
  );
  if (viewWidth / viewHeight < ratio) viewWidth = viewHeight * ratio;
  else viewHeight = viewWidth / ratio;
  const viewBox =
    (bounds.centerX - viewWidth / 2).toFixed(1) +
    ' ' +
    (bounds.centerY - viewHeight / 2).toFixed(1) +
    ' ' +
    viewWidth.toFixed(1) +
    ' ' +
    viewHeight.toFixed(1);
  routeSvg.setAttribute('viewBox', viewBox);
  backgrounds.forEach((bgSvg) => {
    bgSvg.setAttribute('viewBox', viewBox);
  });
  const dotRadius = ((ROUTE_DOT_RADIUS_PX * viewWidth) / boxWidth).toFixed(2);
  startDot.setAttribute('r', dotRadius);
  endDot.setAttribute('r', dotRadius);
}

/**
 * Route over the base map: grey Esri canvas (basemap and labels, one dark and one light set). The
 * route is projected in Web Mercator at the map's zoom, the framing follows the box size and CSS
 * picks the set by theme. The published page never receives the tiles.
 * @param {number[][]} latLngs Route points as [latitude, longitude].
 * @param {Object} mapData Map: zoom `z`, `tuiles` [x, y], `couches` by theme, optional
 *   `adresse(layer, z, x, y)` and `attribution`.
 * @param {HTMLElement} box Box the map is drawn in: the backgrounds and attribution go into it.
 * @returns {SVGSVGElement} The route SVG, for the caller to place in the box.
 */
function rkTileMap(latLngs, mapData, box) {
  const worldSize = Math.pow(2, mapData.z) * MAP_TILE_PX;
  const projected = latLngs.map((latLng) => runTileProject(latLng, worldSize));
  const bounds = runTileBounds(projected);
  const routeSvg = svg('svg', { class: 'rk-so-carte plan', preserveAspectRatio: 'xMidYMid slice' });
  const backgrounds = runTileBackgrounds(mapData);
  const pathData = projected
    .map((point, i) => (i ? 'L' : 'M') + point.x.toFixed(1) + ',' + point.y.toFixed(1))
    .join(' ');
  routeSvg.appendChild(svg('path', { d: pathData, class: 'ombre' }));
  routeSvg.appendChild(svg('path', { d: pathData, class: 'ligne' }));
  const startDot = runTileDot(projected[0], 'dep');
  const endDot = runTileDot(projected[projected.length - 1], 'arr');
  routeSvg.appendChild(startDot);
  routeSvg.appendChild(endDot);
  const view = { box, bounds, routeSvg, backgrounds, startDot, endDot };
  const fitView = () => runTileFitView(view);
  fitView();
  if (window.ResizeObserver) new ResizeObserver(fitView).observe(box);
  else addEventListener('resize', fitView);
  box.classList.add('avec-carte');
  backgrounds.forEach((bgSvg) => {
    box.appendChild(bgSvg);
  });
  box.appendChild(
    el('div', 'rk-so-map-attr', mapData.attribution || '© Esri, HERE, Garmin, OpenStreetMap')
  );
  return routeSvg;
}
/** Charts are drawn in a 100 × 100 viewBox, so that their coordinates read as percents. */
const RUN_FULL_PERCENT = 100;
const RUN_HALF_PERCENT = 50;
/** Heights of the horizontal grid lines of a chart, in percent: top, middle and bottom. */
const RUN_CHART_GRID_PERCENTS = [0, RUN_HALF_PERCENT, RUN_FULL_PERCENT];
/** Multiply, round, then divide by this to keep one decimal. */
const RUN_ONE_DECIMAL_FACTOR = 10;
const RUN_METRES_PER_KM = 1000;
/** Names of the five heart-rate zones, in the tooltip of each segment of the zone bar. */
const RUN_HR_ZONE_NAMES = ['Z1 échauffement', 'Z2 facile', 'Z3 aérobie', 'Z4 seuil', 'Z5 maximale'];
/** Zones below this index count as under the Pacing threshold when the day has no stage block. */
const RUN_DEFAULT_ZONES_BELOW_THRESHOLD = 2;
/** Highest training-effect score Garmin gives. */
const RUN_TRAINING_EFFECT_MAX = 5;
/** Pace bars: the slowest split is drawn as if this much slower, so that its bar is not empty. */
const SPLITS_SLOW_PACE_STRETCH = 1.1;
/** ...and the fastest as if this much faster, so that its bar just reaches the top. */
const SPLITS_FAST_PACE_STRETCH = 0.99;
/** Shortest pace bar, as a fraction of the full height. */
const SPLITS_MIN_BAR_RATIO = 0.12;
/** Decimals of the bar height written in the `--p` custom property. */
const SPLITS_BAR_RATIO_DECIMALS = 3;
/** The splits' heart-rate axis spans their rates plus this margin, rounded to the step, in bpm. */
const SPLITS_HR_MARGIN_BPM = 3;
const SPLITS_HR_STEP_BPM = 5;
/** A heart-rate point sits in the middle of its kilometre column (fraction of a column). */
const SPLITS_COLUMN_CENTER_RATIO = 0.5;
/** Below this many samples, Garmin's curve is not drawn and the splits are shown instead. */
const RUN_SERIES_MIN_POINTS = 20;
/** Columns of a wire sample of `serie`: [elapsed s, distance km, pace s/km, heart rate bpm]. */
const RUN_SERIES_KM_COLUMN = 1;
const RUN_SERIES_PACE_COLUMN = 2;
const RUN_SERIES_HR_COLUMN = 3;
/** Smoothing half-windows, in samples on each side: pace over 9 samples, heart rate over 3. */
const RUN_SERIES_PACE_SMOOTHING_SAMPLES = 4;
const RUN_SERIES_HR_SMOOTHING_SAMPLES = 1;
/** Quantiles of the smoothed pace that bound the pace axis, so that outliers stay off the scale. */
const RUN_SERIES_FAST_QUANTILE = 0.02;
const RUN_SERIES_SLOW_QUANTILE = 0.97;
/** The pace axis is rounded to this step, in seconds per km. */
const RUN_SERIES_PACE_STEP_S = 30;
/** The curve's heart-rate axis spans its rates plus this margin, rounded to the step, in bpm. */
const RUN_SERIES_HR_MARGIN_BPM = 4;
const RUN_SERIES_HR_STEP_BPM = 10;
/** Distance axis: a tick every 2 km from 8 km on, every km from 4 km, else every 500 m. */
const RUN_SERIES_LONG_RUN_KM = 8;
const RUN_SERIES_LONG_RUN_TICK_KM = 2;
const RUN_SERIES_MEDIUM_RUN_KM = 4;
const RUN_SERIES_MEDIUM_RUN_TICK_KM = 1;
const RUN_SERIES_SHORT_RUN_TICK_KM = 0.5;
/** Rounding slack of the tick loop, in km, so that a tick on the total distance is kept. */
const RUN_SERIES_TICK_SLACK_KM = 1e-6;
/** The total distance gets its own last tick when it is this far past the previous one (steps). */
const RUN_SERIES_LAST_TICK_MIN_STEPS = 0.45;

/**
 * Colour of a heart-rate zone: below the Pacing threshold in pink (heart), above it in orange
 * (load), as in « Ton cœur aujourd'hui » and the session timeline; never the green, amber and red
 * of states.
 * @param {number} i Zone index, 0 for Z1.
 * @returns {string} Colour token name (`d-coeur` or `d-charge`).
 */
function rkZoneColor(i) {
  const stage = rkFindBlockByType(briefs[dayIndex], 'pacing_palier');
  const belowThreshold =
    stage && stage.zones_sous_seuil != null
      ? stage.zones_sous_seuil
      : RUN_DEFAULT_ZONES_BELOW_THRESHOLD;
  return i < belowThreshold ? 'd-coeur' : 'd-charge';
}

/**
 * Time per heart-rate zone as one bar of segments, with a legend of the zones that last a minute
 * or more: shorter ones would only clutter it.
 * @param {number[]} zoneSeconds Seconds spent in each of the five zones.
 * @returns {HTMLElement|null} The bar and legend, or null when no time was recorded.
 */
function rkHeartRateZones(zoneSeconds) {
  const total = zoneSeconds.reduce((sum, seconds) => sum + seconds, 0);
  if (!total) return null;
  const colors = RUN_HR_ZONE_NAMES.map((_name, i) => 'var(--' + rkZoneColor(i) + ')');
  const wrap = el('div', 'rk-so-zones');
  const bar = el('div', 'bar');
  zoneSeconds.forEach((seconds, i) => {
    if (!seconds) return;
    const segment = el('i');
    segment.style.width = (seconds / total) * RUN_FULL_PERCENT + '%';
    segment.style.background = colors[i];
    segment.title = RUN_HR_ZONE_NAMES[i] + ' · ' + rkDuration(seconds);
    bar.appendChild(segment);
  });
  wrap.appendChild(bar);
  const legend = el('div', 'leg');
  zoneSeconds.forEach((seconds, i) => {
    if (!seconds || seconds < SECONDS_PER_MINUTE) return;
    const legendItem = el('span');
    const dot = el('i');
    dot.style.background = colors[i];
    legendItem.appendChild(dot);
    legendItem.appendChild(document.createTextNode('Z' + (i + 1) + ' ' + rkDuration(seconds)));
    legend.appendChild(legendItem);
  });
  wrap.appendChild(legend);
  return wrap;
}

/**
 * Garmin's aerobic and anaerobic training effect, each as a score out of 5 with its bar, then
 * Garmin's label: how much the run loaded each energy system, as the watch rates it.
 * @param {RunBlock} block Run block.
 * @returns {HTMLElement|null} The bars, or null when Garmin gave no aerobic effect.
 */
function rkTrainingEffect(block) {
  if (block.te_aerobie == null) return null;
  const wrap = el('div', 'rk-so-te');
  [
    { label: 'Aérobie', score: block.te_aerobie },
    { label: 'Anaérobie', score: block.te_anaerobie },
  ].forEach(({ label, score }) => {
    if (score == null) return;
    const row = el('div', 'te');
    const track = el('div', 't');
    track.appendChild(el('span', null, label));
    const rounded = Math.round(score * RUN_ONE_DECIMAL_FACTOR) / RUN_ONE_DECIMAL_FACTOR;
    track.appendChild(el('b', null, rounded.toFixed(1).replace('.', ',') + ' / 5'));
    row.appendChild(track);
    const barBox = el('div', 'p');
    const fill = el('i');
    fill.style.width = (score / RUN_TRAINING_EFFECT_MAX) * RUN_FULL_PERCENT + '%';
    barBox.appendChild(fill);
    row.appendChild(barBox);
    wrap.appendChild(row);
  });
  if (block.te_libelle) {
    const labelRow = el('div', 'te-lab');
    labelRow.appendChild(el('b', null, block.te_libelle));
    labelRow.appendChild(document.createTextNode(' · effet d’entraînement selon Garmin'));
    wrap.appendChild(labelRow);
  }
  return wrap;
}

/**
 * Empty chart in the 100 × 100 viewBox, stretched to its box, with its three grid lines.
 * @returns {SVGSVGElement} The chart SVG.
 */
function runChartSvg() {
  const chartSvg = svg('svg', { viewBox: '0 0 100 100', preserveAspectRatio: 'none' });
  RUN_CHART_GRID_PERCENTS.forEach((y) => {
    chartSvg.appendChild(
      svg('line', { x1: 0, x2: RUN_FULL_PERCENT, y1: y, y2: y, class: 'grille' })
    );
  });
  return chartSvg;
}

/**
 * Range of a heart-rate axis: the rates plus a margin, widened to whole steps, so that the curve
 * never touches the edges and the labels are round.
 * @param {number[]} heartRates Heart rates drawn, in bpm.
 * @param {number} marginBpm Margin above and below, in bpm.
 * @param {number} stepBpm Rounding step, in bpm.
 * @returns {{min: number, max: number}} Axis bounds, in bpm.
 */
function runHeartAxisRange(heartRates, marginBpm, stepBpm) {
  return {
    min: Math.floor((Math.min.apply(null, heartRates) - marginBpm) / stepBpm) * stepBpm,
    max: Math.ceil((Math.max.apply(null, heartRates) + marginBpm) / stepBpm) * stepBpm,
  };
}

/**
 * Labels of a heart-rate axis: maximum at the top, middle, minimum at the bottom.
 * @param {{min: number, max: number}} range Result of runHeartAxisRange.
 * @returns {Array<{topPercent: number, label: string}>} Ticks for runVerticalAxis.
 */
function runHeartAxisTicks(range) {
  return [
    { topPercent: 0, label: String(range.max) },
    { topPercent: RUN_HALF_PERCENT, label: String(Math.round((range.max + range.min) / 2)) },
    { topPercent: RUN_FULL_PERCENT, label: String(range.min) },
  ];
}

/**
 * Vertical axis beside a chart: one label per tick, placed by CSS `top`.
 * @param {string} className Axis class (`ag` left, `ad` or `ax` right).
 * @param {Array<{topPercent: number, label: string}>} ticks Labels from top to bottom.
 * @returns {HTMLElement} The axis.
 */
function runVerticalAxis(className, ticks) {
  const axisBox = el('div', className);
  ticks.forEach(({ topPercent, label }) => {
    const tickLabel = el('span', null, label);
    tickLabel.style.top = topPercent + '%';
    axisBox.appendChild(tickLabel);
  });
  return axisBox;
}

/**
 * Legend of the splits chart: pace bars, heart-rate curve when there is one, and the best km.
 * @param {boolean} hasHeartRate Whether the heart-rate curve is drawn.
 * @param {number} fastestPace Pace of the best km, in seconds per km.
 * @param {number} bestKm Number of the best km.
 * @returns {HTMLElement} The legend.
 */
function runSplitsLegend(hasHeartRate, fastestPace, bestKm) {
  const legend = el('div', 'leg');
  const paceLegend = el('span');
  paceLegend.appendChild(el('i', 'bar'));
  paceLegend.appendChild(document.createTextNode('Allure par kilomètre'));
  legend.appendChild(paceLegend);
  if (hasHeartRate) {
    const heartLegend = el('span');
    heartLegend.appendChild(el('i', 'fc'));
    heartLegend.appendChild(document.createTextNode('Cœur (bpm)'));
    legend.appendChild(heartLegend);
  }
  legend.appendChild(
    el('em', null, 'Meilleur km : ' + rkMmss(fastestPace) + ' (km ' + bestKm + ')')
  );
  return legend;
}

/**
 * One pace bar per km, its height growing with speed (fast is tall), the best km marked.
 * @param {Array<RunSplit>} valid Splits long enough to count.
 * @param {{paces: number[], fastest: number, slowest: number, best: number}} paceScale Pace of
 *   each split, the fastest and slowest paces (s/km) and the index of the best split.
 * @returns {HTMLElement} The columns.
 */
function runSplitsColumns(valid, paceScale) {
  const cols = el('div', 'cols');
  const minSpeed = 1 / (paceScale.slowest * SPLITS_SLOW_PACE_STRETCH);
  const maxSpeed = 1 / (paceScale.fastest * SPLITS_FAST_PACE_STRETCH);
  valid.forEach((split, i) => {
    const splitPace = paceScale.paces[i];
    const col = el('div', 'km' + (i === paceScale.best ? ' best' : ''));
    const heightRatio = (1 / splitPace - minSpeed) / (maxSpeed - minSpeed || 1);
    col.appendChild(el('b', null, rkMmss(splitPace)));
    const bar = el('i');
    bar.style.setProperty(
      '--p',
      Math.max(SPLITS_MIN_BAR_RATIO, Math.min(1, heightRatio)).toFixed(SPLITS_BAR_RATIO_DECIMALS)
    );
    col.appendChild(bar);
    col.title =
      'km ' +
      split.km +
      ' : ' +
      rkMmss(splitPace) +
      '/km' +
      (split.fc ? ', ' + Math.round(split.fc) + ' bpm' : '');
    cols.appendChild(col);
  });
  return cols;
}

/**
 * Heart-rate curve over the pace bars, one point in the middle of each km that has a rate.
 * @param {Array<RunSplit>} valid Splits long enough to count.
 * @param {number[]} heartRates Their known heart rates, in the same order.
 * @param {{min: number, max: number}} hrRange Heart-rate axis bounds.
 * @returns {HTMLElement} The overlay.
 */
function runSplitsHeartOverlay(valid, heartRates, hrRange) {
  const over = el('div', 'over');
  const chartSvg = runChartSvg();
  const hrPoints = [];
  valid.forEach((split, i) => {
    if (!split.fc) return;
    hrPoints.push({
      x: ((i + SPLITS_COLUMN_CENTER_RATIO) / valid.length) * RUN_FULL_PERCENT,
      y:
        RUN_FULL_PERCENT -
        ((split.fc - hrRange.min) / (hrRange.max - hrRange.min || 1)) * RUN_FULL_PERCENT,
    });
  });
  chartSvg.appendChild(
    svg('path', {
      d: hrPoints
        .map((point, i) => (i ? 'L' : 'M') + point.x.toFixed(2) + ',' + point.y.toFixed(2))
        .join(' '),
      class: 'l',
    })
  );
  over.appendChild(chartSvg);
  hrPoints.forEach((point, i) => {
    const pointDot = el('i', 'pt');
    pointDot.style.left = point.x + '%';
    pointDot.style.top = point.y + '%';
    pointDot.title = Math.round(heartRates[i]) + ' bpm';
    over.appendChild(pointDot);
  });
  return over;
}

/**
 * Kilometre numbers under the splits chart.
 * @param {Array<RunSplit>} valid Splits long enough to count.
 * @returns {HTMLElement} The labels.
 */
function runSplitsKmLabels(valid) {
  const xs = el('div', 'xs');
  valid.forEach((split) => {
    xs.appendChild(el('span', null, 'km ' + split.km));
  });
  return xs;
}

/**
 * Kilometre by kilometre: legend on top, pace bars on a grid, heart-rate curve in the same area,
 * bpm axis on the right, km numbers at the bottom. Drawn when Garmin gave no curve.
 * @param {Array<RunSplit>|undefined} splits Splits of the run (Strava).
 * @returns {HTMLElement|null} The chart, or null with fewer than two splits long enough to count.
 */
function rkSplits(splits) {
  const valid = (splits || []).filter((split) => split.s && split.m && split.m >= MIN_SPLIT_METRES);
  if (valid.length < 2) return null;
  const splitPaces = valid.map((split) => split.s / (split.m / RUN_METRES_PER_KM));
  const fastestPace = Math.min.apply(null, splitPaces);
  const paceScale = {
    paces: splitPaces,
    fastest: fastestPace,
    slowest: Math.max.apply(null, splitPaces),
    best: splitPaces.indexOf(fastestPace),
  };
  const heartRates = valid.map((split) => split.fc).filter(Boolean);
  const hasHeartRate = heartRates.length >= 2;
  const wrap = el('div', 'rk-so-combo');
  wrap.appendChild(runSplitsLegend(hasHeartRate, fastestPace, valid[paceScale.best].km));
  const zone = el('div', 'zone');
  zone.appendChild(runSplitsColumns(valid, paceScale));
  const hrRange = hasHeartRate
    ? runHeartAxisRange(heartRates, SPLITS_HR_MARGIN_BPM, SPLITS_HR_STEP_BPM)
    : null;
  if (hrRange) zone.appendChild(runSplitsHeartOverlay(valid, heartRates, hrRange));
  wrap.appendChild(zone);
  if (hrRange) wrap.appendChild(runVerticalAxis('ax', runHeartAxisTicks(hrRange)));
  wrap.appendChild(runSplitsKmLabels(valid));
  return wrap;
}

/**
 * Pace and heart-rate curve of the run, under its figures. Curve colours come from CSS
 * (.rk-so-serie .aire/.allure/.coeur, the same tokens as the legend): inline `var(--rk-coeur)`
 * overrides pointed at undefined variables and left both curves unpainted.
 * @param {RunBlock} block Run block.
 * @returns {HTMLElement|null} The curve, or null when Garmin gave too few samples.
 */
function rkRunCurve(block) {
  return rkRunSeries(block);
}

/**
 * Kilometre-by-kilometre chart, shown in the details sheet when the run has no curve.
 * @param {Array<RunSplit>|undefined} splits Splits of the run.
 * @returns {HTMLElement|null} The chart, or null with too few splits.
 */
function rkSplitsCurve(splits) {
  return rkSplits(splits);
}

/**
 * Moving average of one column of the series, skipping missing values; a sample with no value
 * around it stays null so that the curve breaks there.
 * @param {Array<Array<number|null>>} samples Wire samples of `serie`.
 * @param {number} column Column to smooth (RUN_SERIES_PACE_COLUMN or RUN_SERIES_HR_COLUMN).
 * @param {number} radius Samples taken on each side.
 * @returns {Array<number|null>} One smoothed value per sample.
 */
function runSeriesSmooth(samples, column, radius) {
  const smoothed = [];
  for (let i = 0; i < samples.length; i++) {
    let sum = 0;
    let count = 0;
    for (let j = Math.max(0, i - radius); j <= Math.min(samples.length - 1, i + radius); j++) {
      if (samples[j][column] != null) {
        sum += samples[j][column];
        count++;
      }
    }
    smoothed.push(count ? sum / count : null);
  }
  return smoothed;
}

/**
 * Scales of the run curve: the pace axis between two quantiles of the smoothed pace (whole steps,
 * at least MIN_PACE_RANGE_S wide) and the heart-rate axis when enough samples have a rate.
 * @param {Array<Array<number|null>>} samples Wire samples of `serie`.
 * @param {{pace: Array<number|null>, heartRate: Array<number|null>}} smoothed Smoothed columns.
 * @returns {{totalKm: number, fastPace: number, slowPace: number, hasHeartRate: boolean,
 *   hrRange: ({min: number, max: number}|null)}|null} The scales, or null with too few paces.
 */
function runSeriesScale(samples, smoothed) {
  const totalKm = samples[samples.length - 1][RUN_SERIES_KM_COLUMN] || 1;
  const sortedPaces = smoothed.pace
    .filter((pace) => pace != null)
    .slice()
    .sort((left, right) => left - right);
  if (sortedPaces.length < RUN_SERIES_MIN_POINTS) return null;
  const paceStep = RUN_SERIES_PACE_STEP_S;
  const fastPace =
    Math.floor(sortedPaces[Math.floor(sortedPaces.length * RUN_SERIES_FAST_QUANTILE)] / paceStep) *
    paceStep;
  let slowPace =
    Math.ceil(sortedPaces[Math.floor(sortedPaces.length * RUN_SERIES_SLOW_QUANTILE)] / paceStep) *
    paceStep;
  if (slowPace - fastPace < MIN_PACE_RANGE_S) slowPace = fastPace + MIN_PACE_RANGE_S;
  const presentHeartRates = smoothed.heartRate.filter(Boolean);
  const hasHeartRate = presentHeartRates.length > RUN_SERIES_MIN_POINTS;
  return {
    totalKm,
    fastPace,
    slowPace,
    hasHeartRate,
    hrRange: hasHeartRate
      ? runHeartAxisRange(presentHeartRates, RUN_SERIES_HR_MARGIN_BPM, RUN_SERIES_HR_STEP_BPM)
      : null,
  };
}

/**
 * Horizontal position of a distance on the curve.
 * @param {Object} scale Result of runSeriesScale.
 * @param {number} km Distance, in km.
 * @returns {number} Position, in percent of the width.
 */
function runSeriesX(scale, km) {
  return (km / scale.totalKm) * RUN_FULL_PERCENT;
}

/**
 * Vertical position of a pace (fast at the top), clamped to the chart.
 * @param {Object} scale Result of runSeriesScale.
 * @param {number} pace Pace, in seconds per km.
 * @returns {number} Position, in percent of the height.
 */
function runSeriesPaceY(scale, pace) {
  return Math.max(
    0,
    Math.min(
      RUN_FULL_PERCENT,
      ((pace - scale.fastPace) / (scale.slowPace - scale.fastPace)) * RUN_FULL_PERCENT
    )
  );
}

/**
 * Vertical position of a heart rate (high at the top).
 * @param {Object} scale Result of runSeriesScale (with a heart-rate range).
 * @param {number} bpm Heart rate.
 * @returns {number} Position, in percent of the height.
 */
function runSeriesHeartY(scale, bpm) {
  const range = scale.hrRange;
  return RUN_FULL_PERCENT - ((bpm - range.min) / (range.max - range.min || 1)) * RUN_FULL_PERCENT;
}

/**
 * Legend of the run curve: mean pace, then mean and max heart rate when the curve has one.
 * @param {RunBlock} block Run block.
 * @param {boolean} hasHeartRate Whether the heart-rate line is drawn.
 * @returns {HTMLElement} The legend.
 */
function runSeriesLegend(block, hasHeartRate) {
  const legend = el('div', 'leg');
  const paceLegend = el('span', 'p');
  paceLegend.appendChild(el('i'));
  paceLegend.appendChild(document.createTextNode('Allure'));
  paceLegend.appendChild(el('b', null, rkMmss(block.allure_s) + '/km'));
  legend.appendChild(paceLegend);
  if (hasHeartRate) {
    const heartLegend = el('span', 'h');
    heartLegend.appendChild(el('i'));
    heartLegend.appendChild(document.createTextNode('Cœur'));
    heartLegend.appendChild(el('b', null, block.fc_moy ? Math.round(block.fc_moy) + ' bpm' : ''));
    if (block.fc_max) heartLegend.appendChild(el('small', null, 'max ' + Math.round(block.fc_max)));
    legend.appendChild(heartLegend);
  }
  return legend;
}

/**
 * Labels of the pace axis: fastest at the top, middle, slowest at the bottom.
 * @param {Object} scale Result of runSeriesScale.
 * @returns {Array<{topPercent: number, label: string}>} Ticks for runVerticalAxis.
 */
function runSeriesPaceTicks(scale) {
  return [
    { topPercent: 0, label: rkMmss(scale.fastPace) },
    { topPercent: RUN_HALF_PERCENT, label: rkMmss((scale.fastPace + scale.slowPace) / 2) },
    { topPercent: RUN_FULL_PERCENT, label: rkMmss(scale.slowPace) },
  ];
}

/**
 * Outline of the pace area: down to the bottom at the first sample with a pace, along the pace,
 * then back along the bottom; samples without a pace are skipped.
 * @param {Array<Array<number|null>>} samples Wire samples of `serie`.
 * @param {Array<number|null>} paceYs Vertical position of each sample's pace, null without one.
 * @param {Object} scale Result of runSeriesScale.
 * @returns {string} SVG path data.
 */
function runSeriesAreaPath(samples, paceYs, scale) {
  let areaPath = '';
  let first = true;
  samples.forEach((sample, i) => {
    if (paceYs[i] == null) return;
    const x = runSeriesX(scale, sample[RUN_SERIES_KM_COLUMN]).toFixed(2);
    areaPath += (first ? ' M' + x + ',100 L' : ' L') + x + ',' + paceYs[i].toFixed(2);
    first = false;
  });
  return (areaPath + ' L100,100 Z').trim();
}

/**
 * Line of a curve over distance, broken wherever a sample has no value.
 * @param {Array<Array<number|null>>} samples Wire samples of `serie`.
 * @param {Array<number|null>} ys Vertical position of each sample, null where the line breaks.
 * @param {Object} scale Result of runSeriesScale.
 * @returns {string} SVG path data.
 */
function runSeriesLinePath(samples, ys, scale) {
  let path = '';
  let newSegment = true;
  samples.forEach((sample, i) => {
    if (ys[i] == null) {
      newSegment = true;
      return;
    }
    path +=
      (newSegment ? ' M' : ' L') +
      runSeriesX(scale, sample[RUN_SERIES_KM_COLUMN]).toFixed(2) +
      ',' +
      ys[i].toFixed(2);
    newSegment = false;
  });
  return path.trim();
}

/**
 * Plot area of the run curve: grid, flat pace area, pace line and heart-rate line.
 * @param {Array<Array<number|null>>} samples Wire samples of `serie`.
 * @param {{pace: Array<number|null>, heartRate: Array<number|null>}} smoothed Smoothed columns.
 * @param {Object} scale Result of runSeriesScale.
 * @returns {HTMLElement} The plot area.
 */
function runSeriesChart(samples, smoothed, scale) {
  const zone = el('div', 'zone');
  const chartSvg = runChartSvg();
  const paceYs = smoothed.pace.map((pace) => (pace == null ? null : runSeriesPaceY(scale, pace)));
  chartSvg.appendChild(
    svg('path', { d: runSeriesAreaPath(samples, paceYs, scale), class: 'aire' })
  );
  chartSvg.appendChild(
    svg('path', { d: runSeriesLinePath(samples, paceYs, scale), class: 'allure' })
  );
  if (scale.hasHeartRate) {
    const heartYs = smoothed.heartRate.map((bpm) => (bpm ? runSeriesHeartY(scale, bpm) : null));
    chartSvg.appendChild(
      svg('path', { d: runSeriesLinePath(samples, heartYs, scale), class: 'coeur' })
    );
  }
  zone.appendChild(chartSvg);
  return zone;
}

/**
 * Distances of the ticks under the curve: whole steps, plus the total distance when it falls far
 * enough past the last step to have room for its label.
 * @param {number} totalKm Distance of the run, in km.
 * @returns {number[]} Tick distances, in km.
 */
function runSeriesDistanceTicks(totalKm) {
  const stepKm =
    totalKm >= RUN_SERIES_LONG_RUN_KM
      ? RUN_SERIES_LONG_RUN_TICK_KM
      : totalKm >= RUN_SERIES_MEDIUM_RUN_KM
        ? RUN_SERIES_MEDIUM_RUN_TICK_KM
        : RUN_SERIES_SHORT_RUN_TICK_KM;
  const ticks = [];
  for (let tick = 0; tick <= totalKm + RUN_SERIES_TICK_SLACK_KM; tick += stepKm) ticks.push(tick);
  if (totalKm - ticks[ticks.length - 1] > stepKm * RUN_SERIES_LAST_TICK_MIN_STEPS)
    ticks.push(totalKm);
  return ticks;
}

/**
 * Distance axis under the curve; the first and last labels carry the unit.
 * @param {Object} scale Result of runSeriesScale.
 * @returns {HTMLElement} The axis.
 */
function runSeriesDistanceAxis(scale) {
  const axisBox = el('div', 'ax');
  const ticks = runSeriesDistanceTicks(scale.totalKm);
  ticks.forEach((tick, i) => {
    const isLast = i === ticks.length - 1;
    const rounded = Math.round(tick * RUN_ONE_DECIMAL_FACTOR) / RUN_ONE_DECIMAL_FACTOR;
    const tickLabel = el(
      'span',
      null,
      rounded.toString().replace('.', ',') + (tick === 0 || isLast ? ' km' : '')
    );
    tickLabel.style.left = runSeriesX(scale, tick) + '%';
    if (isLast) tickLabel.classList.add('fin');
    axisBox.appendChild(tickLabel);
  });
  return axisBox;
}

/**
 * The two Garmin charts (pace, heart rate) overlaid over distance: a flat blue pace area (fast at
 * the top) and a red heart-rate line. Pace is smoothed over about 9 samples (the curve was too
 * jagged), heart rate over about 50 s.
 * @param {RunBlock} block Run block (`serie`, `allure_s`, `fc_moy`, `fc_max`).
 * @returns {HTMLElement|null} The curve, or null when the series is too short.
 */
function rkRunSeries(block) {
  const samples = block.serie || [];
  if (samples.length < RUN_SERIES_MIN_POINTS) return null;
  const smoothed = {
    pace: runSeriesSmooth(samples, RUN_SERIES_PACE_COLUMN, RUN_SERIES_PACE_SMOOTHING_SAMPLES),
    heartRate: runSeriesSmooth(samples, RUN_SERIES_HR_COLUMN, RUN_SERIES_HR_SMOOTHING_SAMPLES),
  };
  const scale = runSeriesScale(samples, smoothed);
  if (!scale) return null;
  const wrap = el('div', 'rk-so-serie');
  wrap.appendChild(runSeriesLegend(block, scale.hasHeartRate));
  wrap.appendChild(runVerticalAxis('ag', runSeriesPaceTicks(scale)));
  wrap.appendChild(runSeriesChart(samples, smoothed, scale));
  wrap.appendChild(
    runVerticalAxis('ad', scale.hasHeartRate ? runHeartAxisTicks(scale.hrRange) : [])
  );
  wrap.appendChild(runSeriesDistanceAxis(scale));
  return wrap;
}
/** Columns of the run's figures banner. */
const RUN_BLOCK_BANNER_COLUMNS = 3;
/** `position` option of rkMiniBars meaning "no bar highlighted". */
const RUN_BLOCK_NO_BAR_POSITION = -1;
/** A heart-rate curve needs at least this many points to be drawn. */
const ACTIVITY_HR_MIN_POINTS = 20;
/** Lowest heart rate of the activity curve, and the range it spans, in bpm. */
const ACTIVITY_HR_FLOOR_BPM = 40;
const ACTIVITY_HR_RANGE_BPM = 60;
/** Most columns of the activity figures banner. */
const ACTIVITY_BANNER_MAX_COLUMNS = 4;

/**
 * Items of the heart-rate zone bar drawn in the heart cell: one per zone, with its minutes and
 * the colour of rkZoneColor, so that the cell matches the zone bar of the details.
 * @param {number[]} zonesSeconds Seconds spent in each zone.
 * @returns {Array<{nom: string, valeur: number, couleur: string}>} Items for rkMiniShare.
 */
function runBlockZoneItems(zonesSeconds) {
  return zonesSeconds.map((seconds, i) => ({
    nom: 'Zone ' + (i + 1) + ' · ' + rkDuration(seconds),
    valeur: seconds,
    couleur: rkZoneColor(i),
  }));
}

/**
 * « Voir sur Strava » link, with the Strava logo (dropped if it fails to load, so that no broken
 * image shows).
 * @param {string} url Activity URL.
 * @returns {HTMLAnchorElement} The link.
 */
function runBlockStravaLink(url) {
  const link = el('a');
  const logoBox = el('i', 'rk-a-logo');
  const logoImg = rkImg('strava.com');
  logoImg.onerror = () => {
    logoImg.remove();
  };
  logoBox.appendChild(logoImg);
  link.appendChild(logoBox);
  link.appendChild(document.createTextNode('Voir sur Strava'));
  link.href = url;
  link.target = '_blank';
  link.rel = 'noopener';
  return link;
}

/**
 * Map column of the run: the route with its start and end legend, or a « no trace » note so
 * that the column keeps its place.
 * @param {RunBlock} block Run block.
 * @returns {HTMLElement} The map box.
 */
function runBlockMapBox(block) {
  const mapBox = el('div', 'rk-so-map');
  const routeMap = block.trace ? rkLargeRouteMap(block.trace, block.carte, mapBox) : null;
  if (!routeMap) {
    mapBox.classList.add('sans');
    mapBox.appendChild(el('span', null, 'Pas de tracé pour cette sortie'));
    return mapBox;
  }
  mapBox.appendChild(routeMap);
  const legend = el('div', 'rk-so-map-l');
  const start = el('span', 'dep');
  start.appendChild(el('i'));
  start.appendChild(document.createTextNode('Départ'));
  const arrival = el('span', 'arr');
  arrival.appendChild(el('i'));
  arrival.appendChild(document.createTextNode('Arrivée'));
  legend.appendChild(start);
  legend.appendChild(arrival);
  mapBox.appendChild(legend);
  return mapBox;
}

/**
 * Place of a run: its `lieu`, else what follows the first comma of the subtitle (a block
 * without `lieu` carries the place only there).
 * @param {RunBlock} block Run block.
 * @returns {string} Place name (possibly empty).
 */
function runBlockLocation(block) {
  if (block.lieu !== undefined) return block.lieu || '';
  return String(block.sous_titre || '')
    .split(', ')
    .slice(1)
    .join(', ');
}

/**
 * Figures of the run: distance, duration, pace (against the previous similar run), then heart
 * rate, calories and cadence only when the watch measured them.
 * @param {RunBlock} block Run block.
 * @returns {Array<KpiItem>} Figures for rkKpiBanner.
 */
function runBlockFigures(block) {
  const gap = block.precedente ? block.allure_s - block.precedente.allure_s : null;
  const figures = [
    {
      libelle: 'Distance',
      valeur: rkKm(block.distance_km),
      note: block.denivele_m != null ? 'D+ ' + Math.round(block.denivele_m) + ' m' : '',
      ico: 'rk-route',
    },
    {
      libelle: 'Durée',
      valeur: rkMinutes(block.duree_min),
      note: 'en mouvement',
      ico: 'rk-chrono',
    },
    {
      libelle: 'Allure',
      valeur: rkMmss(block.allure_s) + '/km',
      note:
        gap != null
          ? (gap <= 0 ? '−' : '+') +
            Math.abs(gap) +
            ' s contre le ' +
            rkShortDate(block.precedente.date)
          : '',
      ico: 'rk-course',
    },
  ];
  if (block.fc_moy)
    figures.push({
      libelle: 'Cœur',
      valeur: Math.round(block.fc_moy) + ' bpm',
      note: block.fc_max ? 'max ' + Math.round(block.fc_max) : '',
      ico: 'rk-coeur',
    });
  if (block.kcal)
    figures.push({
      libelle: 'Calories',
      valeur: Math.round(block.kcal) + ' kcal',
      ico: 'rk-flamme',
    });
  if (block.cadence)
    figures.push({
      libelle: 'Cadence',
      valeur: block.cadence + ' pas/min',
      note: block.vo2max ? 'VO2max ' + String(block.vo2max).replace('.', ',') : '',
      ico: 'rk-jauge',
    });
  return figures;
}

/**
 * Colour and drawing of each figure cell (variety reference: the Pacing programme; the owner): one
 * stroke per km, time of each km, pace km by km, time per heart-rate zone. The colour is that of
 * the data type.
 * @param {RunBlock} block Run block.
 * @param {Array<RunSplit>} kmSplits Kilometre splits long enough to count.
 * @returns {Object<string, {tint: string, viz: (HTMLElement|null)}>} Cell style by figure label.
 */
function runBlockCellViz(block, kmSplits) {
  return {
    Distance: {
      tint: 'd-distance',
      viz: kmSplits.length >= 2 ? rkMiniProgress(RUN_FULL_PERCENT) : null,
    },
    Durée: {
      tint: 'd-duree',
      viz: rkMiniBars(
        kmSplits.map((split) => (split.s / split.m) * RUN_METRES_PER_KM),
        { count: kmSplits.length, position: RUN_BLOCK_NO_BAR_POSITION }
      ),
    },
    Allure: {
      tint: 'd-allure',
      viz: rkMiniSparkline(kmSplits.map((split) => (-split.s / split.m) * RUN_METRES_PER_KM)),
    },
    Cœur: {
      tint: 'd-coeur',
      viz: block.zones_fc_s ? rkMiniShare(runBlockZoneItems(block.zones_fc_s)) : null,
    },
    Calories: { tint: 'd-calories', viz: null },
    Cadence: { tint: 'd-cadence', viz: null },
  };
}

/**
 * Figures banner of the run, each cell with its colour and drawing (runBlockCellViz), flat
 * because it sits inside the run card.
 * @param {RunBlock} block Run block.
 * @returns {HTMLElement} The banner.
 */
function runBlockBanner(block) {
  const figures = runBlockFigures(block);
  const kmSplits = (block.splits || []).filter(
    (split) => split.s && split.m && split.m >= MIN_SPLIT_METRES
  );
  const vizByLabel = runBlockCellViz(block, kmSplits);
  figures.forEach((figure) => {
    const cellViz = vizByLabel[figure.libelle];
    figure.sans_visuel = true;
    if (cellViz) {
      figure.teinte = cellViz.tint;
      if (cellViz.viz) figure.viz = cellViz.viz;
    }
  });
  const banner = rkKpiBanner(figures, 'forme', RUN_BLOCK_BANNER_COLUMNS);
  banner.classList.add('plat');
  return banner;
}

/**
 * Garmin box: training effect and time per heart-rate zone, grouped because both come from the
 * watch and move together into the details sheet.
 * @param {RunBlock} block Run block.
 * @returns {HTMLElement} The box (no children when Garmin has nothing).
 */
function runBlockGarminBox(block) {
  const garminBox = el('div', 'rk-so-garmin');
  const effect = rkTrainingEffect(block);
  if (effect) garminBox.appendChild(effect);
  if (!block.zones_fc_s) return garminBox;
  const zoneBox = rkHeartRateZones(block.zones_fc_s);
  if (zoneBox) {
    const zonesWrap = el('div', 'rk-so-zw');
    zonesWrap.appendChild(el('div', 'rk-so-zt', 'Temps par zone cardiaque'));
    zonesWrap.appendChild(zoneBox);
    garminBox.appendChild(zonesWrap);
  }
  return garminBox;
}

/**
 * Best efforts of the run (fastest stretch of each distance), the run's records at a glance.
 * @param {Array<RunEffort>} efforts Best efforts.
 * @returns {HTMLElement} The box.
 */
function runBlockEffortsBox(efforts) {
  const effortsBox = el('div', 'rk-so-efforts');
  effortsBox.appendChild(el('h5', null, 'Meilleurs efforts de la sortie'));
  const list = el('div', 'l');
  efforts.forEach((effort) => {
    const effortCell = el('span');
    effortCell.appendChild(el('small', null, effort.nom));
    effortCell.appendChild(el('b', null, rkChrono(effort.s)));
    list.appendChild(effortCell);
  });
  effortsBox.appendChild(list);
  return effortsBox;
}

/**
 * Details of the run, shown in the sheet: Garmin box, km-by-km splits (when no curve replaces
 * them) and best efforts.
 * @param {RunBlock} block Run block.
 * @param {HTMLElement} garminBox Result of runBlockGarminBox.
 * @param {HTMLElement|null} curve The pace and heart-rate curve, if any.
 * @returns {HTMLElement} The bottom container.
 */
function runBlockBottom(block, garminBox, curve) {
  const bottom = el('div', 'rk-so-bas');
  if (garminBox.children.length) {
    const garminBottom = el('div', 'rk-so-garmin-bas');
    garminBottom.appendChild(el('h5', null, 'Effet d’entraînement et zones cardiaques'));
    garminBottom.appendChild(garminBox);
    bottom.appendChild(garminBottom);
  }
  if (!curve) {
    const splitsChart = rkSplitsCurve(block.splits);
    if (splitsChart) {
      const splitsBox = el('div', 'rk-so-km');
      splitsBox.appendChild(el('h5', null, 'Kilomètre par kilomètre'));
      splitsBox.appendChild(splitsChart);
      bottom.appendChild(splitsBox);
    }
  }
  if (block.efforts && block.efforts.length) bottom.appendChild(runBlockEffortsBox(block.efforts));
  return bottom;
}

/**
 * Button opening the details sheet, which keeps the card short.
 * @param {RunBlock} block Run block.
 * @param {HTMLElement} bottom Details to show in the sheet.
 * @returns {HTMLButtonElement} The button.
 */
function runBlockSheetButton(block, bottom) {
  const sheetBtn = el('button');
  const iconEl = el('i');
  sheetBtn.type = 'button';
  iconEl.appendChild(createIcon('rk-jauge'));
  sheetBtn.appendChild(iconEl);
  sheetBtn.appendChild(document.createTextNode('Effet d’entraînement, zones et meilleurs efforts'));
  sheetBtn.onclick = () => {
    rkOpenSheetModal({
      title: block.nom || 'Sortie',
      subtitle: block.titre || 'Ta dernière activité',
      fill: (sheetArea) => {
        sheetArea.appendChild(bottom);
      },
    });
  };
  return sheetBtn;
}

/**
 * Button opening the pace and heart-rate curve sheet, keeping the run card compact.
 * @param {RunBlock} block Run block.
 * @param {HTMLElement} curve Curve element built by rkRunCurve.
 * @returns {HTMLButtonElement} The button.
 */
function runBlockCurveButton(block, curve) {
  const curveBtn = el('button');
  const iconEl = el('i');
  curveBtn.type = 'button';
  iconEl.appendChild(createIcon('rk-coeur'));
  curveBtn.appendChild(iconEl);
  curveBtn.appendChild(document.createTextNode('Allure et cœur'));
  curveBtn.onclick = () => {
    rkOpenSheetModal({
      title: 'Allure et cœur',
      subtitle: block.nom || 'Sortie',
      fill: (sheetArea) => {
        const curveBox = el('div', 'rk-so-km');
        curveBox.appendChild(curve);
        sheetArea.appendChild(curveBox);
      },
    });
  };
  return curveBtn;
}

/** The view of the latest activity last chosen with the arrows. */
const RUN_VIEW_STORAGE_KEY = 'rk-so-vue';

/**
 * Header and content of the latest activity: the map first and the figures one arrow away when the
 * activity has a route, else the figures alone.
 * @param {HTMLElement} card Card to fill.
 * @param {{header: HTMLElement, figures: HTMLElement, mapBox: HTMLElement|null}} parts Parts.
 */
function runCardFillViews(card, { header, figures, mapBox }) {
  card.appendChild(header);
  if (!mapBox) {
    card.appendChild(figures);
    return;
  }
  const pager = rkViewPager(
    [
      { key: 'carte', label: 'la carte', node: mapBox },
      { key: 'chiffres', label: 'les chiffres', node: figures },
    ],
    { storageKey: RUN_VIEW_STORAGE_KEY }
  );
  header.appendChild(pager.nav);
  card.appendChild(pager.stage);
}

/**
 * A record beaten on the run: a gold trophy and one word ahead of the hour, no pill.
 * @param {HTMLElement} header Session header to mark.
 */
function runMarkRecord(header) {
  const mark = el('span', 'rk-so-record');
  mark.title = 'Record sur cette sortie';
  mark.appendChild(createIcon('rk-trophee', 'ico'));
  mark.appendChild(el('b', null, 'Record'));
  const line = header.querySelector('.rk-sc-nom p');
  if (line) line.prepend(mark, ' · ');
  else header.querySelector('.rk-sc-nom').appendChild(mark);
}

/**
 * Latest run: route map or figures, and buttons opening the curve and details sheets alongside the
 * Strava link.
 * @param {RunBlock} block Run block (wire shape, built by build/health/running.py).
 * @returns {HTMLElement} The card.
 */
function renderRunBlock(block) {
  const card = el('div', 'carte rk-sortie');
  const info = el('div', 'rk-so-inf');
  const header = rkSessionHeader({
    date: block.date,
    title: block.nom || 'Sortie',
    subtitle: [block.heure ? rkShortDate(block.heure, 'heure') : '', runBlockLocation(block)]
      .filter(Boolean)
      .join(' · '),
  });
  if (block.pr) runMarkRecord(header);
  info.appendChild(runBlockBanner(block));
  const garminBox = runBlockGarminBox(block);
  const curve = rkRunCurve(block);
  const mapBox = block.trace ? runBlockMapBox(block) : null;
  runCardFillViews(card, { header, figures: info, mapBox });
  const bottom = runBlockBottom(block, garminBox, curve);
  // The curve and details open in sheets, with the Strava link beside them.
  const linksBox = el('div', 'rk-docs');
  if (curve) linksBox.appendChild(runBlockCurveButton(block, curve));
  if (bottom.children.length) {
    bottom.classList.add('n' + bottom.children.length, 'ouvert');
    linksBox.appendChild(runBlockSheetButton(block, bottom));
  }
  if (block.lien && !PUBLIE) linksBox.appendChild(runBlockStravaLink(block.lien));
  if (linksBox.children.length) card.appendChild(linksBox);
  return card;
}

/**
 * Figures of a generic activity: only those the activity has data for, since a strength session, a
 * walk and a football match measure different things. The heart cell carries no drawing: the time
 * per zone has its own case under the figures (a ring alone under one figure unbalanced the row).
 * @param {ActivityBlock} block Activity block.
 * @returns {Array<KpiItem>} Figures for rkKpiBanner.
 */
function activityBlockCells(block) {
  const cells = [];
  if (block.duree_min)
    cells.push({
      libelle: 'Durée',
      valeur: rkMinutes(block.duree_min),
      ico: 'rk-chrono',
      teinte: 'd-duree',
    });
  if (block.distance_km)
    cells.push({
      libelle: 'Distance',
      valeur: rkKm(block.distance_km),
      note: block.denivele_m ? 'D+ ' + Math.round(block.denivele_m) + ' m' : '',
      ico: 'rk-route',
      teinte: 'd-distance',
    });
  if (block.fc_moy)
    cells.push({
      libelle: 'Cœur',
      valeur: Math.round(block.fc_moy) + ' bpm',
      note: block.fc_max ? 'max ' + Math.round(block.fc_max) : '',
      ico: 'rk-coeur',
      teinte: 'd-coeur',
    });
  if (block.kcal)
    cells.push({
      libelle: 'Calories',
      valeur: Math.round(block.kcal) + ' kcal',
      ico: 'rk-flamme',
      teinte: 'd-calories',
    });
  if (block.series)
    cells.push({
      libelle: 'Séries',
      valeur: String(block.series),
      note: block.reps ? block.reps + ' répétitions' : '',
      ico: 'rk-halt',
      teinte: 'd-duree',
    });
  if (block.tonnage)
    cells.push({
      libelle: 'Charge soulevée',
      valeur: formatNumber(Math.round(block.tonnage)) + ' kg',
      ico: 'rk-jauge',
      teinte: 'd-charge',
    });
  return cells;
}

/**
 * Row of an exercise of the activity: name, sets and repetitions, load on the right; sets the
 * watch did not recognise are counted without a name.
 * @param {StrengthExercise} exercise Exercise (`nom`, `series`, `reps`, `kg`, `inconnu`).
 * @returns {HTMLElement} List row.
 */
function activityBlockExerciseRow(exercise) {
  const setCount = exercise.series || (exercise.reps || []).length;
  const detail = exercise.inconnu
    ? 'non reconnues par la montre'
    : exercise.reps && exercise.reps.length
      ? exercise.reps.join(' · ') + ' répétitions'
      : '';
  const rightEl = exercise.kg ? el('b', null, String(exercise.kg).replace('.', ',') + ' kg') : null;
  return rkListRow({
    picture: 'rk-halt',
    title: exercise.inconnu ? setCount + ' séries' : exercise.nom,
    subtitle: exercise.inconnu
      ? detail
      : setCount + ' série' + (setCount > 1 ? 's' : '') + (detail ? ' · ' + detail : ''),
    trailing: rightEl,
  });
}

/**
 * Heart-rate curve of the activity on a fixed 40 to 100 bpm scale, drawn in the same style as
 * the run block so that both cards read alike.
 * @param {number[][]} points Wire points [seconds, bpm].
 * @returns {HTMLElement} The curve box.
 */
function activityBlockHeartCurve(points) {
  const hrBox = el('div', 'rk-so-km');
  const [firstSecond] = points[0];
  const [lastSecond] = points[points.length - 1];
  const hrSvg = svg('svg', { viewBox: '0 0 100 100', class: 'rk-curve-hr' });
  const pathData = points
    .map(([second, bpm], i) => {
      const x = ((second - firstSecond) / (lastSecond - firstSecond)) * RUN_FULL_PERCENT;
      const y =
        RUN_FULL_PERCENT -
        ((bpm - ACTIVITY_HR_FLOOR_BPM) / ACTIVITY_HR_RANGE_BPM) * RUN_FULL_PERCENT;
      return (i ? 'L' : 'M') + x.toFixed(2) + ',' + y.toFixed(2);
    })
    .join(' ');
  hrSvg.appendChild(svg('path', { d: pathData, class: 'rk-curve-hr-line' }));
  hrBox.appendChild(hrSvg);
  return hrBox;
}

/**
 * Fill the activity's info column: figures, exercises, time per zone and heart-rate curve, or
 * the block's note when there is nothing to show, so that the card is never empty.
 * @param {HTMLElement} info Info column.
 * @param {ActivityBlock} block Activity block.
 */
function activityBlockFillInfo(info, block) {
  const cells = activityBlockCells(block);
  cells.forEach((figure) => {
    figure.sans_visuel = true;
  });
  if (cells.length) {
    const banner = rkKpiBanner(
      cells,
      'forme',
      cells.length >= ACTIVITY_BANNER_MAX_COLUMNS ? ACTIVITY_BANNER_MAX_COLUMNS : cells.length
    );
    banner.classList.add('plat');
    info.appendChild(banner);
  }
  const exercises = (block.exos || []).filter((exercise) => !exercise.inconnu || exercise.series);
  if (exercises.length) {
    const exercisesBox = el('div', 'rk-so-km');
    exercisesBox.appendChild(el('h5', null, 'Exercices'));
    const exerciseList = el('ul', 'rk-liste');
    exercises.forEach((exercise) => {
      exerciseList.appendChild(activityBlockExerciseRow(exercise));
    });
    exercisesBox.appendChild(exerciseList);
    info.appendChild(exercisesBox);
  }
  if (!cells.length && !exercises.length)
    info.appendChild(el('p', 'rk-so-quand', block.note || ''));
  if (block.zones_fc_s && block.zones_fc_s.length && block.fc_moy) {
    const zonesBox = el('div', 'rk-so-km');
    zonesBox.appendChild(el('h5', null, 'Temps par zone cardiaque'));
    const zoneBox = rkHeartRateZones(block.zones_fc_s);
    if (zoneBox) {
      zonesBox.appendChild(zoneBox);
      info.appendChild(zonesBox);
    }
  }
  if (block.fc_points && block.fc_points.length >= ACTIVITY_HR_MIN_POINTS)
    info.appendChild(activityBlockHeartCurve(block.fc_points));
}

/**
 * Latest activity when it is not a run of 2 km or more: strength, walking, football and the rest in
 * compact form.
 * @param {ActivityBlock} block Activity block (wire shape).
 * @returns {HTMLElement} The card.
 */
function renderActivityBlock(block) {
  const card = el('div', 'carte rk-sortie rk-activite');
  const info = el('div', 'rk-so-inf');
  const routeMap =
    block.trace && block.genre !== 'muscu' ? rkLargeRouteMap(block.trace, null, null) : null;
  const header = rkSessionHeader({
    date: block.date,
    title: block.nom || 'Activité',
    subtitle: [
      block.heure ? rkShortDate(block.heure, 'heure') : '',
      block.agenda ? 'notée dans l’agenda' : '',
    ]
      .filter(Boolean)
      .join(' · '),
  });
  activityBlockFillInfo(info, block);
  let mapBox = null;
  if (routeMap) {
    mapBox = el('div', 'rk-so-map');
    mapBox.appendChild(routeMap);
  }
  runCardFillViews(card, { header, figures: info, mapBox });
  if (block.lien && !PUBLIE) {
    const linksBox = el('div', 'rk-docs');
    linksBox.appendChild(runBlockStravaLink(block.lien));
    card.appendChild(linksBox);
  }
  return card;
}
