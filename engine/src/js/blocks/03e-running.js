const ROUTE_MAP_VIEWBOX_WIDTH = 320;
const ROUTE_MAP_VIEWBOX_HEIGHT = 220;
const ROUTE_MAP_VIEWBOX_MARGIN = 16;
const ROUTE_DOT_RADIUS_PX = 5;
const ROUTE_MIN_SPAN_DEG = 1e-5;
const ROUTE_HALF_TURN_DEG = 180;
const ROUTE_FULL_TURN_DEG = 360;
const MIN_SPLIT_METRES = 300;
const SECONDS_PER_MINUTE = 60;
const MIN_PACE_RANGE_S = 90;
const MAP_TILE_PX = 256;
const TILE_MAP_FALLBACK_WIDTH_PX = 400;
const TILE_MAP_FALLBACK_HEIGHT_PX = 300;
const TILE_MAP_VIEW_PADDING_RATIO = 1.18;
const TILE_MAP_MIN_VIEW_WORLD_PX = 80;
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
function runMapProject(frame, [lat, lng]) {
  return {
    x: ((lng - frame.minLng) * frame.cosLat * frame.scale + frame.offsetX).toFixed(1),
    y: (ROUTE_MAP_VIEWBOX_HEIGHT - ((lat - frame.minLat) * frame.scale + frame.offsetY)).toFixed(1),
  };
}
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
function runTileProject([lat, lng], worldSize) {
  const latRad = (lat * Math.PI) / ROUTE_HALF_TURN_DEG;
  return {
    x: ((lng + ROUTE_HALF_TURN_DEG) / ROUTE_FULL_TURN_DEG) * worldSize,
    y: ((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2) * worldSize,
  };
}
function runTileBounds(projected) {
  const xs = projected.map((point) => point.x);
  const ys = projected.map((point) => point.y);
  const minX = Math.min.apply(null, xs);
  const maxX = Math.max.apply(null, xs);
  const minY = Math.min.apply(null, ys);
  const maxY = Math.max.apply(null, ys);
  return { minX, maxX, minY, maxY, centerX: (minX + maxX) / 2, centerY: (minY + maxY) / 2 };
}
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
function runTileDot(point, className) {
  return svg('circle', {
    cx: point.x.toFixed(1),
    cy: point.y.toFixed(1),
    r: ROUTE_DOT_RADIUS_PX,
    class: className,
  });
}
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
const RUN_FULL_PERCENT = 100;
const RUN_HALF_PERCENT = 50;
const RUN_CHART_GRID_PERCENTS = [0, RUN_HALF_PERCENT, RUN_FULL_PERCENT];
const RUN_ONE_DECIMAL_FACTOR = 10;
const RUN_METRES_PER_KM = 1000;
const RUN_HR_ZONE_NAMES = ['Z1 échauffement', 'Z2 facile', 'Z3 aérobie', 'Z4 seuil', 'Z5 maximale'];
const RUN_DEFAULT_ZONES_BELOW_THRESHOLD = 2;
const RUN_TRAINING_EFFECT_MAX = 5;
const SPLITS_SLOW_PACE_STRETCH = 1.1;
const SPLITS_FAST_PACE_STRETCH = 0.99;
const SPLITS_MIN_BAR_RATIO = 0.12;
const SPLITS_BAR_RATIO_DECIMALS = 3;
const SPLITS_HR_MARGIN_BPM = 3;
const SPLITS_HR_STEP_BPM = 5;
const SPLITS_COLUMN_CENTER_RATIO = 0.5;
const RUN_SERIES_MIN_POINTS = 20;
const RUN_SERIES_KM_COLUMN = 1;
const RUN_SERIES_PACE_COLUMN = 2;
const RUN_SERIES_HR_COLUMN = 3;
const RUN_SERIES_PACE_SMOOTHING_SAMPLES = 4;
const RUN_SERIES_HR_SMOOTHING_SAMPLES = 1;
const RUN_SERIES_FAST_QUANTILE = 0.02;
const RUN_SERIES_SLOW_QUANTILE = 0.97;
const RUN_SERIES_PACE_STEP_S = 30;
const RUN_SERIES_HR_MARGIN_BPM = 4;
const RUN_SERIES_HR_STEP_BPM = 10;
const RUN_SERIES_LONG_RUN_KM = 8;
const RUN_SERIES_LONG_RUN_TICK_KM = 2;
const RUN_SERIES_MEDIUM_RUN_KM = 4;
const RUN_SERIES_MEDIUM_RUN_TICK_KM = 1;
const RUN_SERIES_SHORT_RUN_TICK_KM = 0.5;
const RUN_SERIES_TICK_SLACK_KM = 1e-6;
const RUN_SERIES_LAST_TICK_MIN_STEPS = 0.45;
function rkZoneColor(i) {
  const stage = rkFindBlockByType(briefs[dayIndex], 'pacing_palier');
  const belowThreshold =
    stage && stage.zones_sous_seuil != null
      ? stage.zones_sous_seuil
      : RUN_DEFAULT_ZONES_BELOW_THRESHOLD;
  return i < belowThreshold ? 'd-coeur' : 'd-charge';
}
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
function runChartSvg() {
  const chartSvg = svg('svg', { viewBox: '0 0 100 100', preserveAspectRatio: 'none' });
  RUN_CHART_GRID_PERCENTS.forEach((y) => {
    chartSvg.appendChild(
      svg('line', { x1: 0, x2: RUN_FULL_PERCENT, y1: y, y2: y, class: 'grille' })
    );
  });
  return chartSvg;
}
function runHeartAxisRange(heartRates, marginBpm, stepBpm) {
  return {
    min: Math.floor((Math.min.apply(null, heartRates) - marginBpm) / stepBpm) * stepBpm,
    max: Math.ceil((Math.max.apply(null, heartRates) + marginBpm) / stepBpm) * stepBpm,
  };
}
function runHeartAxisTicks(range) {
  return [
    { topPercent: 0, label: String(range.max) },
    { topPercent: RUN_HALF_PERCENT, label: String(Math.round((range.max + range.min) / 2)) },
    { topPercent: RUN_FULL_PERCENT, label: String(range.min) },
  ];
}
function runVerticalAxis(className, ticks) {
  const axisBox = el('div', className);
  ticks.forEach(({ topPercent, label }) => {
    const tickLabel = el('span', null, label);
    tickLabel.style.top = topPercent + '%';
    axisBox.appendChild(tickLabel);
  });
  return axisBox;
}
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
function runSplitsKmLabels(valid) {
  const xs = el('div', 'xs');
  valid.forEach((split) => {
    xs.appendChild(el('span', null, 'km ' + split.km));
  });
  return xs;
}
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
function rkRunCurve(block) {
  return rkRunSeries(block);
}
function rkSplitsCurve(splits) {
  return rkSplits(splits);
}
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
function runSeriesX(scale, km) {
  return (km / scale.totalKm) * RUN_FULL_PERCENT;
}
function runSeriesPaceY(scale, pace) {
  return Math.max(
    0,
    Math.min(
      RUN_FULL_PERCENT,
      ((pace - scale.fastPace) / (scale.slowPace - scale.fastPace)) * RUN_FULL_PERCENT
    )
  );
}
function runSeriesHeartY(scale, bpm) {
  const range = scale.hrRange;
  return RUN_FULL_PERCENT - ((bpm - range.min) / (range.max - range.min || 1)) * RUN_FULL_PERCENT;
}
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
function runSeriesPaceTicks(scale) {
  return [
    { topPercent: 0, label: rkMmss(scale.fastPace) },
    { topPercent: RUN_HALF_PERCENT, label: rkMmss((scale.fastPace + scale.slowPace) / 2) },
    { topPercent: RUN_FULL_PERCENT, label: rkMmss(scale.slowPace) },
  ];
}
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
const RUN_BLOCK_BANNER_COLUMNS = 3;
const RUN_BLOCK_NO_BAR_POSITION = -1;
const ACTIVITY_HR_MIN_POINTS = 20;
const ACTIVITY_HR_FLOOR_BPM = 40;
const ACTIVITY_HR_RANGE_BPM = 60;
const ACTIVITY_BANNER_MAX_COLUMNS = 4;
function runBlockZoneItems(zonesSeconds) {
  return zonesSeconds.map((seconds, i) => ({
    nom: 'Zone ' + (i + 1) + ' · ' + rkDuration(seconds),
    valeur: seconds,
    couleur: rkZoneColor(i),
  }));
}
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
function runBlockLocation(block) {
  if (block.lieu !== undefined) return block.lieu || '';
  return String(block.sous_titre || '')
    .split(', ')
    .slice(1)
    .join(', ');
}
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
const RUN_VIEW_STORAGE_KEY = 'rk-so-vue';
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
function runMarkRecord(header) {
  const mark = el('span', 'rk-so-record');
  mark.title = 'Record sur cette sortie';
  mark.appendChild(createIcon('rk-trophee', 'ico'));
  mark.appendChild(el('b', null, 'Record'));
  const line = header.querySelector('.rk-sc-nom p');
  if (line) line.prepend(mark, ' · ');
  else header.querySelector('.rk-sc-nom').appendChild(mark);
}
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
