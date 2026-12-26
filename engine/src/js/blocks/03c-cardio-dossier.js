const CARDIO_STATE = {
  vert: 'récupéré',
  ambre: 'récupération incomplète',
  rouge: 'pas récupéré',
};
const CARDIO_NO_ESTIMATE_REASONS = {
  rapide: 'séance rapide ou fractionnée : pas de mesure à allure facile',
  'sans cœur': 'sans la montre, pas de cœur : elle compte quand même comme charge',
  lente: 'trop lente pour la ramener à 6:30',
};
const CARDIO_CURVE_WIDTH_MIN_PX = 240;
const CARDIO_CURVE_WIDTH_DEFAULT_PX = 560;
const CARDIO_CURVE_MARGIN_TOP_PX = 22;
const CARDIO_CURVE_MARGIN_LEFT_MIN_PX = 30;
const CARDIO_CURVE_GAP_DAYS = 14;
const CARDIO_MS_PER_DAY = 864e5;
const CARDIO_CURVE_LAST_DOT_PX = 6.5;
const CARDIO_CURVE_DOT_PX = 5;
const CARDIO_CURVE_NARROW_BELOW_PX = 480;
const CARDIO_CURVE_MEDIUM_BELOW_PX = 640;
const CARDIO_CURVE_HEIGHT_NARROW_PX = 210;
const CARDIO_CURVE_HEIGHT_MEDIUM_PX = 250;
const CARDIO_CURVE_HEIGHT_WIDE_PX = 280;
const CARDIO_CURVE_REST_LABEL_GAP_PX = 10;
const CARDIO_CURVE_BASE_LABEL_GAP_PX = 12;
const CARDIO_CURVE_MARGIN_BOTTOM_WITH_REST_PX = 42;
const CARDIO_CURVE_MARGIN_BOTTOM_PX = 24;
const CARDIO_CURVE_SCALE_PADDING_BPM = 5;
const CARDIO_CURVE_SCALE_STEP_BPM = 10;
const CARDIO_CURVE_SCALE_WIDE_STEP_BPM = 20;
const CARDIO_CURVE_GRID_MIN_GAP_PX = 24;
const CARDIO_CURVE_AXIS_LABEL_GAP_PX = 6;
const CARDIO_CURVE_LABEL_BASELINE_PX = 4;
const CARDIO_CURVE_VALUE_MIN_Y_PX = 11;
const CARDIO_CURVE_VALUE_RISE_PX = 11;
const CARDIO_CURVE_VALUE_MIN_GAP_PX = 6;
const CARDIO_CURVE_VALUE_MIN_ROW_GAP_PX = 15;
const CARDIO_CURVE_DATE_MIN_GAP_PX = 8;
const CARDIO_CURVE_DATE_BOTTOM_GAP_PX = 6;
const CARDIO_CURVE_REST_LANE_OFFSET_PX = 8;
const CARDIO_CURVE_REST_LABEL_BASELINE_PX = 8;
const CARDIO_CURVE_REST_MARK_WIDTH_PX = 4;
const CARDIO_CURVE_REST_MARK_HEIGHT_PX = 9;
const CARDIO_CURVE_ZONE_SIDE_OVERSHOOT_PX = 6;
const CARDIO_CURVE_ZONE_TOP_OVERSHOOT_PX = 14;
function cardioTooltip(run) {
  return (
    rkShortDate(run.date) +
    ' · ' +
    rkMmss(run.allure_s) +
    '/km · cœur ' +
    run.fc +
    ' · ' +
    run.estime +
    ' à 6:30' +
    (run.methode === 'moyenne' ? '\nmoyenne de la sortie, moins précis' : '')
  );
}
function cardioPeriodLabel(days) {
  if (!days.length) return '';
  if (days.length === 1) return rkShortDate(days[0], 'date');
  const [, firstDay, firstMonth] = rkShortDate(days[0], 'date').split(/\s/);
  const last = rkShortDate(days[days.length - 1], 'date').split(/\s/);
  const [, , lastMonth] = last;
  return (
    (firstMonth === lastMonth ? firstDay : firstDay + ' ' + firstMonth) +
    ' – ' +
    last.slice(1).join(' ')
  );
}
function cardioSvgText(chart, { x, y, text, anchor, cls }) {
  const node = svg('text', { x: x.toFixed(1), y: y.toFixed(1), class: cls || '' });
  if (anchor) node.setAttribute('text-anchor', anchor);
  node.textContent = text;
  chart.appendChild(node);
  return node;
}
function cardioZone(chart, { x, width, height, text, tooltip }) {
  const zone = svg('rect', {
    x: x.toFixed(1),
    y: 0,
    width: Math.max(1, width).toFixed(1),
    height: height,
    class: 'zone',
  });
  zone.addEventListener('mousemove', (mouseEvent) => {
    tooltip.show(mouseEvent, text);
  });
  zone.addEventListener('mouseleave', tooltip.hide);
  chart.appendChild(zone);
}
function cardioCurveFrame(easyHeart, width, viewHeight) {
  const frameWidth = Math.max(
    CARDIO_CURVE_WIDTH_MIN_PX,
    Math.round(width || CARDIO_CURVE_WIDTH_DEFAULT_PX)
  );
  const recovery = easyHeart.recup || [];
  const frameHeight = Math.round(
    viewHeight ||
      (frameWidth < CARDIO_CURVE_NARROW_BELOW_PX
        ? CARDIO_CURVE_HEIGHT_NARROW_PX
        : frameWidth < CARDIO_CURVE_MEDIUM_BELOW_PX
          ? CARDIO_CURVE_HEIGHT_MEDIUM_PX
          : CARDIO_CURVE_HEIGHT_WIDE_PX)
  );
  const points = (easyHeart.sorties || []).filter((runEntry) => runEntry.estime);
  const baseLabel = 'base ' + easyHeart.base;
  const marginLeft = recovery.length
    ? Math.max(
        CARDIO_CURVE_MARGIN_LEFT_MIN_PX,
        Math.round(rkTextWidth('repos')) + CARDIO_CURVE_REST_LABEL_GAP_PX
      )
    : CARDIO_CURVE_MARGIN_LEFT_MIN_PX;
  const marginRight = Math.round(rkTextWidth(baseLabel)) + CARDIO_CURVE_BASE_LABEL_GAP_PX;
  const marginTop = CARDIO_CURVE_MARGIN_TOP_PX;
  const marginBottom = recovery.length
    ? CARDIO_CURVE_MARGIN_BOTTOM_WITH_REST_PX
    : CARDIO_CURVE_MARGIN_BOTTOM_PX;
  const allValues = points.map((runEntry) => runEntry.estime).concat([easyHeart.base]);
  return {
    width: frameWidth,
    height: frameHeight,
    recovery,
    points,
    baseLabel,
    base: easyHeart.base,
    marginLeft,
    marginRight,
    marginTop,
    plotWidth: frameWidth - marginLeft - marginRight,
    plotHeight: frameHeight - marginTop - marginBottom,
    startTime: Date.parse(easyHeart.debut + 'T12:00:00'),
    endTime: Date.parse(easyHeart.fin + 'T12:00:00'),
    scaleBottom:
      Math.floor(
        (Math.min.apply(null, allValues) - CARDIO_CURVE_SCALE_PADDING_BPM) /
          CARDIO_CURVE_SCALE_STEP_BPM
      ) * CARDIO_CURVE_SCALE_STEP_BPM,
    scaleTop:
      Math.ceil(
        (Math.max.apply(null, allValues) + CARDIO_CURVE_SCALE_PADDING_BPM) /
          CARDIO_CURVE_SCALE_STEP_BPM
      ) * CARDIO_CURVE_SCALE_STEP_BPM,
  };
}
function cardioCurveX(frame, isoDay) {
  return (
    frame.marginLeft +
    ((Date.parse(isoDay + 'T12:00:00') - frame.startTime) /
      (frame.endTime - frame.startTime || 1)) *
      frame.plotWidth
  );
}
function cardioCurveY(frame, value) {
  return (
    frame.marginTop +
    frame.plotHeight -
    ((value - frame.scaleBottom) / (frame.scaleTop - frame.scaleBottom || 1)) * frame.plotHeight
  );
}
function cardioCurveGrid(chart, frame) {
  const { marginLeft, marginRight, width, plotHeight, scaleBottom, scaleTop } = frame;
  const stepY =
    plotHeight / ((scaleTop - scaleBottom) / CARDIO_CURVE_SCALE_STEP_BPM) >=
    CARDIO_CURVE_GRID_MIN_GAP_PX
      ? CARDIO_CURVE_SCALE_STEP_BPM
      : CARDIO_CURVE_SCALE_WIDE_STEP_BPM;
  for (let gridValue = scaleBottom; gridValue <= scaleTop; gridValue += stepY) {
    const y = cardioCurveY(frame, gridValue);
    chart.appendChild(
      svg('line', {
        x1: marginLeft,
        x2: width - marginRight,
        y1: y.toFixed(1),
        y2: y.toFixed(1),
        class: 'grille',
      })
    );
    cardioSvgText(chart, {
      x: marginLeft - CARDIO_CURVE_AXIS_LABEL_GAP_PX,
      y: y + CARDIO_CURVE_LABEL_BASELINE_PX,
      text: String(gridValue),
      anchor: 'end',
    });
  }
  const baseY = cardioCurveY(frame, frame.base);
  chart.appendChild(
    svg('line', {
      x1: marginLeft,
      x2: width - marginRight,
      y1: baseY.toFixed(1),
      y2: baseY.toFixed(1),
      class: 'base',
    })
  );
  cardioSvgText(chart, {
    x: width - 2,
    y: baseY + CARDIO_CURVE_LABEL_BASELINE_PX,
    text: frame.baseLabel,
    anchor: 'end',
    cls: 'base-l',
  });
}
function cardioCurveLines(chart, frame) {
  const { points } = frame;
  points.forEach((run, i) => {
    if (!i) return;
    const previous = points[i - 1];
    const hasGap =
      Date.parse(run.date) - Date.parse(previous.date) > CARDIO_CURVE_GAP_DAYS * CARDIO_MS_PER_DAY;
    chart.appendChild(
      svg('path', {
        d:
          'M' +
          cardioCurveX(frame, previous.date).toFixed(1) +
          ' ' +
          cardioCurveY(frame, previous.estime).toFixed(1) +
          ' L' +
          cardioCurveX(frame, run.date).toFixed(1) +
          ' ' +
          cardioCurveY(frame, run.estime).toFixed(1),
        class: 'courbe' + (hasGap ? ' saut' : ''),
      })
    );
  });
  points.forEach((run, i) => {
    chart.appendChild(
      svg('circle', {
        cx: cardioCurveX(frame, run.date).toFixed(1),
        cy: cardioCurveY(frame, run.estime).toFixed(1),
        r: i === points.length - 1 ? CARDIO_CURVE_LAST_DOT_PX : CARDIO_CURVE_DOT_PX,
        class: 'pt' + (run.methode === 'moyenne' ? ' creux' : ''),
        'data-etat': run.etat || '',
      })
    );
  });
}
function cardioCurveValues(chart, frame) {
  const { points, marginLeft, marginRight, width } = frame;
  let taken = null;
  for (let k = points.length - 1; k >= 0; k--) {
    const run = points[k];
    const labelWidth = rkTextWidth(String(run.estime));
    const pointX = Math.max(
      marginLeft + labelWidth / 2,
      Math.min(width - marginRight - labelWidth / 2, cardioCurveX(frame, run.date))
    );
    const pointY = Math.max(
      CARDIO_CURVE_VALUE_MIN_Y_PX,
      cardioCurveY(frame, run.estime) - CARDIO_CURVE_VALUE_RISE_PX
    );
    if (
      taken &&
      Math.abs(taken.x - pointX) < (taken.width + labelWidth) / 2 + CARDIO_CURVE_VALUE_MIN_GAP_PX &&
      Math.abs(taken.y - pointY) < CARDIO_CURVE_VALUE_MIN_ROW_GAP_PX
    )
      continue;
    const hasFallen = k > 0 && points[k - 1].estime > run.estime && k === points.length - 1;
    cardioSvgText(chart, {
      x: pointX + (hasFallen ? CARDIO_CURVE_LAST_DOT_PX : 0),
      y: pointY,
      text: String(run.estime),
      anchor: hasFallen ? 'start' : 'middle',
      cls: 'val',
    });
    taken = { x: pointX, y: pointY, width: labelWidth };
  }
}
function cardioCurveAxis(chart, frame) {
  const { points, marginRight, width, height } = frame;
  let end = Infinity;
  for (let j = points.length - 1; j >= 0; j--) {
    const label = rkShortDate(points[j].date, 'axe');
    const textWidth = rkTextWidth(label);
    const labelX = Math.max(
      textWidth / 2 + 2,
      Math.min(width - marginRight - textWidth / 2, cardioCurveX(frame, points[j].date))
    );
    if (labelX + textWidth / 2 > end - CARDIO_CURVE_DATE_MIN_GAP_PX) continue;
    cardioSvgText(chart, {
      x: labelX,
      y: height - CARDIO_CURVE_DATE_BOTTOM_GAP_PX,
      text: label,
      anchor: 'middle',
    });
    end = labelX - textWidth / 2;
  }
}
function cardioCurveRecovery(chart, frame) {
  const labelY = frame.marginTop + frame.plotHeight + CARDIO_CURVE_REST_LANE_OFFSET_PX;
  cardioSvgText(chart, {
    x: frame.marginLeft - CARDIO_CURVE_AXIS_LABEL_GAP_PX,
    y: labelY + CARDIO_CURVE_REST_LABEL_BASELINE_PX,
    text: 'repos',
    anchor: 'end',
    cls: 'rec-l',
  });
  frame.recovery.forEach((day) => {
    const mark = svg('rect', {
      x: (cardioCurveX(frame, day) - 2).toFixed(1),
      y: labelY,
      width: CARDIO_CURVE_REST_MARK_WIDTH_PX,
      height: CARDIO_CURVE_REST_MARK_HEIGHT_PX,
      rx: 2,
      class: 'rec',
    });
    const title = svg('title', {});
    title.textContent = rkShortDate(day) + ' : jour de récupération';
    mark.appendChild(title);
    chart.appendChild(mark);
  });
}
function cardioCurveZones(chart, frame, tooltip) {
  const { points, marginLeft, marginRight, marginTop, plotHeight, width } = frame;
  points.forEach((run, i) => {
    const originX = i
      ? (cardioCurveX(frame, points[i - 1].date) + cardioCurveX(frame, run.date)) / 2
      : marginLeft - CARDIO_CURVE_ZONE_SIDE_OVERSHOOT_PX;
    const endX =
      i < points.length - 1
        ? (cardioCurveX(frame, run.date) + cardioCurveX(frame, points[i + 1].date)) / 2
        : width - marginRight + CARDIO_CURVE_ZONE_SIDE_OVERSHOOT_PX;
    rkMonthHitZone(chart, {
      x: originX,
      y: marginTop - CARDIO_CURVE_ZONE_TOP_OVERSHOOT_PX,
      width: Math.max(endX - originX, 1),
      height: plotHeight + 2 * CARDIO_CURVE_ZONE_TOP_OVERSHOOT_PX,
      text: cardioTooltip(run),
      tooltip,
    });
  });
}
function cardioRenderCurve({ block, width, height, tooltip }) {
  const frame = cardioCurveFrame(block, width, height);
  const chart = svg('svg', {
    viewBox: '0 0 ' + frame.width + ' ' + frame.height,
    width: frame.width,
    height: frame.height,
    class: 'cf-svg',
    role: 'img',
    'aria-label': 'Ton cœur ramené à 6:30/km, sortie par sortie, base ' + block.base,
  });
  cardioCurveGrid(chart, frame);
  cardioCurveLines(chart, frame);
  cardioCurveValues(chart, frame);
  cardioCurveAxis(chart, frame);
  if (frame.recovery.length) cardioCurveRecovery(chart, frame);
  if (tooltip) cardioCurveZones(chart, frame, tooltip);
  return chart;
}
function cardioAppendSentences(sheet, text) {
  const sentences = String(text || '').split(/\.\s+(?=[A-ZÀ-ÖØ-Ý])/);
  sentences.forEach((sentence, i) => {
    const trimmed = sentence.trim();
    if (trimmed)
      sheet.appendChild(
        el('p', null, trimmed + (i < sentences.length - 1 && !/[.!?…]$/.test(trimmed) ? '.' : ''))
      );
  });
}
function openCardioBaseModal(easyHeart) {
  rkOpenSheetModal({
    title: 'Ta base',
    subtitle: easyHeart.titre,
    fill: (sheet) => {
      cardioAppendSentences(sheet, easyHeart.pourquoi);
    },
  });
}
function cardioRunRows(easyHeart) {
  return (easyHeart.sorties || [])
    .slice()
    .reverse()
    .map((run) => {
      const summary =
        rkKm(run.km) +
        (run.allure_s ? ' à ' + rkMmss(run.allure_s) + '/km' : '') +
        (run.fc ? ', cœur ' + run.fc : '');
      return {
        label: rkShortDate(run.date),
        value: run.estime
          ? summary +
            ' · ' +
            run.estime +
            ' à 6:30, ' +
            CARDIO_STATE[run.etat] +
            (run.methode === 'moyenne' ? ' (moyenne de la sortie, moins précis)' : '')
          : summary + ' · ' + (CARDIO_NO_ESTIMATE_REASONS[run.raison] || run.raison),
      };
    });
}
function openCardioRunsModal(easyHeart) {
  rkOpenSheetModal({
    title: 'Sortie par sortie',
    subtitle: easyHeart.titre,
    fill: (sheet) => {
      sheet.appendChild(
        el(
          'p',
          null,
          'Ton cœur ramené à 6:30/km, sur les 6 dernières semaines ; ta base : ' +
            easyHeart.base +
            '.'
        )
      );
      rkSheetRows(sheet, cardioRunRows(easyHeart));
    },
  });
}
const CARDIO_TONES = {
  repos: 'bon',
  entre: 'alerte',
  signal: 'mauvais',
};
const CARDIO_DOT_TONES = {
  repos: 'vert',
  entre: 'ambre',
  signal: 'rouge',
};
const CARDIO_GREY_NIGHT_TEXTS = {
  'pas calculée': 'nuit pas encore calculée',
  incomplète: 'nuit incomplète : montre retirée',
};
const CARDIO_DEFAULT_HEIGHT_PX = 112;
const CARDIO_MIN_HEIGHT_PX = 48;
const CARDIO_CHART_STYLE = {
  fc_sommeil: 'points',
  vfc: 'aire',
  profond: 'barres',
  recharge: 'tiges',
  stress: 'ecarts',
};
const CARDIO_UNITS = { fc_sommeil: ' bpm', vfc: ' ms', fc: ' bpm', respiration: ' /min' };
const CARDIO_MINUTES_PER_HOUR = 60;
const CARDIO_MINI_WIDTH_MIN_PX = 120;
const CARDIO_MINI_WIDTH_DEFAULT_PX = 180;
const CARDIO_MINI_PLOT_PADDING_PX = 8;
const CARDIO_MINI_NIGHTS_DEFAULT = 14;
const CARDIO_HALF_SLOT = 0.5;
const CARDIO_BAR_GAP_PX = 4;
const CARDIO_MINI_BAR_MIN_WIDTH_PX = 3;
const CARDIO_BAR_WIDTH_PER_RADIUS = 3;
const CARDIO_MINI_BAR_RADIUS_MAX_PX = 5;
const CARDIO_MINI_GAP_RADIUS_MAX_PX = 4;
const CARDIO_MINI_BAR_MIN_HEIGHT_PX = 3;
const CARDIO_MINI_LONE_DOT_PX = 3.2;
const CARDIO_MINI_CURVE_GLOW_PX = 3.5;
const CARDIO_MINI_BASE_BAND_HALF_PX = 9;
const CARDIO_MINI_BASE_ZONE_RADIUS_PX = 6;
let cardioBaselineGradientSeq = 0;
const CARDIO_ZOOM_FLAT_SPREAD_SHARE = 0.2;
const CARDIO_ZOOM_BELOW_SHARE = 0.7;
const CARDIO_ZOOM_ABOVE_SHARE = 0.1;
const CARDIO_MINI_MIN_PADDING = 1.5;
const CARDIO_MINI_PADDING_SHARE = 0.12;
const CARDIO_MINI_ROBUST_MAX_GAIN = 1.2;
const CARDIO_MINI_MIN_SPREAD = 3;
const CARDIO_MINI_OPPOSITE_SPREAD_SHARE = 0.35;
function cardioDrawingHeightPx(element) {
  const height = element && element.clientHeight;
  return height >= CARDIO_MIN_HEIGHT_PX ? height : CARDIO_DEFAULT_HEIGHT_PX;
}
function cardioFormatNumber(key, value) {
  if (value == null) return '';
  if (key === 'profond') return rkMinutes(value * CARDIO_MINUTES_PER_HOUR);
  return (
    (key === 'recharge' ? '+' : '') + String(value).replace('.', ',') + (CARDIO_UNITS[key] || '')
  );
}
function cardioNightText(nightValue) {
  return (
    CARDIO_GREY_NIGHT_TEXTS[nightValue] ||
    (nightValue === 'non portée' ? 'montre non portée' : 'pas de relevé')
  );
}
const CARDIO_DAYS = 7;
function cardioSevenDays(metric) {
  const dates = metric.dates || [];
  const offset = Math.max(0, dates.length - CARDIO_DAYS);
  const series = {};
  Object.keys(metric.series || {}).forEach((key) => {
    series[key] = metric.series[key].slice(offset);
  });
  return {
    dates: dates.slice(offset),
    nuits: (metric.nuits || []).slice(offset),
    series,
    bases: metric.bases,
    historique: (metric.historique || []).slice(offset),
  };
}
function cardioZoomRange(values) {
  const bottom = Math.min.apply(null, values);
  const top = Math.max.apply(null, values);
  const spread = top - bottom || Math.max(1, top * CARDIO_ZOOM_FLAT_SPREAD_SHARE);
  return {
    bottom: Math.max(0, bottom - spread * CARDIO_ZOOM_BELOW_SHARE),
    top: top + spread * CARDIO_ZOOM_ABOVE_SHARE,
  };
}
function cardioMiniScale({ shape, valueList, baseline, plotTop, plotBottom }) {
  const withBase = valueList.concat(baseline != null ? [baseline] : []);
  if (shape === 'barres' || shape === 'tiges') {
    const zoom = cardioZoomRange(withBase);
    return (scaledValue) =>
      plotBottom -
      ((scaledValue - zoom.bottom) / (zoom.top - zoom.bottom || 1)) * (plotBottom - plotTop);
  }
  let scaleBottom = Math.min.apply(null, withBase);
  let scaleTop = Math.max.apply(null, withBase);
  const padding = Math.max(
    CARDIO_MINI_MIN_PADDING,
    (scaleTop - scaleBottom) * CARDIO_MINI_PADDING_SHARE
  );
  scaleBottom -= padding;
  scaleTop += padding;
  if (shape === 'ecarts' && baseline != null) {
    const aboveBase = valueList
      .map((nightReading) => Math.max(0, nightReading - baseline))
      .sort((left, right) => left - right);
    const belowBase = valueList
      .map((nightReading) => Math.max(0, baseline - nightReading))
      .sort((left, right) => left - right);
    const robustMax = (sorted) =>
      sorted.length > 2
        ? sorted[sorted.length - 2] * CARDIO_MINI_ROBUST_MAX_GAIN
        : sorted[sorted.length - 1] || 0;
    const upperSpread = Math.max(CARDIO_MINI_MIN_SPREAD, robustMax(aboveBase));
    const lowerSpread = Math.max(CARDIO_MINI_MIN_SPREAD, robustMax(belowBase));
    scaleBottom = baseline - Math.max(lowerSpread, upperSpread * CARDIO_MINI_OPPOSITE_SPREAD_SHARE);
    scaleTop = baseline + Math.max(upperSpread, lowerSpread * CARDIO_MINI_OPPOSITE_SPREAD_SHARE);
  }
  return (scaledValue) =>
    Math.max(
      plotTop,
      Math.min(
        plotBottom,
        plotBottom -
          ((scaledValue - scaleBottom) / (scaleTop - scaleBottom || 1)) * (plotBottom - plotTop)
      )
    );
}
function cardioBarRadius(barWidth, maxRadius) {
  return Math.min(maxRadius, barWidth / CARDIO_BAR_WIDTH_PER_RADIUS);
}
function cardioMiniBaselineFade(chart, width) {
  const id = 'cf-bf-' + ++cardioBaselineGradientSeq;
  const defs = svg('defs');
  const grad = svg('linearGradient', {
    id,
    gradientUnits: 'userSpaceOnUse',
    x1: '0',
    x2: String(width),
    y1: '0',
    y2: '0',
  });
  [
    { offset: '0%', opacity: '0' },
    { offset: '12%', opacity: '1' },
    { offset: '88%', opacity: '1' },
    { offset: '100%', opacity: '0' },
  ].forEach((stop) => {
    grad.appendChild(
      svg('stop', {
        offset: stop.offset,
        'stop-opacity': stop.opacity,
        style: 'stop-color:var(--cf-base-stroke)',
      })
    );
  });
  defs.appendChild(grad);
  chart.appendChild(defs);
  return 'url(#' + id + ')';
}
function cardioMiniBaseline(chart, geometry) {
  const { shape, baseline, plotTop, plotBottom, width } = geometry;
  if (baseline == null) return;
  const baseY = geometry.yOf(baseline);
  const stroke = cardioMiniBaselineFade(chart, width);
  if (shape === 'barres' || shape === 'tiges') {
    const shelfHeight = Math.max(0, plotBottom - baseY);
    if (shelfHeight > 1)
      chart.appendChild(
        svg('path', {
          d: chartRoundedBarPath({
            left: 0,
            zero: plotBottom,
            width,
            height: shelfHeight,
            radius: CARDIO_MINI_BASE_ZONE_RADIUS_PX,
          }),
          class: 'base-zone',
        })
      );
  } else if (shape !== 'ecarts') {
    const bandTop = Math.max(plotTop, baseY - CARDIO_MINI_BASE_BAND_HALF_PX);
    const bandBottom = Math.min(plotBottom, baseY + CARDIO_MINI_BASE_BAND_HALF_PX);
    chart.appendChild(
      svg('rect', {
        x: 0,
        y: bandTop.toFixed(1),
        width,
        height: Math.max(2, bandBottom - bandTop).toFixed(1),
        rx: CARDIO_MINI_BASE_ZONE_RADIUS_PX,
        class: 'base-zone',
      })
    );
  }
  chart.appendChild(
    svg('line', {
      x1: 0,
      x2: width,
      y1: baseY.toFixed(1),
      y2: baseY.toFixed(1),
      stroke,
      class: shape === 'ecarts' ? 'base-line base-zero' : 'base-line',
    })
  );
}
function cardioMiniBars(chart, geometry) {
  const { layer, paint } = barsGlassLayer(chart, {
    width: geometry.width,
    height: geometry.height,
  });
  const radius = cardioBarRadius(geometry.barWidth, CARDIO_MINI_BAR_RADIUS_MAX_PX);
  const { litFrom = geometry.last } = geometry;
  geometry.values.forEach((barValue, i) => {
    if (barValue == null) return;
    const y = Math.min(geometry.plotBottom - CARDIO_MINI_BAR_MIN_HEIGHT_PX, geometry.yOf(barValue));
    const height = Math.max(CARDIO_MINI_BAR_MIN_HEIGHT_PX, geometry.plotBottom - y);
    const pathD = chartRoundedBarPath({
      left: geometry.xOf(i) - geometry.barWidth / 2,
      zero: geometry.plotBottom,
      width: geometry.barWidth,
      height,
      radius,
    });
    if (i >= litFrom)
      layer.appendChild(svg('path', { d: pathD, fill: paint('var(--su)'), class: 'on' }));
    else chart.insertBefore(svg('path', { d: pathD, class: 'peu' }), layer);
  });
}
function cardioMiniGap(chart, geometry, { gapValue, i, glass }) {
  const baseY = geometry.yOf(geometry.baseline);
  const y = geometry.yOf(gapValue);
  const downward = gapValue < geometry.baseline;
  const height = Math.max(CARDIO_MINI_BAR_MIN_HEIGHT_PX, Math.abs(y - baseY));
  const radius = cardioBarRadius(geometry.barWidth, CARDIO_MINI_GAP_RADIUS_MAX_PX);
  const pathD = chartRoundedBarPath({
    left: geometry.xOf(i) - geometry.barWidth / 2,
    zero: baseY,
    width: geometry.barWidth,
    height,
    radius,
    downward,
  });
  if (i === geometry.last)
    glass.layer.appendChild(svg('path', { d: pathD, fill: glass.paint('var(--su)'), class: 'on' }));
  else chart.insertBefore(svg('path', { d: pathD, class: 'peu' }), glass.layer);
}
function cardioMiniGaps(chart, geometry) {
  const glass = barsGlassLayer(chart, { width: geometry.width, height: geometry.height });
  geometry.values.forEach((gapValue, i) => {
    if (gapValue != null) cardioMiniGap(chart, geometry, { gapValue, i, glass });
  });
}
function cardioMiniArea(chart, geometry, run, areaFill) {
  const first = run[0];
  const last = run[run.length - 1];
  const smooth = rkSmoothPath(run);
  chart.appendChild(
    svg('path', {
      d:
        'M' +
        first.x.toFixed(1) +
        ',' +
        geometry.plotBottom +
        'L' +
        smooth.slice(1) +
        'L' +
        last.x.toFixed(1) +
        ',' +
        geometry.plotBottom +
        'Z',
      fill: areaFill,
      class: 'aire',
    })
  );
}
function cardioMiniRuns(geometry) {
  const runs = [];
  let current = null;
  geometry.values.forEach((value, index) => {
    if (value == null) {
      current = null;
      return;
    }
    if (!current) {
      current = [];
      runs.push(current);
    }
    current.push({ index, x: geometry.xOf(index), y: geometry.yOf(value) });
  });
  return runs;
}
function cardioMiniDots(chart, geometry) {
  const runs = cardioMiniRuns(geometry);
  if (!runs.length) return;
  const areaFill = chartAppendAreaGradient(chart, 'var(--su)');
  runs.forEach((run) => {
    if (run.length > 1) cardioMiniArea(chart, geometry, run, areaFill);
  });
  const { layer } = chartGlowLayer(chart, {
    width: geometry.width,
    height: geometry.height,
    blur: CARDIO_MINI_CURVE_GLOW_PX,
  });
  let lastPoint = null;
  runs.forEach((run) => {
    if (run.length > 1) layer.appendChild(svg('path', { d: rkSmoothPath(run), class: 'ligne' }));
    else if (run[0].index !== geometry.last)
      chart.appendChild(
        svg('circle', {
          cx: run[0].x.toFixed(1),
          cy: run[0].y.toFixed(1),
          r: CARDIO_MINI_LONE_DOT_PX,
          class: 'peu',
        })
      );
    const tail = run[run.length - 1];
    if (tail.index === geometry.last) lastPoint = tail;
  });
  if (lastPoint)
    chartAppendLastDot(chart, {
      x: lastPoint.x.toFixed(1),
      y: lastPoint.y.toFixed(1),
      color: 'var(--su)',
    });
}
function cardioMiniZones(chart, geometry, { key, metric, tooltip }) {
  const series = (metric.series || {})[key] || [];
  for (let i = 0; i < geometry.count; i++) {
    const date = (metric.dates || [])[i];
    const reading = series[i] || [];
    if (date)
      cardioZone(chart, {
        x: i * geometry.step,
        width: geometry.step,
        height: geometry.height,
        text:
          rkShortDate(date) +
          ' : ' +
          (reading[0] != null
            ? cardioFormatNumber(key, reading[0]) +
              (reading[1] != null ? ' · note ' + reading[1] + ' sur 100' : '')
            : cardioNightText((metric.nuits || [])[i])),
        tooltip,
      });
  }
}
function cardioMiniDraw(chart, spec) {
  const { shape, valueList, baseline, plotTop, plotBottom, step } = spec;
  const geometry = {
    ...spec,
    barWidth: Math.max(CARDIO_MINI_BAR_MIN_WIDTH_PX, step - CARDIO_BAR_GAP_PX),
    xOf: (i) => (i + CARDIO_HALF_SLOT) * step,
    yOf: cardioMiniScale({ shape, valueList, baseline, plotTop, plotBottom }),
  };
  cardioMiniBaseline(chart, geometry);
  if (shape === 'barres' || shape === 'tiges') cardioMiniBars(chart, geometry);
  else if (shape === 'ecarts' && baseline != null) cardioMiniGaps(chart, geometry);
  else cardioMiniDots(chart, geometry);
}
function cardioMiniChart({ key, metric, width, tooltip, height }) {
  const trimmed = cardioSevenDays(metric);
  const frameWidth = Math.max(
    CARDIO_MINI_WIDTH_MIN_PX,
    Math.round(width || CARDIO_MINI_WIDTH_DEFAULT_PX)
  );
  const frameHeight = Math.max(
    CARDIO_MIN_HEIGHT_PX,
    Math.round(height || CARDIO_DEFAULT_HEIGHT_PX)
  );
  const plotTop = CARDIO_MINI_PLOT_PADDING_PX;
  const plotBottom = frameHeight - CARDIO_MINI_PLOT_PADDING_PX;
  const series = (trimmed.series || {})[key] || [];
  const count = series.length || CARDIO_MINI_NIGHTS_DEFAULT;
  const step = frameWidth / count;
  const values = series.map((nightReading) => nightReading[0]);
  const valueList = values.filter((barValue) => barValue != null);
  const shape = CARDIO_CHART_STYLE[key] || 'points';
  const baseline = (trimmed.bases || {})[key];
  const last = count - 1;
  const chart = svg('svg', {
    viewBox: '0 0 ' + frameWidth + ' ' + frameHeight,
    width: frameWidth,
    height: frameHeight,
    class: 'cf-mini',
    'aria-hidden': 'true',
  });
  if (valueList.length)
    cardioMiniDraw(chart, {
      shape,
      values,
      valueList,
      baseline,
      plotTop,
      plotBottom,
      count,
      step,
      last,
      width: frameWidth,
      height: frameHeight,
    });
  if (tooltip)
    cardioMiniZones(chart, { count, step, height: frameHeight }, { key, metric: trimmed, tooltip });
  return chart;
}
const CARDIO_INDEX_DAYS_DEFAULT = 14;
const CARDIO_INDEX_FALLBACK_RANGE = { bottom: 0, top: 100 };
const CARDIO_INDEX_MAX = 100;
const CARDIO_INDEX_BAR_MIN_HEIGHT_PX = 3;
const CARDIO_INDEX_BAR_MIN_WIDTH_PX = 4;
const CARDIO_INDEX_BAR_RADIUS_MAX_PX = 5;
const CARDIO_INDEX_VALUE_EDGE_PX = 10;
const CARDIO_INDEX_VALUE_RISE_PX = 5;
const CARDIO_INDEX_DATE_BOTTOM_GAP_PX = 4;
const CARDIO_INDEX_WIDTH_MIN_PX = 140;
const CARDIO_INDEX_WIDTH_DEFAULT_PX = 240;
const CARDIO_INDEX_HEIGHT_MIN_PX = 44;
const CARDIO_INDEX_HEIGHT_DEFAULT_PX = 52;
const CARDIO_INDEX_AXIS_FROM_HEIGHT_PX = 70;
const CARDIO_INDEX_TOP_WITH_AXIS_PX = 18;
const CARDIO_INDEX_BOTTOM_WITH_AXIS_PX = 20;
const CARDIO_INDEX_PADDING_PX = 3;
const CARDIO_HEADER_INDEX_WIDTH_PX = 224;
const CARDIO_HEADER_INDEX_HEIGHT_PX = 94;
const CARDIO_RING_PENDING_LABEL_Y_PX = 38;
const CARDIO_SHEET_SCROLL_DELAY_MS = 60;
function cardioIndexBarHeight(value, range, plotHeight) {
  return Math.max(
    CARDIO_INDEX_BAR_MIN_HEIGHT_PX,
    ((value - range.bottom) / (range.top - range.bottom || 1)) * plotHeight
  );
}
function cardioIndexLabels(chart, geometry) {
  const { metric, history, range, last, plotTop, plotBottom, width, height } = geometry;
  const dates = metric.dates || [];
  const latestEntry = history[last] || {};
  if (latestEntry.v != null)
    cardioSvgText(chart, {
      x: Math.max(
        CARDIO_INDEX_VALUE_EDGE_PX,
        Math.min(width - CARDIO_INDEX_VALUE_EDGE_PX, geometry.xOf(last))
      ),
      y:
        plotBottom -
        cardioIndexBarHeight(latestEntry.v, range, plotBottom - plotTop) -
        CARDIO_INDEX_VALUE_RISE_PX,
      text: String(latestEntry.v),
      anchor: 'middle',
      cls: 'val',
    });
  if (dates.length) {
    cardioSvgText(chart, {
      x: 0,
      y: height - CARDIO_INDEX_DATE_BOTTOM_GAP_PX,
      text: rkShortDate(dates[0], 'axe'),
      anchor: 'start',
    });
    cardioSvgText(chart, {
      x: width,
      y: height - CARDIO_INDEX_DATE_BOTTOM_GAP_PX,
      text: rkShortDate(dates[dates.length - 1], 'axe'),
      anchor: 'end',
    });
  }
}
function cardioIndexBars(chart, geometry) {
  const { layer, paint } = barsGlassLayer(chart, {
    width: geometry.width,
    height: geometry.height,
  });
  const radius = cardioBarRadius(geometry.barWidth, CARDIO_INDEX_BAR_RADIUS_MAX_PX);
  geometry.history.forEach((entry, i) => {
    if (entry.v == null) return;
    const barHeight = cardioIndexBarHeight(
      entry.v,
      geometry.range,
      geometry.plotBottom - geometry.plotTop
    );
    const pathD = chartRoundedBarPath({
      left: geometry.xOf(i) - geometry.barWidth / 2,
      zero: geometry.plotBottom,
      width: geometry.barWidth,
      height: barHeight,
      radius,
    });
    if (i === geometry.last)
      layer.appendChild(svg('path', { d: pathD, fill: paint('var(--su)'), class: 'on' }));
    else chart.insertBefore(svg('path', { d: pathD, class: 'peu' }), layer);
  });
}
function cardioIndexZones(chart, geometry, tooltip) {
  geometry.history.forEach((entry, i) => {
    const date = (geometry.metric.dates || [])[i];
    if (date)
      cardioZone(chart, {
        x: i * geometry.step,
        width: geometry.step,
        height: geometry.height,
        text:
          rkShortDate(date) +
          ' : ' +
          (entry.v != null
            ? entry.v + ' sur 100' + (entry.plafond ? '\nplafonné : ' + entry.plafond : '')
            : cardioNightText((geometry.metric.nuits || [])[i])),
        tooltip,
      });
  });
}
function cardioMetricVisual({ metric: rawMetric, width, height, tooltip, axis }) {
  const metric = cardioSevenDays(rawMetric);
  const frameWidth = Math.max(
    CARDIO_INDEX_WIDTH_MIN_PX,
    Math.round(width || CARDIO_INDEX_WIDTH_DEFAULT_PX)
  );
  const frameHeight = Math.max(
    CARDIO_INDEX_HEIGHT_MIN_PX,
    Math.round(height || CARDIO_INDEX_HEIGHT_DEFAULT_PX)
  );
  const showAxis = axis || frameHeight >= CARDIO_INDEX_AXIS_FROM_HEIGHT_PX;
  const history = metric.historique || [];
  const count = history.length || CARDIO_INDEX_DAYS_DEFAULT;
  const plotTop = showAxis ? CARDIO_INDEX_TOP_WITH_AXIS_PX : CARDIO_INDEX_PADDING_PX;
  const plotBottom =
    frameHeight - (showAxis ? CARDIO_INDEX_BOTTOM_WITH_AXIS_PX : CARDIO_INDEX_PADDING_PX);
  const step = frameWidth / count;
  const barWidth = Math.max(CARDIO_INDEX_BAR_MIN_WIDTH_PX, step - CARDIO_BAR_GAP_PX);
  const last = count - 1;
  const chart = svg('svg', {
    viewBox: '0 0 ' + frameWidth + ' ' + frameHeight,
    width: frameWidth,
    height: frameHeight,
    class: 'cf-mini cf-ix',
    role: 'img',
    'aria-label': 'Indice de récupération, 7 derniers jours',
  });
  let range = cardioZoomRange(
    history.filter((dayEntry) => dayEntry.v != null).map((dayEntry) => dayEntry.v)
  );
  if (!(range.bottom < range.top)) range = CARDIO_INDEX_FALLBACK_RANGE;
  const geometry = {
    metric,
    history,
    range,
    last,
    plotTop,
    plotBottom,
    step,
    barWidth,
    width: frameWidth,
    height: frameHeight,
    xOf: (i) => (i + CARDIO_HALF_SLOT) * step,
  };
  cardioIndexBars(chart, geometry);
  if (showAxis) cardioIndexLabels(chart, geometry);
  if (tooltip) cardioIndexZones(chart, geometry, tooltip);
  return chart;
}
function openCardioEasyPaceModal(easyHeart, toRule) {
  rkOpenSheetModal({
    title: 'Cœur à allure facile',
    subtitle: easyHeart.titre,
    fill: (sheet) => {
      const content = el('div', 'rk-pc rk-pc-palier cf');
      content.appendChild(cardioEasyPaceContent(easyHeart));
      sheet.appendChild(content);
      if (toRule)
        setTimeout(() => {
          content.querySelector('.cf-regle').scrollIntoView({ block: 'center' });
        }, CARDIO_SHEET_SCROLL_DELAY_MS);
    },
  });
}
const CARDIO_INDEX_NAMES = {
  vert: 'Récupéré',
  ambre: 'Récupération en cours',
  rouge: 'À ménager',
};
const CARDIO_SCORE_RESTED = 100;
const CARDIO_SCORE_SIGNAL = 0;
function cardioZoneOfScore(score) {
  if (score == null) return '';
  if (score >= CARDIO_SCORE_RESTED) return 'repos';
  return score <= CARDIO_SCORE_SIGNAL ? 'signal' : 'entre';
}
function cardioMetricUpTo(metric, day) {
  const upTo = (list) => (list || []).slice(0, day + 1);
  const series = {};
  const notes = {};
  Object.keys(metric.series || {}).forEach((key) => {
    series[key] = upTo(metric.series[key]);
    const [, score] = series[key][day] || [];
    if (score != null) notes[key] = score;
  });
  return {
    ...metric,
    valeur: metric.historique[day].v,
    dates: upTo(metric.dates),
    nuits: upTo(metric.nuits),
    historique: upTo(metric.historique),
    series,
    notes,
  };
}
function cardioShownNight(easyHeart) {
  const metric = easyHeart.indice || {};
  const night = easyHeart.matin || {};
  const markers = night.reperes || [];
  if (metric.valeur != null || markers.some((marker) => !marker.complement && marker.valeur))
    return easyHeart;
  const history = metric.historique || [];
  let day = history.length - 1;
  while (day >= 0 && history[day].v == null) day--;
  if (day < 0) return easyHeart;
  const shownMetric = cardioMetricUpTo(metric, day);
  const shownMarkers = markers.map((marker) => {
    const [value, score] = (shownMetric.series[marker.cle] || [])[day] || [];
    const base = (metric.bases || {})[marker.cle];
    return {
      ...marker,
      valeur: cardioFormatNumber(marker.cle, value),
      base: cardioFormatNumber(
        marker.cle,
        marker.cle === 'profond' || base == null ? base : Math.round(base)
      ),
      zone: cardioZoneOfScore(score),
    };
  });
  return {
    ...easyHeart,
    indice: shownMetric,
    matin: { ...night, nuit: 'complète', reperes: shownMarkers },
    nuit_du: metric.dates[day],
    etat_nuit: CARDIO_INDEX_NAMES[history[day].etat] || '',
  };
}
function cardioHeaderRing(easyHeart) {
  const index = (easyHeart.indice || {}).valeur;
  const conclusion = easyHeart.conclusion || {};
  const holder = el('div', 'cf-ann');
  const ring = sportRenderRing({
    done: index > 0 ? index : 0,
    total: CARDIO_INDEX_MAX,
    label: index != null ? String(index) : '—',
    sublabel: index != null ? '' : 'en attente',
    ariaLabel: '',
    className: 'anneau',
    centred: index != null,
  });
  if (index == null) ring.querySelector('.v').setAttribute('y', CARDIO_RING_PENDING_LABEL_Y_PX);
  holder.appendChild(ring);
  holder.setAttribute('role', 'img');
  holder.setAttribute(
    'aria-label',
    index != null
      ? 'Indice de récupération : ' +
          index +
          ' sur 100, ' +
          String(conclusion.etat || '').toLowerCase()
      : 'Indice de récupération en attente de la nuit'
  );
  return holder;
}
const CARDIO_ALL_RESTED_RE = /^sur \d+ repères, tous dans tes valeurs reposées$/i;
function cardioShortGuidance(conclusion, hasTestLink) {
  const text = conclusion.texte || '';
  if (!text) return '';
  if (conclusion.course === 'marche' || conclusion.ton === 'rouge')
    return conclusion.raison === 'fenêtre post-effort'
      ? 'Fenêtre post-effort · marche douce'
      : 'Repos ou marche douce';
  if (conclusion.course === 'raccourcie') return 'Sortie courte et lente';
  if (conclusion.course === 'prudent')
    return hasTestLink ? 'prudent · 20 min max' : 'Kilomètre test prudent · 20 min max';
  const ceilingMatch = /sous (\d+)\s*bpm/i.exec(text);
  if (ceilingMatch) {
    const target = '20\u201330 min sous ' + ceilingMatch[1] + ' bpm';
    return hasTestLink ? target : 'Kilomètre test · ' + target;
  }
  return hasTestLink && /kilomètre test/i.test(text) ? '' : text;
}
function cardioTestKmLink(easyHeart) {
  const link = el('button', 'rk-lien cf-km');
  link.type = 'button';
  link.appendChild(createIcon('rk-chrono'));
  link.appendChild(document.createTextNode('Kilomètre test'));
  link.onclick = () => {
    openCardioEasyPaceModal(easyHeart, true);
  };
  return link;
}
function cardioHeaderText(easyHeart) {
  const conclusion = easyHeart.conclusion || {};
  const textBox = el('div', 'tx');
  const { nuit_du: nightDay, etat_nuit: nightState } = easyHeart;
  const titleEl = el('b', null, nightState || conclusion.etat || 'Pas d’indice ce matin');
  if (nightDay)
    titleEl.appendChild(el('span', 'cf-nuit-date', ' · nuit du ' + rkShortDate(nightDay)));
  textBox.appendChild(titleEl);
  const rawWhy = (conclusion.pourquoi || '').trim();
  const shortWhy =
    rawWhy && !CARDIO_ALL_RESTED_RE.test(rawWhy)
      ? pacingUpdate(rawWhy.split(' (')[0].split(' : ')[0])
      : '';
  const hasTestLink = Boolean(easyHeart.derniere && /kilomètre test/i.test(conclusion.texte || ''));
  const guidance = cardioShortGuidance(conclusion, hasTestLink);
  const cueText =
    shortWhy && !guidance.toLowerCase().includes(shortWhy.toLowerCase())
      ? [shortWhy, guidance].filter(Boolean).join(' · ')
      : guidance || shortWhy;
  if (hasTestLink || cueText) {
    const line = el('span', 'cf-course');
    if (conclusion.texte) line.title = conclusion.texte;
    if (hasTestLink) line.appendChild(cardioTestKmLink(easyHeart));
    if (hasTestLink && cueText) line.appendChild(el('span', 'cf-sep', '·'));
    if (cueText) line.appendChild(document.createTextNode(cueText));
    textBox.appendChild(line);
  }
  return textBox;
}
function cardioHeader(container, easyHeart) {
  const metric = easyHeart.indice || {};
  const index = metric.valeur;
  const head = el('div', 'haut cf-jour');
  head.dataset.etat = index != null ? (easyHeart.conclusion || {}).ton || '' : '';
  head.appendChild(cardioHeaderRing(easyHeart));
  head.appendChild(cardioHeaderText(easyHeart));
  if ((metric.historique || []).some((dayEntry) => dayEntry.v != null)) {
    const statusEl = el('div', 'rk-pc-stat cf-14');
    const graph = el('div', 'cf-14-g');
    const tooltip = attachTooltip(graph);
    graph.appendChild(
      cardioMetricVisual({
        metric,
        width: CARDIO_HEADER_INDEX_WIDTH_PX,
        height: CARDIO_HEADER_INDEX_HEIGHT_PX,
        tooltip,
      })
    );
    rkFitWidth(graph, (width) =>
      cardioMetricVisual({ metric, width, height: CARDIO_HEADER_INDEX_HEIGHT_PX, tooltip })
    );
    statusEl.appendChild(graph);
    head.appendChild(statusEl);
  }
  container.appendChild(head);
}
function cardioBenchmarkIntro(marker, { note, nightValue, nightDay }) {
  const which = nightDay ? 'Nuit du ' + rkShortDate(nightDay) : 'Cette nuit';
  if (marker.valeur && CARDIO_TONES[marker.zone])
    return (
      which +
      ' : ' +
      marker.valeur +
      (marker.note ? ' (' + marker.note + ')' : '') +
      (marker.base ? ', pour ' + marker.base + ' sur ta base' : '') +
      (note != null ? ' : ' + note + ' sur 100 dans l’indice' : '') +
      '.'
    );
  if (marker.zone === 'attente') return 'Cette nuit : en attente du résumé de Garmin.';
  return (
    which +
    ' : ' +
    cardioNightText(nightValue) +
    (marker.valeur ? ', ' + marker.valeur + ' pour l’instant' : '') +
    '.'
  );
}
function openCardioBenchmarkModal(marker, easyHeart) {
  const metric = easyHeart.indice || {};
  const series = (metric.series || {})[marker.cle] || [];
  const note = (metric.notes || {})[marker.cle];
  const bounds = (metric.bornes || {})[marker.cle];
  const nightValue = (easyHeart.matin || {}).nuit;
  rkOpenSheetModal({
    title: marker.nom,
    subtitle: easyHeart.titre,
    fill: (sheet) => {
      sheet.appendChild(
        el(
          'p',
          null,
          cardioBenchmarkIntro(marker, { note, nightValue, nightDay: easyHeart.nuit_du })
        )
      );
      if (bounds) sheet.appendChild(el('p', null, 'Sa note dans l’indice : ' + bounds + '.'));
      rkSheetRows(
        sheet,
        (metric.dates || [])
          .map((date, i) => {
            const reading = series[i] || [];
            return {
              label: rkShortDate(date),
              value:
                reading[0] != null
                  ? cardioFormatNumber(marker.cle, reading[0]) +
                    (reading[1] != null ? ' · note ' + reading[1] : '')
                  : cardioNightText((metric.nuits || [])[i]),
            };
          })
          .reverse()
      );
    },
  });
}
function cardioCompactBase(marker) {
  const base = marker.base || '';
  const unit = CARDIO_UNITS[marker.cle] || '';
  if (unit && base.endsWith(unit) && (marker.valeur || '').endsWith(unit))
    return base.slice(0, -unit.length);
  return base;
}
function cardioBenchmarkNote(marker, night) {
  if (CARDIO_TONES[marker.zone]) {
    const base = cardioCompactBase(marker);
    return [marker.note, base ? 'base ' + base : ''].filter(Boolean).join(' · ');
  }
  if (marker.zone === 'attente') return 'en attente du résumé Garmin';
  if (marker.zone === 'provisoire')
    return night.nuit === 'incomplète' ? 'relevé partiel' : 'pour l’instant';
  return cardioNightText(night.nuit).split(' : ')[0];
}
function cardioBenchmarkCell(marker, easyHeart) {
  const metric = easyHeart.indice || {};
  const night = easyHeart.matin || {};
  const cell = el('li', 'cf-n');
  const viz = el('div', 'cf-n-viz');
  const tooltip = attachTooltip(viz);
  const title = el('div', 'cf-n-t');
  const picto = el('i', 'cf-n-pic');
  const tone = CARDIO_TONES[marker.zone];
  cell.dataset.cle = marker.cle;
  cell.dataset.ton = tone || 'info';
  cell.style.setProperty('--su', 'var(--' + (marker.teinte || 'rk-bleu') + ')');
  viz.appendChild(
    cardioMiniChart({ key: marker.cle, metric, width: CARDIO_MINI_WIDTH_DEFAULT_PX, tooltip })
  );
  rkFitWidth(viz, (width) =>
    cardioMiniChart({ key: marker.cle, metric, width, tooltip, height: cardioDrawingHeightPx(viz) })
  );
  cell.appendChild(viz);
  picto.appendChild(createIcon(marker.ico));
  title.appendChild(picto);
  const nameEl = el('b', null, marker.nom);
  if (tone) nameEl.insertBefore(el('i', 'rk-lc-etat'), nameEl.firstChild);
  title.appendChild(nameEl);
  cell.appendChild(title);
  const valueRow = el('div', 'cf-n-val');
  valueRow.appendChild(el('div', 'cf-n-v' + (tone ? '' : ' gris'), marker.valeur || '—'));
  valueRow.appendChild(el('small', 'cf-n-b', cardioBenchmarkNote(marker, night)));
  cell.appendChild(valueRow);
  cell.setAttribute(
    'aria-label',
    marker.nom +
      ' : ' +
      (marker.valeur || 'pas relevé') +
      (marker.base ? ', base ' + marker.base : '')
  );
  rkMakeFocusableAction(cell, () => {
    openCardioBenchmarkModal(marker, easyHeart);
  });
  return cell;
}
function cardioComplementLine(extras) {
  const complement = el('div', 'cf-compl');
  extras.forEach((marker) => {
    const item = el('span', 'cf-cp');
    if (CARDIO_DOT_TONES[marker.zone]) item.dataset.ton = CARDIO_DOT_TONES[marker.zone];
    item.appendChild(el('span', null, marker.nom));
    item.appendChild(
      el('b', null, marker.valeur || (marker.zone === 'attente' ? 'en attente' : '—'))
    );
    if (marker.valeur && marker.base) item.title = 'Base : ' + marker.base;
    complement.appendChild(item);
  });
  return complement;
}
function cardioRefreshControls() {
  const statusNote = el('span', 'note');
  const refresh = rkButton('Actualiser', {
    onClick: (button) => {
      button.disabled = true;
      button.textContent = 'Demandé';
      fetch('/refresh', { method: 'POST' })
        .then((response) => {
          if (!response.ok) throw response;
          button.textContent = 'Envoyé';
          statusNote.textContent = 'Relevés relus, la page se met à jour d’elle-même';
        })
        .catch(() => {
          button.disabled = false;
          button.textContent = 'Échec';
        });
    },
  });
  return [refresh, statusNote];
}
function cardioRenderBenchmarks(container, easyHeart, tonight) {
  const metric = tonight.indice || {};
  const night = tonight.matin || {};
  const markers = (easyHeart.matin || {}).reperes || [];
  const list = el('ul', 'cf-nuit-l');
  markers
    .filter((marker) => !marker.complement)
    .forEach((marker) => {
      list.appendChild(cardioBenchmarkCell(marker, easyHeart));
    });
  container.appendChild(list);
  const footer = el('div', 'cf-pied');
  footer.appendChild(cardioComplementLine(markers.filter((marker) => marker.complement)));
  const actions = el('div', 'cf-act');
  if (tonight.derniere)
    actions.appendChild(
      rkButton('Cœur à allure facile', {
        onClick: () => {
          openCardioEasyPaceModal(tonight);
        },
      })
    );
  if (
    metric.valeur == null &&
    (night.nuit === 'absente' || night.nuit === 'pas calculée') &&
    /^https?:$/.test(location.protocol) &&
    !PUBLIE
  )
    cardioRefreshControls().forEach((control) => {
      actions.appendChild(control);
    });
  if (actions.childElementCount) footer.appendChild(actions);
  container.appendChild(footer);
}
function cardioFoldHead(easyHeart) {
  const last = easyHeart.derniere;
  const head = el('div', 'haut cf-tete');
  const textBox = el('div', 'tx');
  textBox.appendChild(el('span', null, easyHeart.dit || easyHeart.conseil));
  textBox.appendChild(
    el(
      'span',
      'cf-quand',
      rkShortDate(last.date, 'date+rel') +
        ' · ' +
        rkKm(last.km) +
        ' à ' +
        rkMmss(last.allure_s) +
        '/km, cœur ' +
        last.fc +
        (easyHeart.recup_depuis
          ? ' · ' +
            easyHeart.recup_depuis +
            ' jour' +
            (easyHeart.recup_depuis > 1 ? 's' : '') +
            ' de récupération depuis'
          : '')
    )
  );
  head.appendChild(textBox);
  const statusEl = el('div', 'rk-pc-stat cf-base');
  const labelBox = el('div');
  statusEl.appendChild(el('b', null, String(easyHeart.base)));
  labelBox.appendChild(el('span', null, 'ta base'));
  labelBox.appendChild(
    el(
      'small',
      null,
      easyHeart.source === 'valeur'
        ? 'à 6:30, valeur choisie'
        : rkShortDate(easyHeart.base_date) + ', reposé'
    )
  );
  statusEl.appendChild(labelBox);
  statusEl.title = 'Pourquoi c’est ta base';
  rkMakeFocusableAction(statusEl, () => {
    openCardioBaseModal(easyHeart);
  });
  head.appendChild(statusEl);
  return head;
}
function cardioFoldRule(easyHeart) {
  const rule = el('div', 'cf-regle');
  const titleEl = el('div', 'rk-col-t');
  titleEl.appendChild(el('b', null, 'Le kilomètre test'));
  rule.appendChild(titleEl);
  rule.appendChild(el('p', 'cf-intro', easyHeart.regle_intro));
  const thresholds = el('ul', 'cf-seuils');
  (easyHeart.regle || []).forEach((step) => {
    const item = el('li');
    const valueBox = el('div');
    item.dataset.ton = step.ton;
    item.appendChild(el('i', 'cf-pt'));
    valueBox.appendChild(el('b', null, step.seuil));
    valueBox.appendChild(el('span', null, step.dit));
    item.appendChild(valueBox);
    thresholds.appendChild(item);
  });
  rule.appendChild(thresholds);
  const noHeart = easyHeart.sans_coeur || [];
  if (noHeart.length) {
    const noHeartList = el('ul', 'rk-liste cf-sans');
    noHeartList.appendChild(
      rkListRow({
        picture: 'telephone',
        title: noHeart.length + ' sortie' + (noHeart.length > 1 ? 's' : '') + ' sans cœur',
        subtitle:
          cardioPeriodLabel(noHeart) +
          ' · téléphone seul : ' +
          (noHeart.length > 1 ? 'elles comptent' : 'elle compte') +
          ' quand même comme charge',
      })
    );
    rule.appendChild(noHeartList);
  }
  const actions = el('div', 'cf-act');
  actions.appendChild(
    rkButton('Sortie par sortie', {
      onClick: () => {
        openCardioRunsModal(easyHeart);
      },
    })
  );
  rule.appendChild(actions);
  return rule;
}
function cardioEasyPaceContent(easyHeart) {
  const card = el('div', 'cf-cf');
  card.appendChild(cardioFoldHead(easyHeart));
  const body = el('div', 'cf-corps');
  const chart = el('div', 'cf-graphe');
  const tooltip = attachTooltip(chart);
  chart.appendChild(
    cardioRenderCurve({
      block: easyHeart,
      width: CARDIO_CURVE_WIDTH_DEFAULT_PX,
      height: null,
      tooltip,
    })
  );
  rkFitWidth(chart, (width, height) =>
    cardioRenderCurve({ block: easyHeart, width, height, tooltip })
  );
  body.appendChild(chart);
  body.appendChild(cardioFoldRule(easyHeart));
  card.appendChild(body);
  return card;
}
const CARDIO_VIEWS = [
  { value: 'jour', label: 'Sur la journée' },
  { value: 'sortie', label: 'Dernière sortie' },
];
const CARDIO_VIEW_STORAGE_KEY = 'rk-cf-vue';
function cardioDayPanel(easyHeart) {
  const panel = el('div', 'cf-vue-j');
  if (easyHeart.conclusion) {
    const shown = cardioShownNight(easyHeart);
    cardioHeader(panel, shown);
    cardioRenderBenchmarks(panel, shown, easyHeart);
  } else if (easyHeart.derniere) panel.appendChild(cardioEasyPaceContent(easyHeart));
  return panel;
}
function cardioRunPanel(easyHeart) {
  const panel = el('div', 'cf-vue-s');
  panel.appendChild(renderPacingRecoveryBlock(easyHeart.apres_sortie, true));
  return panel;
}
function cardioShowView({ card, panels, builders }, view) {
  if (!panels[view]) {
    panels[view] = builders[view]();
    card.appendChild(panels[view]);
  }
  Object.keys(panels).forEach((key) => {
    panels[key].hidden = key !== view;
  });
  try {
    localStorage.setItem(CARDIO_VIEW_STORAGE_KEY, view);
  } catch (storageError) {}
}
function renderEasyHeartBlock(easyHeart) {
  const heartCard = el('div', 'carte rk-pc rk-pc-palier cf');
  pacingHeader(heartCard, easyHeart);
  if (!easyHeart.apres_sortie) {
    const dayBlock = cardioDayPanel(easyHeart);
    while (dayBlock.firstChild) heartCard.appendChild(dayBlock.firstChild);
    return heartCard;
  }
  if (!easyHeart.conclusion && !easyHeart.derniere) {
    heartCard.appendChild(cardioRunPanel(easyHeart));
    return heartCard;
  }
  let view = 'jour';
  const state = {
    card: heartCard,
    panels: {},
    builders: { jour: () => cardioDayPanel(easyHeart), sortie: () => cardioRunPanel(easyHeart) },
  };
  try {
    view = localStorage.getItem(CARDIO_VIEW_STORAGE_KEY) === 'sortie' ? 'sortie' : 'jour';
  } catch (storageError) {}
  const segmented = rkMiniSegments(CARDIO_VIEWS, view, (key) => cardioShowView(state, key), {
    label: 'Vue',
    className: 'cf-vue',
  });
  heartCard.appendChild(segmented);
  cardioShowView(state, view);
  return heartCard;
}
let PACING_FOLDER_DATA = null;
function pacingDossierReference(reference, url) {
  const link = el('a', 'rk-ref');
  const icon = el('i');
  const text = el('span');
  icon.appendChild(createIcon('rk-ordo'));
  link.appendChild(icon);
  text.appendChild(el('b', null, reference.titre));
  text.appendChild(el('small', null, reference.sous || ''));
  link.appendChild(text);
  link.appendChild(el('em', null, '↗'));
  link.href = url;
  link.target = '_blank';
  link.rel = 'noopener';
  return link;
}
function pacingDossierSheetBody(sheet, dossier) {
  const reference = dossier.reference && safeUrl(dossier.reference.lien);
  if (reference) sheet.appendChild(pacingDossierReference(dossier.reference, reference));
  if (dossier.rdv && (dossier.rdv.points || []).length) {
    sheet.appendChild(el('h3', null, 'À aborder'));
    const list = el('ul');
    dossier.rdv.points.forEach((point) => {
      list.appendChild(el('li', null, point.texte || point));
    });
    sheet.appendChild(list);
  }
  (dossier.sections || []).forEach((section) => {
    sheet.appendChild(el('h3', null, section.titre));
    const list = el('ul');
    (section.points || []).forEach((point) => {
      list.appendChild(el('li', null, point));
    });
    sheet.appendChild(list);
  });
  if ((dossier.documents || []).length) {
    sheet.appendChild(el('h3', null, 'Documents'));
    const documents = el('div', 'rk-docs');
    dossier.documents.forEach((file) => {
      const link = el('a');
      const icon = el('i');
      icon.appendChild(createIcon('fichier'));
      link.appendChild(icon);
      link.appendChild(document.createTextNode(file.nom));
      link.href = file.lien;
      link.target = '_blank';
      link.rel = 'noopener';
      documents.appendChild(link);
    });
    sheet.appendChild(documents);
  }
}
function openFullPacingDossier(dossier) {
  rkOpenSheetModal({
    title: dossier.titre,
    subtitle: dossier.rdv ? dossier.rdv.quand : '',
    fill: (sheet) => {
      pacingDossierSheetBody(sheet, dossier);
    },
  });
}
function pacingDossierChip(point) {
  const chip = el('button');
  const icon = el('i');
  chip.type = 'button';
  icon.appendChild(createIcon(point.icone || 'checks'));
  chip.appendChild(icon);
  chip.appendChild(document.createTextNode(point.court || point));
  chip.onclick = () => {
    rkOpenSheetModal({
      title: point.court || 'À aborder',
      subtitle: 'À aborder',
      fill: (sheet) => {
        sheet.appendChild(el('p', null, point.texte || point));
      },
    });
  };
  return chip;
}
function pacingDossierPlace(rdv) {
  const place = el('span', 'ds-lieu');
  const piece = (iconName, text) => {
    const item = el('span');
    item.appendChild(createIcon(iconName));
    item.appendChild(document.createTextNode(text));
    place.appendChild(item);
  };
  if (rdv.heure)
    piece(
      'agenda',
      rkShortDate(rdv.heure, 'heure') + (rdv.dans >= 0 ? ' · ' + rkShortDate(rdv.date, 'rel') : '')
    );
  if (rdv.role) piece('rk-stetho', rdv.role);
  if (rdv.telephone) piece('rk-tel', 'par téléphone');
  if (rdv.lieu) piece('rk-epingle', rdv.lieu);
  if (rdv.trajet_min) piece('voiture', rdv.trajet_min + ' min en voiture');
  return place;
}
function pacingDossierAppointment(dossier) {
  const row = el('div', 'ds-rdv');
  row.appendChild(rkDateLeaf(dossier.rdv.date));
  const textBox = el('div', 'ds-tx');
  const name = el('div', 'ds-nom');
  const button = rkButton('Dossier complet', {
    primary: true,
    onClick: () => {
      openFullPacingDossier(dossier);
    },
  });
  name.appendChild(
    el('b', null, dossier.rdv.nom || dossier.rdv.titre.replace(/^rendez-vous chez /i, ''))
  );
  name.appendChild(button);
  textBox.appendChild(name);
  textBox.appendChild(pacingDossierPlace(dossier.rdv));
  if ((dossier.rdv.points || []).length) {
    textBox.appendChild(el('small', 'ds-lib', 'À aborder'));
    const points = el('div', 'ds-pts rk-docs');
    dossier.rdv.points.forEach((point) => {
      points.appendChild(pacingDossierChip(point));
    });
    textBox.appendChild(points);
  }
  row.appendChild(textBox);
  if (dossier.rdv.lat != null)
    row.appendChild(
      carRenderMap(
        { lat: dossier.rdv.lat, lon: dossier.rdv.lon },
        { point: true, lien: safeUrl(dossier.rdv.itineraire), aide: 'Voir le trajet sur la carte' }
      )
    );
  return row;
}
function pacingExternalLink(text) {
  const marker = el('span', 'ag-lh');
  marker.appendChild(el('small', null, text + ' ↗'));
  return marker;
}
function pacingOpenLink(url) {
  return () => {
    window.open(url, '_blank', 'noopener');
  };
}
function pacingDossierSectionRow(section) {
  const count = (section.points || []).length;
  const row = rkListRow({
    picture: section.icone || 'fichier',
    title: section.titre,
    subtitle: count ? count + (count > 1 ? ' points' : ' point') : null,
    onOpen: () => {
      rkOpenSheetModal({
        title: section.titre,
        subtitle: 'Dossier pour le médecin',
        fill: (sheet) => {
          const list = el('ul');
          (section.points || []).forEach((point) => {
            list.appendChild(el('li', null, point));
          });
          sheet.appendChild(list);
        },
      });
    },
  });
  row.title = section.resume || '';
  return row;
}
function pacingDossierDocumentsRow(documents) {
  return rkListRow({
    picture: 'fichier',
    title: 'Documents',
    subtitle: documents.length + (documents.length > 1 ? ' fichiers' : ' fichier'),
    onOpen: () => {
      rkOpenSheetModal({
        title: 'Documents',
        subtitle: 'Dossier pour le médecin',
        fill: (sheet) => {
          const list = el('ul', 'rk-liste');
          documents.forEach((file) => {
            const url = safeUrl(file.lien);
            if (url)
              list.appendChild(
                rkListRow({ picture: 'fichier', title: file.nom, onOpen: pacingOpenLink(url) })
              );
          });
          sheet.appendChild(list);
        },
      });
    },
  });
}
function renderPacingDossierBlock(dossier) {
  PACING_FOLDER_DATA = dossier;
  const dossierCard = el('div', 'carte rk-pc rk-pc-dos');
  pacingHeader(dossierCard, dossier);
  if (dossier.rdv) dossierCard.appendChild(pacingDossierAppointment(dossier));
  const list = el('ul', 'rk-liste');
  (dossier.sections || []).forEach((section) => {
    list.appendChild(pacingDossierSectionRow(section));
  });
  const reference = dossier.reference && safeUrl(dossier.reference.lien);
  if (reference)
    list.appendChild(
      rkListRow({
        picture: 'rk-ordo',
        title: dossier.reference.titre,
        trailing: pacingExternalLink('Google Docs'),
        onOpen: pacingOpenLink(reference),
      })
    );
  if ((dossier.documents || []).length)
    list.appendChild(pacingDossierDocumentsRow(dossier.documents));
  dossierCard.appendChild(list);
  return dossierCard;
}
const PACING_VISUAL_WIDTH_PX = 220;
const PACING_VISUAL_HEIGHT_PX = 66;
const PACING_VISUAL_COURSE_BAR_HEIGHTS_PX = [18, 28, 38, 48, 58];
const PACING_VISUAL_DEFAULT_ZONES_BELOW = 2;
const PACING_VISUAL_DEFAULT_GRID = { litColumns: 3, columns: 4, litRows: 2, rows: 2 };
const PACING_VISUAL_WEEK_DAYS = 7;
const PACING_VISUAL_OFFSETS_PX = { course: 6, renfo: 4, marche: 12, souffle: 7, soutenu: 24 };
const PACING_VISUAL_ZONE_PITCH_PX = 44.6;
const PACING_VISUAL_ZONE_WIDTH_PX = 41.6;
const PACING_VISUAL_ZONE_RADIUS_PX = 5;
const PACING_VISUAL_GRID_GAP_PX = 8;
const PACING_VISUAL_GRID_HEIGHT_PX = 60;
const PACING_VISUAL_GRID_TOP_PX = 6;
const PACING_VISUAL_TILE_RADIUS_PX = 6;
const PACING_VISUAL_DAY_PITCH_PX = 31.9;
const PACING_VISUAL_DAY_WIDTH_PX = 28.6;
const PACING_VISUAL_DAY_RADIUS_PX = 5;
const PACING_VISUAL_STEP_BAR_MIN_PX = 5;
const PACING_VISUAL_STEP_BAR_MAX_PX = 50;
const PACING_VISUAL_EMPTY_DAY_Y_PX = 61;
const PACING_VISUAL_EMPTY_DAY_HEIGHT_PX = 5;
const PACING_VISUAL_EMPTY_DAY_RADIUS_PX = 2.5;
const PACING_VISUAL_LEGEND_TOP_Y_PX = 10;
const PACING_VISUAL_WAVE_MID_Y_PX = 33;
const PACING_VISUAL_WAVE_AMPLITUDE_PX = 24;
const PACING_VISUAL_WAVE_HALF_TURNS = 6;
function pacingVisualBlock(chart, { x, y, width, height, radius, cls, help }) {
  const block = svg('rect', { x, y, width, height, rx: radius, class: cls });
  if (help) {
    const title = svg('title', {});
    title.textContent = help;
    block.appendChild(title);
  }
  chart.appendChild(block);
}
function pacingVisualLegend(chart, { x, y, text, alignEnd }) {
  const node = svg('text', { x, y, class: 'leg' });
  if (alignEnd) node.setAttribute('text-anchor', 'end');
  node.textContent = text;
  chart.appendChild(node);
}
function pacingVisualRunning(chart, thresholdBlock) {
  const heights = PACING_VISUAL_COURSE_BAR_HEIGHTS_PX;
  const below =
    thresholdBlock.zones_sous_seuil == null
      ? PACING_VISUAL_DEFAULT_ZONES_BELOW
      : thresholdBlock.zones_sous_seuil;
  heights.forEach((height, i) => {
    pacingVisualBlock(chart, {
      x: i * PACING_VISUAL_ZONE_PITCH_PX,
      y: PACING_VISUAL_HEIGHT_PX - height,
      width: PACING_VISUAL_ZONE_WIDTH_PX,
      height,
      radius: PACING_VISUAL_ZONE_RADIUS_PX,
      cls: i < below ? 'on' : 'off',
    });
  });
}
function pacingVisualGridFromWire([litColumns, columns, litRows, rows]) {
  return { litColumns, columns, litRows, rows };
}
function pacingVisualStrength(chart, item) {
  const { litColumns, columns, litRows, rows } = item.grille
    ? pacingVisualGridFromWire(item.grille)
    : PACING_VISUAL_DEFAULT_GRID;
  const gap = PACING_VISUAL_GRID_GAP_PX;
  const tileWidth = (PACING_VISUAL_WIDTH_PX - gap * (columns - 1)) / columns;
  const cellHeight = (PACING_VISUAL_GRID_HEIGHT_PX - gap * (rows - 1)) / rows;
  for (let row = 0; row < rows; row++)
    for (let column = 0; column < columns; column++)
      pacingVisualBlock(chart, {
        x: column * (tileWidth + gap),
        y: PACING_VISUAL_GRID_TOP_PX + row * (cellHeight + gap),
        width: tileWidth,
        height: cellHeight,
        radius: PACING_VISUAL_TILE_RADIUS_PX,
        cls: column < litColumns && row < litRows ? 'on' : 'peu',
      });
}
function pacingVisualWalking(chart, thresholdBlock) {
  const steps = thresholdBlock.pas || [];
  const maxSteps = Math.max.apply(null, steps.map((dayEntry) => dayEntry.pas).concat([1]));
  for (let i = 0; i < PACING_VISUAL_WEEK_DAYS; i++) {
    const day = steps[i - (PACING_VISUAL_WEEK_DAYS - steps.length)];
    if (day) {
      const barHeight = Math.max(
        PACING_VISUAL_STEP_BAR_MIN_PX,
        (day.pas / maxSteps) * PACING_VISUAL_STEP_BAR_MAX_PX
      );
      pacingVisualBlock(chart, {
        x: i * PACING_VISUAL_DAY_PITCH_PX,
        y: PACING_VISUAL_HEIGHT_PX - barHeight,
        width: PACING_VISUAL_DAY_WIDTH_PX,
        height: barHeight,
        radius: PACING_VISUAL_DAY_RADIUS_PX,
        cls: 'on',
        help: rkShortDate(day.date) + ' : ' + formatNumber(day.pas) + ' pas',
      });
    } else
      pacingVisualBlock(chart, {
        x: i * PACING_VISUAL_DAY_PITCH_PX,
        y: PACING_VISUAL_EMPTY_DAY_Y_PX,
        width: PACING_VISUAL_DAY_WIDTH_PX,
        height: PACING_VISUAL_EMPTY_DAY_HEIGHT_PX,
        radius: PACING_VISUAL_EMPTY_DAY_RADIUS_PX,
        cls: 'off',
      });
  }
  pacingVisualLegend(chart, {
    x: PACING_VISUAL_WIDTH_PX,
    y: PACING_VISUAL_LEGEND_TOP_Y_PX,
    text: 'pas, 7 jours',
    alignEnd: true,
  });
}
function pacingVisualBreathing(chart) {
  let path = 'M0 ' + PACING_VISUAL_WAVE_MID_Y_PX;
  for (let x = 2; x <= PACING_VISUAL_WIDTH_PX; x += 2)
    path +=
      ' L' +
      x +
      ' ' +
      (
        PACING_VISUAL_WAVE_MID_Y_PX -
        PACING_VISUAL_WAVE_AMPLITUDE_PX *
          Math.sin((x / PACING_VISUAL_WIDTH_PX) * PACING_VISUAL_WAVE_HALF_TURNS * Math.PI)
      ).toFixed(1);
  chart.appendChild(
    svg('path', {
      d:
        path +
        ' L' +
        PACING_VISUAL_WIDTH_PX +
        ' ' +
        PACING_VISUAL_HEIGHT_PX +
        ' L0 ' +
        PACING_VISUAL_HEIGHT_PX +
        ' Z',
      class: 'aire',
    })
  );
  chart.appendChild(svg('path', { d: path, class: 'onde' }));
}
const PACING_VISUAL_BY_CATEGORY = {
  course: pacingVisualRunning,
  renfo: pacingVisualStrength,
  marche: pacingVisualWalking,
  souffle: pacingVisualBreathing,
};
function pacingMetricVisual(item, thresholdBlock) {
  const draw = PACING_VISUAL_BY_CATEGORY[item.cat];
  if (!draw) return null;
  const chart = svg('svg', {
    viewBox: '0 0 ' + PACING_VISUAL_WIDTH_PX + ' ' + PACING_VISUAL_HEIGHT_PX,
    class: 'rk-pc-viz',
    preserveAspectRatio: 'xMinYMax meet',
    'aria-hidden': 'true',
  });
  draw(chart, item.cat === 'renfo' ? item : thresholdBlock);
  chart.style.setProperty(
    '--vy',
    (PACING_VISUAL_OFFSETS_PX[item.cat] || 0) / PACING_VISUAL_WIDTH_PX
  );
  return chart;
}
const PACING_PROGRAMME_TONES = {
  course: 'rk-c-orange',
  renfo: 'rk-sc-muscu',
  marche: 'd-pas',
  souffle: 'd-vfc',
  soutenu: 'd-charge',
};
const PACING_THRESHOLD_TARGET_DAYS_DEFAULT = 21;
const PACING_FREQUENCY_SEPARATOR = ' · ';
const PACING_PROGRAMME_ICONS = {
  course: 'rk-course',
  renfo: 'rk-halt',
  marche: 'rk-pas',
  souffle: 'rk-coeur',
  soutenu: 'rk-eclair',
};
function pacingStageHeld(days, target) {
  return target > 0 && days >= target;
}
function pacingThresholdHead(thresholdBlock) {
  const head = el('div', 'haut');
  const days = thresholdBlock.jours_sans || 0;
  const target = thresholdBlock.cible || PACING_THRESHOLD_TARGET_DAYS_DEFAULT;
  const held = pacingStageHeld(days, target);
  head.appendChild(
    sportRenderRing({
      done: days,
      total: target,
      label: days,
      sublabel: held ? (days > 1 ? 'jours' : 'jour') : 'sur ' + target,
      ariaLabel: days + ' jours sans malaise, ' + (held ? 'palier tenu' : 'sur ' + target),
      className: 'anneau',
    })
  );
  const textBox = el('div', 'tx');
  textBox.appendChild(el('b', null, 'Sans malaise post-effort'));
  const details = [];
  if (thresholdBlock.depuis)
    details.push(
      (new Date(thresholdBlock.depuis + 'T12:00:00') > new Date() ? 'Commence le ' : 'Depuis le ') +
        rkShortDate(thresholdBlock.depuis)
    );
  if (held) details.push('Palier tenu');
  if (thresholdBlock.suivant) details.push('Prochain : ' + thresholdBlock.suivant);
  const detailEl = el('span', null, details.join(' · '));
  if (thresholdBlock.dernier_mpe)
    detailEl.title = 'Dernier malaise le ' + rkShortDate(thresholdBlock.dernier_mpe);
  textBox.appendChild(detailEl);
  head.appendChild(textBox);
  return head;
}
function pacingProgrammeText(item) {
  return {
    word: item.court || item.comment,
    frequencyText: pacingUpdate(item.combien).replace(', ', PACING_FREQUENCY_SEPARATOR),
  };
}
function pacingHeavyDaysNote(thresholdBlock) {
  const { chargees: done, chargees_max: max } = thresholdBlock;
  const plural = done > 1 ? 's' : '';
  return done + ' journée' + plural + ' chargée' + plural + ' sur 7 jours, ' + max + ' au plus';
}
function pacingProgrammeCell(item) {
  const { frequencyText } = pacingProgrammeText(item);
  const split = frequencyText.indexOf(PACING_FREQUENCY_SEPARATOR);
  const duration = split > 0 ? frequencyText.slice(split + PACING_FREQUENCY_SEPARATOR.length) : '';
  return {
    libelle: item.titre || item.quoi,
    valeur: split > 0 ? frequencyText.slice(0, split) : frequencyText,
    note: duration,
    ico: PACING_PROGRAMME_ICONS[item.cat] || 'activite',
    teinte: PACING_PROGRAMME_TONES[item.cat] || 'rk-bleu',
    sans_visuel: true,
  };
}
function pacingHeavyDaysBars(days) {
  const chart = rkMiniBars(
    days.map((day) => day.min),
    { count: days.length, strong: days.map((day) => day.lourd) }
  );
  if (chart)
    chart.querySelectorAll('.rk-mb-r>span').forEach((bar, i) => {
      bar.title =
        rkShortDate(days[i].date) +
        ' : ' +
        (days[i].min == null ? 'pas de relevé' : rkMinutes(days[i].min)) +
        (days[i].lourd ? ', journée chargée' : '');
    });
  return chart;
}
function pacingProgrammeDecorate(kpi, item, thresholdBlock) {
  const bars = item.cat === 'soutenu' && pacingHeavyDaysBars(thresholdBlock.charge7 || []);
  const visual = bars ? null : pacingMetricVisual(item, thresholdBlock);
  const iconEl = kpi.querySelector('.rk-kpi-ic');
  const tone = PACING_PROGRAMME_TONES[item.cat] || 'rk-bleu';
  const { word, frequencyText } = pacingProgrammeText(item);
  if (iconEl) {
    iconEl.classList.add('rk-lc-ic');
    iconEl.style.setProperty('--ic', 'var(--' + tone + ')');
  }
  if (bars) {
    kpi.style.setProperty('--t', 'var(--' + tone + ')');
    kpi.appendChild(bars);
  }
  if (visual) {
    const zone = el('div', 'rk-viz rk-pcj-w prog');
    zone.style.setProperty('--su', 'var(--' + tone + ')');
    zone.appendChild(visual);
    kpi.appendChild(zone);
  }
  if (
    item.comment ||
    word ||
    (item.cat === 'course' && thresholdBlock.seuil) ||
    (item.cat === 'soutenu' && thresholdBlock.charge7)
  )
    rkMakeFocusableAction(kpi, () => {
      rkOpenSheetModal({
        title: item.quoi,
        subtitle: thresholdBlock.nom,
        fill: (sheet) => {
          sheet.appendChild(el('p', null, frequencyText + '.'));
          if (word) sheet.appendChild(el('p', null, word));
          if (item.comment && item.comment !== word) sheet.appendChild(el('p', null, item.comment));
          if (item.cat === 'course' && thresholdBlock.seuil)
            sheet.appendChild(el('p', null, 'Seuil cardiaque : ' + thresholdBlock.seuil + ' bpm'));
          if (item.cat === 'soutenu' && thresholdBlock.charge7)
            sheet.appendChild(el('p', null, pacingHeavyDaysNote(thresholdBlock)));
        },
      });
    });
}
function pacingProgrammeBanner(thresholdBlock, weeks) {
  const banner = rkKpiBanner(
    weeks.map((item) => pacingProgrammeCell(item)),
    'pacing'
  );
  banner.classList.add('plat');
  banner.querySelectorAll('.rk-kpi').forEach((kpi, i) => {
    pacingProgrammeDecorate(kpi, weeks[i], thresholdBlock);
  });
  return banner;
}
function openPacingRules(thresholdBlock) {
  const rules = (thresholdBlock.regles || []).slice();
  if (thresholdBlock.a_eviter) rules.unshift(['À éviter', thresholdBlock.a_eviter]);
  rkOpenSheetModal({
    title: 'Règles du palier',
    subtitle: thresholdBlock.nom,
    fill: (sheet) => {
      const list = el('div', 'rk-pc-regles');
      rules.forEach(([title, text]) => {
        const rule = el('div');
        const sentence = pacingUpdate(text);
        rule.appendChild(el('b', null, title));
        rule.appendChild(el('p', null, sentence.charAt(0).toUpperCase() + sentence.slice(1)));
        list.appendChild(rule);
      });
      sheet.appendChild(list);
    },
  });
}
function pacingRulesRow(thresholdBlock) {
  const list = el('ul', 'rk-liste rk-pc-regle');
  const avoid = String(thresholdBlock.a_eviter || '').split(/[,:.]/)[0];
  list.appendChild(
    rkListRow({
      picture: 'rk-bouclier',
      title: 'Règles du palier',
      subtitle: avoid ? 'À éviter : ' + avoid.charAt(0).toLowerCase() + avoid.slice(1) : '',
      onOpen: () => {
        openPacingRules(thresholdBlock);
      },
    })
  );
  return list;
}
function renderPacingThresholdBlock(thresholdBlock) {
  const thresholdCard = el('div', 'carte rk-pc rk-pc-palier');
  pacingHeader(thresholdCard, thresholdBlock);
  thresholdCard.appendChild(pacingThresholdHead(thresholdBlock));
  const weeks = thresholdBlock.semaine || [];
  if (weeks.length) thresholdCard.appendChild(pacingProgrammeBanner(thresholdBlock, weeks));
  thresholdCard.appendChild(pacingRulesRow(thresholdBlock));
  return thresholdCard;
}
