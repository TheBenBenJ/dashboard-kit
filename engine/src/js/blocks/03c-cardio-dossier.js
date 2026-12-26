/* « Ta récupération » (recovery index, night markers, easy-pace heart rate curve), the doctor's
   dossier and the tiered programme of Pacing. Exports the render* functions of 00-registry.js
   and the night helpers that 03b reads (cardioZone, cardioFormatNumber, cardioNightText,
   cardioDrawingHeightPx, CARDIO_GREY_NIGHT_TEXTS, CARDIO_DEFAULT_HEIGHT_PX, openFullPacingDossier);
   depends on core/, 00-charts, 02-home-sports (sportRenderRing), 03a, 03b, 03f (rkMonthHitZone)
   and 04-car (carRenderMap). */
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
/** Drawing widths below which the curve takes its narrow, then medium height. */
const CARDIO_CURVE_NARROW_BELOW_PX = 480;
const CARDIO_CURVE_MEDIUM_BELOW_PX = 640;
const CARDIO_CURVE_HEIGHT_NARROW_PX = 210;
const CARDIO_CURVE_HEIGHT_MEDIUM_PX = 250;
const CARDIO_CURVE_HEIGHT_WIDE_PX = 280;
const CARDIO_CURVE_REST_LABEL_GAP_PX = 10;
const CARDIO_CURVE_BASE_LABEL_GAP_PX = 12;
/** The bottom margin leaves room for the « repos » lane when there are recovery days. */
const CARDIO_CURVE_MARGIN_BOTTOM_WITH_REST_PX = 42;
const CARDIO_CURVE_MARGIN_BOTTOM_PX = 24;
const CARDIO_CURVE_SCALE_PADDING_BPM = 5;
const CARDIO_CURVE_SCALE_STEP_BPM = 10;
const CARDIO_CURVE_SCALE_WIDE_STEP_BPM = 20;
/** Under this gap between two 10-bpm grid lines, the grid goes to 20 bpm. */
const CARDIO_CURVE_GRID_MIN_GAP_PX = 24;
const CARDIO_CURVE_AXIS_LABEL_GAP_PX = 6;
/** Moves a text down so that it is centred on its line. */
const CARDIO_CURVE_LABEL_BASELINE_PX = 4;
const CARDIO_CURVE_VALUE_MIN_Y_PX = 11;
const CARDIO_CURVE_VALUE_RISE_PX = 11;
/** Two value labels closer than this (sideways and vertically) would touch: the older one goes. */
const CARDIO_CURVE_VALUE_MIN_GAP_PX = 6;
const CARDIO_CURVE_VALUE_MIN_ROW_GAP_PX = 15;
const CARDIO_CURVE_DATE_MIN_GAP_PX = 8;
const CARDIO_CURVE_DATE_BOTTOM_GAP_PX = 6;
const CARDIO_CURVE_REST_LANE_OFFSET_PX = 8;
const CARDIO_CURVE_REST_LABEL_BASELINE_PX = 8;
const CARDIO_CURVE_REST_MARK_WIDTH_PX = 4;
const CARDIO_CURVE_REST_MARK_HEIGHT_PX = 9;
/** Hover zones reach past the plot so that the first and last runs and their labels are caught. */
const CARDIO_CURVE_ZONE_SIDE_OVERSHOOT_PX = 6;
const CARDIO_CURVE_ZONE_TOP_OVERSHOOT_PX = 14;

/**
 * Tooltip text of one run on the easy-pace curve.
 * @param {object} run The run wire entry (date, allure_s, fc, estime, methode).
 * @returns {string} The text.
 */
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

/**
 * Compact label of a set of days, « 11 – 13 nov. » (« Dates » charter).
 * @param {Array<string>} days ISO days in order.
 * @returns {string} The label, empty without days.
 */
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

/**
 * Appends an SVG text node.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} spec x, y, text, anchor (text-anchor, optional) and cls (optional).
 * @returns {SVGElement} The text node.
 */
function cardioSvgText(chart, { x, y, text, anchor, cls }) {
  const node = svg('text', { x: x.toFixed(1), y: y.toFixed(1), class: cls || '' });
  if (anchor) node.setAttribute('text-anchor', anchor);
  node.textContent = text;
  chart.appendChild(node);
  return node;
}

/**
 * Hover zone of a recovery drawing: an invisible rectangle over one night or day that shows
 * its bubble. Shared with 03b, so that every drawing of « Ta récupération » answers the same way.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} spec x, width, height, text and tooltip (from attachTooltip).
 */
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

/**
 * Layout of the easy-pace curve: margins, plot size, time range and value scale.
 * @param {object} easyHeart The easy-heart wire block (recup, sorties, base, debut, fin).
 * @param {number} width Drawing width.
 * @param {number|null} viewHeight Drawing height, or null for a width-based default.
 * @returns {object} The frame used by the cardioCurve* helpers.
 */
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

/**
 * Horizontal position of a day on the curve.
 * @param {object} frame From cardioCurveFrame.
 * @param {string} isoDay Day as YYYY-MM-DD.
 * @returns {number} x in px.
 */
