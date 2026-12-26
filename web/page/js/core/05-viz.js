const RK_PICTOGRAMS = {
  oeil: '<path d="M2.06 12.35a1 1 0 0 1 0-.7 10.75 10.75 0 0 1 19.88 0 1 1 0 0 1 0 .7 10.75 10.75 0 0 1-19.88 0"/><circle cx="12" cy="12" r="3"/>',
  lune: '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
  cible:
    '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
  eclair: '<path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/>',
  goutte:
    '<path d="M12 22a7 7 0 0 0 7-7c0-2-1-3.9-3-5.5s-3.5-4-4-6.5c-.5 2.5-2 4.9-4 6.5C6 11.1 5 13 5 15a7 7 0 0 0 7 7z"/>',
  hausse: '<path d="m22 7-8.5 8.5-5-5L2 17"/><path d="M16 7h6v6"/>',
  etoile:
    '<path d="m12 2 3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/>',
  carte: '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M2 10h20"/>',
  colis:
    '<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><path d="M3.3 7 12 12l8.7-5M12 22V12M16.5 9.4 7.55 4.24"/>',
  pieces:
    '<circle cx="8" cy="8" r="6"/><path d="M18.09 10.37A6 6 0 1 1 10.34 18"/><path d="M7 6h1v4M16.71 13.88l.7.71-2.82 2.82"/>',
  tirelire:
    '<path d="M19 5c-1.5 0-2.8 1.4-3 2-3.5-1.5-11-.3-11 5 0 1.8 0 3 2 4.5V20h4v-2h3v2h4v-4c1-.5 1.7-1 2-2h2v-4h-2c0-1-.5-1.5-1-2V5z"/><path d="M2 9v1c0 1.1.9 2 2 2h1M16 11h.01"/>',
  calcul:
    '<rect x="4" y="2" width="16" height="20" rx="2"/><path d="M8 6h8M16 14v4M16 10h.01M12 10h.01M8 10h.01M12 14h.01M8 14h.01M12 18h.01M8 18h.01"/>',
  alerte:
    '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4M12 17h.01"/>',
  info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>',
  horloge: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
  bouclier: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
  bas: '<path d="M12 5v14M19 12l-7 7-7-7"/>',
  porte:
    '<path d="M11 20H2M22 20h-3M14 12h.01"/><path d="M11 4.56v16.16a1 1 0 0 0 1.24.97L19 20V5.56a2 2 0 0 0-1.52-1.94l-4-1A2 2 0 0 0 11 4.56z"/><path d="M11 4H8a2 2 0 0 0-2 2v14"/>',
  carburant:
    '<path d="M3 22h12M4 9h10"/><path d="M14 22V4a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v18"/><path d="M14 13h2a2 2 0 0 1 2 2v2a2 2 0 0 0 2 2 2 2 0 0 0 2-2V9.83a2 2 0 0 0-.59-1.42L18 5"/>',
};
Object.keys(RK_PICTOGRAMS).forEach((pictogramName) => {
  ICONS['rk-' + pictogramName] = RK_PICTOGRAMS[pictogramName];
});
const RK_COLORS = {
  rouge: 'var(--rk-c-rouge)',
  indigo: 'var(--rk-c-indigo)',
  vert: 'var(--rk-c-vert)',
  orange: 'var(--rk-c-orange)',
  ambre: 'var(--rk-c-ambre)',
  ciel: 'var(--rk-c-ciel)',
  bleu: 'var(--rk-c-bleu)',
  violet: 'var(--rk-c-violet)',
  sarcelle: 'var(--rk-c-sarcelle)',
  ardoise: 'var(--rk-c-ardoise)',
  cyan: 'var(--rk-c-cyan)',
  pourpre: 'var(--rk-c-pourpre)',
};
const RK_DAY_MS = 86400000;
const RK_NOON_SUFFIX = 'T12:00:00';
const RK_MINI_BARS_DEFAULT_COUNT = 14;
const RK_MINI_CHART_MIN_POINTS = 3;
const RK_MINI_BAR_MIN_HEIGHT_PCT = 6;
const RK_MINI_BAR_STAGGER_MS = 28;
const RK_MINI_PROGRESS_MIN_PCT = 3;
function rkChartColor(text) {
  const lowered = String(text || '').toLowerCase();
  const rule = RK_CHART_COLORS.find(({ pattern }) => pattern.test(lowered));
  return rule ? rule.token : null;
}
function rkApplyAllIcons(text) {
  const lowered = String(text || '').toLowerCase();
  const found = [];
  const seen = {};
  RK_ICON_RULES.forEach(({ pattern, icon, tone }) => {
    if (!pattern.test(lowered) || seen[icon]) return;
    seen[icon] = 1;
    found.push({ icon, tone });
  });
  return found;
}
function rkPickIcon(item, section, taken) {
  const fixed =
    section === 'foot' && RK_FOOT_KPI_ICONS.find(({ pattern }) => pattern.test(item.libelle));
  if (fixed) {
    taken[fixed.icon] = 1;
    return { icon: fixed.icon, tone: 'bleu' };
  }
  const text = item.libelle + ' ' + item.valeur;
  const candidates = rkApplyAllIcons(text).concat([
    { icon: rkGlyphIcon(text, section), tone: RK_SECTION_ICONS[section] || 'bleu' },
  ]);
  let free = candidates.find((candidate) => !taken[candidate.icon]);
  if (!free) {
    const spare = (RK_FALLBACK_ICONS[section] || []).find((name) => !taken[name]);
    free = spare ? { icon: spare, tone: candidates[0].tone } : candidates[0];
  }
  taken[free.icon] = 1;
  return free;
}
function rkParseNumber(text) {
  const match = String(text == null ? '' : text)
    .replace(/[  ]/g, '')
    .match(/[+\-−]?\d+(?:[,.]\d+)?/);
  return match ? parseFloat(match[0].replace('−', '-').replace(',', '.')) : null;
}
function rkWalkBlocks(blocks, visit) {
  (blocks || []).forEach((block) => {
    if (block.type === 'deux') {
      rkWalkBlocks(block.blocs, visit);
      return;
    }
    visit(block);
  });
}
function rkCollectBlocks(brief) {
  if (brief._rkSeries) return brief._rkSeries;
  const found = [];
  brief.themes.forEach((theme) => {
    rkWalkBlocks(theme.blocs, (block) => {
      if (/^(barres|ligne|lignes|aires|programme)$/.test(block.type)) found.push(block);
    });
  });
  brief._rkSeries = found;
  return found;
}
function rkFindBlock(brief, pattern) {
  return rkCollectBlocks(brief).find((block) => pattern.test(block.titre || ''));
}
function rkDailyValues(points) {
  const byDay = {};
  points.forEach(([day, value]) => {
    byDay[day] = value;
  });
  const [firstDay] = points[0];
  const [lastDay] = points[points.length - 1];
  const last = new Date(lastDay + RK_NOON_SUFFIX);
  const values = [];
  for (
    let day = new Date(firstDay + RK_NOON_SUFFIX);
    day <= last;
    day = new Date(day.getTime() + RK_DAY_MS)
  ) {
    const value = byDay[rkIsoDay(day)];
    values.push(value == null ? null : value);
  }
  return values;
}
function rkExtractSeriesValues(block, seriesName) {
  if (!block) return null;
  if (block.type === 'ligne') return block.points.map(([, value]) => value);
  if (block.type === 'lignes') {
    const series =
      block.series.find((entry) => seriesName && seriesName.test(entry.nom)) || block.series[0];
    if (block.axe_jours && series.points.length > 1) return rkDailyValues(series.points);
    return series.points.map(([, value]) => value);
  }
  if (block.type === 'aires')
    return block.categories.map((_, index) =>
      block.series.reduce((sum, series) => sum + (series.valeurs[index] || 0), 0)
    );
  if (block.type === 'barres' && block.series && block.series[0]) {
    const missing = block.manquants || [];
    return block.series[0].valeurs.map((value, index) =>
      missing.indexOf(index) >= 0 && !value ? null : value
    );
  }
  return null;
}
function rkMiniProgress(percent, rightText, leftText) {
  const wrapper = el('div', 'rk-viz');
  const track = el('div', 'rk-prog' + (percent >= 100 ? ' plein' : ''));
  const fill = el('i');
  fill.style.setProperty('--p', Math.max(RK_MINI_PROGRESS_MIN_PCT, Math.min(100, percent)) + '%');
  track.appendChild(fill);
  if (rightText) {
    const row = el('div', 'rk-prog-r');
    row.appendChild(track);
    row.appendChild(el('b', null, rightText));
    wrapper.appendChild(row);
  } else wrapper.appendChild(track);
  if (leftText) {
    const caption = el('div', 'rk-prog-l');
    caption.appendChild(el('span', null, leftText));
    wrapper.appendChild(caption);
  }
  return wrapper;
}
function rkDrawBehind(chart, line) {
  chart.insertBefore(line, chart.firstChild);
}
function rkMiniBarClass({ value, index, here, hasPosition, strong }) {
  let state = '';
  if (index === here) state = ' der';
  else if (index > here) state = ' apres';
  else if (hasPosition) state = ' avant';
  return (value == null ? 'rk-nul' : '') + state + (strong ? ' fort' : '');
}
function rkMiniBars(values, options = {}) {
  const { count, position, strong, threshold } = options;
  const recent = (values || []).slice(-(count || RK_MINI_BARS_DEFAULT_COUNT));
  if (recent.filter((value) => value != null).length < RK_MINI_CHART_MIN_POINTS) return null;
  const maxValue =
    Math.max.apply(null, recent.map((value) => value || 0).concat([threshold || 0])) || 1;
  const known = recent.filter((value) => value != null);
  const average = known.reduce((sum, value) => sum + value, 0) / known.length;
  const wrapper = el('div', 'rk-viz rk-mb');
  const row = el('div', 'rk-mb-r');
  const hasPosition = position != null && position >= 0;
  const here = hasPosition ? position : recent.length - 1;
  recent.forEach((value, index) => {
    const bar = el(
      'span',
      rkMiniBarClass({ value, index, here, hasPosition, strong: !!(strong && strong[index]) })
    );
    const level = value == null ? average : value;
    bar.style.setProperty(
      '--h',
      Math.max(RK_MINI_BAR_MIN_HEIGHT_PCT, (level / maxValue) * 100) + '%'
    );
    bar.style.transitionDelay = index * RK_MINI_BAR_STAGGER_MS + 'ms';
    row.appendChild(bar);
  });
  if (threshold > 0) {
    const tick = el('i', 'rk-mb-seuil');
    tick.style.bottom = (threshold / maxValue) * 100 + '%';
    wrapper.appendChild(tick);
  }
  wrapper.appendChild(row);
  return wrapper;
}
const RK_SPARK_WIDTH = 100;
const RK_SPARK_HEIGHT = 32;
const RK_SPARK_MARGIN = 6;
const RK_SPARK_PLOT_LOSS = 13;
const RK_SPARK_DOT_LENGTH = 0.01;
const RK_SPARK_LONE_DOT_STYLE = 'stroke:currentColor;stroke-width:5;stroke-linecap:round';
const RK_RING_SIZE = 60;
const RK_RING_CENTRE = 30;
const RK_RING_RADIUS = 23;
const RK_RING_STROKE = 11;
const RK_RING_OVERLAP_RAD = 0.01;
const RK_RING_CLOSE_GUARD_RAD = 0.001;
const RK_LIGHT_COLORS = {
  rouge: 'var(--rk-rouge)',
  orange: 'var(--rk-ambre-p)',
  vert: 'var(--rk-vert)',
};
const RK_WINDOW_START_TIME = 'T18:00:00';
const RK_WINDOW_END_TIME = 'T08:00:00';
const RK_RANGE_TOP_OVER_HIGH_RATIO = 1.25;
const RK_RANGE_TOP_OVER_VALUE_RATIO = 1.1;
const RK_RANGE_BOTTOM_UNDER_LOW_RATIO = 0.6;
const RK_RANGE_BOTTOM_UNDER_VALUE_RATIO = 0.9;
function rkSparkCurveStart(values, first, last) {
  let start = first;
  while (start < last && values[start + 1] == null) {
    start++;
    while (values[start] == null) start++;
  }
  const kept = values.slice(start, last + 1).filter((value) => value != null);
  return kept.length >= RK_MINI_CHART_MIN_POINTS ? start : first;
}
function rkSparklineData(values, position) {
  let gaps = null;
  let average = 0;
  let known = values;
  if (position == null && values) {
    let first = 0;
    let last = values.length - 1;
    while (first <= last && values[first] == null) first++;
    while (last >= first && values[last] == null) last--;
    first = rkSparkCurveStart(values, first, last);
    const body = values.slice(first, last + 1);
    const actuals = body.filter((value) => value != null);
    known = actuals;
    if (actuals.length >= RK_MINI_CHART_MIN_POINTS && actuals.length < body.length) {
      gaps = body;
      average = actuals.reduce((sum, value) => sum + value, 0) / actuals.length;
    }
  }
  if (!gaps) known = (known || []).filter((value) => value != null);
  return { values: known, gaps, average };
}
function rkSparkY(value, { min, range }) {
  return (
    RK_SPARK_HEIGHT -
    RK_SPARK_MARGIN -
    ((value - min) / range) * (RK_SPARK_HEIGHT - RK_SPARK_PLOT_LOSS)
  );
}
function rkSparkDot(x, y, { style, class: className }) {
  return svg('line', {
    x1: x,
    x2: x + RK_SPARK_DOT_LENGTH,
    y1: y,
    y2: y,
    style,
    'vector-effect': 'non-scaling-stroke',
    class: className,
  });
}
function rkSparkSegment(chart, segment) {
  const { x: firstX, y: firstY } = segment[0];
  if (segment.length < 2) {
    chart.appendChild(rkSparkDot(firstX, firstY, { style: RK_SPARK_LONE_DOT_STYLE, class: 'l' }));
    return;
  }
  const path = rkSmoothPath(segment);
  const { x: lastX } = segment[segment.length - 1];
  chart.appendChild(
    svg('path', {
      d: path + ' L' + lastX + ',' + RK_SPARK_HEIGHT + ' L' + firstX + ',' + RK_SPARK_HEIGHT + ' Z',
      class: 'a',
    })
  );
  chart.appendChild(svg('path', { d: path, class: 'l' }));
}
function rkSparkLastDot(x, y) {
  const dot = el('i', x >= RK_SPARK_WIDTH ? 'pt fin' : 'pt');
  dot.style.left = x + '%';
  dot.style.top = (y / RK_SPARK_HEIGHT) * 100 + '%';
  return dot;
}
function rkSparkCanvas() {
  return svg('svg', {
    viewBox: '0 0 ' + RK_SPARK_WIDTH + ' ' + RK_SPARK_HEIGHT,
    preserveAspectRatio: 'none',
    class: 'rk-spark',
  });
}
function rkSparklineWithGaps(gaps, scale) {
  const wrapper = el('div', 'rk-viz rk-sw');
  const chart = rkSparkCanvas();
  const segments = [];
  let current = null;
  let lastPoint = null;
  gaps.forEach((value, index) => {
    const x = (index / (gaps.length - 1)) * RK_SPARK_WIDTH;
    if (value == null) {
      current = null;
      return;
    }
    if (!current) {
      current = [];
      segments.push(current);
    }
    const y = rkSparkY(value, scale);
    current.push({ x, y });
    lastPoint = { x, y };
  });
  segments.forEach((segment) => {
    rkSparkSegment(chart, segment);
  });
  wrapper.appendChild(chart);
  wrapper.appendChild(rkSparkLastDot(lastPoint.x, lastPoint.y));
  return wrapper;
}
function rkSparklineContinuous(values, position, scale) {
  const future = position != null && position > 0 && position < values.length - 1;
  const points = values.map((value, index) => ({
    x: (index / (values.length - 1)) * RK_SPARK_WIDTH,
    y: rkSparkY(value, scale),
  }));
  const here = future ? position : points.length - 1;
  const path = rkSmoothPath(points.slice(0, here + 1));
  const { x: lastX, y: lastY } = points[here];
  const wrapper = el('div', 'rk-viz rk-sw');
  const chart = rkSparkCanvas();
  chart.appendChild(
    svg('path', {
      d: path + ' L' + lastX + ',' + RK_SPARK_HEIGHT + ' L0,' + RK_SPARK_HEIGHT + ' Z',
      class: 'a',
    })
  );
  chart.appendChild(svg('path', { d: path, class: 'l' }));
  if (future) {
    const futurePath = rkSmoothPath(points.slice(here));
    chart.appendChild(
      svg('path', {
        d:
          futurePath +
          ' L' +
          RK_SPARK_WIDTH +
          ',' +
          RK_SPARK_HEIGHT +
          ' L' +
          lastX +
          ',' +
          RK_SPARK_HEIGHT +
          ' Z',
        class: 'a f',
      })
    );
    chart.appendChild(svg('path', { d: futurePath, class: 'l f' }));
  }
  wrapper.appendChild(chart);
  wrapper.appendChild(rkSparkLastDot(lastX, lastY));
  return wrapper;
}
function rkMiniSparkline(values, position) {
  const data = rkSparklineData(values, position);
  if (data.values.length < RK_MINI_CHART_MIN_POINTS) return null;
  const min = Math.min.apply(null, data.values);
  const max = Math.max.apply(null, data.values);
  const scale = { min, range: max - min || 1 };
  if (data.gaps) return rkSparklineWithGaps(data.gaps, scale);
  return rkSparklineContinuous(data.values, position, scale);
}
function rkMiniRing(segments, base) {
  const ring = svg('svg', {
    viewBox: '0 0 ' + RK_RING_SIZE + ' ' + RK_RING_SIZE,
    class: 'rk-part-an',
    'aria-hidden': 'true',
  });
  const sum = segments.reduce((total, segment) => total + segment.valeur, 0);
  const whole = Math.max(base || sum, sum);
  let angle = 0;
  ring.appendChild(
    svg('circle', {
      cx: RK_RING_CENTRE,
      cy: RK_RING_CENTRE,
      r: RK_RING_RADIUS,
      fill: 'none',
      stroke: 'var(--surface-2)',
      'stroke-width': RK_RING_STROKE,
    })
  );
  segments.forEach((segment) => {
    const sweep = (segment.valeur / whole) * Math.PI * 2;
    if (sweep <= 0) return;
    const overlap = segments.length > 1 ? RK_RING_OVERLAP_RAD : 0;
    ring.appendChild(
      svg('path', {
        d: arc(
          RK_RING_CENTRE,
          RK_RING_CENTRE,
          RK_RING_RADIUS,
          angle,
          Math.min(angle + sweep + overlap, angle + Math.PI * 2 - RK_RING_CLOSE_GUARD_RAD)
        ),
        fill: 'none',
        stroke: 'var(--' + segment.couleur + ')',
        'stroke-width': RK_RING_STROKE,
      })
    );
    angle += sweep;
  });
  return ring;
}
function rkSearchField({ label, onInput }) {
  const field = el('input', 'rk-search');
  field.type = 'search';
  field.placeholder = label;
  field.setAttribute('aria-label', label);
  field.oninput = () => {
    onInput(field.value);
  };
  return field;
}
function rkMiniSegments(items, value, onChange, options) {
  const settings = options || {};
  const group = settings.into || el('div', 'rk-seg');
  group.classList.add('rk-seg');
  if (settings.className) group.classList.add(settings.className);
  group.setAttribute('role', 'group');
  if (settings.label) group.setAttribute('aria-label', settings.label);
  group.update = (pressed) => {
    [].forEach.call(group.children, (button) => {
      button.setAttribute('aria-pressed', button.dataset.v === String(pressed) ? 'true' : 'false');
    });
  };
  items.forEach(({ value: itemValue, label: itemLabel, domain, disabled, content }) => {
    const button = el('button', null, content ? '' : itemLabel);
    if (content) {
      button.title = itemLabel;
      button.setAttribute('aria-label', itemLabel);
      button.appendChild(content);
    }
    button.disabled = Boolean(disabled);
    if (domain) {
      const logo = rkLogo(domain, itemLabel, 'mini');
      logo.setAttribute('aria-hidden', 'true');
      button.prepend(logo);
    }
    button.type = 'button';
    button.dataset.v = String(itemValue);
    button.onclick = () => {
      group.update(itemValue);
      if (onChange) onChange(itemValue);
    };
    group.appendChild(button);
  });
  group.update(value);
  return group;
}
function rkMiniSwitch(options) {
  const settings = options || {};
  const toggle = el(
    settings.drawn ? 'span' : 'button',
    'maison-switch' + (settings.mini ? ' mini' : '')
  );
  if (!settings.drawn) {
    toggle.type = 'button';
    toggle.setAttribute('role', 'switch');
  }
  if (settings.label) toggle.setAttribute('aria-label', settings.label);
  toggle.appendChild(el('i'));
  toggle.setOn = (on) => {
    toggle.classList.toggle('on', !!on);
    if (!settings.drawn) toggle.setAttribute('aria-checked', on ? 'true' : 'false');
    return toggle;
  };
  toggle.setOn(!!settings.on);
  return toggle;
}
function rkMiniShare(segments, total, unit) {
  const shown = (segments || []).filter((segment) => segment.valeur > 0);
  if (!shown.length) return null;
  const sum = shown.reduce((runningSum, segment) => runningSum + segment.valeur, 0);
  const base = total || sum;
  const wrapper = el('div', 'rk-viz rk-part');
  const legend = el('div', 'rk-part-l');
  shown.forEach((segment) => {
    const name = String(segment.nom).replace(/\s*\(.*$/, '');
    const entry = el('span');
    const swatch = el('i');
    swatch.style.background = 'var(--' + segment.couleur + ')';
    entry.appendChild(swatch);
    entry.appendChild(el('span', 'rk-part-n', name));
    entry.appendChild(
      el(
        'b',
        null,
        unit
          ? formatNumber(segment.valeur, 0) + ' ' + unit
          : Math.round((segment.valeur / base) * 100) + ' %'
      )
    );
    entry.title = name;
    legend.appendChild(entry);
  });
  wrapper.appendChild(rkMiniRing(shown, base));
  wrapper.appendChild(legend);
  return wrapper;
}
function rkMiniStack(block) {
  const totals = block.categories.map((_, index) =>
    block.series.reduce((sum, series) => sum + (series.valeurs[index] || 0), 0)
  );
  const maxTotal = Math.max.apply(null, totals) || 1;
  const wrapper = el('div', 'rk-viz rk-mb rk-pile');
  const row = el('div', 'rk-mb-r');
  let count = totals.length;
  while (count && !totals[count - 1]) count--;
  if (count < 2) return null;
  for (let index = 0; index < count; index++) {
    const column = el('span');
    column.style.setProperty(
      '--h',
      Math.max(RK_MINI_BAR_MIN_HEIGHT_PCT, (totals[index] / maxTotal) * 100) + '%'
    );
    column.style.transitionDelay = index * RK_MINI_BAR_STAGGER_MS + 'ms';
    block.series.forEach((series) => {
      const slice = el('i');
      slice.style.cssText =
        'flex:' + (series.valeurs[index] || 0) + ' 0 0;background:var(--' + series.couleur + ')';
      slice.title = series.nom;
      column.appendChild(slice);
    });
    row.appendChild(column);
  }
  wrapper.appendChild(row);
  return wrapper;
}
function rkFormatPrice(value, unit) {
  if (typeof value !== 'number') return value;
  return formatNumber(value, value % 1 ? 2 : 0) + (unit ? ' ' + unit : '');
}
function rkBuildPriceLogo(domain, hasDots) {
  const mark = el('i', 'rk-marque mini');
  const image = rkImg(domain);
  image.onerror = () => {
    if (hasDots) {
      image.remove();
      mark.className = 'rk-prix-pt';
    } else mark.remove();
  };
  mark.appendChild(image);
  return mark;
}
function rkMiniPrice({ names, values, unit, domains, tooltips }) {
  const wrapper = el('div', 'rk-viz rk-prix' + (domains ? ' rk-prix-l' : ''));
  names.forEach((name, index) => {
    const row = el('span');
    const domain = domains ? domains[index] : rkResolveBrand(name);
    row.title = (tooltips && tooltips[index]) || name;
    if (domain) row.appendChild(rkBuildPriceLogo(domain, !!domains));
    else row.appendChild(domains ? el('i', 'rk-prix-pt') : el('small', null, name));
    if (domains) row.appendChild(el('span', 'rk-part-n', name));
    row.appendChild(el('b', null, rkFormatPrice(values[index], unit)));
    wrapper.appendChild(row);
  });
  return wrapper;
}
function rkMiniRange(value, low, high, settings = {}) {
  const { leftText, rightText } = settings;
  const top =
    settings.trackMax != null
      ? settings.trackMax
      : Math.max(high * RK_RANGE_TOP_OVER_HIGH_RATIO, value * RK_RANGE_TOP_OVER_VALUE_RATIO);
  const bottom =
    settings.trackMin != null
      ? settings.trackMin
      : Math.min(low * RK_RANGE_BOTTOM_UNDER_LOW_RATIO, value * RK_RANGE_BOTTOM_UNDER_VALUE_RATIO);
  const position = (point) => Math.max(0, Math.min(100, ((point - bottom) / (top - bottom)) * 100));
  const wrapper = el('div', 'rk-viz');
  if (settings.tint) wrapper.style.setProperty('--t', 'var(--' + settings.tint + ')');
  const track = el('div', 'rk-plage');
  const fill = el('i', 'valeur');
  fill.style.width = position(value) + '%';
  track.appendChild(fill);
  [low, high].forEach((bound) => {
    const marker = el('i', 'borne');
    marker.style.left = position(bound) + '%';
    track.appendChild(marker);
  });
  wrapper.appendChild(track);
  if (!settings.hideLegend) {
    const captions = el('div', 'rk-prog-l');
    captions.appendChild(el('span', null, leftText ?? 'plage ' + low + ' à ' + high));
    let where = 'au-dessus';
    if (value >= low && value <= high) where = 'dans la plage';
    else if (value < low) where = 'sous la plage';
    captions.appendChild(rightText ? el('span', null, rightText) : el('b', null, where));
    wrapper.appendChild(captions);
  }
  return wrapper;
}
function rkApplyTint(visual, token, title) {
  if (visual && token) visual.style.setProperty('--t', 'var(--' + token + ')');
  if (visual && title) visual.title = title;
  return visual;
}
function rkAllThemeBlocks(brief) {
  if (brief._rkBlocs) return brief._rkBlocs;
  const found = [];
  brief.themes.forEach((theme) => {
    rkWalkBlocks(theme.blocs, (block) => {
      found.push(block);
    });
  });
  brief._rkBlocs = found;
  return found;
}
function rkFindBlockByType(brief, type, pattern) {
  return rkAllThemeBlocks(brief).filter(
    (block) => block.type === type && (!pattern || pattern.test(block.titre || ''))
  )[0];
}
function rkFindMarketQuote(brief, name) {
  let quote = null;
  rkAllThemeBlocks(brief).forEach((block) => {
    if (block.type === 'cours' && !quote)
      quote = (block.items || []).filter((item) => item.nom === name)[0] || null;
  });
  return quote;
}
const RK_BUDGET_BAR_MIN_VALUE = 0.5;
const RK_BUDGET_BAR_MIN_HEIGHT_PCT = 4;
const RK_BUDGET_LEGEND_COUNT = 3;
const RK_STANDINGS_BAR_MIN_WIDTH_PCT = 3;
function rkDataVisual(visual) {
  if (visual.type === 'barres') return rkDataBarsVisual(visual);
  if (visual.type === 'jauge') return rkMiniProgress(visual.pct, visual.droite, visual.gauche);
  if (visual.type === 'fenetre') return rkMiniWindow(visual);
  if (visual.type === 'part') return rkMiniShare(visual.segs, visual.total || 0, visual.unite);
  if (visual.type === 'barres_b') return rkMiniBarsBudget(visual);
  if (visual.type === 'part_b') return rkMiniShareBudget(visual);
  if (visual.type === 'classement') return rkMiniStandings(visual);
  if (visual.type === 'depenses')
    return rkMiniPrice({
      names: visual.items.map((item) => item.nom),
      values: visual.items.map((item) => item.valeur),
      unit: '€',
      domains: visual.items.map(
        (item) =>
          item.domaine || rkResolveBrand(item.libelle) || rkResolveMerchant(item.libelle) || ''
      ),
      tooltips: visual.items.map((item) => item.libelle),
    });
  return null;
}
function rkMiniWindow({ debut, fin, cause }) {
  const start = Date.parse(debut + RK_WINDOW_START_TIME);
  const end = Date.parse(fin + RK_WINDOW_END_TIME);
  const elapsed = ((Date.now() - start) / (end - start)) * 100;
  const gauge = rkMiniProgress(elapsed);
  const span = 'Du ' + rkShortDate(debut) + ' au ' + rkShortDate(fin);
  return rkApplyTint(gauge, null, span + (cause ? ', ' + cause : ''));
}
function rkDataBarsVisual(visual) {
  const chart = rkMiniBars(visual.vals, {
    count: visual.vals.length,
    position: visual.pos,
    threshold: visual.seuil,
  });
  if (chart && visual.titres)
    [].forEach.call(chart.querySelectorAll('.rk-mb-r>span'), (bar, index) => {
      if (visual.titres[index]) bar.title = visual.titres[index];
    });
  if (chart && visual.tons)
    [].forEach.call(chart.querySelectorAll('.rk-mb-r>span'), (bar, index) => {
      const color = RK_LIGHT_COLORS[visual.tons[index]];
      if (color) bar.style.setProperty('--t', color);
    });
  const tick = chart && chart.querySelector('.rk-mb-seuil');
  if (tick && visual.seuil_titre) tick.title = visual.seuil_titre;
  return chart ? rkApplyTint(chart, null, visual.titre) : null;
}
function rkBuildBudgetColumn(visual, { value, index, maxValue }) {
  const thresholds = visual.seuils || [];
  const state = index === visual.pos ? 'der' : index > visual.pos ? 'apres' : 'avant';
  const column = el('span', state);
  if (value > RK_BUDGET_BAR_MIN_VALUE) {
    const bar = el('i');
    bar.style.height = Math.max(RK_BUDGET_BAR_MIN_HEIGHT_PCT, (value / maxValue) * 100) + '%';
    column.appendChild(bar);
  }
  if (thresholds[index] > 0) {
    const tick = el('u');
    tick.style.bottom = (thresholds[index] / maxValue) * 100 + '%';
    column.appendChild(tick);
  }
  if (visual.titres && visual.titres[index]) column.title = visual.titres[index];
  return column;
}
function rkMiniBarsBudget(visual) {
  const values = visual.vals || [];
  if (!values.length) return null;
  const maxValue = Math.max.apply(null, values.concat(visual.seuils || []).concat([1]));
  const wrapper = el('div', 'rk-viz rk-vb' + (visual.jours ? ' jours' : ''));
  const bars = el('div', 'rk-vb-p');
  const labels = el('div', 'rk-vb-e');
  values.forEach((value, index) => {
    bars.appendChild(rkBuildBudgetColumn(visual, { value, index, maxValue }));
    const label = el('span', index === visual.pos ? 'ici' : index > visual.pos ? 'apres' : null);
    label.appendChild(el('b', null, (visual.etiquettes || [])[index] || ''));
    labels.appendChild(label);
  });
  wrapper.appendChild(bars);
  if (visual.etiquettes) wrapper.appendChild(labels);
  wrapper.setAttribute('aria-label', visual.titre || '');
  return wrapper;
}
function rkMiniShareBudget(visual) {
  const segments = (visual.segs || []).filter((segment) => segment.valeur > 0);
  if (!segments.length) return null;
  const wrapper = el('div', 'rk-viz rk-pb');
  const legend = el('div', 'rk-pb-l');
  segments.slice(0, RK_BUDGET_LEGEND_COUNT).forEach((segment) => {
    const entry = el('span');
    const dot = el('i');
    dot.style.background = 'var(--' + segment.couleur + ')';
    entry.appendChild(dot);
    entry.appendChild(el('span', 'rk-part-n', segment.nom));
    entry.appendChild(
      el('b', null, rkFormatNbsp(formatNumber(segment.valeur, 0) + ' ' + (visual.unite || '')))
    );
    legend.appendChild(entry);
  });
  wrapper.appendChild(rkMiniRing(segments));
  wrapper.appendChild(legend);
  return wrapper;
}
function rkBuildStandingRow(item, { maxValue, unit }) {
  const row = el('span');
  const domain =
    item.domaine || rkResolveBrand(item.libelle) || rkResolveMerchant(item.libelle) || '';
  let mark;
  row.title = item.libelle || item.nom;
  if (domain) {
    mark = el('i', 'rk-marque mini');
    const image = rkImg(domain);
    image.onerror = () => {
      image.remove();
      mark.className = 'rk-cl-pt';
    };
    mark.appendChild(image);
  } else mark = el('i', 'rk-cl-pt');
  row.appendChild(mark);
  row.appendChild(el('span', 'rk-part-n', item.nom));
  row.appendChild(el('b', null, rkFormatNbsp(formatNumber(item.valeur, 0) + ' ' + unit)));
  const track = el('u', 'rk-cl-b');
  const bar = el('s');
  bar.style.width = Math.max(RK_STANDINGS_BAR_MIN_WIDTH_PCT, (item.valeur / maxValue) * 100) + '%';
  track.appendChild(bar);
  row.appendChild(track);
  return row;
}
function rkMiniStandings(visual) {
  const items = visual.items || [];
  if (!items.length) return null;
  const maxValue = Math.max.apply(null, items.map((item) => item.valeur).concat([1]));
  const wrapper = el('div', 'rk-viz rk-cl');
  items.forEach((item) => {
    wrapper.appendChild(rkBuildStandingRow(item, { maxValue, unit: visual.unite || '€' }));
  });
  return wrapper;
}
function rkShareOfBlock(brief, type, pattern) {
  const block = rkFindBlockByType(brief, type, pattern);
  return block ? rkMiniShare(block.segments) : undefined;
}
function rkOwnDataVisual({ item }) {
  if (item.parts) return rkMiniShare(item.parts);
  if (item.prog != null) return rkMiniProgress(item.prog, '', 'depuis le dernier entretien');
  if (item.serie) return rkApplyTint(rkMiniSparkline(item.serie), null, 'À chaque sortie');
  if (item.detail)
    return rkMiniPrice({
      names: item.detail.map(([name]) => name),
      values: item.detail.map(([, amount]) => amount),
    });
  return undefined;
}
function rkBudgetVisual({ label, brief }) {
  if (/taux d.épargne/.test(label)) {
    const share = rkShareOfBlock(brief, 'repartition', /^Ton /);
    if (share !== undefined) return share;
  }
  if (/^charges fixes/.test(label)) {
    const share = rkShareOfBlock(brief, 'anneau', /charges fixes/);
    if (share !== undefined) return share;
  }
  if (/^alimentation/.test(label)) {
    const block = rkFindBlock(brief, /dépenses d.alimentation/);
    if (block) return rkMiniStack(block);
  }
  return undefined;
}
function rkRealVisual(cell) {
  for (const family of RK_REAL_VISUAL_FAMILIES) {
    const visual = family(cell);
    if (visual !== undefined) return visual;
  }
  return null;
}
const RK_SCORE_MAX = 100;
const RK_PERCENT_BAR_MAX = 300;
function rkTextVisual({ label, value, note, number }) {
  const range = note.match(/plage (\d+) à (\d+)/);
  if (range && number != null) {
    const [, low, high] = range;
    return rkMiniRange(number, +low, +high, { leftText: '' });
  }
  if (/score/.test(label) && number != null && number <= RK_SCORE_MAX)
    return rkMiniProgress(number, number + ' / ' + RK_SCORE_MAX, '');
  if (
    /%/.test(value) &&
    !/^[+\-−]/.test(value.trim()) &&
    number != null &&
    number >= 0 &&
    number <= RK_PERCENT_BAR_MAX
  )
    return rkMiniProgress(
      number,
      '',
      /hier/.test(value) ? 'hier' : /net/.test(value) ? 'du revenu net' : ''
    );
  const count = value.match(/^(\d+)\s+\/\s+(\d+)$/);
  if (count) {
    const [, doneCount, totalCount] = count;
    return rkMiniProgress((+doneCount / +totalCount) * 100);
  }
  const ofTotal = note.match(/sur ([\d  ]+(?:,\d+)?)\s?€/);
  if (ofTotal && /€/.test(value) && number != null) {
    const [, totalText] = ofTotal;
    const total = rkParseNumber(totalText);
    if (total)
      return rkApplyTint(
        rkMiniProgress((number / total) * 100, Math.round((number / total) * 100) + ' %', ''),
        /agios|intérêts/.test(label) ? 'cat-2' : null
      );
  }
  return undefined;
}
function rkSeriesVisual({ label, brief }) {
  for (const rule of RK_SERIES_VISUAL_RULES) {
    if (!rule.label.test(label)) continue;
    const values = rkExtractSeriesValues(rkFindBlock(brief, rule.block), rule.series);
    const visual = rule.kind === 'bars' ? rkMiniBars(values) : rkMiniSparkline(values);
    if (visual) return visual;
  }
  return undefined;
}
function rkBuildKpiVisual(item, brief) {
  if (item.visuel) return rkDataVisual(item.visuel);
  const label = String(item.libelle || '').toLowerCase();
  const value = String(item.valeur || '');
  const note = String(item.note || '');
  const number = rkParseNumber(value);
  const cell = { item, label, value, note, number, brief };
  const real = rkRealVisual(cell);
  if (real) return real;
  return rkTodayVisual(cell) || rkTextVisual(cell) || rkSeriesVisual(cell) || null;
}
const RK_OBSERVER_VISIBLE_RATIO = 0.25;
const RK_COUNTER_OBSERVER =
  window.IntersectionObserver &&
  !(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches)
    ? new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            const cell = entry.target;
            if (!entry.isIntersecting) return;
            if (cell.classList.contains('rk-vu')) return;
            cell.classList.add('rk-vu');
            RK_COUNTER_OBSERVER.unobserve(cell);
            const figure = cell.querySelector('.rk-kpi-v b');
            if (figure) rkAnimateCounters(figure);
          });
        },
        { threshold: RK_OBSERVER_VISIBLE_RATIO }
      )
    : null;
