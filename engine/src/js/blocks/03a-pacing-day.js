const PACING_MINI_WIDTH_PX = 140;
const PACING_MINI_HEIGHT_PX = 44;
const PACING_MINI_BASELINE_Y = 43.5;
const PACING_MINI_BAR_AREA_PX = 38;
const PACING_MINI_BAR_MAX_WIDTH_PX = 22;
const PACING_MINI_BAR_FILL_RATIO = 0.62;
const PACING_MINI_BAR_MIN_HEIGHT_PX = 3;
const PACING_MINI_LINE_BOTTOM_Y = 41;
const PACING_MINI_LINE_AREA_PX = 36;
const PACING_MINI_LINE_MARGIN_BPM = 3;
const PACING_MINI_DOT_RADIUS_PX = 3;
const PACING_TREND_SPAN_PX = 136;
const PACING_TREND_MARGIN_PX = 2;
const PACING_TREND_DAYS = 7;
const PACING_TREND_BAR_AREA_PX = 42;
const PACING_TREND_BAR_MIN_HEIGHT_PX = 4;
const PACING_TREND_EMPTY_BAR_HEIGHT_PX = 3;
const PACING_TREND_BAR_PITCH_PX = 21;
const PACING_TREND_BAR_WIDTH_PX = 14;
const PACING_TREND_BAR_RADIUS_PX = 4;
const PACING_TREND_MINUTES_BAR_MIN_HEIGHT_PX = 6;
const PACING_TREND_SHORT_BAR_RADIUS_PX = 1.5;
const PACING_TREND_ZONE_BAR_PITCH_PX = 29;
const PACING_TREND_ZONE_BAR_WIDTH_PX = 24;
const PACING_TREND_ZONE_BAR_RADIUS_PX = 5;
const PACING_TREND_SLEEP_FULL_HOURS = 10;
const PACING_TREND_SLEEP_BAR_MAX_WIDTH_PX = 20;
const PACING_TREND_SLEEP_BAR_FILL_RATIO = 0.66;
const PACING_TREND_LINE_AREA_PX = 38;
const PACING_TREND_MISSING_DOT_RADIUS_PX = 2.4;
const PACING_TREND_DOT_RADIUS_PX = 2.6;
const PACING_TREND_LAST_DOT_RADIUS_PX = 4;
const PACING_BAR_MAX_RADIUS_PX = 4;
const PACING_BAR_RADIUS_DIVISOR = 3;
const PACING_BATTERY_WIDTH_PX = 700;
const PACING_BATTERY_HEIGHT_PX = 100;
const PACING_BATTERY_DEFAULT_DAYS = 7;
const PACING_BATTERY_SEGMENT_BREAK_RATIO = 0.75;
const PACING_BATTERY_MIN_DAY_SHARE = 0.4;
const PACING_BATTERY_MAX_LEVEL = 100;
const PACING_BATTERY_BOTTOM_PAD_PX = 2;
const PACING_BATTERY_VERTICAL_PAD_PX = 6;
const PACING_BATTERY_MIN_GAP_PX = 2;
const PACING_BATTERY_GAP_RATIO = 0.01;
const PACING_BATTERY_LABEL_EDGES = { start: 5, end: 95 };
const PACING_PERCENT = 100;
const PACING_MINUTES_PER_DAY = 1440;
const PACING_MINUTES_PER_HOUR = 60;
function pacingHeader(container, block) {
  container.appendChild(el('h4', null, block.titre));
}
function pacingEdgeClass(percent, edges) {
  if (percent < edges.start) return 'deb';
  if (percent > edges.end) return 'fin';
  return null;
}
function pacingEdgeLeft(percent, edges) {
  if (percent < edges.start) return 0;
  if (percent > edges.end) return PACING_PERCENT;
  return percent;
}
function pacingAreaPath(pathData) {
  return pathData
    .split(' M')
    .map((run) => {
      const points = run.replace(/[ML]/g, '').trim().split(/\s+/);
      const bottom = PACING_MINI_HEIGHT_PX;
      const rightX = points[points.length - 2];
      return `M${run.replace(/^M/, '')} L${rightX} ${bottom} L${points[0]} ${bottom} Z`;
    })
    .join(' ');
}
function pacingMiniHeartRate(chart, { values, dataValues, trends, xOf }) {
  const referenceHr = trends.fc_ref;
  const scaleValues = dataValues.concat(referenceHr ? [referenceHr] : []);
  const low = Math.min.apply(null, scaleValues) - PACING_MINI_LINE_MARGIN_BPM;
  const high = Math.max.apply(null, scaleValues) + PACING_MINI_LINE_MARGIN_BPM;
  const yOf = (bpm) =>
    PACING_MINI_LINE_BOTTOM_Y - ((bpm - low) / (high - low || 1)) * PACING_MINI_LINE_AREA_PX;
  let pathData = '';
  let previousIndex = -2;
  if (referenceHr)
    chart.appendChild(
      svg('line', {
        x1: 0,
        x2: PACING_MINI_WIDTH_PX,
        y1: yOf(referenceHr),
        y2: yOf(referenceHr),
        class: 'seuil',
      })
    );
  values.forEach((bpm, i) => {
    if (bpm == null) return;
    pathData +=
      (previousIndex === i - 1 ? ' L' : pathData ? ' M' : 'M') +
      xOf(i).toFixed(1) +
      ' ' +
      yOf(bpm).toFixed(1);
    previousIndex = i;
  });
  chart.appendChild(svg('path', { d: pacingAreaPath(pathData), class: 'aire' }));
  chart.appendChild(svg('path', { d: pathData, class: 'onde' }));
  values.forEach((bpm, i) => {
    if (bpm != null)
      chart.appendChild(
        svg('circle', {
          cx: xOf(i).toFixed(1),
          cy: yOf(bpm).toFixed(1),
          r: PACING_MINI_DOT_RADIUS_PX,
          class: 'on',
        })
      );
  });
}
function pacingMiniBars(chart, { key, values, dataValues, trends, step, xOf }) {
  const barWidth = Math.min(PACING_MINI_BAR_MAX_WIDTH_PX, step * PACING_MINI_BAR_FILL_RATIO);
  const scaleMax = Math.max.apply(
    null,
    dataValues.concat([key === 'charge' ? trends.seuil * 2 : 1])
  );
  const heightOf = (minutes) =>
    Math.max(PACING_MINI_BAR_MIN_HEIGHT_PX, (minutes / scaleMax) * PACING_MINI_BAR_AREA_PX);
  const classOf = (minutes, i) => {
    if (key === 'charge') return minutes >= trends.seuil ? 'on' : 'off';
    return i < trends.sous ? 'on' : 'haut';
  };
  chart.appendChild(
    svg('line', {
      x1: 0,
      x2: PACING_MINI_WIDTH_PX,
      y1: PACING_MINI_BASELINE_Y,
      y2: PACING_MINI_BASELINE_Y,
      class: 'base',
    })
  );
  if (key === 'charge') {
    const thresholdY = PACING_MINI_BASELINE_Y - (trends.seuil / scaleMax) * PACING_MINI_BAR_AREA_PX;
    chart.appendChild(
      svg('line', {
        x1: 0,
        x2: PACING_MINI_WIDTH_PX,
        y1: thresholdY,
        y2: thresholdY,
        class: 'seuil',
      })
    );
  }
  values.forEach((minutes, i) => {
    if (!minutes) return;
    const height = heightOf(minutes);
    const bar = svg('rect', {
      x: (xOf(i) - barWidth / 2).toFixed(1),
      y: (PACING_MINI_BASELINE_Y - height).toFixed(1),
      width: barWidth.toFixed(1),
      height: height.toFixed(1),
      rx: Math.min(PACING_BAR_MAX_RADIUS_PX, barWidth / PACING_BAR_RADIUS_DIVISOR),
      class: classOf(minutes, i),
    });
    const titleNode = svg('title', {});
    titleNode.textContent =
      key === 'zones' ? 'Zone ' + (i + 1) + ' : ' + rkMinutes(minutes) : rkMinutes(minutes);
    bar.appendChild(titleNode);
    chart.appendChild(bar);
  });
}
function pacingMiniStat(key, trends) {
  const values = trends[key] || [];
  const chart = svg('svg', {
    viewBox: '0 0 140 44',
    class: 'rk-pc-viz',
    preserveAspectRatio: 'xMinYMax meet',
    'aria-hidden': 'true',
  });
  const dataValues = values.filter((value) => value != null);
  const step = PACING_MINI_WIDTH_PX / Math.max(values.length, 1);
  if (!dataValues.length) return null;
  const xOf = (i) => step * i + step / 2;
  if (key === 'fc') pacingMiniHeartRate(chart, { values, dataValues, trends, xOf });
  else pacingMiniBars(chart, { key, values, dataValues, trends, step, xOf });
  return chart;
}
function pacingUpdate(text) {
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : '';
}
function pacingBatteryX(dayIndex, time, dayCount) {
  const [hours, minutes] = time.split(':');
  const dayFraction = (+hours * PACING_MINUTES_PER_HOUR + +minutes) / PACING_MINUTES_PER_DAY;
  return ((dayIndex + dayFraction) / dayCount) * PACING_BATTERY_WIDTH_PX;
}
function pacingBatteryY(level) {
  return (
    PACING_BATTERY_HEIGHT_PX -
    PACING_BATTERY_BOTTOM_PAD_PX -
    (level / PACING_BATTERY_MAX_LEVEL) * (PACING_BATTERY_HEIGHT_PX - PACING_BATTERY_VERTICAL_PAD_PX)
  );
}
function pacingBatterySegments(days, dayCount) {
  const segments = [];
  let current = null;
  let last = null;
  days.forEach(([, readings], i) => {
    (readings || []).forEach(([time, level]) => {
      const point = { x: pacingBatteryX(i, time, dayCount), y: pacingBatteryY(level) };
      if (
        last &&
        point.x - last.x > (PACING_BATTERY_WIDTH_PX / dayCount) * PACING_BATTERY_SEGMENT_BREAK_RATIO
      ) {
        segments.push(current);
        current = null;
      }
      if (!current) current = [];
      current.push(point);
      last = point;
    });
  });
  if (current) segments.push(current);
  return { segments, last };
}
function pacingBatteryTitle(latest) {
  const titleEl = el('div', 't');
  const nameEl = el('span', 'nom');
  nameEl.appendChild(document.createTextNode('Body Battery, 7 jours'));
  titleEl.appendChild(nameEl);
  if (latest) {
    const latestEl = el('span', 'der');
    latestEl.appendChild(el('b', null, String(latest.valeur)));
    latestEl.appendChild(el('small', null, latest.quand));
    titleEl.appendChild(latestEl);
  }
  return titleEl;
}
function pacingBatteryPaths(segment) {
  const first = segment[0];
  const end = segment[segment.length - 1];
  let curve = 'M' + first.x.toFixed(1) + ' ' + first.y.toFixed(1);
  segment.forEach((point, k) => {
    if (k && k < segment.length - 1)
      curve +=
        ' Q' +
        point.x.toFixed(1) +
        ' ' +
        point.y.toFixed(1) +
        ' ' +
        ((point.x + segment[k + 1].x) / 2).toFixed(1) +
        ' ' +
        ((point.y + segment[k + 1].y) / 2).toFixed(1);
  });
  curve += ' L' + end.x.toFixed(1) + ' ' + end.y.toFixed(1);
  const area =
    curve +
    ' L' +
    end.x.toFixed(1) +
    ' ' +
    PACING_BATTERY_HEIGHT_PX +
    ' L' +
    first.x.toFixed(1) +
    ' ' +
    PACING_BATTERY_HEIGHT_PX +
    ' Z';
  return { curve, area };
}
function pacingBatteryZone({ segments, last, dayCount, range }) {
  const chart = svg('svg', {
    viewBox: '0 0 ' + PACING_BATTERY_WIDTH_PX + ' ' + PACING_BATTERY_HEIGHT_PX,
    class: 'rk-pc-viz',
    preserveAspectRatio: 'none',
    'aria-hidden': 'true',
  });
  const percentOf = (x) => ((x - range.start) / (range.end - range.start)) * PACING_PERCENT;
  chart.setAttribute(
    'viewBox',
    range.start + ' 0 ' + (range.end - range.start) + ' ' + PACING_BATTERY_HEIGHT_PX
  );
  for (let i = 1; i < dayCount; i++) {
    const x = (i / dayCount) * PACING_BATTERY_WIDTH_PX;
    if (x > range.start && x < range.end)
      chart.appendChild(
        svg('line', {
          x1: x,
          x2: x,
          y1: 0,
          y2: PACING_BATTERY_HEIGHT_PX,
          class: 'jr',
          'vector-effect': 'non-scaling-stroke',
        })
      );
  }
  segments.forEach((segment) => {
    const { curve, area } = pacingBatteryPaths(segment);
    chart.appendChild(svg('path', { d: area, class: 'aire' }));
    chart.appendChild(
      svg('path', { d: curve, class: 'onde', 'vector-effect': 'non-scaling-stroke' })
    );
  });
  const zoneEl = el('div', 'zone');
  zoneEl.appendChild(chart);
  const dot = el('i', 'der-pt');
  dot.style.left = percentOf(last.x) + '%';
  dot.style.top = (last.y / PACING_BATTERY_HEIGHT_PX) * PACING_PERCENT + '%';
  zoneEl.appendChild(dot);
  return zoneEl;
}
function pacingBatteryDayLabels(days, dayCount, range) {
  const daysEl = el('div', 'jrs');
  const dayWidth = PACING_BATTERY_WIDTH_PX / dayCount;
  days.forEach(([date], i) => {
    const from = Math.max((i / dayCount) * PACING_BATTERY_WIDTH_PX, range.start);
    const to = Math.min(((i + 1) / dayCount) * PACING_BATTERY_WIDTH_PX, range.end);
    if (to - from < dayWidth * PACING_BATTERY_MIN_DAY_SHARE) return;
    const percent = (((from + to) / 2 - range.start) / (range.end - range.start)) * PACING_PERCENT;
    const label = el(
      'span',
      pacingEdgeClass(percent, PACING_BATTERY_LABEL_EDGES),
      RK_DAYS_SHORT[new Date(date + 'T12:00:00').getDay()]
    );
    label.style.left = pacingEdgeLeft(percent, PACING_BATTERY_LABEL_EDGES) + '%';
    daysEl.appendChild(label);
  });
  return daysEl;
}
function pacingEnergyBadge(trends) {
  let days = trends.bb || [];
  const filledIndexes = days
    .map(([, readings], i) => ((readings || []).length ? i : -1))
    .filter((i) => i >= 0);
  const pointCount = days.reduce((total, [, readings]) => total + (readings || []).length, 0);
  if (filledIndexes.length)
    days = days.slice(filledIndexes[0], filledIndexes[filledIndexes.length - 1] + 1);
  const dayCount = days.length || PACING_BATTERY_DEFAULT_DAYS;
  const { segments, last } = pacingBatterySegments(days, dayCount);
  if (!segments.length) return null;
  const cell = el('div', 'rk-pc-bb');
  if (pointCount < 2) {
    cell.appendChild(pacingBatteryTitle(null));
    cell.appendChild(rkEmptyState('Pas assez de données'));
    return cell;
  }
  cell.appendChild(pacingBatteryTitle(trends.bb_dernier));
  const gap = Math.max(
    PACING_BATTERY_MIN_GAP_PX,
    (last.x - segments[0][0].x) * PACING_BATTERY_GAP_RATIO
  );
  const range = {
    start: Math.max(0, segments[0][0].x - gap),
    end: Math.min(PACING_BATTERY_WIDTH_PX, last.x + gap),
  };
  cell.appendChild(pacingBatteryZone({ segments, last, dayCount, range }));
  cell.appendChild(pacingBatteryDayLabels(days, dayCount, range));
  return cell;
}
function pacingTrendSleepStretched(chart, values) {
  const count = values.length;
  const barWidth = Math.min(
    PACING_TREND_SLEEP_BAR_MAX_WIDTH_PX,
    (PACING_MINI_WIDTH_PX / count) * PACING_TREND_SLEEP_BAR_FILL_RATIO
  );
  const step = (PACING_MINI_WIDTH_PX - barWidth) / (count - 1);
  const present = values.filter((hours) => hours != null);
  const average = present.reduce((sum, hours) => sum + hours, 0) / (present.length || 1);
  values.forEach((hours, i) => {
    const height = Math.max(
      PACING_TREND_BAR_MIN_HEIGHT_PX,
      ((hours == null ? average : hours) / PACING_TREND_SLEEP_FULL_HOURS) * PACING_TREND_BAR_AREA_PX
    );
    chart.appendChild(
      svg('rect', {
        x: i * step,
        y: PACING_MINI_HEIGHT_PX - height,
        width: barWidth,
        height: height,
        rx: Math.min(PACING_BAR_MAX_RADIUS_PX, barWidth / PACING_BAR_RADIUS_DIVISOR),
        class: hours == null ? 'off' : 'on',
      })
    );
  });
  return chart;
}
function pacingTrendSleepBars(chart, values) {
  values.forEach((hours, i) => {
    const height =
      hours == null
        ? PACING_TREND_EMPTY_BAR_HEIGHT_PX
        : Math.max(
            PACING_TREND_BAR_MIN_HEIGHT_PX,
            (hours / PACING_TREND_SLEEP_FULL_HOURS) * PACING_TREND_BAR_AREA_PX
          );
    chart.appendChild(
      svg('rect', {
        x: i * PACING_TREND_BAR_PITCH_PX,
        y: PACING_MINI_HEIGHT_PX - height,
        width: PACING_TREND_BAR_WIDTH_PX,
        height: height,
        rx: PACING_TREND_BAR_RADIUS_PX,
        class: hours == null ? 'off' : 'on',
      })
    );
  });
  return chart;
}
function pacingTrendMinutesBar(minutes, maxValue, radius) {
  const height = minutes
    ? Math.max(
        PACING_TREND_MINUTES_BAR_MIN_HEIGHT_PX,
        (minutes / maxValue) * PACING_TREND_BAR_AREA_PX
      )
    : PACING_TREND_EMPTY_BAR_HEIGHT_PX;
  return {
    height,
    radius:
      height < PACING_TREND_MINUTES_BAR_MIN_HEIGHT_PX ? PACING_TREND_SHORT_BAR_RADIUS_PX : radius,
  };
}
function pacingTrendLoadBars(chart, { values, dataValues, trends }) {
  const maxChart = Math.max.apply(null, dataValues.concat([trends.seuil * 2]));
  values.forEach((minutes, i) => {
    const { height, radius } = pacingTrendMinutesBar(minutes, maxChart, PACING_TREND_BAR_RADIUS_PX);
    chart.appendChild(
      svg('rect', {
        x: i * PACING_TREND_BAR_PITCH_PX,
        y: PACING_MINI_HEIGHT_PX - height,
        width: PACING_TREND_BAR_WIDTH_PX,
        height: height,
        rx: radius,
        class: minutes >= trends.seuil ? 'on' : 'off',
      })
    );
  });
  return chart;
}
function pacingTrendZoneBars(chart, values, trends) {
  const maxValue = Math.max.apply(null, values.concat([1]));
  values.forEach((minutes, i) => {
    const { height, radius } = pacingTrendMinutesBar(
      minutes,
      maxValue,
      PACING_TREND_ZONE_BAR_RADIUS_PX
    );
    const bar = svg('rect', {
      x: i * PACING_TREND_ZONE_BAR_PITCH_PX,
      y: PACING_MINI_HEIGHT_PX - height,
      width: PACING_TREND_ZONE_BAR_WIDTH_PX,
      height: height,
      rx: radius,
      class: !minutes ? 'off' : i < trends.sous ? 'on' : 'haut',
    });
    const titleNode = svg('title', {});
    titleNode.textContent = 'Zone ' + (i + 1) + ' : ' + rkMinutes(minutes);
    bar.appendChild(titleNode);
    chart.appendChild(bar);
  });
  return chart;
}
function pacingTrendMissingDots(chart, { values, dataValues, xOf, yOf }) {
  const average = dataValues.reduce((sum, value) => sum + value, 0) / dataValues.length;
  values.forEach((value, i) => {
    if (value == null)
      chart.appendChild(
        svg('circle', {
          cx: xOf(i),
          cy: yOf(average),
          r: PACING_TREND_MISSING_DOT_RADIUS_PX,
          class: 'off rk-manque',
        })
      );
  });
}
function pacingTrendCurve(chart, { key, values, dataValues, trends, stretch, xOf }) {
  const hrvRange = key === 'vfc' ? trends.vfc_plage : null;
  const referenceHr = key === 'fc' ? trends.fc_ref : null;
  const scaleValues = dataValues.concat(hrvRange || []).concat(referenceHr ? [referenceHr] : []);
  const low = Math.min.apply(null, scaleValues) - (hrvRange ? 0 : 2);
  const high = Math.max.apply(null, scaleValues) + (hrvRange ? 0 : 2);
  const yOf = (value) =>
    PACING_MINI_LINE_BOTTOM_Y - ((value - low) / (high - low || 1)) * PACING_TREND_LINE_AREA_PX;
  let pathData = '';
  let last = null;
  if (referenceHr)
    chart.appendChild(
      svg('line', {
        x1: 0,
        x2: PACING_MINI_WIDTH_PX,
        y1: yOf(referenceHr),
        y2: yOf(referenceHr),
        class: 'seuil',
      })
    );
  let previousIndex = -2;
  values.forEach((value, i) => {
    if (value == null) return;
    pathData +=
      (pathData ? (previousIndex === i - 1 || !stretch ? ' L' : ' M') : 'M') +
      xOf(i).toFixed(1) +
      ' ' +
      yOf(value).toFixed(1);
    previousIndex = i;
    last = { x: xOf(i), y: yOf(value) };
  });
  if ((hrvRange || key === 'fc') && last) {
    const first = values.findIndex((value) => value != null);
    const bottom = PACING_MINI_HEIGHT_PX;
    const area = stretch
      ? pacingAreaPath(pathData)
      : `${pathData} L${last.x.toFixed(1)} ${bottom} L${xOf(first).toFixed(1)} ${bottom} Z`;
    chart.appendChild(svg('path', { d: area, class: 'aire' }));
  }
  if (stretch) pacingTrendMissingDots(chart, { values, dataValues, xOf, yOf });
  chart.appendChild(svg('path', { d: pathData, class: 'onde' }));
  if (key === 'fc')
    values.forEach((value, i) => {
      if (value != null)
        chart.appendChild(
          svg('circle', { cx: xOf(i), cy: yOf(value), r: PACING_TREND_DOT_RADIUS_PX, class: 'on' })
        );
    });
  chart.appendChild(
    svg('circle', { cx: last.x, cy: last.y, r: PACING_TREND_LAST_DOT_RADIUS_PX, class: 'on' })
  );
  return chart;
}
function pacingTrend(key, trends, stretch) {
  let values = trends[key] || [];
  const chart = svg('svg', {
    viewBox: '0 0 140 44',
    class: 'rk-pc-viz',
    preserveAspectRatio: 'xMinYMax meet',
    'aria-hidden': 'true',
  });
  let xOf = (i) => (i / (PACING_TREND_DAYS - 1)) * PACING_TREND_SPAN_PX + PACING_TREND_MARGIN_PX;
  const dataValues = values.filter((value) => value != null);
  if (!dataValues.length) return null;
  if (stretch) {
    const firstIndex = values.findIndex((value) => value != null);
    let lastIndex = values.length - 1;
    while (values[lastIndex] == null) lastIndex--;
    values = values.slice(firstIndex, lastIndex + 1);
    const count = values.length;
    if (count < 2) return null;
    xOf = (i) => (i / (count - 1)) * PACING_TREND_SPAN_PX + PACING_TREND_MARGIN_PX;
    if (key === 'sommeil') return pacingTrendSleepStretched(chart, values);
  }
  if (key === 'sommeil') return pacingTrendSleepBars(chart, values);
  if (key === 'charge') return pacingTrendLoadBars(chart, { values, dataValues, trends });
  if (key === 'zones') return pacingTrendZoneBars(chart, values, trends);
  return pacingTrendCurve(chart, { key, values, dataValues, trends, stretch, xOf });
}
const PACING_HEART_PLOT_HEIGHT_PX = 100;
const PACING_HEART_Y_MIN_BPM = 40;
const PACING_HEART_Y_FLOOR_MAX_BPM = 100;
const PACING_HEART_Y_HEADROOM_BPM = 20;
const PACING_HEART_Y_STEP_BPM = 20;
const PACING_HEART_NEAR_CEILING_BPM = 35;
const PACING_HEART_CEILING_MARGIN_BPM = 15;
const PACING_HEART_SEGMENT_BREAK_MIN = 10;
const PACING_HEART_SAMPLE_MINUTES = 2;
const PACING_HEART_AXIS_MARGIN_RATIO = 0.03;
const PACING_HEART_AXIS_MARGIN_MIN = 10;
const PACING_HEART_BAND_RIGHT_PERCENT = 70;
const PACING_HEART_ZONE_COUNT = 5;
const PACING_HEART_HOUR_STEPS = [
  { maxSpanMinutes: 360, stepHours: 1 },
  { maxSpanMinutes: 720, stepHours: 2 },
  { maxSpanMinutes: 1080, stepHours: 3 },
];
const PACING_HEART_WIDE_STEP_HOURS = 6;
const PACING_HEART_HOUR_LABEL_EDGES = { start: 4, end: 96 };
const PACING_CLIP_ID_RADIX = 36;
const PACING_CLIP_ID_END_INDEX = 8;
const PACING_WEEKDAYS_FULL = [
  'dimanche',
  'lundi',
  'mardi',
  'mercredi',
  'jeudi',
  'vendredi',
  'samedi',
];
function pacingClockMinutes(time) {
  const [hours, minutes] = String(time).split(':');
  return +hours * PACING_MINUTES_PER_HOUR + +minutes;
}
function pacingLastValue(values) {
  for (let i = (values || []).length - 1; i >= 0; i--) if (values[i] != null) return values[i];
  return null;
}
function pacingLastIndex(values) {
  for (let i = (values || []).length - 1; i >= 0; i--) if (values[i] != null) return i;
  return -1;
}
function pacingKpiBanner(cells, visuals) {
  const banner = rkKpiBanner(cells, 'pacing', cells.length === 3 ? 3 : undefined);
  banner.classList.add('plat');
  banner.querySelectorAll('.rk-kpi').forEach((kpi, i) => {
    const { chart, tone, isBars, mini } = visuals[i];
    const iconEl = kpi.querySelector('.rk-kpi-ic');
    if (iconEl) {
      iconEl.classList.add('rk-lc-ic');
      iconEl.style.setProperty('--ic', 'var(--' + tone + ')');
    }
    if (mini) {
      kpi.style.setProperty('--t', 'var(--' + tone + ')');
      kpi.appendChild(mini);
      return;
    }
    const zone = el('div', 'rk-viz rk-pcj-w' + (isBars ? ' barres' : ''));
    zone.style.setProperty('--su', 'var(--' + tone + ')');
    if (isBars && chart.setAttribute) chart.setAttribute('preserveAspectRatio', 'none');
    zone.appendChild(chart);
    kpi.appendChild(zone);
  });
  return banner;
}
const PACING_LIGHT_LEVELS = { rouge: 1, orange: 2, vert: 3 };
function pacingLightRow(block) {
  const lightEl = el('div', 'rk-pc-feu ' + block.feu);
  const adviceParts = /^(.*?)(\. | : )(.*)$/.exec(String(block.conseil || ''));
  const label = (adviceParts ? adviceParts[1] : String(block.conseil || '')).replace(
    /[.:]\s*$/,
    ''
  );
  const titleEl = el('b', 'rk-pc-niveau', label);
  const gauge = el('span', 'rk-pc-segs');
  const filled = PACING_LIGHT_LEVELS[block.feu] || 0;
  gauge.setAttribute('aria-hidden', 'true');
  for (let i = 0; i < 3; i += 1) gauge.appendChild(el('i', i < filled ? 'seg on' : 'seg'));
  lightEl.append(titleEl, gauge);
  const summary = 'Feu ' + block.feu + (block.pourquoi ? ' : ' + block.pourquoi : '');
  lightEl.title = summary;
  lightEl.setAttribute('aria-label', label + ' — ' + summary);
  if (block.conseil || block.pourquoi) {
    rkMakeFocusableAction(lightEl, () =>
      rkOpenSheetModal({
        title: label || 'Ton énergie aujourd’hui',
        fill: (body) =>
          rkSheetRows(body, [
            { label: 'Feu du jour', value: 'Feu ' + block.feu },
            { label: 'Motif', value: block.pourquoi || null },
            { label: 'Consigne', value: block.conseil || null },
          ]),
      })
    );
  }
  return lightEl;
}
function pacingEnergyMetrics(trends) {
  return [
    {
      key: 'sommeil',
      label: 'Sommeil',
      format: (hours) => rkMinutes(hours * PACING_MINUTES_PER_HOUR),
      note: trends.score ? 'score ' + trends.score : '',
      tone: 'd-sommeil',
    },
    {
      key: 'vfc',
      label: 'VFC de la nuit',
      format: (value) => value + ' ms',
      note: trends.vfc_moyenne ? 'moyenne ' + trends.vfc_moyenne + ' ms' : '',
      tone: 'd-vfc',
    },
    {
      key: 'fc',
      label: 'FC au repos',
      format: (value) => value + ' bpm',
      note: trends.fc_ref ? 'habituelle ' + Math.round(trends.fc_ref) + ' bpm' : '',
      tone: 'd-coeur',
    },
  ];
}
function pacingEnergyCell(metric, trends, marks) {
  const { key, label, format, note, tone } = metric;
  const value = pacingLastValue(trends[key]);
  if (value == null) return null;
  const chart = pacingTrend(key, trends, true) || rkEmptyState('Pas assez de données');
  const mark = marks[key];
  const dayName = (trends.noms || [])[pacingLastIndex(trends[key])];
  return {
    cell: {
      libelle: label,
      valeur: mark ? mark.valeur : format(value),
      note: mark
        ? mark.repere
        : [dayName && dayName !== "aujourd'hui" ? dayName : '', note].filter(Boolean).join(' · '),
      ico: key === 'sommeil' ? 'rk-lune' : key === 'fc' ? 'rk-coeur' : 'activite',
      teinte: tone,
      sans_visuel: true,
    },
    visual: {
      chart,
      tone,
      isBars: tone === 'd-sommeil',
      mini:
        key === 'sommeil'
          ? rkMiniBars(trends.sommeil, { count: PACING_TREND_DAYS })
          : rkMiniSparkline(trends[key]),
    },
  };
}
function renderPacingDayBlock(block) {
  const card = el('div', 'carte rk-pc rk-pc-jour');
  const trends = block.tendances || {};
  const marks = {};
  pacingHeader(card, block);
  (block.marqueurs || []).forEach((mark) => {
    marks[mark.cle] = mark;
  });
  card.appendChild(pacingLightRow(block));
  const energyBadge = pacingEnergyBadge(trends);
  if (energyBadge) card.appendChild(energyBadge);
  const entries = pacingEnergyMetrics(trends)
    .map((metric) => pacingEnergyCell(metric, trends, marks))
    .filter(Boolean);
  if (entries.length)
    card.appendChild(
      pacingKpiBanner(
        entries.map((entry) => entry.cell),
        entries.map((entry) => entry.visual)
      )
    );
  return card;
}
const PACING_JOURNAL_LEVEL_LABELS = ['Aucun', 'Léger', 'Marqué', 'Fort'];
const PACING_SYMPTOM_ICONS = {
  fatigue: 'rk-batterie',
  brouillard: 'fog',
  yeux: 'rk-oeil',
  nuque: 'rk-nuque',
  digestion: 'rk-assiette',
  sommeil: 'rk-lit',
};
const PACING_NOTE_MAX_LENGTH = 280;
const PACING_SCREEN_HOURS_MAX = 18;
const PACING_SCREEN_HOURS_STEP = 0.5;
function pacingJournalIsFilled(journal, date) {
  const entry = (journal.valeurs || {})[date];
  return !!(entry && entry.maj);
}
function pacingJournalLoad(form) {
  form.values = JSON.parse(JSON.stringify((form.block.valeurs || {})[form.selected] || {}));
}
function pacingJournalDayButton(form, day) {
  const { block } = form;
  const dateObj = new Date(day + 'T12:00:00');
  const button = el('button', 'ag-j' + (day === block.date ? ' auj' : ''));
  const dayLabel = el('span', 'ag-sj-l');
  const points = el('span', 'ag-pts');
  button.type = 'button';
  dayLabel.appendChild(el('small', null, RK_DAYS_SHORT[dateObj.getDay()]));
  dayLabel.appendChild(el('span', 'ag-num', String(dateObj.getDate())));
  button.appendChild(dayLabel);
  button.appendChild(points);
  button.setAttribute(
    'aria-label',
    (day === block.date ? 'aujourd’hui, ' : '') +
      PACING_WEEKDAYS_FULL[dateObj.getDay()] +
      ' ' +
      dateObj.getDate()
  );
  button.onclick = () => {
    form.selected = day;
    pacingJournalLoad(form);
    pacingJournalPaint(form);
  };
  return button;
}
function pacingJournalWeek(form) {
  const week = el('div', 'ag-sent rk-pc-sem');
  (form.block.jours || []).forEach((day) => {
    const button = pacingJournalDayButton(form, day);
    form.cells[day] = button;
    week.appendChild(button);
  });
  return week;
}
function pacingJournalLevelRow(form, field, label) {
  const choices = PACING_JOURNAL_LEVEL_LABELS.map((levelLabel, level) => {
    const content = el('span', 'rk-pc-niv');
    content.append(el('i'), el('i'), el('i'));
    return { value: level, content, label: label + ' : ' + levelLabel.toLowerCase() };
  });
  const segmentEl = rkMiniSegments(choices, null, (level) => {
    form.values[field] = form.values[field] === level ? null : level;
    pacingJournalPaint(form);
  });
  form.segments[field] = segmentEl;
  return rkListRow({
    picture: PACING_SYMPTOM_ICONS[field] || 'activite',
    title: label,
    trailing: segmentEl,
  });
}
function pacingJournalRows(form) {
  const rows = el('ul', 'rk-liste rk-pc-lignes');
  (form.block.champs || []).forEach(([field, label]) => {
    rows.appendChild(pacingJournalLevelRow(form, field, label));
  });
  const malaise = form.malaiseButton;
  malaise.onclick = () => {
    form.values.mpe = !form.values.mpe;
    pacingJournalPaint(form);
  };
  rows.appendChild(
    rkListRow({
      picture: 'rk-eclair',
      title: 'Malaise post-effort',
      subtitle: 'crash, rechute du jour',
      trailing: malaise,
    })
  );
  const screen = form.screenInput;
  screen.type = 'number';
  screen.min = '0';
  screen.max = String(PACING_SCREEN_HOURS_MAX);
  screen.step = String(PACING_SCREEN_HOURS_STEP);
  screen.inputMode = 'decimal';
  screen.placeholder = '0';
  screen.setAttribute('aria-label', 'Heures d’écran');
  screen.oninput = () => {
    form.values.ecran_h = screen.value === '' ? null : screen.value;
    form.saveButton.textContent = 'Enregistrer';
  };
  rows.appendChild(rkListRow({ picture: 'mac', title: 'Heures d’écran', trailing: screen }));
  return rows;
}
function pacingJournalActions(form) {
  const actionsEl = el('div', 'rk-pc-act');
  const note = form.noteInput;
  form.saveButton = rkButton('Enregistrer', {
    primary: true,
    onClick: () => pacingJournalSave(form),
  });
  note.type = 'text';
  note.maxLength = PACING_NOTE_MAX_LENGTH;
  note.placeholder = 'Avant ou après un effort ? Une note, si besoin';
  note.oninput = () => {
    form.values.note = note.value;
    form.saveButton.textContent = 'Enregistrer';
  };
  actionsEl.appendChild(note);
  return actionsEl;
}
function pacingJournalPaint(form) {
  const { block, values } = form;
  form.saveButton.textContent = 'Enregistrer';
  Object.keys(form.cells).forEach((date) => {
    const isSelected = date === form.selected;
    form.cells[date].classList.toggle('choisi', isSelected);
    form.cells[date].setAttribute('aria-pressed', isSelected ? 'true' : 'false');
    const points = form.cells[date].querySelector('.ag-pts');
    points.textContent = '';
    if (pacingJournalIsFilled(block, date)) points.appendChild(el('i', 'bleu'));
  });
  Object.keys(form.segments).forEach((field) => {
    form.segments[field].update(values[field]);
  });
  form.malaiseButton.setOn(!!values.mpe);
  form.screenInput.value = values.ecran_h != null ? values.ecran_h : '';
  form.noteInput.value = values.note || '';
  form.statusNote.textContent = values.maj
    ? 'Enregistré ' +
      (form.selected === block.date
        ? 'à ' + rkShortDate(values.maj, 'heure')
        : 'le ' + rkShortDate(values.maj))
    : form.onServer
      ? ''
      : 'Enregistrement depuis le Dashboard servi par le serveur.';
}
function pacingJournalSave(form) {
  const { block, values, saveButton } = form;
  if (!form.onServer) return;
  const entry = {};
  (block.champs || []).forEach(([field]) => {
    if (values[field] != null) entry[field] = values[field];
  });
  entry.mpe = !!values.mpe;
  if (values.ecran_h != null && values.ecran_h !== '') entry.ecran_h = String(values.ecran_h);
  if (values.note) entry.note = values.note;
  saveButton.disabled = true;
  saveButton.textContent = 'Enregistrement…';
  fetch('/pacing', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ date: form.selected, valeurs: entry }),
  })
    .then((response) => response.json().then((body) => ({ ok: response.ok, body })))
    .then(({ ok, body }) => {
      saveButton.disabled = false;
      if (ok && body.ok) {
        block.valeurs = block.valeurs || {};
        block.valeurs[form.selected] = body.entree;
        pacingJournalLoad(form);
        pacingJournalPaint(form);
        saveButton.textContent = 'Enregistré';
      } else {
        saveButton.textContent = 'Échec';
        form.statusNote.textContent = (body && body.erreur) || 'Pas enregistré';
      }
    })
    .catch(() => {
      saveButton.disabled = false;
      saveButton.textContent = 'Échec';
      form.statusNote.textContent = 'Serveur injoignable, réessaie';
    });
}
function pacingJournalBody(block) {
  const container = el('div', 'rk-pc rk-pc-journal');
  const form = {
    block,
    onServer: /^https?:$/.test(location.protocol) && !PUBLIE,
    selected: block.date,
    values: {},
    cells: {},
    segments: {},
    malaiseButton: rkMiniSwitch({ label: 'Malaise post-effort' }),
    screenInput: el('input'),
    noteInput: el('input', 'rk-pc-note'),
    statusNote: el('div', 'note'),
    saveButton: null,
  };
  container.appendChild(pacingJournalWeek(form));
  const levelNames = el('div', 'rk-pc-nivs');
  PACING_JOURNAL_LEVEL_LABELS.forEach((name) => {
    levelNames.appendChild(el('span', null, name));
  });
  container.appendChild(levelNames);
  container.appendChild(pacingJournalRows(form));
  container.appendChild(pacingJournalActions(form));
  container.appendChild(form.statusNote);
  form.saveButton.disabled = !form.onServer;
  pacingJournalLoad(form);
  pacingJournalPaint(form);
  return { body: container, saveButton: form.saveButton };
}
function pacingHeartPoints(block) {
  return (block.points || []).map(([time, bpm]) => ({ minutes: pacingClockMinutes(time), bpm }));
}
function pacingHeartPlot(block, points) {
  const peak = points.reduce((highest, point) => (point.bpm > highest.bpm ? point : highest));
  const last = points[points.length - 1];
  const near = block.plafond - peak.bpm <= PACING_HEART_NEAR_CEILING_BPM;
  const roundedTop =
    Math.ceil((peak.bpm + PACING_HEART_Y_HEADROOM_BPM) / PACING_HEART_Y_STEP_BPM) *
    PACING_HEART_Y_STEP_BPM;
  const yMax = near
    ? Math.max(roundedTop, block.plafond + PACING_HEART_CEILING_MARGIN_BPM)
    : Math.max(PACING_HEART_Y_FLOOR_MAX_BPM, roundedTop);
  const gap = Math.max(
    PACING_HEART_AXIS_MARGIN_MIN,
    Math.round((last.minutes - points[0].minutes) * PACING_HEART_AXIS_MARGIN_RATIO)
  );
  return {
    peak,
    last,
    near,
    yMin: PACING_HEART_Y_MIN_BPM,
    yMax,
    startMin: Math.max(0, points[0].minutes - gap),
    endMin: Math.min(PACING_MINUTES_PER_DAY, last.minutes + gap),
  };
}
function pacingHeartX(plot, minutes) {
  return ((minutes - plot.startMin) / (plot.endMin - plot.startMin)) * PACING_PERCENT;
}
function pacingHeartY(plot, bpm) {
  const clamped = Math.min(Math.max(bpm, plot.yMin), plot.yMax);
  return ((plot.yMax - clamped) / (plot.yMax - plot.yMin)) * PACING_HEART_PLOT_HEIGHT_PX;
}
function pacingHeartTitle(block, last) {
  const titleEl = el('div', 't');
  const legend = el('div', 'rk-pc-leg');
  [
    { text: 'sous ' + block.plafond + ' bpm', cls: '' },
    { text: 'au-dessus', cls: 'haut' },
  ].forEach(({ text, cls }) => {
    const item = el('span', cls);
    item.appendChild(el('i'));
    item.appendChild(document.createTextNode(text));
    legend.appendChild(item);
  });
  titleEl.appendChild(legend);
  const lastEl = el('span', 'der');
  lastEl.appendChild(el('b', null, last.bpm + ' bpm'));
  lastEl.appendChild(el('small', null, rkClock(last.minutes)));
  titleEl.appendChild(lastEl);
  return titleEl;
}
function pacingHeartHours(plot) {
  const span = plot.endMin - plot.startMin;
  const tier = PACING_HEART_HOUR_STEPS.find(({ maxSpanMinutes }) => span <= maxSpanMinutes);
  const hourStep = tier ? tier.stepHours : PACING_HEART_WIDE_STEP_HOURS;
  const hours = [];
  for (
    let hour = Math.ceil(plot.startMin / PACING_MINUTES_PER_HOUR / hourStep) * hourStep;
    hour * PACING_MINUTES_PER_HOUR <= plot.endMin;
    hour += hourStep
  )
    hours.push(hour);
  return hours;
}
function pacingHeartSegment(chart, segment, { plot, id }) {
  const floor = PACING_HEART_PLOT_HEIGHT_PX;
  const start = segment[0];
  const end = segment[segment.length - 1];
  const linePath = segment
    .map(
      (point, i) => (i ? 'L' : 'M') + point.minutes + ' ' + pacingHeartY(plot, point.bpm).toFixed(2)
    )
    .join(' ');
  const areaPath =
    linePath + ' L' + end.minutes + ' ' + floor + ' L' + start.minutes + ' ' + floor + ' Z';
  chart.appendChild(svg('path', { d: areaPath, class: 'aire', 'clip-path': 'url(#' + id + 'b)' }));
  chart.appendChild(
    svg('path', { d: areaPath, class: 'aire haut', 'clip-path': 'url(#' + id + 'h)' })
  );
  chart.appendChild(
    svg('path', {
      d: linePath,
      class: 'onde',
      'clip-path': 'url(#' + id + 'b)',
      'vector-effect': 'non-scaling-stroke',
    })
  );
  chart.appendChild(
    svg('path', {
      d: linePath,
      class: 'onde haut',
      'clip-path': 'url(#' + id + 'h)',
      'vector-effect': 'non-scaling-stroke',
    })
  );
}
function pacingHeartCurves(chart, points, { plot, id }) {
  const segments = [[]];
  points.forEach((point, i) => {
    if (i && point.minutes - points[i - 1].minutes > PACING_HEART_SEGMENT_BREAK_MIN)
      segments.push([]);
    segments[segments.length - 1].push(point);
  });
  segments.forEach((segment) => {
    if (segment.length < 2) return;
    pacingHeartSegment(chart, segment, { plot, id });
  });
}
function pacingHeartSvg(block, points, { plot, id, hours }) {
  const ceilingY = pacingHeartY(plot, block.plafond);
  const width = PACING_MINUTES_PER_DAY;
  const height = PACING_HEART_PLOT_HEIGHT_PX;
  const chart = svg('svg', {
    viewBox: plot.startMin + ' 0 ' + (plot.endMin - plot.startMin) + ' ' + height,
    class: 'rk-pc-viz',
    preserveAspectRatio: 'none',
    role: 'img',
    'aria-label':
      block.titre + ' : ' + plot.peak.bpm + ' bpm au plus haut, seuil à ' + block.plafond + ' bpm',
  });
  const defs = svg('defs', {});
  const aboveClip = svg('clipPath', { id: id + 'h' });
  const belowClip = svg('clipPath', { id: id + 'b' });
  aboveClip.appendChild(svg('rect', { x: 0, y: 0, width: width, height: ceilingY }));
  belowClip.appendChild(
    svg('rect', { x: 0, y: ceilingY, width: width, height: height - ceilingY })
  );
  defs.appendChild(aboveClip);
  defs.appendChild(belowClip);
  chart.appendChild(defs);
  hours.forEach((hour) => {
    const minutes = hour * PACING_MINUTES_PER_HOUR;
    if (minutes > plot.startMin && minutes < plot.endMin)
      chart.appendChild(
        svg('line', {
          x1: minutes,
          x2: minutes,
          y1: 0,
          y2: height,
          class: 'jr',
          'vector-effect': 'non-scaling-stroke',
        })
      );
  });
  pacingHeartCurves(chart, points, { plot, id });
  if (plot.near)
    rkDrawBehind(
      chart,
      svg('line', {
        x1: plot.startMin,
        x2: plot.endMin,
        y1: ceilingY,
        y2: ceilingY,
        class: 'seuil',
        'vector-effect': 'non-scaling-stroke',
      })
    );
  return chart;
}
function pacingHeartZone(block, points, { plot, id, hours, tooltip }) {
  const zoneEl = el('div', 'zone');
  const { peak, last } = plot;
  zoneEl.appendChild(pacingHeartSvg(block, points, { plot, id, hours, tooltip }));
  const peakLabel = el('span', 'rk-pc-pic', String(peak.bpm));
  peakLabel.style.left = pacingHeartX(plot, peak.minutes) + '%';
  peakLabel.style.top = pacingHeartY(plot, peak.bpm) + '%';
  zoneEl.appendChild(peakLabel);
  const lastDot = el('i', 'der-pt' + (last.bpm > block.plafond ? ' haut' : ''));
  lastDot.style.left = pacingHeartX(plot, last.minutes) + '%';
  lastDot.style.top = pacingHeartY(plot, last.bpm) + '%';
  zoneEl.appendChild(lastDot);
  const hover = (event) => {
    const rect = zoneEl.getBoundingClientRect();
    const minutes =
      plot.startMin + ((event.clientX - rect.left) / rect.width) * (plot.endMin - plot.startMin);
    const nearest = points.reduce((closest, point) =>
      Math.abs(point.minutes - minutes) < Math.abs(closest.minutes - minutes) ? point : closest
    );
    tooltip.show(event, rkClock(nearest.minutes) + ' · ' + nearest.bpm + ' bpm');
  };
  zoneEl.addEventListener('mousemove', hover);
  zoneEl.addEventListener('click', hover);
  zoneEl.addEventListener('mouseleave', tooltip.hide);
  return zoneEl;
}
function pacingHeartAddBand(bandsEl, plot, { from, to, cls, text }) {
  const start = Math.max(from, plot.startMin);
  const end = Math.min(to, plot.endMin);
  if (end <= start) return;
  const bandEl = el('span', 'b ' + cls);
  if (pacingHeartX(plot, start) > PACING_HEART_BAND_RIGHT_PERCENT) {
    bandEl.classList.add('fin');
    bandEl.style.right = PACING_PERCENT - pacingHeartX(plot, end) + '%';
  } else bandEl.style.left = pacingHeartX(plot, start) + '%';
  bandEl.style.width = pacingHeartX(plot, end) - pacingHeartX(plot, start) + '%';
  bandEl.appendChild(el('small', null, text));
  bandEl.appendChild(el('i'));
  bandEl.title = text + ', de ' + rkClock(start) + ' à ' + rkClock(end);
  bandsEl.appendChild(bandEl);
}
function pacingHeartBands(block, plot) {
  const bandsEl = el('div', 'rk-pc-bandes');
  if (block.sommeil && block.sommeil.lever && block.sommeil.coucher) {
    let bedtime = pacingClockMinutes(block.sommeil.coucher);
    const wake = pacingClockMinutes(block.sommeil.lever);
    if (bedtime > wake) bedtime = 0;
    const sleepHours = block.sommeil.sommeil_h;
    pacingHeartAddBand(bandsEl, plot, {
      from: bedtime,
      to: wake,
      cls: 'nuit',
      text: 'Sommeil' + (sleepHours ? ' ' + rkMinutes(sleepHours * PACING_MINUTES_PER_HOUR) : ''),
    });
  }
  (block.activites || []).forEach((activity) => {
    const start = pacingClockMinutes(activity.debut);
    pacingHeartAddBand(bandsEl, plot, {
      from: start,
      to: Math.min(PACING_MINUTES_PER_DAY, start + activity.min),
      cls: 'act',
      text: activity.nom + (activity.km ? ' ' + formatNumber(activity.km, 1) + ' km' : ''),
    });
  });
  return bandsEl;
}
function pacingHeartHourLabels(plot, hours) {
  const hoursEl = el('div', 'rk-pc-heures');
  hours.forEach((hour) => {
    const leftPercent = pacingHeartX(plot, hour * PACING_MINUTES_PER_HOUR);
    const label = el(
      'span',
      pacingEdgeClass(leftPercent, PACING_HEART_HOUR_LABEL_EDGES),
      hour + ' h'
    );
    label.style.left = leftPercent + '%';
    hoursEl.appendChild(label);
  });
  return hoursEl;
}
function pacingHeartZoneMinutes(points, zones) {
  const minutes = new Array(PACING_HEART_ZONE_COUNT).fill(0);
  let total = 0;
  points.forEach((point) => {
    for (let i = zones.length - 1; i >= 0; i--)
      if (point.bpm >= zones[i]) {
        minutes[i] += PACING_HEART_SAMPLE_MINUTES;
        total += PACING_HEART_SAMPLE_MINUTES;
        break;
      }
  });
  return { minutes, total };
}
function pacingHeartKpi({ kind, chart, name, value, subLabel, mini }) {
  if (!chart) return null;
  const isLoad = kind === 'charge';
  const tone = isLoad ? 'd-charge' : 'd-coeur';
  return {
    cell: {
      libelle: name,
      valeur: String(value),
      note: subLabel || '',
      ico: isLoad ? 'rk-eclair' : 'rk-coeur',
      teinte: tone,
      sans_visuel: true,
    },
    visual: { chart, tone, isBars: isLoad || name === 'Temps par zone', mini },
  };
}
function pacingHeartBanner(block, plot, points) {
  const week = block.sept || {};
  const zones = block.zones || [];
  const zoneTime = pacingHeartZoneMinutes(points, zones);
  const entries = [
    pacingHeartKpi({
      kind: 'charge',
      chart: pacingMiniStat('charge', { charge: week.min || [], seuil: block.seuil }),
      name: 'Au-dessus du seuil',
      value: block.minutes != null ? rkMinutes(block.minutes) : '—',
      subLabel: [
        block.hier != null ? 'hier ' + rkMinutes(block.hier) : '',
        'chargée à ' + rkMinutes(block.seuil),
      ]
        .filter(Boolean)
        .join(' · '),
      mini: rkMiniBars(week.min || [], { count: PACING_TREND_DAYS, threshold: block.seuil }),
    }),
    pacingHeartKpi({
      kind: 'fc',
      chart: pacingMiniStat('fc', { fc: week.max || [], fc_ref: block.plafond }),
      name: 'Au plus haut',
      value: plot.peak.bpm + ' bpm',
      subLabel: 'à ' + rkClock(plot.peak.minutes),
      mini: rkMiniSparkline(week.max || []),
    }),
  ];
  if (zoneTime.total)
    entries.push(
      pacingHeartKpi({
        kind: 'fc',
        chart: pacingMiniStat('zones', {
          zones: zoneTime.minutes,
          sous: zones.filter((lowerBpm, i) => i && lowerBpm <= block.plafond + 1).length,
        }),
        name: 'Temps par zone',
        value: rkMinutes(zoneTime.total),
        subLabel: 'au-dessus de ' + (zones[0] - 1) + ' bpm',
        mini: rkMiniBars(zoneTime.minutes, { count: PACING_HEART_ZONE_COUNT }),
      })
    );
  const shown = entries.filter(Boolean);
  if (!shown.length) return null;
  return pacingKpiBanner(
    shown.map((entry) => entry.cell),
    shown.map((entry) => entry.visual)
  );
}
function renderPacingJournalBlock(block) {
  const card = el('div', 'carte rk-pc rk-pc-courbe');
  pacingHeader(card, block);
  const points = pacingHeartPoints(block);
  if (points.length < 2) {
    card.appendChild(el('p', 'note', 'Pas encore de relevé.'));
    return card;
  }
  const plot = pacingHeartPlot(block, points);
  const tooltip = attachTooltip(card);
  const id =
    'rkpc' + Math.random().toString(PACING_CLIP_ID_RADIX).slice(2, PACING_CLIP_ID_END_INDEX);
  const hours = pacingHeartHours(plot);
  const body = el('div', 'rk-pc-cote');
  const cell = el('div', 'rk-pc-bb rk-pc-fc');
  cell.appendChild(pacingHeartTitle(block, plot.last));
  cell.appendChild(pacingHeartZone(block, points, { plot, id, hours, tooltip }));
  const bandsEl = pacingHeartBands(block, plot);
  if (bandsEl.children.length) cell.appendChild(bandsEl);
  cell.appendChild(pacingHeartHourLabels(plot, hours));
  body.appendChild(cell);
  body.style.gridTemplateColumns = 'minmax(0,1fr)';
  card.appendChild(body);
  const banner = pacingHeartBanner(block, plot, points);
  if (banner) card.appendChild(banner);
  return card;
}
let pacingJournalData = null;
function openPacingJournalModal(block) {
  const journal = pacingJournalBody(block);
  rkOpenSheetModal({
    title: 'Ton journal',
    subtitle: 'Pacing',
    footer: journal.saveButton,
    fill: (sheetArea) => {
      sheetArea.appendChild(journal.body);
    },
  });
}
function scrollToPacingJournal() {
  const pacingIndex = briefs[dayIndex].themes.findIndex((theme) => theme.id === 'pacing');
  if (pacingIndex < 0) return;
  if (pacingIndex !== themeIndex || !pacingJournalData) goToTheme(pacingIndex);
  if (pacingJournalData) openPacingJournalModal(pacingJournalData);
}
function pacingAccessRow({ icon, tint, title, subLabel, onOpen }) {
  const item = rkListRow({ picture: icon, title, subtitle: subLabel });
  item.dataset.sujet = icon;
  item.style.setProperty('--rk-sujet', 'var(--' + tint + ')');
  return rkMakeFocusableAction(item, onOpen);
}
function renderPacingAccessBlock(block) {
  const card = el('div', 'carte rk-pc rk-pc-acces');
  const journal = block.journal;
  const list = el('ul', 'rk-liste');
  const todayEntry = (journal.valeurs || {})[journal.date];
  const hasUpdate = !!(todayEntry && todayEntry.maj);
  pacingJournalData = journal;
  const loadBlock = Object.assign({}, block, { titre: block.titre_charge || 'Charge, 4 semaines' });
  const journalRow = pacingAccessRow({
    icon: 'notes',
    tint: 'd-symptomes',
    title: 'Ton journal',
    subLabel: hasUpdate ? 'rempli aujourd’hui' : 'pas encore rempli aujourd’hui',
    onOpen: () => {
      openPacingJournalModal(journal);
    },
  });
  if (!hasUpdate) {
    journalRow.dataset.ton = 'alerte';
    rkStatusDot(journalRow);
  }
  list.appendChild(journalRow);
  list.appendChild(
    pacingAccessRow({
      icon: 'rk-jauge',
      tint: 'd-charge',
      title: 'Charge, 4 semaines',
      subLabel: 'minutes au-dessus du seuil, jour par jour',
      onOpen: () => {
        rkOpenSheetModal({
          title: loadBlock.titre,
          subtitle: 'Pacing',
          fill: (sheetArea) => {
            sheetArea.appendChild(pacingTimelineBody(loadBlock));
          },
        });
      },
    })
  );
  card.appendChild(list);
  return card;
}
const PACING_TIMELINE_LEVEL_LABELS = ['aucun', 'léger', 'marqué', 'fort'];
const PACING_WEEKDAY_INITIALS = ['D', 'L', 'M', 'M', 'J', 'V', 'S'];
const PACING_DEFAULT_SCREEN_THRESHOLD_HOURS = 7;
const PACING_DEFAULT_WINDOW_DAYS = 2;
const PACING_TIMELINE_HEAVY_MIN_BAR_PERCENT = 6;
const PACING_TIMELINE_LIGHT_MIN_BAR_PERCENT = 2;
function pacingTimelineMaxSymptom(ctx, day) {
  let strongest = null;
  ctx.symptoms.forEach(([key]) => {
    const level = day.journal ? day.journal[key] : null;
    if (level != null) strongest = Math.max(strongest || 0, level);
  });
  return strongest;
}
function pacingTimelineSymptomList(ctx, day) {
  const list = [];
  ctx.symptoms.forEach(([key, label]) => {
    const level = day.journal ? day.journal[key] : null;
    if (level > 0) list.push(label.toLowerCase() + ' : ' + PACING_TIMELINE_LEVEL_LABELS[level]);
  });
  return list;
}
function pacingTimelineSummary(ctx, day) {
  const entry = day.journal || {};
  return [
    rkShortDate(day.date) +
      ' : ' +
      (day.min_plafond == null
        ? 'pas de relevé'
        : day.min_plafond + ' min au-dessus de ' + ctx.block.plafond + ' bpm') +
      (day.lourd
        ? day.cause === 'écran'
          ? ', journée chargée par l’écran'
          : ', journée chargée'
        : ''),
    entry.ecran_h != null ? rkMinutes(entry.ecran_h * PACING_MINUTES_PER_HOUR) + ' d’écran' : '',
    day.risque ? 'fenêtre post-effort' : '',
    entry.mpe ? 'malaise' : '',
    pacingTimelineSymptomList(ctx, day).join(', '),
  ]
    .filter(Boolean)
    .join(' · ');
}
function pacingLevelBars(level) {
  const bars = el('span', 'rk-pc-niv');
  bars.dataset.n = level;
  bars.appendChild(el('i'));
  bars.appendChild(el('i'));
  bars.appendChild(el('i'));
  return bars;
}
function pacingWindowText(windowDays) {
  return (
    'les ' +
    windowDays +
    ' jours qui suivent une journée chargée ou un malaise, jusqu’au réveil du suivant'
  );
}
function pacingStripAddLabel(labelsEl, { cls, text, help }) {
  const label = el('span', 'pf-r ' + cls, text);
  if (help) label.title = help;
  labelsEl.appendChild(label);
}
function pacingStripSymptomCells(ctx, button, day) {
  const entry = day.journal || {};
  const malaiseEl = el('span', 'pf-r pf-mpe');
  const strongestEl = el('span', 'pf-r pf-symp');
  const strongest = pacingTimelineMaxSymptom(ctx, day);
  if (entry.mpe) malaiseEl.appendChild(el('i', 'oui'));
  else if ('mpe' in entry) malaiseEl.appendChild(el('i', 'non'));
  button.appendChild(malaiseEl);
  if (strongest != null) strongestEl.appendChild(pacingLevelBars(strongest));
  button.appendChild(strongestEl);
  ctx.symptoms.forEach(([key]) => {
    const cell = el('span', 'pf-r pf-symp pf-det');
    if (entry[key] != null) cell.appendChild(pacingLevelBars(entry[key]));
    button.appendChild(cell);
  });
}
function pacingStripLoadCells(ctx, button, { day, k }) {
  const entry = day.journal || {};
  const minutes = day.min_plafond;
  const chargeEl = el('span', 'pf-r pf-charge');
  const windowEl = el('span', 'pf-r pf-fen');
  if (day.lourd || minutes) {
    const barEl = el('i', day.lourd ? 'lourd' : '');
    const minPercent = day.lourd
      ? PACING_TIMELINE_HEAVY_MIN_BAR_PERCENT
      : PACING_TIMELINE_LIGHT_MIN_BAR_PERCENT;
    barEl.style.height =
      Math.max(minPercent, Math.round(((minutes || 0) / ctx.maxMinutes) * PACING_PERCENT)) + '%';
    if (day.lourd)
      barEl.appendChild(
        el(
          'b',
          null,
          day.cause === 'écran'
            ? rkMinutes(entry.ecran_h * PACING_MINUTES_PER_HOUR)
            : String(minutes)
        )
      );
    chargeEl.appendChild(barEl);
  }
  button.appendChild(chargeEl);
  if (day.risque) {
    const dotEl = el('i');
    if (!(ctx.days[k - 1] && ctx.days[k - 1].risque)) dotEl.classList.add('r0');
    if (!(ctx.days[k + 1] && ctx.days[k + 1].risque)) dotEl.classList.add('r1');
    windowEl.appendChild(dotEl);
  }
  button.appendChild(windowEl);
}
function pacingStripDay(ctx, { day, k, symptomMode, onClick }) {
  const dateObj = new Date(day.date + 'T12:00:00');
  const isMonday = dateObj.getDay() === 1;
  const button = el(
    'button',
    'ag-j pf-j' + (k === ctx.count - 1 ? ' auj' : '') + (isMonday ? ' lundi' : '')
  );
  const dateEl = el('span', 'pf-r pf-date');
  const summary = pacingTimelineSummary(ctx, day);
  button.type = 'button';
  button.dataset.k = k;
  button.dataset.date = day.date;
  button.title = summary;
  button.setAttribute('aria-label', summary);
  button.onclick = () => {
    onClick(k);
  };
  if (symptomMode) pacingStripSymptomCells(ctx, button, day);
  else pacingStripLoadCells(ctx, button, { day, k });
  button.appendChild(el('span', 'pf-r pf-lj', PACING_WEEKDAY_INITIALS[dateObj.getDay()]));
  dateEl.appendChild(el('span', 'ag-num', String(dateObj.getDate())));
  button.appendChild(dateEl);
  return button;
}
function pacingTimelineStrip(ctx, symptomMode, onClick) {
  const grid = el('div', 'pf-grille' + (symptomMode ? ' pf-sy-grille ouvert' : ''));
  const labelsEl = el('div', 'pf-libs');
  const cols = el('div', 'pf-cols');
  if (symptomMode) {
    pacingStripAddLabel(labelsEl, {
      cls: 'pf-mpe',
      text: 'Malaise',
      help: 'Malaise post-effort noté au journal',
    });
    const strongestHelp = 'Le plus fort du jour, noté au journal';
    pacingStripAddLabel(labelsEl, { cls: 'pf-symp', text: 'Symptômes', help: strongestHelp });
    ctx.symptoms.forEach(([, label]) => {
      pacingStripAddLabel(labelsEl, {
        cls: 'pf-symp pf-det',
        text: label.split(' ')[0],
        help: label,
      });
    });
  } else {
    grid.style.setProperty('--k', ctx.block.seuil / ctx.maxMinutes);
    pacingStripAddLabel(labelsEl, {
      cls: 'pf-charge',
      text: 'Charge',
      help: 'Minutes au-dessus de ' + ctx.block.plafond + ' bpm',
    });
    pacingStripAddLabel(labelsEl, {
      cls: 'pf-fen',
      text: 'Post-effort',
      help: 'Fenêtre post-effort : ' + ctx.windowText,
    });
  }
  pacingStripAddLabel(labelsEl, { cls: 'pf-lj', text: '' });
  pacingStripAddLabel(labelsEl, { cls: 'pf-date', text: '' });
  ctx.days.forEach((day, k) => {
    cols.appendChild(pacingStripDay(ctx, { day, k, symptomMode, onClick }));
    if (new Date(day.date + 'T12:00:00').getDay() === 1 && k) {
      const separator = el('span', 'pf-sem');
      separator.style.left = (k / ctx.count) * PACING_PERCENT + '%';
      cols.appendChild(separator);
    }
  });
  grid.appendChild(labelsEl);
  grid.appendChild(cols);
  return grid;
}
function pacingTimelineMarkCell(ctx, grid, selected) {
  const today = ctx.count - 1;
  grid.querySelectorAll('.pf-j').forEach((button) => {
    const index = +button.dataset.k;
    const isSelected = index === selected;
    button.classList.toggle('choisi', isSelected);
    button.setAttribute('aria-pressed', isSelected ? 'true' : 'false');
    button.classList.toggle(
      'pf-pres',
      index !== today && (Math.abs(index - today) === 1 || Math.abs(index - selected) === 1)
    );
  });
}
function pacingTimelineValue(value, unit) {
  const valueEl = el('span', 'ag-lh');
  valueEl.appendChild(el('b', null, value));
  if (unit) valueEl.appendChild(el('small', null, unit));
  return valueEl;
}
function pacingTimelineRow({ icon, tint, title, subLabel, value, tone }) {
  return rkListRow({
    picture: icon,
    title,
    subtitle: subLabel,
    trailing: value,
    subject: icon,
    tint,
    tone,
  });
}
function pacingDayTitle(day) {
  const [datePart, relativePart] = rkShortDate(day.date, 'date+rel').split(' · ');
  const titleEl = el('div', 'pf-jt');
  titleEl.appendChild(el('b', null, datePart));
  if (relativePart) titleEl.appendChild(el('span', null, ' · ' + relativePart));
  return titleEl;
}
function pacingTimelineChargeRow(ctx, day) {
  const minutes = day.min_plafond;
  const today = ctx.selected === ctx.count - 1;
  const isHeavy = day.lourd && day.cause !== 'écran';
  return pacingTimelineRow({
    icon: 'rk-jauge',
    tint: 'd-charge',
    title: 'Charge',
    subLabel:
      minutes == null
        ? today
          ? 'pas encore de relevé de la montre'
          : 'pas de relevé de la montre'
        : 'au-dessus de ' + ctx.block.plafond + ' bpm' + (isHeavy ? ' · journée chargée' : ''),
    value: minutes == null ? null : pacingTimelineValue(rkMinutes(minutes)),
    tone: minutes == null || (day.lourd && !isHeavy) ? null : isHeavy ? 'alerte' : 'bon',
  });
}
function pacingTimelineWindowRow(ctx, day) {
  let sourceIndex = -1;
  for (let i = ctx.selected - 1; i >= Math.max(0, ctx.selected - ctx.windowDays); i--)
    if (day.fenetre_depuis ? ctx.days[i].date === day.fenetre_depuis : ctx.days[i].lourd) {
      sourceIndex = i;
      break;
    }
  const hasMalaise = sourceIndex >= 0 && (ctx.days[sourceIndex].journal || {}).mpe;
  const heavySelected = sourceIndex >= 0 && ctx.days[sourceIndex].lourd;
  return pacingTimelineRow({
    icon: 'rk-horloge',
    tint: 'rk-bleu',
    title: 'Fenêtre post-effort',
    subLabel:
      sourceIndex < 0
        ? ctx.windowText
        : (hasMalaise && !heavySelected
            ? 'après le malaise noté le '
            : hasMalaise
              ? 'après la journée chargée et le malaise du '
              : 'après la journée chargée du ') + rkShortDate(ctx.days[sourceIndex].date),
    value:
      sourceIndex < 0
        ? null
        : pacingTimelineValue(
            'J+' + (ctx.selected - sourceIndex),
            'sur ' + ctx.windowDays + ' jours'
          ),
    tone: 'alerte',
  });
}
function pacingTimelineVitalRows(ctx, day, list) {
  const entry = day.journal || {};
  if (entry.ecran_h != null)
    list.appendChild(
      pacingTimelineRow({
        icon: 'mac',
        tint: 'rk-bleu',
        title: 'Écran',
        subLabel:
          (entry.ecran_h >= ctx.screenThreshold ? 'journée chargée dès ' : 'chargée dès ') +
          rkMinutes(ctx.screenThreshold * PACING_MINUTES_PER_HOUR),
        value: pacingTimelineValue(rkMinutes(entry.ecran_h * PACING_MINUTES_PER_HOUR)),
        tone: entry.ecran_h >= ctx.screenThreshold ? 'alerte' : null,
      })
    );
  if (day.pas != null)
    list.appendChild(
      pacingTimelineRow({
        icon: 'rk-pas',
        tint: 'd-pas',
        title: 'Pas',
        subLabel: null,
        value: pacingTimelineValue(formatNumber(day.pas)),
      })
    );
  if (day.fc_repos != null)
    list.appendChild(
      pacingTimelineRow({
        icon: 'rk-coeur',
        tint: 'd-coeur',
        title: 'Cœur au repos',
        subLabel: day.vfc ? 'VFC de la nuit ' + day.vfc + ' ms' : null,
        value: pacingTimelineValue(day.fc_repos + ' bpm'),
      })
    );
  else if (day.vfc)
    list.appendChild(
      pacingTimelineRow({
        icon: 'activite',
        tint: 'd-vfc',
        title: 'VFC de la nuit',
        subLabel: null,
        value: pacingTimelineValue(day.vfc + ' ms'),
      })
    );
}
function pacingTimelineRenderDay(ctx) {
  const day = ctx.days[ctx.selected];
  const list = el('ul', 'rk-liste');
  ctx.dayEl.textContent = '';
  ctx.dayEl.appendChild(pacingDayTitle(day));
  list.appendChild(pacingTimelineChargeRow(ctx, day));
  if (day.risque) list.appendChild(pacingTimelineWindowRow(ctx, day));
  pacingTimelineVitalRows(ctx, day, list);
  ctx.dayEl.appendChild(list);
}
function pacingSymptomRows(ctx, { day, k, dismiss }) {
  const entry = day.journal || {};
  const list = el('ul', 'rk-liste');
  const isToday = k === ctx.count - 1;
  if ('mpe' in entry)
    list.appendChild(
      pacingTimelineRow({
        icon: 'rk-eclair',
        tint: 'rk-bleu',
        title: 'Malaise post-effort',
        subLabel: null,
        value: pacingTimelineValue(entry.mpe ? 'noté' : 'aucun'),
        tone: entry.mpe ? 'mauvais' : 'bon',
      })
    );
  ctx.symptoms.forEach(([key, label]) => {
    const level = entry[key];
    if (level != null)
      list.appendChild(
        pacingTimelineRow({
          icon: 'rk-oeil',
          tint: 'd-symptomes',
          title: label,
          subLabel: null,
          value: pacingTimelineValue(PACING_TIMELINE_LEVEL_LABELS[level]),
          tone: level >= 2 ? 'alerte' : null,
        })
      );
  });
  if (!list.children.length)
    list.appendChild(
      pacingTimelineRow({
        icon: 'notes',
        tint: 'd-symptomes',
        title: 'Journal',
        subLabel: isToday ? null : 'pas rempli ce jour-là',
        value: isToday
          ? rkButton('Remplir le journal', {
              primary: true,
              onClick: () => {
                dismiss();
                scrollToPacingJournal();
              },
            })
          : null,
      })
    );
  return list;
}
function pacingSymptomShowDay(ctx, sheet, { k, dismiss }) {
  const day = ctx.days[k];
  const entry = day.journal || {};
  pacingTimelineMarkCell(ctx, sheet.strip, k);
  sheet.focusDay.textContent = '';
  sheet.focusDay.appendChild(pacingDayTitle(day));
  if (entry.note) sheet.focusDay.appendChild(el('p', 'pf-note', '« ' + entry.note + ' »'));
  sheet.focusDay.appendChild(pacingSymptomRows(ctx, { day, k, dismiss }));
}
function pacingTimelineOpenSymptomSheet(ctx) {
  rkOpenSheetModal({
    title: 'Malaise et symptômes',
    subtitle: ctx.block.titre,
    fill: (sheetArea, dismiss) => {
      const gridWrap = el('div', 'pf-g');
      const sheet = { focusDay: el('section', 'pf-jour pf-fj'), strip: null };
      const show = (k) => pacingSymptomShowDay(ctx, sheet, { k, dismiss });
      sheet.strip = pacingTimelineStrip(ctx, true, show);
      gridWrap.appendChild(sheet.strip);
      sheetArea.appendChild(gridWrap);
      sheetArea.appendChild(sheet.focusDay);
      show(ctx.selected);
    },
  });
}
function pacingTimelineFooter(ctx) {
  const footer = el('div', 'rk-pf-pied');
  const legend = el('div', 'rk-pc-leg');
  const item = el('span', 'lourd');
  item.appendChild(el('i'));
  item.appendChild(document.createTextNode('Journée chargée, ' + ctx.block.seuil + ' min ou plus'));
  legend.appendChild(item);
  footer.appendChild(legend);
  return footer;
}
function pacingTimelineSymptomEntry(ctx) {
  const daysWithJournal = ctx.days.filter(
    (day) => day.journal && Object.keys(day.journal).length
  ).length;
  const lastMalaise = ctx.days.filter((day) => (day.journal || {}).mpe).pop();
  const entriesEl = el('ul', 'rk-liste pf-entree');
  entriesEl.appendChild(
    rkMakeFocusableAction(
      pacingTimelineRow({
        icon: 'rk-oeil',
        tint: 'd-symptomes',
        title: 'Malaise et symptômes',
        subLabel:
          (daysWithJournal
            ? 'journal rempli ' +
              daysWithJournal +
              ' jour' +
              (daysWithJournal > 1 ? 's' : '') +
              ' sur ' +
              ctx.count
            : 'journal pas rempli ces ' + ctx.count + ' jours') +
          (lastMalaise ? ' · dernier malaise ' + rkShortDate(lastMalaise.date) : ''),
      }),
      () => pacingTimelineOpenSymptomSheet(ctx)
    )
  );
  return entriesEl;
}
function pacingTimelineBody(block) {
  const container = el('div', 'rk-pc rk-pc-frise');
  const days = block.jours || [];
  const count = days.length;
  const windowDays = block.fenetre_jours || PACING_DEFAULT_WINDOW_DAYS;
  const ctx = {
    block,
    days,
    count,
    symptoms: block.symptomes || [],
    screenThreshold: block.seuil_ecran || PACING_DEFAULT_SCREEN_THRESHOLD_HOURS,
    maxMinutes: Math.max(
      block.seuil * 2,
      Math.max.apply(
        null,
        days.map((day) => day.min_plafond || 0)
      )
    ),
    windowDays,
    windowText: pacingWindowText(windowDays),
    selected: count - 1,
    grid: null,
    dayEl: el('section', 'ag-jour pf-jour'),
  };
  const body = el('div', 'pf-corps');
  const leftEl = el('div', 'pf-g');
  const choose = (k) => {
    ctx.selected = k;
    pacingTimelineMarkCell(ctx, ctx.grid, k);
    pacingTimelineRenderDay(ctx);
  };
  ctx.grid = pacingTimelineStrip(ctx, false, choose);
  leftEl.appendChild(ctx.grid);
  leftEl.appendChild(pacingTimelineFooter(ctx));
  if (ctx.symptoms.length) leftEl.appendChild(pacingTimelineSymptomEntry(ctx));
  body.appendChild(leftEl);
  body.appendChild(ctx.dayEl);
  container.appendChild(body);
  choose(ctx.selected);
  return container;
}