function cardioCurveX(frame, isoDay) {
  return (
    frame.marginLeft +
    ((Date.parse(isoDay + 'T12:00:00') - frame.startTime) /
      (frame.endTime - frame.startTime || 1)) *
      frame.plotWidth
  );
}

/**
 * Vertical position of a heart rate on the curve.
 * @param {object} frame From cardioCurveFrame.
 * @param {number} value Heart rate at 6:30.
 * @returns {number} y in px.
 */
function cardioCurveY(frame, value) {
  return (
    frame.marginTop +
    frame.plotHeight -
    ((value - frame.scaleBottom) / (frame.scaleTop - frame.scaleBottom || 1)) * frame.plotHeight
  );
}

/**
 * Grid, labels and the baseline in dashed grey, labelled in the margin, never a band.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} frame From cardioCurveFrame.
 */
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

/**
 * Segments between consecutive runs (dashed after a long gap) and one dot per run.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} frame From cardioCurveFrame.
 */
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

/**
 * The value above its point, from the last run: one that would touch its neighbour is left to
 * the bubble.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} frame From cardioCurveFrame.
 */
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
    /* after a fall the line comes down on the dot: the value stands at its right, clear of it */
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

/**
 * The dates of the axis under their points, never touching.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} frame From cardioCurveFrame.
 */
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

/**
 * Recovery days, with no run, in their lane under the curve.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} frame From cardioCurveFrame.
 */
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

/**
 * Hover zones, one per run, from the middle of the gap before it to the middle of the gap after.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} frame From cardioCurveFrame.
 * @param {object} tooltip From attachTooltip.
 */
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

/**
 * The easy-pace curve: one point per measured run over the last 6 weeks, at its date (scaled time
 * axis), the baseline in grey dashes written in the margin, no target band.
 * @param {object} spec block (easy-heart wire block), width, height (optional) and tooltip
 *   (optional, from attachTooltip).
 * @returns {SVGElement} The chart.
 */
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

/**
 * Splits a text into one paragraph per sentence in a sheet.
 * @param {HTMLElement} sheet Sheet area.
 * @param {string} text The text.
 */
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

/**
 * Opens the sheet that explains where the base heart rate comes from.
 * @param {object} easyHeart The easy-heart wire block (titre, pourquoi).
 */
function openCardioBaseModal(easyHeart) {
  rkOpenSheetModal({
    title: 'Ta base',
    subtitle: easyHeart.titre,
    fill: (sheet) => {
      cardioAppendSentences(sheet, easyHeart.pourquoi);
    },
  });
}

/**
 * Rows of the run-by-run sheet, most recent first.
 * @param {object} easyHeart The easy-heart wire block (sorties).
 * @returns {Array<SheetRow>} Rows labelled by date, with the run's summary as value.
 */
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

/**
 * Opens the run-by-run sheet.
 * @param {object} easyHeart The easy-heart wire block (titre, base, sorties).
 */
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

/* « Ta récupération ». The Pacing programme header: today's index in the ring, recovery lime green,
 status dot on its corner; status, overall conclusion and what drives it; running advice separate,
 in grey; its last days on the right. Then the five night markers, each with a drawing of its last
 nights in its data-type colour (night heart rate as dotted curve, HRV as area, deep sleep as bars,
 recharge as stems, stress as deviations from baseline), grey dashed baseline, last night solid,
 uncomputed or incomplete night in grey, nothing for a night without watch; value, baseline and
 status dot below, each cell opens a sheet. Resting HR and respiration as extras. Easy-pace heart
 rate collapsed below, like « Règles du palier »; « Le kilomètre test » in the header opens it.
 Data: easy_heart_block (build/health/easy_hr.py). */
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
/** What a night drawn grey (no value) says, by its wire state `nuit`; 03b reads it too. */
const CARDIO_GREY_NIGHT_TEXTS = {
  'pas calculée': 'nuit pas encore calculée',
  incomplète: 'nuit incomplète : montre retirée',
};
/* The drawings fill their cell's height (112 px; 84 px on a phone):, « beaucoup plus de place ». */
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
/** Room above and below the readings, so that the glowing dot and bar tops are not cut. */
const CARDIO_MINI_PLOT_PADDING_PX = 8;
const CARDIO_MINI_NIGHTS_DEFAULT = 14;
/** A reading is drawn in the middle of its night's slot. */
const CARDIO_HALF_SLOT = 0.5;
/** Rounded bars across the width with an airy 4 px gap. */
const CARDIO_BAR_GAP_PX = 4;
const CARDIO_MINI_BAR_MIN_WIDTH_PX = 3;
/** A bar's corner radius is at most its width divided by this. */
const CARDIO_BAR_WIDTH_PER_RADIUS = 3;
const CARDIO_MINI_BAR_RADIUS_MAX_PX = 5;
const CARDIO_MINI_GAP_RADIUS_MAX_PX = 4;
const CARDIO_MINI_BAR_MIN_HEIGHT_PX = 3;
const CARDIO_MINI_LONE_DOT_PX = 3.2;
const CARDIO_MINI_CURVE_GLOW_PX = 3.5;
/** Half-height and corner radius of the soft translucent baseline ribbon behind curves. */
const CARDIO_MINI_BASE_BAND_HALF_PX = 9;
const CARDIO_MINI_BASE_ZONE_RADIUS_PX = 6;
/** Sequence counter for horizontal baseline fade gradients. */
let cardioBaselineGradientSeq = 0;
/** Zoom of the bars and stems: room under the lowest value and over the highest, as a share of
 * their spread (a flat series spreads over a fifth of its value). */
