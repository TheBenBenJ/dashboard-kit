const DAY_MS = 864e5;
const DAYS_PER_WEEK = 7;
const WEEKS_PER_PAGE = 13;
const RECORDS_FULL_WIDTH_PERCENT = 100;
const RECORDS_FOCUS_TOOLTIP_DROP_PX = 14;
function rkYearSelector(options) {
  const { card, head, years, draw, tooltip, yearName } = options;
  const nav = el('div', 'nav');
  const nameEl = yearName ? el('span', 'rk-ans-nom') : null;
  const [prevButton, nextButton] = rkStepButtons({
    labels: ['Année précédente', 'Année suivante'],
    onStep: (step) =>
      scroller.scrollBy({ left: step * scroller.clientWidth, behavior: smoothBehavior() }),
  });
  nav.append(...[prevButton, nameEl, nextButton].filter(Boolean));
  head.appendChild(nav);
  const scroller = el('div', 'rk-ans-defil');
  const track = el('div', 'rk-ans-rang');
  track.style.width = years.length * RECORDS_FULL_WIDTH_PERCENT + '%';
  years.forEach((yearPage) => {
    const pane = el('div', 'rk-ans-an');
    pane.style.width = RECORDS_FULL_WIDTH_PERCENT / years.length + '%';
    pane.appendChild(draw(yearPage));
    track.appendChild(pane);
  });
  scroller.appendChild(track);
  card.appendChild(scroller);
  function update() {
    const maxScroll = scroller.scrollWidth - scroller.clientWidth;
    const position = Math.abs(scroller.scrollLeft);
    prevButton.disabled = !(maxScroll > 2 && position < maxScroll - 2);
    nextButton.disabled = !(maxScroll > 2 && position > 2);
    if (nameEl && years.length)
      nameEl.textContent = yearName(
        years[Math.max(0, years.length - 1 - Math.round(position / (scroller.clientWidth || 1)))]
      );
  }
  const smoothBehavior = () =>
    window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
  scroller.addEventListener(
    'scroll',
    () => {
      if (tooltip) tooltip.hide();
      update();
    },
    { passive: true }
  );
  if (window.ResizeObserver) new ResizeObserver(update).observe(scroller);
  update();
  return scroller;
}
function rkMonthHitZone(chart, options) {
  const { x, y, width, height, text: tooltipText, tooltip } = options;
  const zone = svg('rect', {
    x,
    y,
    width,
    height,
    class: 'zone',
    tabindex: 0,
    'aria-label': tooltipText,
  });
  zone.addEventListener('mousemove', (mouseEvent) => {
    tooltip.show(mouseEvent, tooltipText);
  });
  zone.addEventListener('mouseleave', tooltip.hide);
  zone.addEventListener('focus', () => {
    const zoneBox = zone.getBoundingClientRect();
    tooltip.show(
      {
        clientX: zoneBox.left + zoneBox.width / 2,
        clientY: zoneBox.top + RECORDS_FOCUS_TOOLTIP_DROP_PX,
      },
      tooltipText
    );
  });
  zone.addEventListener('blur', tooltip.hide);
  chart.appendChild(zone);
  return zone;
}
const RECORDS_MONTH_INITIALS = ['J', 'F', 'M', 'A', 'M', 'J', 'J', 'A', 'S', 'O', 'N', 'D'];
const RECORDS_MONTHS_PER_YEAR = 12;
const RECORDS_NARROW_VIEWPORT_PX = 600;
const RECORDS_WIDE_VIEWPORT_PX = 1000;
const RECORDS_WIDTH_NARROW = 360;
const RECORDS_WIDTH_MEDIUM = 560;
const RECORDS_BARS_WIDTH_WIDE = 860;
const RECORDS_RIGHT_MARGIN = 10;
const RECORDS_BOTTOM_MARGIN = 24;
const RECORDS_HIT_ZONE_OVERSHOOT = 8;
const RECORDS_AXIS_LABEL_GAP = 6;
const RECORDS_AXIS_LABEL_BASELINE = 4;
const RECORDS_MONTH_LABEL_BOTTOM_GAP = 6;
const RECORDS_PEAK_LABEL_GAP = 6;
const RECORDS_BAR_CORNER_RADIUS = 4;
const RECORDS_MIDWEEK_OFFSET_DAYS = 3.5;
const RECORDS_HALF_SLOT = 0.5;
const RECORDS_ISO_YEAR_END = 4;
const RECORDS_ISO_MONTH_START = 5;
const RECORDS_ISO_MONTH_END = 7;
const RECORDS_ISO_DAY_START = 8;
const RECORDS_ISO_DAY_END = 10;
const RECORDS_SECONDS_PER_MINUTE = 60;
function recordsMonthYear(month) {
  return (
    RK_MONTHS[+month.slice(RECORDS_ISO_MONTH_START, RECORDS_ISO_MONTH_END) - 1] +
    ' ' +
    month.slice(0, RECORDS_ISO_YEAR_END)
  );
}
function recordsRoundedBarPath(x, y, barWidth, barHeight, cornerRadius) {
  const radius = Math.min(cornerRadius, barHeight, barWidth / 2);
  return (
    'M' +
    x +
    ',' +
    (y + barHeight) +
    'V' +
    (y + radius) +
    'Q' +
    x +
    ',' +
    y +
    ' ' +
    (x + radius) +
    ',' +
    y +
    'H' +
    (x + barWidth - radius) +
    'Q' +
    (x + barWidth) +
    ',' +
    y +
    ' ' +
    (x + barWidth) +
    ',' +
    (y + radius) +
    'V' +
    (y + barHeight) +
    'Z'
  );
}
function recordsBarsGeometry(layout) {
  const viewport = window.innerWidth;
  const width =
    viewport < RECORDS_NARROW_VIEWPORT_PX
      ? RECORDS_WIDTH_NARROW
      : viewport >= RECORDS_WIDE_VIEWPORT_PX
        ? RECORDS_BARS_WIDTH_WIDE
        : RECORDS_WIDTH_MEDIUM;
  const geo = {
    width,
    height: layout.height,
    marginLeft: layout.marginLeft,
    marginRight: RECORDS_RIGHT_MARGIN,
    marginTop: layout.marginTop,
    marginBottom: RECORDS_BOTTOM_MARGIN,
  };
  geo.plotWidth = geo.width - geo.marginLeft - geo.marginRight;
  geo.plotHeight = geo.height - geo.marginTop - geo.marginBottom;
  return geo;
}
function recordsBarsY(geo, value) {
  return geo.marginTop + geo.plotHeight - (value / geo.scaleTop) * geo.plotHeight;
}
function recordsBarsGrid(chart, geo, step) {
  for (let gridValue = 0; gridValue <= geo.scaleTop; gridValue += step) {
    const y = recordsBarsY(geo, gridValue);
    chart.appendChild(
      svg('line', {
        x1: geo.marginLeft,
        x2: geo.width - geo.marginRight,
        y1: y,
        y2: y,
        class: gridValue ? 'grille' : 'base',
      })
    );
    const gridText = svg('text', {
      x: geo.marginLeft - RECORDS_AXIS_LABEL_GAP,
      y: y + RECORDS_AXIS_LABEL_BASELINE,
      'text-anchor': 'end',
    });
    gridText.textContent = formatNumber(gridValue);
    chart.appendChild(gridText);
  }
}
function recordsAppendScreenReaderTable(card, table) {
  const srWrap = el('div', 'rk-sr');
  srWrap.appendChild(table);
  card.appendChild(srWrap);
}
const METRIC_INDEX_PEAK = 100;
const METRIC_INDEX_GRID_STEP = 10;
const METRIC_INDEX_SCALE_FLOOR_MARGIN = 2;
const METRIC_INDEX_WIDTH_WIDE_MAX = 1100;
const METRIC_INDEX_WIDE_SIDE_SPACE_PX = 400;
const METRIC_INDEX_COMPACT_WIDTH = 500;
const METRIC_INDEX_HEIGHT_COMPACT = 200;
const METRIC_INDEX_HEIGHT_DEFAULT = 230;
const METRIC_INDEX_MARGINS = { left: 30, right: 10, top: 22, bottom: 24 };
const METRIC_INDEX_POINT_RADIUS_COMPACT = 2.5;
const METRIC_INDEX_POINT_RADIUS_DEFAULT = 3.5;
const METRIC_INDEX_HIGHLIGHT_RADIUS_GAIN = 1.5;
const METRIC_INDEX_ANNEX_HEIGHT_SHARE = 0.45;
const METRIC_INDEX_ANNEX_STEPS_SHARE = 0.62;
const METRIC_INDEX_ANNEX_BAR_MIN_WIDTH = 2.5;
const METRIC_INDEX_ANNEX_BAR_WIDTH_SHARE = 0.9;
const METRIC_INDEX_WEEKS_PER_YEAR = 52.18;
const METRIC_INDEX_STRENGTH_SEGMENT_MAX_COMPACT = 4;
const METRIC_INDEX_STRENGTH_SEGMENT_MAX_DEFAULT = 5.5;
const METRIC_INDEX_STEPS_BAR_MIN_HEIGHT = 2;
const METRIC_INDEX_LABEL_RISE = 11;
const METRIC_INDEX_LABEL_EDGE_MARGIN = 16;
const METRIC_INDEX_STEPS_BAR_RADIUS = 1.5;
const METRIC_INDEX_STRENGTH_BLOCK_RADIUS = 1.2;
const METRIC_INDEX_STRENGTH_BLOCK_GAP = 1;
function metricIndexWeekLabel(monday, withoutYear) {
  const day = +monday.slice(RECORDS_ISO_DAY_START, RECORDS_ISO_DAY_END);
  return (
    'semaine du ' +
    day +
    (day === 1 ? 'er' : '') +
    ' ' +
    (withoutYear
      ? RK_MONTHS[+monday.slice(RECORDS_ISO_MONTH_START, RECORDS_ISO_MONTH_END) - 1]
      : recordsMonthYear(monday))
  );
}
function metricIndexPace(seconds) {
  return (
    Math.floor(seconds / RECORDS_SECONDS_PER_MINUTE) +
    ':' +
    ('0' + (seconds % RECORDS_SECONDS_PER_MINUTE)).slice(-2)
  );
}
function metricIndexAnnexLine(annex) {
  if (!annex) return '';
  const parts = [];
  if (annex.pas != null)
    parts.push(
      formatNumber(annex.total) +
        ' pas (' +
        formatNumber(annex.pas) +
        ' par jour' +
        (annex.tel ? ', au téléphone' : '') +
        ')'
    );
  if (annex.muscu) parts.push(annex.muscu + ' séance' + (annex.muscu > 1 ? 's' : '') + ' de muscu');
  return 'Annexe : ' + parts.join(' · ');
}
function metricIndexOutingText(outing) {
  const [date, paceSeconds, km, stopMinutes, kept] = outing;
  return (
    rkShortDate(date) +
    ' · ' +
    metricIndexPace(paceSeconds) +
    ' /km · ' +
    formatNumber(km, 1) +
    ' km' +
    (stopMinutes ? ' · ' + stopMinutes + ' min d’arrêts' : '') +
    (kept ? ' · retenue' : '')
  );
}
function metricIndexMeasureText(indexContext, week) {
  const { block: indexBlock } = indexContext;
  return (
    'S' +
    metricIndexWeekLabel(week.lundi).slice(1) +
    ' · ' +
    week.indice +
    (week.lundi === indexBlock.prime ? ', ton prime' : '') +
    '\nEnviron ' +
    rkDuration(week.chrono_s) +
    ' sur 10 km' +
    (week.allure_s
      ? ' · ' + metricIndexPace(week.allure_s) + ' /km à ' + indexBlock.ref + ' bpm'
      : '') +
    '\n' +
    week.sorties.map(metricIndexOutingText).join('\n')
  );
}
function metricIndexWeekText(indexContext, monday) {
  const week = indexContext.weekByMonday[monday];
  const annexText = metricIndexAnnexLine(indexContext.annexes[monday]);
  return (
    (week
      ? metricIndexMeasureText(indexContext, week)
      : 'S' + metricIndexWeekLabel(monday).slice(1) + '\nPas de mesure cette semaine') +
    (annexText ? '\n' + annexText : '')
  );
}
function metricIndexHead(indexContext) {
  const { block: indexBlock } = indexContext;
  const head = el('div', 'rk-ans-tete');
  const latestWeek = indexContext.weeks.find((indexWeek) => indexWeek.lundi === indexBlock.dernier);
  if (!latestWeek) return head;
  const valueBox = el('div', 'val');
  valueBox.appendChild(el('b', null, String(latestWeek.indice)));
  valueBox.appendChild(
    el(
      'span',
      null,
      [
        rkDuration(latestWeek.chrono_s) +
          (indexBlock.dernier === indexBlock.cette_semaine
            ? ' cette semaine'
            : ' la ' +
              metricIndexWeekLabel(
                indexBlock.dernier,
                indexBlock.dernier.slice(0, RECORDS_ISO_YEAR_END) ===
                  indexBlock.courant.slice(0, RECORDS_ISO_YEAR_END)
              )),
        indexBlock.prime !== indexBlock.dernier
          ? 'prime ' +
            rkDuration(indexBlock.prime_s) +
            ' en ' +
            recordsMonthYear(indexBlock.prime_mois)
          : null,
        indexBlock.allure_s
          ? metricIndexPace(indexBlock.allure_s) + ' /km à ' + indexBlock.ref + ' bpm'
          : null,
      ]
        .filter(Boolean)
        .join(' · ')
    )
  );
  head.appendChild(valueBox);
  return head;
}
function metricIndexGeometry(weeks, annexes) {
  const values = weeks.map((indexWeek) => indexWeek.indice);
  const step = METRIC_INDEX_GRID_STEP;
  const scaleBottom =
    Math.floor((Math.min.apply(null, values) - METRIC_INDEX_SCALE_FLOOR_MARGIN) / step) * step;
  const scaleTop = Math.max(
    METRIC_INDEX_PEAK,
    Math.ceil(Math.max.apply(null, values) / step) * step
  );
  const viewport = window.innerWidth;
  const width =
    viewport < RECORDS_NARROW_VIEWPORT_PX
      ? RECORDS_WIDTH_NARROW
      : viewport >= RECORDS_WIDE_VIEWPORT_PX
        ? Math.min(METRIC_INDEX_WIDTH_WIDE_MAX, viewport - METRIC_INDEX_WIDE_SIDE_SPACE_PX)
        : RECORDS_WIDTH_MEDIUM;
  const isCompact = width < METRIC_INDEX_COMPACT_WIDTH;
  const height = isCompact ? METRIC_INDEX_HEIGHT_COMPACT : METRIC_INDEX_HEIGHT_DEFAULT;
  const marginLeft = METRIC_INDEX_MARGINS.left;
  const marginRight = METRIC_INDEX_MARGINS.right;
  const marginTop = METRIC_INDEX_MARGINS.top;
  const marginBottom = METRIC_INDEX_MARGINS.bottom;
  const plotWidth = width - marginLeft - marginRight;
  const plotHeight = height - marginTop - marginBottom;
  const annexHeight = plotHeight * METRIC_INDEX_ANNEX_HEIGHT_SHARE;
  return {
    scaleBottom,
    scaleTop,
    width,
    height,
    marginLeft,
    marginRight,
    marginTop,
    plotWidth,
    plotHeight,
    pointRadius: isCompact ? METRIC_INDEX_POINT_RADIUS_COMPACT : METRIC_INDEX_POINT_RADIUS_DEFAULT,
    hasAnnex: Object.keys(annexes).length > 0,
    annexBase: marginTop + plotHeight,
    annexHeight,
    stepsHeight: annexHeight * METRIC_INDEX_ANNEX_STEPS_SHARE,
    annexBarWidth: Math.max(
      METRIC_INDEX_ANNEX_BAR_MIN_WIDTH,
      (plotWidth / METRIC_INDEX_WEEKS_PER_YEAR) * METRIC_INDEX_ANNEX_BAR_WIDTH_SHARE
    ),
    strengthSegmentMax: isCompact
      ? METRIC_INDEX_STRENGTH_SEGMENT_MAX_COMPACT
      : METRIC_INDEX_STRENGTH_SEGMENT_MAX_DEFAULT,
    maxSteps: Math.max.apply(
      null,
      Object.keys(annexes)
        .map((k) => annexes[k].pas || 0)
        .concat([1])
    ),
  };
}
function metricIndexScaleX(geo, year, time) {
  const start = Date.UTC(year, 0, 1);
  return (
    geo.marginLeft +
    Math.min(1, (time - start) / (Date.UTC(year + 1, 0, 1) - start)) * geo.plotWidth
  );
}
function metricIndexScaleY(geo, value) {
  return (
    geo.marginTop +
    geo.plotHeight -
    ((value - geo.scaleBottom) / (geo.scaleTop - geo.scaleBottom)) * geo.plotHeight
  );
}
function metricIndexGrid(chart, geo) {
  for (
    let gridValue = geo.scaleBottom;
    gridValue <= geo.scaleTop;
    gridValue += METRIC_INDEX_GRID_STEP
  ) {
    const y = metricIndexScaleY(geo, gridValue);
    const cls = gridValue === METRIC_INDEX_PEAK ? 'cent' : 'grille';
    chart.appendChild(
      svg('line', { x1: geo.marginLeft, x2: geo.width - geo.marginRight, y1: y, y2: y, class: cls })
    );
    const gridText = svg('text', {
      x: geo.marginLeft - RECORDS_AXIS_LABEL_GAP,
      y: y + RECORDS_AXIS_LABEL_BASELINE,
      'text-anchor': 'end',
      class: cls,
    });
    gridText.textContent = gridValue;
    chart.appendChild(gridText);
  }
}
function metricIndexAnnexBars(chart, options) {
  const { indexContext, geo, year, annexKeys } = options;
  annexKeys.forEach((monday) => {
    const centerX = metricIndexScaleX(
      geo,
      year,
      Date.parse(monday) + RECORDS_MIDWEEK_OFFSET_DAYS * DAY_MS
    );
    metricIndexAnnexBar(chart, { annex: indexContext.annexes[monday], geo, centerX });
  });
}
function metricIndexAnnexBar(chart, options) {
  const { annex, geo, centerX } = options;
  let y = geo.annexBase;
  const stepsBarHeight = annex.pas
    ? Math.max(METRIC_INDEX_STEPS_BAR_MIN_HEIGHT, (annex.pas / geo.maxSteps) * geo.stepsHeight)
    : 0;
  const segment = annex.muscu
    ? Math.min(
        geo.strengthSegmentMax,
        (geo.annexHeight - stepsBarHeight) / annex.muscu - METRIC_INDEX_STRENGTH_BLOCK_GAP
      )
    : 0;
  if (stepsBarHeight) {
    y -= stepsBarHeight;
    chart.appendChild(
      svg('rect', {
        x: centerX - geo.annexBarWidth / 2,
        y: y,
        width: geo.annexBarWidth,
        height: stepsBarHeight,
        rx: METRIC_INDEX_STEPS_BAR_RADIUS,
        class: 'ann-pas' + (annex.tel ? ' tel' : ''),
      })
    );
  }
  for (let sessionIndex = 0; sessionIndex < (annex.muscu || 0); sessionIndex++) {
    y -= segment + METRIC_INDEX_STRENGTH_BLOCK_GAP;
    chart.appendChild(
      svg('rect', {
        x: centerX - geo.annexBarWidth / 2,
        y: y,
        width: geo.annexBarWidth,
        height: segment,
        rx: METRIC_INDEX_STRENGTH_BLOCK_RADIUS,
        class: 'ann-mu',
      })
    );
  }
}
function metricIndexPoints(indexContext, geo, year) {
  return indexContext.weeks
    .filter((indexWeek) => +indexWeek.lundi.slice(0, RECORDS_ISO_YEAR_END) === year)
    .map((indexWeek) => {
      const mondayTime = Date.parse(indexWeek.lundi);
      return {
        mondayTime,
        x: metricIndexScaleX(geo, year, mondayTime + RECORDS_MIDWEEK_OFFSET_DAYS * DAY_MS),
        y: metricIndexScaleY(geo, indexWeek.indice),
        week: indexWeek,
      };
    });
}
function metricIndexCurve(chart, points) {
  points.forEach((point, i) => {
    if (!i) return;
    const previousPoint = points[i - 1];
    chart.appendChild(
      svg('line', {
        x1: previousPoint.x,
        y1: previousPoint.y,
        x2: point.x,
        y2: point.y,
        class:
          point.mondayTime - previousPoint.mondayTime > DAYS_PER_WEEK * DAY_MS ? 'saut' : 'courbe',
      })
    );
  });
}
function metricIndexDots(chart, options) {
  const { points, indexContext, geo } = options;
  points.forEach((point) => {
    metricIndexDot(chart, { point, indexBlock: indexContext.block, geo });
  });
}
function metricIndexDot(chart, options) {
  const { point, indexBlock, geo } = options;
  const isPrime = point.week.lundi === indexBlock.prime;
  const latest = point.week.lundi === indexBlock.dernier;
  chart.appendChild(
    svg('circle', {
      cx: point.x,
      cy: point.y,
      r: geo.pointRadius + (isPrime || latest ? METRIC_INDEX_HIGHLIGHT_RADIUS_GAIN : 0),
      class: 'pt' + (point.week.coupee ? ' creux' : ''),
    })
  );
  if (!(isPrime || latest)) return;
  const labelText = svg('text', {
    x: point.x,
    y: point.y - METRIC_INDEX_LABEL_RISE,
    'text-anchor':
      point.x > geo.width - geo.marginRight - METRIC_INDEX_LABEL_EDGE_MARGIN
        ? 'end'
        : point.x < geo.marginLeft + METRIC_INDEX_LABEL_EDGE_MARGIN
          ? 'start'
          : 'middle',
    class: 'lab',
  });
  labelText.textContent = isPrime ? 'Prime' : String(point.week.indice);
  chart.appendChild(labelText);
}
function metricIndexMonthTicks(chart, options) {
  const { indexBlock, geo, year } = options;
  for (let k = 0; k < RECORDS_MONTHS_PER_YEAR; k++) {
    const monthKey = year + '-' + ('0' + (k + 1)).slice(-2);
    const monthTick = svg('text', {
      x: metricIndexScaleX(geo, year, (Date.UTC(year, k, 1) + Date.UTC(year, k + 1, 1)) / 2),
      y: geo.height - RECORDS_MONTH_LABEL_BOTTOM_GAP,
      'text-anchor': 'middle',
      class:
        'mois' +
        (monthKey === indexBlock.courant ? ' auj' : '') +
        (monthKey > indexBlock.courant ? ' futur' : ''),
    });
    monthTick.textContent = RECORDS_MONTH_INITIALS[k];
    chart.appendChild(monthTick);
  }
}
function metricIndexHitZones(chart, options) {
  const { indexContext, geo, tooltip, drawn } = options;
  const weekKeys = drawn.annexKeys
    .concat(drawn.points.map((point) => point.week.lundi))
    .filter((weekMonday, i, allMondays) => allMondays.indexOf(weekMonday) === i)
    .sort();
  const xPositions = weekKeys.map((weekMonday) =>
    metricIndexScaleX(
      geo,
      drawn.year,
      Date.parse(weekMonday) + RECORDS_MIDWEEK_OFFSET_DAYS * DAY_MS
    )
  );
  weekKeys.forEach((weekMonday, i) => {
    const hitLeft = i ? (xPositions[i - 1] + xPositions[i]) / 2 : geo.marginLeft;
    const rightEdge =
      i < weekKeys.length - 1
        ? (xPositions[i] + xPositions[i + 1]) / 2
        : geo.width - geo.marginRight;
    const zone = rkMonthHitZone(chart, {
      x: hitLeft,
      y: geo.marginTop - RECORDS_HIT_ZONE_OVERSHOOT,
      width: Math.max(rightEdge - hitLeft, 1),
      height: geo.height - geo.marginTop + RECORDS_HIT_ZONE_OVERSHOOT,
      text: metricIndexWeekText(indexContext, weekMonday),
      tooltip,
    });
    if (!indexContext.weekByMonday[weekMonday]) zone.removeAttribute('tabindex');
  });
}
function metricIndexDrawYear(options) {
  const { indexContext, geo, tooltip, year } = options;
  const chart = svg('svg', {
    viewBox: '0 0 ' + geo.width + ' ' + geo.height,
    role: 'img',
    'aria-label': 'Indice de forme en ' + year,
  });
  metricIndexGrid(chart, geo);
  const annexKeys = Object.keys(indexContext.annexes).filter(
    (weekMonday) => +weekMonday.slice(0, RECORDS_ISO_YEAR_END) === year
  );
  metricIndexAnnexBars(chart, { indexContext, geo, year, annexKeys });
  const points = metricIndexPoints(indexContext, geo, year);
  metricIndexCurve(chart, points);
  metricIndexDots(chart, { points, indexContext, geo });
  metricIndexMonthTicks(chart, { indexBlock: indexContext.block, geo, year });
  metricIndexHitZones(chart, { indexContext, geo, tooltip, drawn: { year, annexKeys, points } });
  return chart;
}
function metricIndexTable(indexContext) {
  const table = el('table');
  table.appendChild(
    el(
      'caption',
      null,
      'Indice de forme, semaine par semaine (100 = ' +
        recordsMonthYear(indexContext.block.prime_mois) +
        ')'
    )
  );
  indexContext.weeks.forEach((indexWeek) => {
    const row = el('tr');
    row.appendChild(el('th', null, metricIndexWeekLabel(indexWeek.lundi)));
    row.appendChild(el('td', null, String(indexWeek.indice)));
    row.appendChild(el('td', null, 'environ ' + rkDuration(indexWeek.chrono_s) + ' sur 10 km'));
    row.appendChild(
      el(
        'td',
        null,
        indexWeek.sorties.length + ' séance' + (indexWeek.sorties.length > 1 ? 's' : '')
      )
    );
    row.appendChild(el('td', null, metricIndexAnnexLine(indexContext.annexes[indexWeek.lundi])));
    table.appendChild(row);
  });
  return table;
}
function metricIndexLegend() {
  const footer = el('div', 'rk-ix-bas');
  const legend = el('div', 'legende');
  legend.appendChild(el('span', 'tt', 'Charges annexes'));
  [
    { label: 'Pas', cls: 'p' },
    { label: 'Pas au téléphone', cls: 't' },
    { label: 'Muscu', cls: 'm' },
  ].forEach(({ label, cls }) => {
    const span = el('span', cls);
    span.appendChild(el('i'));
    span.appendChild(document.createTextNode(label));
    legend.appendChild(span);
  });
  footer.appendChild(legend);
  return footer;
}
function renderMetricIndexBlock(indexBlock) {
  const card = el('div', 'carte rk-ans rk-ix');
  const weeks = indexBlock.semaines || [];
  const weekByMonday = {};
  weeks.forEach((indexWeek) => {
    weekByMonday[indexWeek.lundi] = indexWeek;
  });
  const indexContext = {
    block: indexBlock,
    weeks,
    annexes: indexBlock.annexes || {},
    weekByMonday,
  };
  const head = metricIndexHead(indexContext);
  card.appendChild(head);
  const geo = metricIndexGeometry(weeks, indexContext.annexes);
  const tooltip = attachTooltip(card);
  rkYearSelector({
    card,
    head,
    years: indexBlock.annees || [],
    draw: (year) => metricIndexDrawYear({ indexContext, geo, tooltip, year }),
    tooltip,
    yearName: String,
  });
  recordsAppendScreenReaderTable(card, metricIndexTable(indexContext));
  if (geo.hasAnnex) card.appendChild(metricIndexLegend());
  return card;
}
const MONTHLY_BARS_COLORS = {
  'serie-1': 'var(--d-calories)',
};
const MONTHLY_BARS_PHRASES = {
  Séances: 'en séance',
  'Séances de l’agenda (estimé)': 'estimées d’après l’agenda',
  "Séances de l'agenda (estimé)": 'estimées d’après l’agenda',
  'Estimé (agenda, jours sans montre)': 'estimées (agenda, jours sans montre)',
  'Pas et déplacements': 'en pas et déplacements',
};
const MONTHLY_BARS_ESTIMATED_COLOR = 'd-calories-doux';
const MONTHLY_BARS_HEIGHT = 220;
const MONTHLY_BARS_MARGIN_LEFT = 36;
const MONTHLY_BARS_MARGIN_TOP = 16;
const MONTHLY_BARS_MIN_SCALE_KCAL = 100;
const MONTHLY_BARS_COARSE_STEP_FROM_KCAL = 600;
const MONTHLY_BARS_COARSE_STEP_KCAL = 200;
const MONTHLY_BARS_FINE_STEP_KCAL = 100;
const MONTHLY_BARS_BAR_GAP = 3;
const MONTHLY_BARS_SEGMENT_GAP = 2;
const MONTHLY_BARS_MIN_SEGMENT_HEIGHT = 0.5;
const MONTHLY_BARS_STACK_TOLERANCE = 0.5;
const MONTHLY_BARS_ESTIMATED_INSET = 0.75;
function monthlyBarsTotal(month) {
  return month.v.reduce((sum, seriesKcal) => sum + seriesKcal, 0);
}
function monthlyBarsMostlyPhone(month) {
  return month.montre * 2 < month.jours;
}
function monthlyBarsDevicesText(month) {
  const withoutWatch = month.sans_montre || 0;
  if (month.montre + withoutWatch === month.jours)
    return month.sans_montre ? month.montre + ' à la montre' : 'tous à la montre';
  return month.montre
    ? month.montre +
        ' à la montre, ' +
        (month.jours - month.montre - withoutWatch) +
        ' au téléphone'
    : 'tous au téléphone, qui voit moins que la montre';
}
function monthlyBarsMonthText(monthlyContext, monthKey) {
  const { block: monthlyBlock } = monthlyContext;
  const monthData = monthlyContext.monthByKey[monthKey];
  if (!monthData)
    return (
      recordsMonthYear(monthKey) +
      (monthKey > monthlyBlock.courant ? ' · à venir' : ' · pas de relevé')
    );
  const agendaNote = monthData.agenda
    ? ' · ' + monthData.agenda + ' séance' + (monthData.agenda > 1 ? 's' : '') + ' de l’agenda'
    : '';
  return (
    recordsMonthYear(monthKey) +
    ' · ' +
    formatNumber(monthlyBarsTotal(monthData)) +
    ' kcal d’activité par jour : ' +
    monthlyContext.series
      .map(
        (seriesEntry, i) =>
          formatNumber(monthData.v[i]) +
          ' ' +
          (MONTHLY_BARS_PHRASES[seriesEntry.nom] || seriesEntry.nom.toLowerCase())
      )
      .join(', ') +
    ' · ' +
    monthData.jours +
    ' jour' +
    (monthData.jours > 1 ? 's' : '') +
    (monthKey === monthlyBlock.courant ? ' terminés' : '') +
    ', ' +
    monthlyBarsDevicesText(monthData) +
    agendaNote +
    (monthData.sans_montre
      ? ' · ' +
        monthData.sans_montre +
        ' jour' +
        (monthData.sans_montre > 1 ? 's' : '') +
        ' sans montre, estimé' +
        (monthData.sans_montre > 1 ? 's' : '')
      : '')
  );
}
function monthlyBarsHead(monthlyContext) {
  const { block: monthlyBlock } = monthlyContext;
  const head = el('div', 'rk-ans-tete');
  const measuredMonths = Object.keys(monthlyContext.monthByKey).sort();
  const latest = monthlyContext.monthByKey[monthlyBlock.courant]
    ? monthlyBlock.courant
    : measuredMonths[measuredMonths.length - 1];
  if (!latest) return head;
  const valueBox = el('div', 'val');
  valueBox.appendChild(
    el('b', null, formatNumber(monthlyBarsTotal(monthlyContext.monthByKey[latest])))
  );
  valueBox.appendChild(
    el(
      'span',
      null,
      'kcal d’activité par jour ' +
        (latest === monthlyBlock.courant ? 'ce mois-ci' : 'en ' + recordsMonthYear(latest))
    )
  );
  head.appendChild(valueBox);
  return head;
}
function monthlyBarsLegend(series, months) {
  const legend = el('div', 'legende');
  series.forEach((seriesEntry) => {
    const span = el('span');
    const swatch = el('i', seriesEntry.couleur === MONTHLY_BARS_ESTIMATED_COLOR ? 'estime' : null);
    if (seriesEntry.couleur !== MONTHLY_BARS_ESTIMATED_COLOR)
      swatch.style.background =
        MONTHLY_BARS_COLORS[seriesEntry.couleur] || 'var(--' + seriesEntry.couleur + ')';
    span.appendChild(swatch);
    span.appendChild(document.createTextNode(seriesEntry.nom));
    legend.appendChild(span);
  });
  if (months.some(monthlyBarsMostlyPhone)) {
    const span = el('span', 'pale');
    const swatch = el('i');
    span.appendChild(swatch);
    span.appendChild(document.createTextNode('Téléphone'));
    span.title =
      'Plus pâle : mois mesuré surtout par le téléphone, ' + 'qui compte moins que la montre';
    legend.appendChild(span);
  }
  return legend;
}
function monthlyBarsSegment(geo, segment) {
  const { series, value, bottom, isTop } = segment;
  const valueHeight = (value / geo.scaleTop) * geo.plotHeight;
  const segTop = bottom - valueHeight;
  const gap =
    bottom < recordsBarsY(geo, 0) - MONTHLY_BARS_STACK_TOLERANCE ? MONTHLY_BARS_SEGMENT_GAP : 0;
  const segmentHeight = Math.max(MONTHLY_BARS_MIN_SEGMENT_HEIGHT, valueHeight - gap);
  const estimated = series.couleur === MONTHLY_BARS_ESTIMATED_COLOR;
  const inset = estimated ? MONTHLY_BARS_ESTIMATED_INSET : 0;
  const attrs = estimated
    ? { class: 'estime' }
    : { fill: MONTHLY_BARS_COLORS[series.couleur] || 'var(--' + series.couleur + ')' };
  if (isTop)
    attrs.d = recordsRoundedBarPath(
      segment.barX + inset,
      segTop + inset,
      geo.barWidth - (estimated ? 2 * inset : 0),
      Math.max(MONTHLY_BARS_MIN_SEGMENT_HEIGHT, segmentHeight - inset),
      RECORDS_BAR_CORNER_RADIUS
    );
  else {
    attrs.x = segment.barX + inset;
    attrs.y = segTop + inset;
    attrs.width = geo.barWidth - (estimated ? 2 * inset : 0);
    attrs.height = Math.max(
      MONTHLY_BARS_MIN_SEGMENT_HEIGHT,
      segmentHeight - (estimated ? 2 * inset : 0)
    );
  }
  return svg(isTop ? 'path' : 'rect', attrs);
}
function monthlyBarsStack(options) {
  const { monthlyContext, geo, month, barX } = options;
  const group = svg('g', { class: 'barre' + (monthlyBarsMostlyPhone(month) ? ' tel' : '') });
  let bottom = recordsBarsY(geo, 0);
  let topSegment = -1;
  month.v.forEach((kcal, i) => {
    if (kcal > 0) topSegment = i;
  });
  month.v.forEach((kcal, i) => {
    if (kcal <= 0) return;
    const segment = {
      value: kcal,
      bottom,
      barX,
      isTop: i === topSegment,
      series: monthlyContext.series[i],
    };
    group.appendChild(monthlyBarsSegment(geo, segment));
    bottom -= (kcal / geo.scaleTop) * geo.plotHeight;
  });
  return group;
}
function monthlyBarsDrawMonth(chart, drawn, k) {
  const { monthlyContext, geo, tooltip, year } = drawn;
  const slotMonthKey = year + '-' + ('0' + (k + 1)).slice(-2);
  const monthData = monthlyContext.monthByKey[slotMonthKey];
  const barX = geo.marginLeft + k * geo.slotWidth + (geo.slotWidth - geo.barWidth) / 2;
  if (monthData) {
    chart.appendChild(monthlyBarsStack({ monthlyContext, geo, month: monthData, barX }));
    if (k === drawn.lastMonthWithData) {
      const labelText = svg('text', {
        x: barX + geo.barWidth / 2,
        y: recordsBarsY(geo, monthlyBarsTotal(monthData)) - RECORDS_PEAK_LABEL_GAP,
        'text-anchor': 'middle',
        class: 'lab',
      });
      labelText.textContent = formatNumber(monthlyBarsTotal(monthData));
      chart.appendChild(labelText);
    }
  }
  const monthTick = svg('text', {
    x: geo.marginLeft + (k + RECORDS_HALF_SLOT) * geo.slotWidth,
    y: geo.height - RECORDS_MONTH_LABEL_BOTTOM_GAP,
    'text-anchor': 'middle',
    class:
      'mois' +
      (slotMonthKey === monthlyContext.block.courant ? ' auj' : '') +
      (slotMonthKey > monthlyContext.block.courant ? ' futur' : ''),
  });
  monthTick.textContent = RECORDS_MONTH_INITIALS[k];
  chart.appendChild(monthTick);
  rkMonthHitZone(chart, {
    x: geo.marginLeft + k * geo.slotWidth,
    y: geo.marginTop - RECORDS_HIT_ZONE_OVERSHOOT,
    width: geo.slotWidth,
    height: geo.plotHeight + geo.marginBottom + RECORDS_HIT_ZONE_OVERSHOOT,
    text: monthlyBarsMonthText(monthlyContext, slotMonthKey),
    tooltip,
  });
}
function monthlyBarsDrawYear(options) {
  const { monthlyContext, geo, tooltip, year } = options;
  const chart = svg('svg', {
    viewBox: '0 0 ' + geo.width + ' ' + geo.height,
    role: 'img',
    'aria-label': 'Dépense d’activité moyenne par mois en ' + year,
  });
  recordsBarsGrid(chart, geo, geo.step);
  let lastMonthWithData = null;
  for (let k = 0; k < RECORDS_MONTHS_PER_YEAR; k++) {
    if (monthlyContext.monthByKey[year + '-' + ('0' + (k + 1)).slice(-2)]) lastMonthWithData = k;
  }
  const drawn = { monthlyContext, geo, tooltip, year, lastMonthWithData };
  for (let k = 0; k < RECORDS_MONTHS_PER_YEAR; k++) monthlyBarsDrawMonth(chart, drawn, k);
  return chart;
}
function monthlyBarsTable(monthlyContext) {
  const table = el('table');
  table.appendChild(
    el('caption', null, 'Dépense d’activité moyenne par jour, mois par mois, en kcal')
  );
  (monthlyContext.block.mois || []).forEach((monthData) => {
    const row = el('tr');
    row.appendChild(el('th', null, recordsMonthYear(monthData.m)));
    row.appendChild(el('td', null, formatNumber(monthlyBarsTotal(monthData))));
    monthlyContext.series.forEach((seriesEntry, i) => {
      row.appendChild(
        el(
          'td',
          null,
          formatNumber(monthData.v[i]) +
            ' ' +
            (MONTHLY_BARS_PHRASES[seriesEntry.nom] || seriesEntry.nom)
        )
      );
    });
    table.appendChild(row);
  });
  return table;
}
function renderMonthlyBarsBlock(monthlyBlock) {
  const card = el('div', 'carte rk-ans rk-dm');
  const monthByKey = {};
  (monthlyBlock.mois || []).forEach((monthData) => {
    monthByKey[monthData.m] = monthData;
  });
  const monthlyContext = { block: monthlyBlock, monthByKey, series: monthlyBlock.series || [] };
  const head = monthlyBarsHead(monthlyContext);
  card.appendChild(head);
  card.appendChild(monthlyBarsLegend(monthlyContext.series, monthlyBlock.mois || []));
  const maxValue = Math.max.apply(
    null,
    (monthlyBlock.mois || []).map(monthlyBarsTotal).concat([MONTHLY_BARS_MIN_SCALE_KCAL])
  );
  const step =
    maxValue > MONTHLY_BARS_COARSE_STEP_FROM_KCAL
      ? MONTHLY_BARS_COARSE_STEP_KCAL
      : MONTHLY_BARS_FINE_STEP_KCAL;
  const geo = recordsBarsGeometry({
    height: MONTHLY_BARS_HEIGHT,
    marginLeft: MONTHLY_BARS_MARGIN_LEFT,
    marginTop: MONTHLY_BARS_MARGIN_TOP,
  });
  geo.step = step;
  geo.scaleTop = Math.ceil(maxValue / step) * step;
  geo.slotWidth = geo.plotWidth / RECORDS_MONTHS_PER_YEAR;
  geo.barWidth = geo.slotWidth - MONTHLY_BARS_BAR_GAP;
  const tooltip = attachTooltip(card);
  rkYearSelector({
    card,
    head,
    years: monthlyBlock.annees || [],
    draw: (year) => monthlyBarsDrawYear({ monthlyContext, geo, tooltip, year }),
    tooltip,
    yearName: String,
  });
  recordsAppendScreenReaderTable(card, monthlyBarsTable(monthlyContext));
  return card;
}
const STRENGTH_BARS_HEIGHT = 200;
const STRENGTH_BARS_MARGIN_LEFT = 40;
const STRENGTH_BARS_MARGIN_TOP = 26;
const STRENGTH_BARS_MIN_SCALE_KCAL = 100;
const STRENGTH_BARS_STEP_THRESHOLDS_KCAL = { coarse: 1200, medium: 600 };
const STRENGTH_BARS_STEPS_KCAL = { coarse: 400, medium: 200, fine: 100 };
const STRENGTH_BARS_BAR_GAP = 3;
const STRENGTH_BARS_TITLE_BASELINE = 15;
const STRENGTH_BARS_NOON_SUFFIX = 'T12:00:00';
const STRENGTH_BARS_NO_KCAL_DOT_RADIUS = 3;
const STRENGTH_BARS_NO_KCAL_DOT_RISE = 4;
const STRENGTH_BARS_FIRST_WEEK_LAST_DAY = 7;
function strengthBarsPadTwo(n) {
  return ('0' + n).slice(-2);
}
function strengthBarsWeeksEndingAt(pageEnd) {
  const weekCursor = new Date(pageEnd + STRENGTH_BARS_NOON_SUFFIX);
  const out = [];
  weekCursor.setDate(weekCursor.getDate() - (WEEKS_PER_PAGE - 1) * DAYS_PER_WEEK);
  for (let i = 0; i < WEEKS_PER_PAGE; i++) {
    out.push(rkIsoDay(weekCursor));
    weekCursor.setDate(weekCursor.getDate() + DAYS_PER_WEEK);
  }
  return out;
}
function strengthBarsHead(strengthBlock) {
  const head = el('div', 'rk-ans-tete');
  const valueBox = el('div', 'val');
  valueBox.appendChild(el('b', null, formatNumber(strengthBlock.kcal_4s || 0)));
  valueBox.appendChild(
    el(
      'span',
      null,
      'kcal en musculation sur 4 semaines · ' +
        (strengthBlock.n_4s || 0) +
        ' séance' +
        ((strengthBlock.n_4s || 0) > 1 ? 's' : '') +
        (strengthBlock.kcal_moy
          ? ' · ' + formatNumber(strengthBlock.kcal_moy) + ' kcal par séance en moyenne'
          : '')
    )
  );
  head.appendChild(valueBox);
  return head;
}
function strengthBarsPeriodLabel(weekStarts, pageEnd) {
  const firstDay = new Date(weekStarts[0] + STRENGTH_BARS_NOON_SUFFIX);
  const lastDay = new Date(pageEnd + STRENGTH_BARS_NOON_SUFFIX);
  lastDay.setDate(lastDay.getDate() + DAYS_PER_WEEK - 1);
  const dayLabel = (labelDate) => (labelDate.getDate() === 1 ? '1er' : String(labelDate.getDate()));
  return (
    'Du ' +
    dayLabel(firstDay) +
    ' ' +
    RK_MONTHS_SHORT[firstDay.getMonth()] +
    (firstDay.getFullYear() !== lastDay.getFullYear() ? ' ' + firstDay.getFullYear() : '') +
    ' au ' +
    dayLabel(lastDay) +
    ' ' +
    RK_MONTHS_SHORT[lastDay.getMonth()] +
    ' ' +
    lastDay.getFullYear()
  );
}
function strengthBarsWeekTooltip(monday, week, future) {
  return (
    'Semaine du ' +
    rkShortDate(monday) +
    (future
      ? ' : à venir'
      : !week || !week.n
        ? ' : pas de musculation'
        : ' : ' +
          week.n +
          ' séance' +
          (week.n > 1 ? 's' : '') +
          (week.kcal ? ', ' + formatNumber(week.kcal) + ' kcal' : '') +
          ', ' +
          rkMinutes(week.min) +
          (week.tonnage ? ', ' + formatNumber(week.tonnage) + ' kg soulevés' : '') +
          ' · ' +
          week.detail)
  );
}
function strengthBarsDrawWeek(chart, options) {
  const { drawn, monday, index: k } = options;
  const { strengthContext, geo, tooltip } = drawn;
  const week = strengthContext.weekByMonday[monday];
  const barX = geo.marginLeft + k * geo.slotWidth + (geo.slotWidth - geo.barWidth) / 2;
  const future = monday > strengthContext.block.courant;
  if (week && week.kcal > 0) {
    chart.appendChild(
      svg('path', {
        d: recordsRoundedBarPath(
          barX,
          recordsBarsY(geo, week.kcal),
          geo.barWidth,
          recordsBarsY(geo, 0) - recordsBarsY(geo, week.kcal),
          RECORDS_BAR_CORNER_RADIUS
        ),
        class: 'barre',
      })
    );
    if (k === drawn.peakIndex) {
      const labelText = svg('text', {
        x: barX + geo.barWidth / 2,
        y: recordsBarsY(geo, week.kcal) - RECORDS_PEAK_LABEL_GAP,
        'text-anchor': 'middle',
        class: 'lab',
      });
      labelText.textContent = formatNumber(week.kcal);
      chart.appendChild(labelText);
    }
  } else if (week && week.n)
    chart.appendChild(
      svg('circle', {
        cx: barX + geo.barWidth / 2,
        cy: recordsBarsY(geo, 0) - STRENGTH_BARS_NO_KCAL_DOT_RISE,
        r: STRENGTH_BARS_NO_KCAL_DOT_RADIUS,
        class: 'sans',
      })
    );
  const weekDate = new Date(monday + STRENGTH_BARS_NOON_SUFFIX);
  if (weekDate.getDate() <= STRENGTH_BARS_FIRST_WEEK_LAST_DAY) {
    const monthTick = svg('text', {
      x: geo.marginLeft + (k + RECORDS_HALF_SLOT) * geo.slotWidth,
      y: geo.height - RECORDS_MONTH_LABEL_BOTTOM_GAP,
      'text-anchor': 'middle',
      class: 'mois' + (future ? ' futur' : ''),
    });
    monthTick.textContent = RK_MONTHS_SHORT[weekDate.getMonth()];
    chart.appendChild(monthTick);
  }
  rkMonthHitZone(chart, {
    x: geo.marginLeft + k * geo.slotWidth,
    y: geo.marginTop - RECORDS_HIT_ZONE_OVERSHOOT,
    width: geo.slotWidth,
    height: geo.plotHeight + geo.marginBottom + RECORDS_HIT_ZONE_OVERSHOOT,
    text: strengthBarsWeekTooltip(monday, week, future),
    tooltip,
  });
}
function strengthBarsDrawPage(options) {
  const { strengthContext, geo, tooltip, pageEnd } = options;
  const weekStarts = strengthBarsWeeksEndingAt(pageEnd);
  const pageGeo = { ...geo, slotWidth: geo.plotWidth / weekStarts.length };
  pageGeo.barWidth = pageGeo.slotWidth - STRENGTH_BARS_BAR_GAP;
  const periodLabel = strengthBarsPeriodLabel(weekStarts, pageEnd);
  const chart = svg('svg', {
    viewBox: '0 0 ' + geo.width + ' ' + geo.height,
    role: 'img',
    'aria-label': 'Calories de musculation par semaine, ' + periodLabel.toLowerCase(),
  });
  const titleText = svg('text', {
    x: geo.marginLeft,
    y: STRENGTH_BARS_TITLE_BASELINE,
    class: 'an',
  });
  titleText.textContent = periodLabel;
  chart.appendChild(titleText);
  recordsBarsGrid(chart, geo, geo.step);
  let peakIndex = -1;
  let peakValue = 0;
  weekStarts.forEach((weekMonday, k) => {
    const weekData = strengthContext.weekByMonday[weekMonday];
    if (weekData && weekData.kcal > peakValue) {
      peakValue = weekData.kcal;
      peakIndex = k;
    }
  });
  const drawn = { strengthContext, geo: pageGeo, tooltip, peakIndex };
  weekStarts.forEach((weekMonday, k) =>
    strengthBarsDrawWeek(chart, { drawn, monday: weekMonday, index: k })
  );
  return chart;
}
function strengthBarsExercise(exercise) {
  const reps = exercise.reps || [];
  const sameReps = reps.length && reps.every((setReps) => setReps === reps[0]);
  return el(
    'span',
    exercise.inconnu ? 'inconnu' : null,
    exercise.inconnu
      ? exercise.series +
          ' série' +
          (exercise.series > 1 ? 's' : '') +
          ' non reconnue' +
          (exercise.series > 1 ? 's' : '') +
          ' par la montre'
      : exercise.nom +
          ' ' +
          (reps.length === exercise.series
            ? sameReps
              ? exercise.series + ' × ' + reps[0]
              : exercise.series + ' séries (' + reps.join(', ') + ')'
            : exercise.series + ' série' + (exercise.series > 1 ? 's' : '')) +
          (exercise.kg
            ? exercise.aide
              ? ' · aide ' + formatNumber(-exercise.kg) + ' kg'
              : ' · ' + formatNumber(exercise.kg) + ' kg'
            : '')
  );
}
function strengthBarsSessionItem(session) {
  const listItem = el('li');
  const dateCell = el('div', 'dt');
  const [weekday, ...dateWords] = session.jour.split(' ');
  dateCell.appendChild(el('b', null, weekday));
  dateCell.appendChild(el('span', null, dateWords.join(' ')));
  listItem.appendChild(dateCell);
  const body = el('div', 'corps');
  const titleBox = el('div', 't');
  titleBox.appendChild(el('b', null, session.nom));
  titleBox.appendChild(
    el(
      'span',
      null,
      [
        rkMinutes(session.duree_min),
        session.kcal ? formatNumber(session.kcal) + ' kcal' : null,
        session.fc_moy ? session.fc_moy + ' bpm' : null,
        session.series ? session.series + ' séries' : null,
      ]
        .filter(Boolean)
        .join(' · ')
    )
  );
  if (session.tonnage) {
    titleBox.appendChild(el('em', null, formatNumber(session.tonnage) + ' kg soulevés'));
  }
  body.appendChild(titleBox);
  if ((session.exos || []).length) {
    const exercises = el('div', 'exos');
    session.exos.forEach((exerciseEntry) => {
      exercises.appendChild(strengthBarsExercise(exerciseEntry));
    });
    body.appendChild(exercises);
  }
  listItem.appendChild(body);
  return listItem;
}
function strengthBarsTable(weeks) {
  const table = el('table');
  table.appendChild(el('caption', null, 'Musculation : calories par semaine'));
  weeks.forEach((weekData) => {
    if (!weekData.n) return;
    const row = el('tr');
    row.appendChild(el('th', null, 'Semaine du ' + weekData.lundi));
    row.appendChild(
      el(
        'td',
        null,
        weekData.kcal != null ? formatNumber(weekData.kcal) + ' kcal' : 'calories inconnues'
      )
    );
    row.appendChild(el('td', null, weekData.detail));
    table.appendChild(row);
  });
  return table;
}
function renderStrengthBlock(strengthBlock) {
  const card = el('div', 'carte rk-ans rk-mu');
  const weekByMonday = {};
  (strengthBlock.semaines || []).forEach((weekData) => {
    weekByMonday[weekData.lundi] = weekData;
  });
  const strengthContext = { block: strengthBlock, weekByMonday };
  const head = strengthBarsHead(strengthBlock);
  card.appendChild(head);
  const maxValue = Math.max.apply(
    null,
    (strengthBlock.semaines || [])
      .map((weekData) => weekData.kcal || 0)
      .concat([STRENGTH_BARS_MIN_SCALE_KCAL])
  );
  const thresholds = STRENGTH_BARS_STEP_THRESHOLDS_KCAL;
  const steps = STRENGTH_BARS_STEPS_KCAL;
  const geo = recordsBarsGeometry({
    height: STRENGTH_BARS_HEIGHT,
    marginLeft: STRENGTH_BARS_MARGIN_LEFT,
    marginTop: STRENGTH_BARS_MARGIN_TOP,
  });
  geo.step =
    maxValue > thresholds.coarse
      ? steps.coarse
      : maxValue > thresholds.medium
        ? steps.medium
        : steps.fine;
  geo.scaleTop = Math.ceil(maxValue / geo.step) * geo.step;
  const tooltip = attachTooltip(card);
  rkYearSelector({
    card,
    head,
    years: strengthBlock.pages || [],
    draw: (pageEnd) => strengthBarsDrawPage({ strengthContext, geo, tooltip, pageEnd }),
    tooltip,
  });
  if ((strengthBlock.dernieres || []).length) {
    card.appendChild(el('div', 'rk-mu-tete', 'Dernières séances'));
    const list = el('ul', 'rk-mu-liste');
    strengthBlock.dernieres.forEach((recentSession) => {
      list.appendChild(strengthBarsSessionItem(recentSession));
    });
    card.appendChild(list);
  }
  recordsAppendScreenReaderTable(card, strengthBarsTable(strengthBlock.semaines || []));
  return card;
}
const RECORDS_KPI_ICONS = ['rk-chrono', 'rk-course', 'rk-medaille', 'rk-trophee', 'rk-route'];
function renderRecordsBlock(recordsBlock) {
  const card = el('div', 'carte rk-records');
  const kpiBanner = rkKpiBanner(
    (recordsBlock.items || []).map((record, i) => ({
      libelle: record.type,
      valeur: record.valeur,
      note: [
        record.date ? rkShortDate(record.date) : '',
        [record.allure || '', record.pred_s ? 'montre ' + rkChrono(record.pred_s) : '']
          .filter(Boolean)
          .join(' · ') ||
          record.note ||
          '',
      ]
        .filter(Boolean)
        .join(' · '),
      ico: RECORDS_KPI_ICONS[i % RECORDS_KPI_ICONS.length],
      sans_visuel: true,
    })),
    'forme'
  );
  kpiBanner.classList.add('plat');
  card.appendChild(kpiBanner);
  return card;
}