function rkObserveAnimations(cell) {
  if (RK_COUNTER_OBSERVER && !RK_QUIET_REFRESH) RK_COUNTER_OBSERVER.observe(cell);
  else cell.classList.add('rk-vu');
}
const RK_COUNTER_MAX_MS = 1200;
const RK_COUNTER_BASE_MS = 500;
const RK_COUNTER_PER_DIGIT_MS = 90;
const RK_COUNTER_EASE_EXPONENT = 3;
const RK_COUNTER_UNITS =
  /^[  ]?(€|k€|%|pas\b|kcal|km\b|min\b|h\b|bpm|ms\b|\/min|j\b|jours?\b|séances?|mails?|produits?|repas|sorties?|nuits?)/;
function rkAnimateCounters(figure) {
  const text = figure.dataset.v || figure.textContent;
  figure.dataset.v = text;
  const parts = text.match(/^([+\-−]?)(\d[\d  ]*(?:[,.]\d+)?)(.*)$/);
  if (!parts) return;
  const [, sign, amountText, unitText] = parts;
  const digits = amountText.replace(/[  ]+$/, '');
  const suffix = amountText.slice(digits.length) + unitText;
  if (suffix.trim() && !RK_COUNTER_UNITS.test(suffix)) return;
  const target = parseFloat(digits.replace(/[  ]/g, '').replace(',', '.'));
  const decimals = (digits.split(/[,.]/)[1] || '').length;
  if (!isFinite(target) || target === 0) return;
  let startTime = null;
  const duration = Math.min(
    RK_COUNTER_MAX_MS,
    RK_COUNTER_BASE_MS + target.toString().length * RK_COUNTER_PER_DIGIT_MS
  );
  function step(time) {
    if (!startTime) startTime = time;
    const progress = Math.min(1, (time - startTime) / duration);
    const eased = 1 - Math.pow(1 - progress, RK_COUNTER_EASE_EXPONENT);
    figure.textContent = sign + formatNumber(target * eased, decimals) + suffix;
    if (progress < 1) requestAnimationFrame(step);
    else figure.textContent = text;
  }
  requestAnimationFrame(step);
}