const CARDIO_ZOOM_FLAT_SPREAD_SHARE = 0.2;
const CARDIO_ZOOM_BELOW_SHARE = 0.7;
const CARDIO_ZOOM_ABOVE_SHARE = 0.1;
/** Scale of the dots and areas: padding of at least 1.5 (value units) or 12 % of the spread. */
const CARDIO_MINI_MIN_PADDING = 1.5;
const CARDIO_MINI_PADDING_SHARE = 0.12;
/** Scale of the stress deviations: the second-largest deviation with 20 % of room, at least 3,
 * and the other side of the baseline gets at least 35 % of it. */
const CARDIO_MINI_ROBUST_MAX_GAIN = 1.2;
const CARDIO_MINI_MIN_SPREAD = 3;
const CARDIO_MINI_OPPOSITE_SPREAD_SHARE = 0.35;

/**
 * Height a night drawing should take: its cell's height, or the default. The drawing fills its cell
 * yet still has a size before the cell is laid out; 03b sizes its own with it.
 * @param {HTMLElement} element The cell holding the drawing.
 * @returns {number} Height in px.
 */
function cardioDrawingHeightPx(element) {
  const height = element && element.clientHeight;
  return height >= CARDIO_MIN_HEIGHT_PX ? height : CARDIO_DEFAULT_HEIGHT_PX;
}

/**
 * Formats a night value with its unit, so that the cells, bubbles and sheets (here and in 03b)
 * write the same figure the same way.
 * @param {string} key Marker key (profond, recharge, fc_sommeil, vfc, fc, respiration...).
 * @param {number|null} value The value.
 * @returns {string} The text, empty when there is no value.
 */
function cardioFormatNumber(key, value) {
  if (value == null) return '';
  if (key === 'profond') return rkMinutes(value * CARDIO_MINUTES_PER_HOUR);
  return (
    (key === 'recharge' ? '+' : '') + String(value).replace('.', ',') + (CARDIO_UNITS[key] || '')
  );
}

/**
 * Explains a night without a value, so that a missing reading says why (not computed yet,
 * watch off) instead of leaving a blank; 03b uses it too.
 * @param {string} nightValue The night state from the wire (`nuit`).
 * @returns {string} The text.
 */
function cardioNightText(nightValue) {
  return (
    CARDIO_GREY_NIGHT_TEXTS[nightValue] ||
    (nightValue === 'non portée' ? 'montre non portée' : 'pas de relevé')
  );
}

/* The drawings of the nights and of the index show the last 7 days; the sheets keep the 14.
 cardioZoomRange: the bars and stems start at the range of their own 7 values, not at zero, like the
 dots and the area, so a night's difference can be seen. */
const CARDIO_DAYS = 7;

/**
 * Keeps the last seven days of a marker's series.
 * @param {object} metric The `indice` wire block (dates, nuits, series, bases, historique).
 * @returns {object} The same shape, trimmed.
 */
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

/**
 * Value range of a drawing, widened so that a night's difference can be seen.
 * @param {Array<number>} values The values.
 * @returns {{bottom: number, top: number}} The range.
 */
function cardioZoomRange(values) {
  const bottom = Math.min.apply(null, values);
  const top = Math.max.apply(null, values);
  const spread = top - bottom || Math.max(1, top * CARDIO_ZOOM_FLAT_SPREAD_SHARE);
  return {
    bottom: Math.max(0, bottom - spread * CARDIO_ZOOM_BELOW_SHARE),
    top: top + spread * CARDIO_ZOOM_ABOVE_SHARE,
  };
}

/**
 * Vertical scale of a night drawing. One night far off (a fever) reaches the frame's edge instead
 * of flattening the others.
 * @param {object} spec shape, valueList, baseline, plotTop and plotBottom.
 * @returns {function(number): number} Value to y.
 */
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

/**
 * Corner radius of a bar: rounded, but never more than a third of a thin bar.
 * @param {number} barWidth Width of the bar in px.
 * @param {number} maxRadius Radius of a wide bar in px.
 * @returns {number} The radius in px.
 */
function cardioBarRadius(barWidth, maxRadius) {
  return Math.min(maxRadius, barWidth / CARDIO_BAR_WIDTH_PER_RADIUS);
}

/**
 * Appends a horizontal edge-faded gradient for a baseline hairline so it dissolves softly at
 * both ends instead of cutting starkly across the mini chart.
 * @param {SVGElement} chart Frame to append `<defs>` to.
 * @param {number} width Chart width in viewBox units.
 * @returns {string} `url(#cf-bf-...)`.
 */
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

