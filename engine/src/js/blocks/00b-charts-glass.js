const GLASS_MAX_DASHED_TICKS = 3;
const GLASS_GRADIENT_TOP_OPACITY = 0.28;
const GLASS_PILL_HEIGHT_PX = 20;
const GLASS_PILL_PAD_X_PX = 8;
const GLASS_PILL_GAP_PX = 10;
const GLASS_PILL_TEXT_DROP_PX = 13.5;
const GLASS_BAR_CORNER_PX = 6;
const GLASS_BAR_MUTED_OPACITY = 0.42;
const GLASS_EMPTY_BAR_HEIGHT_PX = 8;
const GLASS_EMPTY_BAR_RADIUS_PX = 4;
const GLASS_LAST_DOT_RADIUS_PX = 5.5;
const GLASS_LAST_DOT_STROKE_PX = 2.5;
const GLASS_LAST_RING_RADIUS_PX = 9;
const GLASS_LAST_RING_OPACITY = 0.26;
const GLASS_ZONE_BAND_OPACITY = 0.11;
const GLASS_ZONE_BAND_RADIUS_PX = 8;
const GLASS_ZONE_LABEL_INSET_X_PX = 6;
const GLASS_ZONE_LABEL_INSET_Y_PX = 12;
const GLASS_AVG_LINE_OPACITY = 0.78;
const GLASS_SPARK_MAX_HEIGHT_PX = 16;
const GLASS_SPARK_MIN_HEIGHT_PX = 2;
const GLASS_WEEK_LOOKBACK = 7;
const GLASS_TIME_BARS_MIN_COUNT = 4;
const GLASS_TIME_X_LABELS_TARGET = 3;
const RING_GLOW_BLUR_RATIO = 0.03;
const BARS_GLOW_BLUR_PX = 5;
const CURVE_GLOW_BLUR_PX = 4;
const GLOW_REACH_PER_BLUR = 4;
const GLOW_OPACITY = 0.4;
const LIGHT_COLOR_SHARE = '62%';
const LIGHT_START = '12%';
const LIGHT_END = '72%';
let glassGradientSequence = 0;
function glassFormatValue(value, unit, decimals) {
  return formatNumber(value, decimals) + (unit ? '\u00a0' + unit : '');
}
function glassFormatSignedDelta(delta, unit, decimals) {
  const sign = delta >= 0 ? '+' : '\u2212';
  return sign + glassFormatValue(Math.abs(delta), unit, decimals);
}
function glassFormatPercentDelta(current, previous) {
  if (!previous) return null;
  const pct = Math.round(((current - previous) / previous) * 100);
  const sign = pct >= 0 ? '+' : '\u2212';
  return sign + Math.abs(pct) + '\u00a0%';
}
function chartCompactTicks(ticks, hasZeroBaseline = false) {
  const limit = hasZeroBaseline ? GLASS_MAX_DASHED_TICKS + 1 : GLASS_MAX_DASHED_TICKS;
  if (ticks.length <= limit) return ticks;
  const last = ticks.length - 1;
  const picked = [];
  for (let slot = 0; slot < limit; slot++) {
    const idx = Math.round((slot * last) / (limit - 1));
    if (!picked.length || picked[picked.length - 1] !== ticks[idx]) picked.push(ticks[idx]);
  }
  return picked;
}
function chartSparseXIndices(count, target = GLASS_TIME_X_LABELS_TARGET) {
  const indices = new Set();
  if (count <= 0) return indices;
  if (count <= target) {
    for (let i = 0; i < count; i++) indices.add(i);
    return indices;
  }
  const steps = Math.max(2, target) - 1;
  for (let slot = 0; slot <= steps; slot++) indices.add(Math.round((slot * (count - 1)) / steps));
  return indices;
}
function chartAppendAreaGradient(root, color) {
  const id = 'rk-ag-' + ++glassGradientSequence;
  const defs = svg('defs');
  const grad = svg('linearGradient', { id, x1: '0', x2: '0', y1: '0', y2: '1' });
  grad.appendChild(
    svg('stop', {
      offset: '0%',
      'stop-color': color,
      'stop-opacity': String(GLASS_GRADIENT_TOP_OPACITY),
    })
  );
  grad.appendChild(
    svg('stop', {
      offset: '100%',
      'stop-color': color,
      'stop-opacity': '0',
    })
  );
  defs.appendChild(grad);
  root.appendChild(defs);
  return 'url(#' + id + ')';
}
function chartGlowLayer(root, { width, height, blur }) {
  const defs = svg('defs');
  const id = 'rk-gl-' + ++glassGradientSequence;
  const reach = blur * GLOW_REACH_PER_BLUR;
  const glow = svg('filter', {
    id,
    filterUnits: 'userSpaceOnUse',
    x: -reach,
    y: -reach,
    width: width + reach * 2,
    height: height + reach * 2,
  });
  glow.appendChild(svg('feGaussianBlur', { stdDeviation: blur, result: 'blur' }));
  const fade = svg('feComponentTransfer', { in: 'blur', result: 'glow' });
  fade.appendChild(svg('feFuncA', { type: 'linear', slope: GLOW_OPACITY }));
  glow.appendChild(fade);
  const merge = svg('feMerge');
  ['glow', 'SourceGraphic'].forEach((layerName) => {
    merge.appendChild(svg('feMergeNode', { in: layerName }));
  });
  glow.appendChild(merge);
  defs.appendChild(glow);
  const layer = svg('g', { filter: 'url(#' + id + ')' });
  root.appendChild(defs);
  root.appendChild(layer);
  return { defs, layer };
}
function chartAppendLastDot(root, { x, y, color, plain = false }) {
  if (!plain)
    root.appendChild(
      svg('circle', {
        cx: x,
        cy: y,
        r: GLASS_LAST_RING_RADIUS_PX,
        fill: color,
        'fill-opacity': GLASS_LAST_RING_OPACITY,
        class: 'rk-last-pt',
      })
    );
  root.appendChild(
    svg('circle', {
      cx: x,
      cy: y,
      r: GLASS_LAST_DOT_RADIUS_PX,
      fill: color,
      stroke: 'var(--v-float,var(--surface))',
      'stroke-width': GLASS_LAST_DOT_STROKE_PX,
      class: 'rk-last-pt',
    })
  );
}
function chartAppendLight(defs, color, light) {
  const id = 'rk-li-' + ++glassGradientSequence;
  const gradient = svg('linearGradient', { id, ...light });
  const lit = 'color-mix(in srgb, ' + color + ' ' + LIGHT_COLOR_SHARE + ', white)';
  [
    { offset: LIGHT_START, color: lit },
    { offset: LIGHT_END, color },
  ].forEach((stop) => {
    gradient.appendChild(svg('stop', { offset: stop.offset, style: 'stop-color:' + stop.color }));
  });
  defs.appendChild(gradient);
  return 'url(#' + id + ')';
}
function ringGlassLayer(root, size) {
  const { defs, layer } = chartGlowLayer(root, {
    width: size,
    height: size,
    blur: size * RING_GLOW_BLUR_RATIO,
  });
  const light = { gradientUnits: 'userSpaceOnUse', x1: 0, y1: 0, x2: size, y2: size };
  return { layer, paint: (color) => chartAppendLight(defs, color, light) };
}
function barsGlassLayer(root, { width, height, horizontal = false, stacked = false }) {
  const { defs, layer } = chartGlowLayer(root, { width, height, blur: BARS_GLOW_BLUR_PX });
  const light = stacked
    ? { gradientUnits: 'userSpaceOnUse', x1: 0, y1: 0, x2: 0, y2: height }
    : { x1: 0, y1: 0, x2: horizontal ? 1 : 0, y2: horizontal ? 0 : 1 };
  const paints = new Map();
  const paint = (color) => {
    if (!paints.has(color)) paints.set(color, chartAppendLight(defs, color, light));
    return paints.get(color);
  };
  return { layer, paint };
}
function chartRoundedBarPath({
  left,
  zero,
  width,
  height,
  radius = GLASS_BAR_CORNER_PX,
  downward = false,
}) {
  const corner = Math.max(0, Math.min(radius, width / 2, height));
  const dir = downward ? 1 : -1;
  return (
    'M' +
    left.toFixed(1) +
    ',' +
    zero.toFixed(1) +
    'V' +
    (zero + dir * (height - corner)).toFixed(1) +
    'q0,' +
    (dir * corner).toFixed(1) +
    ' ' +
    corner.toFixed(1) +
    ',' +
    (dir * corner).toFixed(1) +
    'H' +
    (left + width - corner).toFixed(1) +
    'q' +
    corner.toFixed(1) +
    ',0 ' +
    corner.toFixed(1) +
    ',' +
    (-dir * corner).toFixed(1) +
    'V' +
    zero.toFixed(1) +
    'Z'
  );
}
function chartAppendValueLabel(root, options) {
  const { anchorX, anchorY, text, width, marginLeft, marginRight, marginTop } = options;
  const textWidth = typeof rkTextWidth === 'function' ? rkTextWidth(text) : text.length * 6.8;
  const pillWidth = Math.ceil(textWidth + GLASS_PILL_PAD_X_PX * 2);
  const minX = marginLeft;
  const maxX = Math.max(minX, width - marginRight - pillWidth);
  const pillX = Math.max(minX, Math.min(maxX, anchorX - pillWidth / 2));
  const pillY = Math.max(2, anchorY - GLASS_PILL_HEIGHT_PX - GLASS_PILL_GAP_PX);
  const group = svg('g', { class: 'rk-g-pill' });
  const label = svg('text', {
    x: (pillX + pillWidth / 2).toFixed(1),
    y: (pillY + GLASS_PILL_TEXT_DROP_PX).toFixed(1),
    'text-anchor': 'middle',
  });
  label.textContent = text;
  group.appendChild(label);
  root.appendChild(group);
}
function linesExtractZoneBand(block) {
  const series = block.series || [];
  let highIdx = -1;
  let lowIdx = -1;
  let highVal = null;
  let lowVal = null;
  series.forEach((entry, idx) => {
    const pts = entry.points || [];
    if (!pts.length) return;
    const first = pts[0][1];
    if (!pts.every(([, val]) => val === first)) return;
    const lower = String(entry.nom || '')
      .trim()
      .toLowerCase();
    if (lower === 'haut') {
      highIdx = idx;
      highVal = first;
    } else if (lower === 'bas') {
      lowIdx = idx;
      lowVal = first;
    }
  });
  if (highIdx < 0 || lowIdx < 0 || highVal <= lowVal) return null;
  const bandIndices = new Set([highIdx, lowIdx]);
  const dataSeries = series.filter((_, idx) => !bandIndices.has(idx));
  if (!dataSeries.length) return null;
  return { high: highVal, low: lowVal, bandIndices, dataSeries };
}
function vendorsMonthSummary(block) {
  const categories = block.categories || [];
  const series = block.series || [];
  const hasCurrent = categories.length >= 2;
  const lastComplete = hasCurrent ? categories.length - 2 : Math.max(0, categories.length - 1);
  const prevComplete = lastComplete - 1;
  const totals = categories.map((_, idx) =>
    series.reduce((sum, entry) => sum + (Number(entry.valeurs[idx]) || 0), 0)
  );
  return {
    categories,
    completeEnd: lastComplete + 1,
    lastComplete,
    prevComplete,
    hasCurrent,
    totals,
  };
}
function glassFullMonthName(shortLabel) {
  return rkCapitalize(rkMonthName(shortLabel));
}
function vendorsHeaderMeta(block) {
  const summary = vendorsMonthSummary(block);
  const { categories, lastComplete, prevComplete, hasCurrent, totals } = summary;
  const unit = block.unite || '\u20ac';
  const figure = glassFormatValue(totals[lastComplete] || 0, unit);
  const lastMonth = glassFullMonthName(categories[lastComplete]);
  let subtitle = lastMonth;
  if (hasCurrent) {
    const curIdx = categories.length - 1;
    const curMonth = glassFullMonthName(categories[curIdx]).toLowerCase();
    const curAmount = totals[curIdx] || 0;
    subtitle =
      lastMonth + ' \u00b7 ' + curMonth + ' en cours\u00a0: ' + glassFormatValue(curAmount, unit);
  }
  const delta =
    prevComplete >= 0 ? glassFormatPercentDelta(totals[lastComplete], totals[prevComplete]) : null;
  const pill = delta ? delta + ' sur ' + categories[prevComplete] : null;
  return { figure, subtitle, pill };
}
function vendorsBuildMiniBars(values) {
  const spark = el('span', 'rk-viz rk-alim-spark');
  const maxVal = Math.max.apply(null, values.map((val) => Number(val) || 0).concat([1]));
  values.forEach((val, idx) => {
    const bar = el('i', idx === values.length - 1 ? 'on' : '');
    const heightPx = Math.max(
      GLASS_SPARK_MIN_HEIGHT_PX,
      Math.round(((Number(val) || 0) / maxVal) * GLASS_SPARK_MAX_HEIGHT_PX)
    );
    bar.style.height = heightPx + 'px';
    spark.appendChild(bar);
  });
  return spark;
}
function vendorsBuildRow(entry, context) {
  const { block, summary, tooltip } = context;
  const { categories, completeEnd, lastComplete, prevComplete, hasCurrent } = summary;
  const unit = block.unite || '\u20ac';
  const completeVals = (entry.valeurs || []).slice(0, completeEnd).map((val) => Number(val) || 0);
  const lastVal = completeVals[lastComplete] || 0;
  const prevVal = prevComplete >= 0 ? completeVals[prevComplete] || 0 : 0;
  const row = el('li', 'rk-alim-li');
  const domain = rkResolveBrand(entry.nom);
  const logo = domain ? rkLogo(domain, entry.nom, 'rk-alim-logo') : el('span', 'rk-alim-logo sans');
  if (!domain) logo.appendChild(createIcon('courses'));
  row.appendChild(logo);
  row.appendChild(el('span', 'rk-alim-nm', entry.nom));
  row.appendChild(el('span', 'rk-alim-am', glassFormatValue(lastVal, unit)));
  const sub = el('span', 'rk-alim-sub');
  sub.appendChild(vendorsBuildMiniBars(completeVals));
  const rangeLabel =
    completeVals.length > 1
      ? categories[0] + ' \u00e0 ' + categories[lastComplete]
      : categories[lastComplete] || '';
  sub.appendChild(
    el('span', 'rk-alim-note', rangeLabel + (entry.note ? ' \u00b7 ' + entry.note : ''))
  );
  row.appendChild(sub);
  const delta = glassFormatPercentDelta(lastVal, prevVal);
  const pillText = delta || (lastVal > 0 && prevVal === 0 ? 'nouveau' : '');
  if (pillText) row.appendChild(el('span', 'rk-ch-pil', pillText));
  const detailParts = categories
    .map((cat, idx) => {
      const amount = Number(entry.valeurs[idx]) || 0;
      if (hasCurrent && idx === categories.length - 1 && !amount) return null;
      return cat + '\u00a0: ' + glassFormatValue(amount, unit);
    })
    .filter(Boolean);
  row.addEventListener('mousemove', (event) => {
    tooltip.show(event, {
      label: entry.nom + ' \u00b7 ' + glassFullMonthName(categories[lastComplete]),
      value: glassFormatValue(lastVal, unit),
      color: 'var(--' + (entry.couleur || 'serie-1') + ')',
      detail: detailParts.join(' \u00b7 '),
    });
  });
  row.addEventListener('mouseleave', tooltip.hide);
  return row;
}
function barsBuildVendorsCard(block) {
  const card = el('div', 'carte graphe rk-alim-carte');
  card.appendChild(el('h4', null, block.titre));
  const tooltip = attachTooltip(card);
  const summary = vendorsMonthSummary(block);
  const list = el('ul', 'rk-liste rk-alim');
  const sorted = (block.series || [])
    .slice()
    .sort(
      (first, second) =>
        (second.valeurs[summary.lastComplete] || 0) - (first.valeurs[summary.lastComplete] || 0)
    );
  sorted.forEach((entry) => {
    list.appendChild(vendorsBuildRow(entry, { block, summary, tooltip }));
  });
  card.appendChild(list);
  return card;
}
function lineHeaderMeta(block) {
  const points = block.points || [];
  if (!points.length) return null;
  const cut = block.previsionnel_depuis == null ? points.length : block.previsionnel_depuis;
  const lastIdx = Math.max(0, Math.min(points.length - 1, cut - 1));
  const lastVal = points[lastIdx][1];
  const unit = block.unite || '';
  const figure = glassFormatValue(lastVal, unit);
  let pill = null;
  const isDaily =
    points.length >= GLASS_WEEK_LOOKBACK + 1 && /^\d{2}\/\d{2}/.test(String(points[0][0]));
  if (isDaily && lastIdx >= GLASS_WEEK_LOOKBACK) {
    const delta = lastVal - points[lastIdx - GLASS_WEEK_LOOKBACK][1];
    pill = glassFormatSignedDelta(delta, unit) + ' sur 7 jours';
  } else if (lastIdx >= 1) {
    const delta = lastVal - points[lastIdx - 1][1];
    pill = glassFormatSignedDelta(delta, unit) + ' vs ' + points[lastIdx - 1][0];
  }
  return { figure, pill };
}
function linesHeaderMeta(block) {
  const band = linesExtractZoneBand(block);
  const mainSeries = band ? band.dataSeries : block.series || [];
  if (mainSeries.length !== 1) return null;
  const pts = mainSeries[0].points || [];
  if (!pts.length) return null;
  const lastVal = pts[pts.length - 1][1];
  const inferredUnit =
    block.unite ||
    (/ms\b/i.test(block.sous_titre || '')
      ? 'ms'
      : /\bbpm\b/i.test(mainSeries[0].nom || '')
        ? 'bpm'
        : '');
  const figure = glassFormatValue(lastVal, inferredUnit);
  if (band) {
    const inZone = lastVal >= band.low && lastVal <= band.high;
    return {
      figure,
      subtitle: 'Moyenne de la nuit \u00b7 ta zone\u00a0: ' + band.low + ' \u00e0 ' + band.high,
      pill: inZone ? 'dans ta zone' : 'hors zone',
      pillDot: inZone ? 'var(--rk-vert)' : 'var(--rk-ambre-p)',
    };
  }
  let pill = null;
  if (pts.length >= GLASS_WEEK_LOOKBACK + 1) {
    const delta = lastVal - pts[pts.length - 1 - GLASS_WEEK_LOOKBACK][1];
    pill =
      delta === 0
        ? 'stable sur 7 jours'
        : glassFormatSignedDelta(delta, inferredUnit) + ' sur 7 jours';
  }
  return { figure, pill };
}
function barsSingleSeriesStats(block) {
  if (
    block.orientation === 'horizontale' ||
    block.empile ||
    block.en_chiffres ||
    block.par_fournisseur ||
    !block.series ||
    block.series.length !== 1 ||
    (block.categories || []).length < GLASS_TIME_BARS_MIN_COUNT
  )
    return null;
  const values = block.series[0].valeurs || [];
  const realizedEnd =
    block.previsionnel_depuis != null && block.previsionnel_depuis > 0
      ? Math.min(values.length, block.previsionnel_depuis)
      : values.length;
  const missing = new Set(block.manquants || []);
  const measured = [];
  values.slice(0, realizedEnd).forEach((val, idx) => {
    if (val == null) return;
    if (missing.has(idx) && !val) return;
    measured.push({ idx, val });
  });
  if (!measured.length) return null;
  const sum = measured.reduce((acc, item) => acc + item.val, 0);
  const hasFractions = measured.some((item) => Math.abs(item.val % 1) > 0.01);
  const decimals = hasFractions ? 1 : 0;
  let lastIdx = realizedEnd - 1;
  if (!block.manquant_libelle) {
    while (lastIdx > 0 && (values[lastIdx] == null || (missing.has(lastIdx) && !values[lastIdx])))
      lastIdx--;
  }
  const lastVal = values[lastIdx] == null ? null : values[lastIdx];
  return { average: sum / measured.length, lastVal, lastIdx, decimals };
}
function barsHeaderMeta(block) {
  const stats = barsSingleSeriesStats(block);
  if (!stats || stats.lastVal == null) return null;
  const unit = block.unite || '';
  return {
    figure: glassFormatValue(stats.lastVal, unit, stats.decimals),
    pill: 'moy.\u00a0' + glassFormatValue(stats.average, unit, stats.decimals),
  };
}
function rkChartHeaderMeta(block) {
  if (!block || !block.type) return null;
  if (block.type === 'barres' && block.par_fournisseur) return vendorsHeaderMeta(block);
  if (block.type === 'ligne') return lineHeaderMeta(block);
  if (block.type === 'lignes') return linesHeaderMeta(block);
  if (block.type === 'barres') return barsHeaderMeta(block);
  if (
    (block.type === 'anneau' || block.type === 'repartition') &&
    block.centre &&
    String(block.titre || '').indexOf(String(block.centre)) < 0
  ) {
    return { figure: String(block.centre) };
  }
  return null;
}