/**
 * Draws the personal baseline without dashed lines: a soft frosted shelf under bars, a calm
 * translucent reference band behind curves, or a crisp solid faded center axis for stress
 * deviations.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} geometry Drawing geometry from cardioMiniChart.
 */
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

/**
 * Bars and stems of the night drawings: rounded top corners, flat bottom, today lit and glowing.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} geometry Drawing geometry from cardioMiniChart; `litFrom` lights every bar from
 *   that index on (the days since the run, 03b) instead of the last one alone.
 */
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

/**
 * One deviation bar of the stress drawing, sitting flush on the center baseline with rounded
 * outer tip.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} geometry Drawing geometry from cardioMiniChart.
 * @param {object} spec gapValue (night value), i (night index) and glass layer.
 */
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

/**
 * Deviations from the baseline (stress): flush bars rising above or dipping below the center
 * baseline.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} geometry Drawing geometry from cardioMiniChart.
 */
function cardioMiniGaps(chart, geometry) {
  const glass = barsGlassLayer(chart, { width: geometry.width, height: geometry.height });
  geometry.values.forEach((gapValue, i) => {
    if (gapValue != null) cardioMiniGap(chart, geometry, { gapValue, i, glass });
  });
}

/**
 * Smooth vertical-gradient area under one run of consecutive nights, melting into the glass card.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} geometry Drawing geometry from cardioMiniChart.
 * @param {Array<{index: number, x: number, y: number}>} run Consecutive points, at least two.
 * @param {string} areaFill SVG gradient `url(#...)`.
 */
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

/**
 * Splits a night series into consecutive measured runs of coordinates.
 * @param {object} geometry Drawing geometry from cardioMiniChart.
 * @returns {Array<Array<{index: number, x: number, y: number}>>} Measured runs.
 */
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

/**
 * Smooth glowing curve with vertical fade gradient for heart rate and HRV; missing nights cleanly
 * break the curve without dashed bridges, and tonight gets the ringed glass endpoint.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} geometry Drawing geometry from cardioMiniChart.
 */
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

/**
 * Hover zones of the night drawings, one per night.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} geometry Drawing geometry from cardioMiniChart.
 * @param {object} spec key, metric (trimmed) and tooltip.
 */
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

/**
 * Draws the baseline layer and the readings of a night drawing (bars, deviations or smooth curve).
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} spec shape, values, valueList, baseline, plot bounds, count, step, last, size.
 */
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

/**
 * One sign's last nights, `width` px wide (its cell's width, rkFitWidth), no text: smooth glowing
 * curve for heart and HRV, lit rounded-top bars for deep sleep and recharge, flush diverging bars
 * for stress; soft frosted baseline instead of dashed lines.
 * @param {object} spec key (marker), metric (the `indice` wire block), width, tooltip (optional)
 *   and height (optional, defaults to CARDIO_DEFAULT_HEIGHT_PX).
 * @returns {SVGElement} The chart.
 */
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
/** Today's value stays this far from the drawing's sides, and sits this far above its bar. */
const CARDIO_INDEX_VALUE_EDGE_PX = 10;
const CARDIO_INDEX_VALUE_RISE_PX = 5;
const CARDIO_INDEX_DATE_BOTTOM_GAP_PX = 4;
const CARDIO_INDEX_WIDTH_MIN_PX = 140;
const CARDIO_INDEX_WIDTH_DEFAULT_PX = 240;
const CARDIO_INDEX_HEIGHT_MIN_PX = 44;
const CARDIO_INDEX_HEIGHT_DEFAULT_PX = 52;
/** From this height the drawing shows its axis (value above today's bar, first and last dates). */
const CARDIO_INDEX_AXIS_FROM_HEIGHT_PX = 70;
const CARDIO_INDEX_TOP_WITH_AXIS_PX = 18;
const CARDIO_INDEX_BOTTOM_WITH_AXIS_PX = 20;
const CARDIO_INDEX_PADDING_PX = 3;
/** Size of the index drawing in the header of « Ta récupération ». */
const CARDIO_HEADER_INDEX_WIDTH_PX = 224;
const CARDIO_HEADER_INDEX_HEIGHT_PX = 94;
/** The ring has no figure while the index waits for the night: its label moves to the middle. */
const CARDIO_RING_PENDING_LABEL_Y_PX = 38;
/** Lets the sheet open before scrolling to « Le kilomètre test ». */
const CARDIO_SHEET_SCROLL_DELAY_MS = 60;

/**
 * Height of one bar of the recovery index drawing.
 * @param {number} value Index value.
 * @param {{bottom: number, top: number}} range Zoomed value range.
 * @param {number} plotHeight Drawing height available for the bars.
 * @returns {number} Bar height in px, at least 3.
 */
function cardioIndexBarHeight(value, range, plotHeight) {
  return Math.max(
    CARDIO_INDEX_BAR_MIN_HEIGHT_PX,
    ((value - range.bottom) / (range.top - range.bottom || 1)) * plotHeight
  );
}

/**
 * Labels of the recovery index drawing (home tile): today's value above its bar, the first and
 * last dates under the bars.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} geometry Drawing geometry from cardioMetricVisual.
 */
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

/**
 * Bars of the recovery index drawing: rounded top corners, flat bottom, today lit and glowing.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} geometry Drawing geometry from cardioMetricVisual.
 */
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

/**
 * Hover zones of the recovery index drawing, one per day.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} geometry Drawing geometry from cardioMetricVisual.
 * @param {object} tooltip From attachTooltip.
 */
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

/**
 * The index's last days in bars of the green of recovery, today in full; with an axis (the
 * vignette of the home): its value above it, the first and last dates under the bars.
 * @param {object} spec metric (the `indice` wire block), width, height, tooltip (optional) and
 *   axis (optional, defaults to true from 70 px high).
 * @returns {SVGElement} The chart.
 */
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

/**
 * Opens the easy-pace heart rate in a sheet: what it says, the curve and « Le kilomètre test » (a
 * button and a sheet like the other cards).
 * @param {object} easyHeart The easy-heart wire block.
 * @param {boolean} [toRule] True to bring « Le kilomètre test » into view.
 */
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

/** Name of each state of the index, as build/health/recovery.py writes it (INDEX_STATES). */
const CARDIO_INDEX_NAMES = {
  vert: 'Récupéré',
  ambre: 'Récupération en cours',
  rouge: 'À ménager',
};
/** Scores of a night marker that read as rested or as a signal; between the two, « entre ». */
const CARDIO_SCORE_RESTED = 100;
const CARDIO_SCORE_SIGNAL = 0;

/**
 * Zone of a past night's marker, from its score in the index.
 * @param {number|null} score Score, 0 to 100; null for a marker that has none.
 * @returns {string} The zone.
 */
function cardioZoneOfScore(score) {
  if (score == null) return '';
  if (score >= CARDIO_SCORE_RESTED) return 'repos';
  return score <= CARDIO_SCORE_SIGNAL ? 'signal' : 'entre';
}

/**
 * Keeps the days of the index up to one day, that day's figure becoming the current one.
 * @param {object} metric The `indice` wire block.
 * @param {number} day Index of the last day kept.
 * @returns {object} The same shape, ending on that day.
 */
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

/**
 * What the card shows: tonight's readings or, when there are none yet, those of the last known
 * night, dated. Today's advice stays today's.
 * @param {object} easyHeart The easy-heart wire block (indice, matin, conclusion).
 * @returns {object} The same block, or a copy on the last known night with `nuit_du` (ISO day).
 */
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

/**
 * Ring of the recovery index in the header.
 * @param {object} easyHeart The easy-heart wire block (indice, conclusion).
 * @returns {HTMLElement} The ring holder.
 */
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

/** Default all-rested summary string already conveyed by the ring and the night cells below. */
const CARDIO_ALL_RESTED_RE = /^sur \d+ repères, tous dans tes valeurs reposées$/i;

/**
 * Distills the daily running guidance into a short scannable cue next to the ring instead of a
 * long grey sentence.
 * @param {object} conclusion The `conclusion` wire block.
 * @param {boolean} hasTestLink True when the « Kilomètre test » button is shown next to it.
 * @returns {string} Short French cue (empty when nothing extra is needed).
 */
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

/**
 * Builds the compact « Kilomètre test » action link that opens the easy-pace sheet at the rule.
 * @param {object} easyHeart The easy-heart wire block.
 * @returns {HTMLButtonElement} The button.
 */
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

/**
 * Text of the header: crisp status title and a single short cue (with « Kilomètre test » when
 * relevant), keeping grey text minimal to the right of the ring.
 * @param {object} easyHeart The easy-heart wire block.
 * @returns {HTMLElement} The text box.
 */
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

/**
 * Header of the day view: ring, text and the last days of the index.
 * @param {HTMLElement} container Container to append the header to.
 * @param {object} easyHeart The easy-heart wire block.
 */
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

/**
 * Sentence that opens the sheet of one night marker.
 * @param {object} marker The marker wire entry (valeur, zone, note, base).
 * @param {object} night note (the marker's note in the index, when known), nightValue
 *   (`matin.nuit`) and nightDay (the day of a past night, when it is not tonight's).
 * @returns {string} The sentence.
 */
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

/**
 * Opens the sheet of one night marker: this night and the day-by-day values.
 * @param {object} marker The marker wire entry.
 * @param {object} easyHeart The easy-heart wire block.
 */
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

/**
 * Strips a trailing unit from the baseline when the main value already displays that same unit
 * (e.g. `56 bpm` + `base 56 bpm` becomes `base 56`).
 * @param {object} marker The marker wire entry (`cle`, `valeur`, `base`).
 * @returns {string} Compact baseline text without redundant unit.
 */
function cardioCompactBase(marker) {
  const base = marker.base || '';
  const unit = CARDIO_UNITS[marker.cle] || '';
  if (unit && base.endsWith(unit) && (marker.valeur || '').endsWith(unit))
    return base.slice(0, -unit.length);
  return base;
}

/**
 * Note beside or under the figure of a marker cell.
 * @param {object} marker The marker wire entry.
 * @param {object} night The `matin` wire block (nuit).
 * @returns {string} The note.
 */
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

/**
 * One night-marker cell: its drawing, name, figure and compact baseline; its sheet on click.
 * @param {object} marker The marker wire entry.
 * @param {object} easyHeart The easy-heart wire block.
 * @returns {HTMLElement} The cell.
 */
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

/**
 * « En complément » line: the extra markers, a clean row (they only count in the index via the
 * traffic light).
 * @param {Array<object>} extras Marker wire entries flagged `complement`.
 * @returns {HTMLElement} The line.
 */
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

/**
 * « Actualiser » button: nothing for the night, or not computed yet: re-read the readings once
 * the watch syncs to Garmin Connect.
 * @returns {Array<HTMLElement>} The button and its status note.
 */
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

/**
 * The night markers of the day view and their footer.
 * @param {HTMLElement} container Container to append to.
 * @param {object} easyHeart The block of the night shown (indice, matin, note_indice).
 * @param {object} tonight The wire block: tonight decides whether « Actualiser » is offered.
 */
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

/**
 * Header of the easy-pace sheet: advice, last run and the base heart rate (its sheet on click).
 * @param {object} easyHeart The easy-heart wire block.
 * @returns {HTMLElement} The header.
 */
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

/**
 * « Le kilomètre test » column: the rule, the runs without heart rate and the actions.
 * @param {object} easyHeart The easy-heart wire block.
 * @returns {HTMLElement} The column.
 */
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

/**
 * Easy-pace heart rate: header, curve and « Le kilomètre test ».
 * @param {object} easyHeart The easy-heart wire block.
 * @returns {HTMLElement} The content.
 */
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

/**
 * The « Sur la journée » panel: the index with its markers; the easy-pace heart rate alone when
 * there is no index.
 * @param {object} easyHeart The easy-heart wire block.
 * @returns {HTMLElement} The panel.
 */
function cardioDayPanel(easyHeart) {
  const panel = el('div', 'cf-vue-j');
  if (easyHeart.conclusion) {
    const shown = cardioShownNight(easyHeart);
    cardioHeader(panel, shown);
    cardioRenderBenchmarks(panel, shown, easyHeart);
  } else if (easyHeart.derniere) panel.appendChild(cardioEasyPaceContent(easyHeart));
  return panel;
}

/**
 * The « Dernière sortie » panel: the recovery after the last run.
 * @param {object} easyHeart The easy-heart wire block (apres_sortie).
 * @returns {HTMLElement} The panel.
 */
function cardioRunPanel(easyHeart) {
  const panel = el('div', 'cf-vue-s');
  panel.appendChild(renderPacingRecoveryBlock(easyHeart.apres_sortie, true));
  return panel;
}

/**
 * Shows one view of the card, building it on first use and remembering the choice. Drawn once
 * visible: the drawings are fitted to their cell's width (rkFitWidth).
 * @param {object} state card, panels and builders of the card.
 * @param {string} view View key (jour or sortie).
 */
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

/**
 * « Ta récupération » and the recovery after the last run were two cards: one card, a « Sur la
 * journée / Dernière sortie » switch under its title, the choice kept (rk-cf-vue).
 * @param {object} easyHeart The easy-heart wire block (conclusion, derniere, apres_sortie...).
 * @returns {HTMLElement} The card.
 */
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

/* Doctor's file: the appointment and what to bring up, summarized sections opening in a sheet, full
 dossier in one click for the consultation. */
let PACING_FOLDER_DATA = null;

/**
 * Link to the reference document at the top of the full dossier.
 * @param {object} reference The `reference` wire block (titre, sous), already checked for a
 *   safe url.
 * @param {string} url The safe url.
 * @returns {HTMLElement} The link.
 */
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

/**
 * Content of the full doctor's dossier sheet.
 * @param {HTMLElement} sheet Sheet area.
 * @param {object} dossier The dossier wire block (reference, rdv, sections, documents).
 */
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

/**
 * Opens the full doctor's dossier in a sheet; 03b opens it from an alert too, so that both
 * show the same dossier.
 * @param {object} dossier The dossier wire block.
 */
function openFullPacingDossier(dossier) {
  rkOpenSheetModal({
    title: dossier.titre,
    subtitle: dossier.rdv ? dossier.rdv.quand : '',
    fill: (sheet) => {
      pacingDossierSheetBody(sheet, dossier);
    },
  });
}

/**
 * A chip of the appointment's talking points, opening its text in a sheet.
 * @param {object|string} point The wire point (court, texte, icone) or a plain text.
 * @returns {HTMLElement} The chip.
 */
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

/**
 * Where and when of the appointment: time, who, by phone, place, drive time.
 * @param {object} rdv The `rdv` wire block (heure, date, dans, role, telephone, lieu, trajet_min).
 * @returns {HTMLElement} The line.
 */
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

/**
 * The appointment row: date leaf, title with the full-dossier button, place, talking points and
 * the map.
 * @param {object} dossier The dossier wire block (rdv).
 * @returns {HTMLElement} The row.
 */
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

/**
 * Right-aligned « Google Docs ↗ » marker of an external row.
 * @param {string} text Label.
 * @returns {HTMLElement} The marker.
 */
function pacingExternalLink(text) {
  const marker = el('span', 'ag-lh');
  marker.appendChild(el('small', null, text + ' ↗'));
  return marker;
}

/**
 * Click handler that opens an address in a new tab.
 * @param {string} url Address.
 * @returns {function(): void} The handler.
 */
function pacingOpenLink(url) {
  return () => {
    window.open(url, '_blank', 'noopener');
  };
}

/**
 * Row of one dossier section: the number of points under the title, the summary stays in the sheet.
 * @param {object} section The section wire entry (icone, titre, points, resume).
 * @returns {HTMLElement} The row.
 */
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

/**
 * Row of the documents to show a doctor: how many, each one a tap away in a sheet.
 * @param {Array<{nom: string, lien: string}>} documents The documents.
 * @returns {HTMLElement} The row.
 */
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

/**
 * Doctor's file block: the appointment, then one row per section, the reference document (a line
 * like the others) and the documents.
 * @param {object} dossier The dossier wire block (rdv, sections, reference, documents).
 * @returns {HTMLElement} The card.
 */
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
/** Strength grid drawn when the item has none: lit columns and rows out of all of them. */
const PACING_VISUAL_DEFAULT_GRID = { litColumns: 3, columns: 4, litRows: 2, rows: 2 };
const PACING_VISUAL_WEEK_DAYS = 7;
const PACING_VISUAL_OFFSETS_PX = { course: 6, renfo: 4, marche: 12, souffle: 7, soutenu: 24 };
/** Running: the watch's five zones, side by side. */
const PACING_VISUAL_ZONE_PITCH_PX = 44.6;
const PACING_VISUAL_ZONE_WIDTH_PX = 41.6;
const PACING_VISUAL_ZONE_RADIUS_PX = 5;
/** Strength: the grid of sets and exercises. */
const PACING_VISUAL_GRID_GAP_PX = 8;
const PACING_VISUAL_GRID_HEIGHT_PX = 60;
const PACING_VISUAL_GRID_TOP_PX = 6;
const PACING_VISUAL_TILE_RADIUS_PX = 6;
/** Walking and sustained effort: one column per day of the week. */
const PACING_VISUAL_DAY_PITCH_PX = 31.9;
const PACING_VISUAL_DAY_WIDTH_PX = 28.6;
const PACING_VISUAL_DAY_RADIUS_PX = 5;
const PACING_VISUAL_STEP_BAR_MIN_PX = 5;
const PACING_VISUAL_STEP_BAR_MAX_PX = 50;
/** A day without steps is a low stub at the bottom of the drawing. */
const PACING_VISUAL_EMPTY_DAY_Y_PX = 61;
const PACING_VISUAL_EMPTY_DAY_HEIGHT_PX = 5;
const PACING_VISUAL_EMPTY_DAY_RADIUS_PX = 2.5;
const PACING_VISUAL_LEGEND_TOP_Y_PX = 10;
/** Breathing: a sine wave of three periods (6 half-turns) around the middle line. */
const PACING_VISUAL_WAVE_MID_Y_PX = 33;
const PACING_VISUAL_WAVE_AMPLITUDE_PX = 24;
const PACING_VISUAL_WAVE_HALF_TURNS = 6;
/** Sustained effort: the second heavy day, three days after the first, when the stage allows
 * two. */

/**
 * Adds a rounded block to a programme drawing.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} spec x, y, width, height, radius, cls and help (optional tooltip text).
 */
function pacingVisualBlock(chart, { x, y, width, height, radius, cls, help }) {
  const block = svg('rect', { x, y, width, height, rx: radius, class: cls });
  if (help) {
    const title = svg('title', {});
    title.textContent = help;
    block.appendChild(title);
  }
  chart.appendChild(block);
}

/**
 * Adds a small legend text to a programme drawing.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} spec x, y, text and alignEnd (right-aligned when true).
 */
function pacingVisualLegend(chart, { x, y, text, alignEnd }) {
  const node = svg('text', { x, y, class: 'leg' });
  if (alignEnd) node.setAttribute('text-anchor', 'end');
  node.textContent = text;
  chart.appendChild(node);
}

/**
 * Course: the watch's five zones, lit up to the threshold.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} thresholdBlock The threshold wire block (zones_sous_seuil, seuil).
 */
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

/**
 * Names the four figures of a strength item's grid, which the wire sends as a list.
 * @param {Array<number>} grid The wire `grille`: [lit columns, columns, lit rows, rows].
 * @returns {{litColumns: number, columns: number, litRows: number, rows: number}} The grid.
 */
function pacingVisualGridFromWire([litColumns, columns, litRows, rows]) {
  return { litColumns, columns, litRows, rows };
}

/**
 * Strength: one row per set, one column per exercise; pale for what is optional.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} item The programme item (grille as [lit columns, columns, lit rows, rows]).
 */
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

/**
 * Walking: actual steps over the last 7 days.
 * @param {SVGElement} chart Frame to draw into.
 * @param {object} thresholdBlock The threshold wire block (pas).
 */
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

/**
 * Breathing: slow breathing, as a wave.
 * @param {SVGElement} chart Frame to draw into.
 */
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

/**
 * An activity's visual: never a goal, target line, or counter to fill, so as not to push
 * exertion (project rule).
 * @param {object} item The programme item (cat, grille).
 * @param {object} thresholdBlock The threshold wire block.
 * @returns {SVGElement|null} The drawing, null for an unknown category.
 */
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
  /* on a phone, the empty top of the drawing is cropped by this share of its width */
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
/** Joins how often and how long in a programme cell (« 2 fois · 20 min »). */
const PACING_FREQUENCY_SEPARATOR = ' · ';
const PACING_PROGRAMME_ICONS = {
  course: 'rk-course',
  renfo: 'rk-halt',
  marche: 'rk-pas',
  souffle: 'rk-coeur',
  soutenu: 'rk-eclair',
};

/**
 * Whether the stage's days without malaise reached its target. Past it the ring stays full and says
 * the days, never « 28 sur 21 »; same rule as `stage_held` in build/pacing/labels.py.
 * @param {number} days Days without malaise.
 * @param {number} target Days the stage asks for.
 * @returns {boolean}
 */
function pacingStageHeld(days, target) {
  return target > 0 && days >= target;
}

/**
 * Header of the threshold block: ring of days without malaise and the stage.
 * @param {object} thresholdBlock The threshold wire block.
 * @returns {HTMLElement} The header row.
 */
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

/**
 * Wording of a programme item: its short instruction and its frequency.
 * @param {object} item The programme item (court, comment, combien).
 * @returns {{word: string, frequencyText: string}} The two texts.
 */
function pacingProgrammeText(item) {
  return {
    word: item.court || item.comment,
    frequencyText: pacingUpdate(item.combien).replace(', ', PACING_FREQUENCY_SEPARATOR),
  };
}

/**
 * Note of the sustained session: the heavy days really done over 7 days and how many the stage
 * allows.
 * @param {object} thresholdBlock The threshold wire block (chargees, chargees_max).
 * @returns {string} The note.
 */
function pacingHeavyDaysNote(thresholdBlock) {
  const { chargees: done, chargees_max: max } = thresholdBlock;
  const plural = done > 1 ? 's' : '';
  return done + ' journée' + plural + ' chargée' + plural + ' sur 7 jours, ' + max + ' au plus';
}

/**
 * Cell of the week's programme: label, how often, note.
 * @param {object} item The programme item (titre, quoi, cat).
 * @returns {object} Cell for rkKpiBanner.
 */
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

/**
 * Sustained session: the minutes above the threshold of the last 7 days, the heavy ones solid,
 * on the shared mini bars.
 * @param {Array<{date: string, min: number|null, lourd: boolean}>} days The last 7 days.
 * @returns {HTMLElement|null} Null when there is nothing to draw.
 */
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

/**
 * Adds the drawing under a programme cell and, when the item has a longer instruction, opens it
 * in a sheet on click.
 * @param {HTMLElement} kpi The banner cell.
 * @param {object} item The programme item.
 * @param {object} thresholdBlock The threshold wire block (nom).
 */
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

/**
 * The week's programme: cells of `rkKpiBanner` (picto, label, how often, note, the drawing at the
 * bottom over the cell's full width), no « drawing on the left, text on the right » row; the full
 * instruction in a sheet.
 * @param {object} thresholdBlock The threshold wire block (semaine, nom).
 * @param {Array<object>} weeks The programme items, at least one.
 * @returns {HTMLElement} The banner.
 */
function pacingProgrammeBanner(thresholdBlock, weeks) {
  const banner = rkKpiBanner(
    weeks.map((item) => pacingProgrammeCell(item)),
    'pacing'
  );
  /* inside its card: flat, hairlines only, never a framed tile (rule 5, charter « Chiffres ») */
  banner.classList.add('plat');
  banner.querySelectorAll('.rk-kpi').forEach((kpi, i) => {
    pacingProgrammeDecorate(kpi, weeks[i], thresholdBlock);
  });
  return banner;
}

/**
 * Opens the rules of the stage: what to avoid first, then each rule.
 * @param {object} thresholdBlock The threshold wire block (nom, a_eviter, regles).
 */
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

/**
 * The row that closes the stage card: what to avoid in one line, the rules one click away.
 * @param {object} thresholdBlock The threshold wire block (a_eviter, regles).
 * @returns {HTMLElement} The list.
 */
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

/**
 * The tiered programme (palier): header, the week's programme, what to avoid and the rules.
 * @param {object} thresholdBlock The threshold wire block.
 * @returns {HTMLElement} The card.
 */
function renderPacingThresholdBlock(thresholdBlock) {
  const thresholdCard = el('div', 'carte rk-pc rk-pc-palier');
  pacingHeader(thresholdCard, thresholdBlock);
  thresholdCard.appendChild(pacingThresholdHead(thresholdBlock));
  const weeks = thresholdBlock.semaine || [];
  if (weeks.length) thresholdCard.appendChild(pacingProgrammeBanner(thresholdBlock, weeks));
  thresholdCard.appendChild(pacingRulesRow(thresholdBlock));
  return thresholdCard;
}
