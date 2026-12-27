/*
 * Pace, timeline strip, milestones, meals, shopping list and Carrefour drive blocks of the
 * Dashboard. Each render*Block turns one block of build/ into a card; the drive* helpers draw the
 * drive receipts and their spending rhythm (the drive's wire keys are read into English locals).
 */

const PACE_MARGIN = { left: 44, bottom: 24, top: 12, right: 6 };
const PACE_DEFAULT_WIDTH = 560;
const PACE_NARROW_WIDTH = 500;
const PACE_NARROW_HEIGHT = 200;
const PACE_WIDE_HEIGHT = 230;
const PACE_SECONDS_PER_MINUTE = 60;
const PACE_STEP_SECONDS = [
  { maxSpan: 120, step: 30 },
  { maxSpan: 300, step: 60 },
];
const PACE_DEFAULT_STEP_SECONDS = 120;
const PACE_DAY_MS = 864e5;
const PACE_DAYS_PER_WEEK = 7;
const PACE_LABEL_GAP_PX = 6;
const PACE_LABEL_BASELINE_PX = 4;
const PACE_AXIS_LABEL_OFFSET_PX = 6;
const PACE_POINT_RADIUS_PX = 4.5;
const PACE_STOP_POINT_RADIUS_PX = 3.5;
const PACE_STOP_POINT_OPACITY = 0.4;
const PACE_VALUE_LABEL_OFFSET_PX = 11;
const PACE_MIN_STOP_SECONDS = 60; // stops shorter than this are not mentioned in the tooltip
/** Positions in a wire pace point, `[date, s/km, km, stop s, hasStops]` (the server's tuple). */
const PACE_POINT = { date: 0, secondsPerKm: 1, km: 2, stopSeconds: 3, hasStops: 4 };
/** A run sits in the middle of its day, and a week label in the middle of its column. */
const PACE_DAY_CENTER_OFFSET_DAYS = 0.5;
const PACE_COLUMN_CENTER_RATIO = 0.5;
const PACE_LEGEND = [
  { label: 'D’une traite', cls: '' },
  { label: 'Avec arrêts', cls: 'pale' },
];

/**
 * Picks the spacing of the horizontal gridlines from the span of the pace axis.
 * @param {number} span Axis span in seconds.
 * @returns {number} Step in seconds.
 */
function paceGridStep(span) {
  const found = PACE_STEP_SECONDS.find((entry) => span <= entry.maxSpan);
  return found ? found.step : PACE_DEFAULT_STEP_SECONDS;
}

/**
 * Adds the dashed gridlines with their pace labels, and the week labels under the chart.
 * @param {SVGElement} chart Chart SVG.
 * @param {object} model Chart model from renderPaceBlock (weeks, lo, hi, stepSize).
 * @param {{width: number, height: number, left: number, group: number, y: Function}} frame
 *   Pixel frame of this drawing.
 * @returns {void}
 */
function paceAppendAxes(chart, model, frame) {
  const { width, height, left, group, y } = frame;
  const right = PACE_MARGIN.right;
  const labelStep = rkAxisStep(
    model.weeks.map((week) => rkShortDate(week, 'axe')),
    group
  );
  for (let value = model.lo; value <= model.hi; value += model.stepSize) {
    const lineY = y(value);
    chart.appendChild(
      svg('line', {
        x1: left,
        x2: width - right,
        y1: lineY,
        y2: lineY,
        stroke: 'var(--trait)',
        'stroke-dasharray': '2 3',
      })
    );
    const label = svg('text', {
      x: left - PACE_LABEL_GAP_PX,
      y: lineY + PACE_LABEL_BASELINE_PX,
      'text-anchor': 'end',
    });
    label.textContent = rkMmss(value);
    chart.appendChild(label);
  }
  model.weeks.forEach((week, index) => {
    if ((model.weeks.length - 1 - index) % labelStep) return;
    const label = svg('text', {
      x: left + (index + PACE_COLUMN_CENTER_RATIO) * group,
      y: height - PACE_AXIS_LABEL_OFFSET_PX,
      'text-anchor': 'middle',
    });
    label.textContent = rkShortDate(week, 'axe');
    chart.appendChild(label);
  });
}

/**
 * Adds one solid dot of a run done without stops, with a value label on the first and last.
 * @param {SVGElement} chart Chart SVG.
 * @param {{point: Array, index: number, last: boolean}} dot Run (wire point) and its rank.
 * @param {{x: Function, y: Function}} frame Pixel frame of this drawing.
 * @returns {void}
 */
function paceAppendDot(chart, dot, frame) {
  const { point, index, last } = dot;
  const { x, y } = frame;
  chart.appendChild(
    svg('circle', {
      cx: x(point),
      cy: y(point[PACE_POINT.secondsPerKm]),
      r: PACE_POINT_RADIUS_PX,
      fill: 'var(--serie-1)',
      stroke: 'var(--rk-panneau,var(--surface))',
      'stroke-width': 2,
    })
  );
  if (index === 0 || last) {
    const label = svg('text', {
      x: x(point),
      y: y(point[PACE_POINT.secondsPerKm]) - PACE_VALUE_LABEL_OFFSET_PX,
      'text-anchor': 'middle',
      class: 'val',
    });
    label.textContent = rkMmss(point[PACE_POINT.secondsPerKm]);
    chart.appendChild(label);
  }
}

/**
 * Adds the pace line through the runs done without stops, faded dots for the runs with stops,
 * and solid dots (with first and last value labels) for the others.
 * @param {SVGElement} chart Chart SVG.
 * @param {object} model Chart model from renderPaceBlock (points, handled).
 * @param {{x: Function, y: Function, xs: number[]}} frame Pixel frame of this drawing.
 * @returns {void}
 */
function paceAppendSeries(chart, model, frame) {
  const { x, y, xs } = frame;
  const { points, handled } = model;
  if (handled.length > 1) {
    chart.appendChild(
      svg('polyline', {
        points: handled
          .map((point) => x(point).toFixed(1) + ',' + y(point[PACE_POINT.secondsPerKm]).toFixed(1))
          .join(' '),
        fill: 'none',
        stroke: 'var(--serie-1)',
        'stroke-width': 2,
        'stroke-linejoin': 'round',
      })
    );
  }
  points.forEach((point, index) => {
    if (point[PACE_POINT.hasStops]) {
      chart.appendChild(
        svg('circle', {
          cx: xs[index],
          cy: y(point[PACE_POINT.secondsPerKm]),
          r: PACE_STOP_POINT_RADIUS_PX,
          fill: 'var(--serie-1)',
          opacity: PACE_STOP_POINT_OPACITY,
        })
      );
    }
  });
  handled.forEach((point, index) => {
    paceAppendDot(chart, { point, index, last: index === handled.length - 1 }, frame);
  });
}

/**
 * Adds the invisible hover column of one run, showing its date, pace, distance and stops.
 * @param {SVGElement} chart Chart SVG.
 * @param {{point: Array, from: number, to: number}} zone Run (wire point) and its column edges.
 * @param {{top: number, plotHeight: number, bubble: object}} frame Plot area and tooltip.
 * @returns {void}
 */
function paceAppendHoverZone(chart, zone, frame) {
  const { point, from, to } = zone;
  const { top, plotHeight, bubble } = frame;
  const rect = svg('rect', {
    x: from,
    y: top,
    width: Math.max(to - from, 1),
    height: plotHeight,
    fill: 'transparent',
  });
  chart.appendChild(rect);
  rect.addEventListener('mousemove', (event) => {
    bubble.show(
      event,
      rkShortDate(point[PACE_POINT.date]) +
        ' · ' +
        rkMmss(point[PACE_POINT.secondsPerKm]) +
        ' /km · ' +
        formatNumber(point[PACE_POINT.km], 1) +
        ' km' +
        (point[PACE_POINT.stopSeconds] >= PACE_MIN_STOP_SECONDS
          ? ' · ' +
            Math.round(point[PACE_POINT.stopSeconds] / PACE_SECONDS_PER_MINUTE) +
            ' min d’arrêts'
          : '')
    );
  });
  rect.addEventListener('mouseleave', bubble.hide);
}

/**
 * Adds one invisible hover column per run, showing its date, pace, distance and stops.
 * @param {SVGElement} chart Chart SVG.
 * @param {object} model Chart model from renderPaceBlock (points, bubble).
 * @param {{xs: number[], group: number, top: number, plotHeight: number}} frame Pixel frame.
 * @returns {void}
 */
function paceAppendHover(chart, model, frame) {
  const { xs, group, top, plotHeight } = frame;
  const { points, bubble } = model;
  points.forEach((point, index) => {
    const from = index ? (xs[index - 1] + xs[index]) / 2 : xs[index] - group / 2;
    const to = index < points.length - 1 ? (xs[index] + xs[index + 1]) / 2 : xs[index] + group / 2;
    paceAppendHoverZone(chart, { point, from, to }, { top, plotHeight, bubble });
  });
}

/**
 * Draws the pace chart at the card's width, and at a vignette's height (rkFitWidth): the text
 * keeps 11.5 px, with the same margins and weeks as « Distance courue par semaine » beside it.
 * @param {{ block: object, model: object, width: number, fixedHeight: number|null }} options
 * @returns {SVGElement}
 */
function paceDrawChart({ block, model, width, fixedHeight }) {
  const height = fixedHeight || (width < PACE_NARROW_WIDTH ? PACE_NARROW_HEIGHT : PACE_WIDE_HEIGHT);
  const { left, bottom, top, right } = PACE_MARGIN;
  const plotWidth = width - left - right;
  const plotHeight = height - top - bottom;
  const group = plotWidth / model.weeks.length;
  const x = (point) =>
    left +
    (((Date.parse(point[PACE_POINT.date]) - model.firstDay) / PACE_DAY_MS +
      PACE_DAY_CENTER_OFFSET_DAYS) /
      PACE_DAYS_PER_WEEK) *
      group;
  const y = (value) => top + ((value - model.lo) / (model.hi - model.lo)) * plotHeight;
  const chart = svg('svg', {
    viewBox: '0 0 ' + width + ' ' + height,
    role: 'img',
    'aria-label': block.titre,
  });
  const xs = model.points.map(x);
  paceAppendAxes(chart, model, { width, height, left, group, y });
  paceAppendSeries(chart, model, { x, y, xs });
  paceAppendHover(chart, model, { xs, group, top, plotHeight });
  return chart;
}

/**
 * Renders the pace block: pace of each run by week, runs with stops faded.
 * @param {object} block The pace block (wire shape: points [date, s/km, km, stop s, hasStops],
 *   semaines, titre, sous_titre, note)
 * @returns {HTMLElement} the card
 */
function renderPaceBlock(block) {
  const card = el('div', 'carte graphe rk-al');
  card.appendChild(el('h4', null, block.titre));
  const points = block.points;
  const seconds = points.map((point) => point[PACE_POINT.secondsPerKm]);
  const lo =
    Math.floor(Math.min.apply(null, seconds) / PACE_SECONDS_PER_MINUTE) * PACE_SECONDS_PER_MINUTE;
  const hi =
    Math.ceil(Math.max.apply(null, seconds) / PACE_SECONDS_PER_MINUTE) * PACE_SECONDS_PER_MINUTE;
  const model = {
    points,
    weeks: block.semaines,
    firstDay: Date.parse(block.semaines[0]),
    bubble: attachTooltip(card),
    lo,
    hi,
    stepSize: paceGridStep(hi - lo),
    handled: points.filter((point) => !point[PACE_POINT.hasStops]),
  };
  const draw = (width, height) => paceDrawChart({ block, model, width, fixedHeight: height });
  card.appendChild(draw(CHART_FULL_WIDTH || PACE_DEFAULT_WIDTH, null));
  rkFitWidth(card, draw);
  const floor = el('div', 'rk-al-bas');
  if (model.handled.length < points.length) {
    const legend = el('div', 'legende');
    PACE_LEGEND.forEach(({ label, cls }) => {
      const entry = el('span', cls);
      entry.appendChild(el('i'));
      entry.appendChild(document.createTextNode(label));
      legend.appendChild(entry);
    });
    floor.appendChild(legend);
  }
  if (floor.childElementCount) card.appendChild(floor);
  return card;
}

const TIMELINE_DEFAULT_GROUPS = [
  { color: 'serie-3', name: 'Logement' },
  { color: 'cat-2', name: 'Voiture' },
  { color: 'cat-4', name: 'Abonnements' },
];
const TIMELINE_NOON_HOUR = 12;
const TIMELINE_MONTHS_BEFORE = 1; // the strip can go back one month from today
const TIMELINE_MONTHS_AFTER = 2; // and forward until (excluded) this many months
const TIMELINE_DAYS_PER_WEEK = 7;
const TIMELINE_SATURDAY_INDEX = 6; // Date#getDay of a Saturday (Sunday is 0)
const TIMELINE_MONDAY_SHIFT_DAYS = 6; // (getDay + 6) % 7 counts the days from Monday
const TIMELINE_MONTHS_PER_YEAR = 12;
const TIMELINE_DECEMBER_INDEX = 11; // Date#getMonth of December

/**
 * Formats an amount in euros without decimals, « 1 234 ».
 * @param {number} value
 * @returns {string}
 */
function timelineFormatEuros(value) {
  return formatNumber(Math.round(value));
}

/**
 * True when the date is a day before today (today itself is not past).
 * @param {Date} date
 * @param {Date} today
 * @returns {boolean}
 */
function timelineIsPast(date, today) {
  return date < today && date.toDateString() !== today.toDateString();
}

/**
 * Lists the debits of a month with the day each one falls on (capped to the month length).
 * @param {object} block Timeline block (wire shape: items with jour, mois, montant).
 * @param {{year: number, month: number}} view Displayed month (month is 0-based).
 * @param {Date} today Today at noon.
 * @returns {{debit: object, dayOfMonth: number, debited: boolean, dueToday: boolean}[]} each
 *   debit with its day, whether it is already debited and whether it falls today
 */
function timelineMonthItems(block, view, today) {
  const daysInMonth = new Date(view.year, view.month + 1, 0).getDate();
  return block.items
    .filter((monthDebit) => !monthDebit.mois || monthDebit.mois.indexOf(view.month + 1) >= 0)
    .map((monthDebit) => {
      const day = Math.min(monthDebit.jour, daysInMonth);
      const date = new Date(view.year, view.month, day, TIMELINE_NOON_HOUR);
      return {
        debit: monthDebit,
        dayOfMonth: day,
        debited: timelineIsPast(date, today),
        dueToday: date.toDateString() === today.toDateString(),
      };
    });
}

/**
 * Fills the summary next to the month title: what went out and what is still to come.
 * @param {HTMLElement} summary Summary element.
 * @param {{debit: object, debited: boolean}[]} items Month items.
 * @param {number} offset Displayed month minus the current one, in months.
 * @returns {void}
 */
function timelineFillSummary(summary, items, offset) {
  const total = items.reduce((sum, monthEntry) => sum + monthEntry.debit.montant, 0);
  const out = items
    .filter((monthEntry) => monthEntry.debited)
    .reduce((sum, monthEntry) => sum + monthEntry.debit.montant, 0);
  const toEuros = timelineFormatEuros;
  summary.textContent = '';
  if (offset === 0) {
    summary.appendChild(el('b', null, toEuros(out) + ' €'));
    summary.appendChild(
      document.createTextNode(
        'sortis sur ' +
          toEuros(total) +
          ' €, encore ' +
          toEuros(total - out) +
          ' € d’ici la fin du mois'
      )
    );
    return;
  }
  summary.appendChild(el('b', null, toEuros(total) + ' €'));
  summary.appendChild(
    document.createTextNode(offset < 0 ? 'prélevés ce mois-là' : 'à prévoir ce mois-là')
  );
}

/**
 * Builds one debit chip in a day cell: organisation logo, label, amount, tooltip.
 * @param {object} debitItem Debit (wire shape: libelle, montant, couleur, organisme, groupe,
 *   hors_total).
 * @param {boolean} compact True in the Home vignette (amount only).
 * @returns {HTMLElement}
 */
function timelineDebitChip(debitItem, compact) {
  const toEuros = timelineFormatEuros;
  const chip = el('div', 'calp-prel');
  chip.style.setProperty('--c', 'var(--' + debitItem.couleur + ')');
  const brand =
    debitItem.organisme && typeof rkResolveBrand === 'function'
      ? rkResolveBrand(debitItem.organisme)
      : null;
  if (brand) {
    const logo = rkImg(brand);
    logo.className = 'calp-logo';
    logo.onerror = () => {
      logo.remove();
      chip.classList.remove('avec-logo');
    };
    chip.appendChild(logo);
    chip.classList.add('avec-logo');
  }
  if (compact) {
    chip.appendChild(el('b', null, toEuros(debitItem.montant) + ' €'));
  } else {
    chip.appendChild(el('span', null, debitItem.libelle));
    chip.appendChild(el('b', null, toEuros(debitItem.montant) + ' €'));
  }
  chip.title =
    debitItem.libelle +
    ' · ' +
    debitItem.groupe +
    ' : ' +
    toEuros(debitItem.montant) +
    ' €' +
    (debitItem.organisme ? ' · ' + debitItem.organisme : '') +
    (debitItem.hors_total ? ' · hors total' : '');
  return chip;
}

/**
 * Builds one calendar day cell with its debit chips.
 * @param {{date: Date, day: number, debits: object[], today: Date, compact: boolean}} cell
 * @returns {HTMLElement}
 */
function timelineDayCell(cell) {
  const { date, day, debits, today, compact } = cell;
  const past = timelineIsPast(date, today);
  const isToday = date.toDateString() === today.toDateString();
  const weekend = date.getDay() === 0 || date.getDay() === TIMELINE_SATURDAY_INDEX;
  const box = el(
    'div',
    'calp-jour' +
      (past ? ' passe' : '') +
      (isToday ? ' auj' : '') +
      (weekend ? ' we' : '') +
      (debits.length ? ' plein' : '')
  );
  const number = el('div', 'calp-num');
  number.appendChild(el('span', null, String(day)));
  if (debits.length && past) number.appendChild(el('em', null, '✓'));
  box.appendChild(number);
  debits.forEach((dayEntry) => {
    box.appendChild(timelineDebitChip(dayEntry.debit, compact));
  });
  return box;
}

/**
 * Fills the month grid: leading blanks, day cells, trailing blanks, a weekly total per row.
 * @param {HTMLElement} grid Grid element.
 * @param {{view: {year: number, month: number}, items: object[], today: Date, compact: boolean}}
 *   month Displayed month, its entries, today and the vignette flag.
 * @returns {void}
 */
function timelineFillGrid(grid, month) {
  const { view, items, today, compact } = month;
  const daysInMonth = new Date(view.year, view.month + 1, 0).getDate();
  const shift =
    (new Date(view.year, view.month, 1).getDay() + TIMELINE_MONDAY_SHIFT_DAYS) %
    TIMELINE_DAYS_PER_WEEK;
  let weekTotal = 0;
  let cells = 0;
  const endWeek = () => {
    const total = el('div', 'calp-tot');
    if (weekTotal) total.appendChild(el('b', null, timelineFormatEuros(weekTotal) + ' €'));
    grid.appendChild(total);
    weekTotal = 0;
  };
  grid.textContent = '';
  for (let blank = 0; blank < shift; blank++) {
    grid.appendChild(el('div', 'calp-jour creux'));
    cells++;
  }
  for (let day = 1; day <= daysInMonth; day++) {
    const debits = items.filter((monthEntry) => monthEntry.dayOfMonth === day);
    debits.forEach((monthEntry) => {
      weekTotal += monthEntry.debit.montant;
    });
    const date = new Date(view.year, view.month, day, TIMELINE_NOON_HOUR);
    grid.appendChild(timelineDayCell({ date, day, debits, today, compact }));
    cells++;
    if (cells % TIMELINE_DAYS_PER_WEEK === 0) endWeek();
  }
  if (cells % TIMELINE_DAYS_PER_WEEK) {
    while (cells % TIMELINE_DAYS_PER_WEEK) {
      grid.appendChild(el('div', 'calp-jour creux'));
      cells++;
    }
    endWeek();
  }
}

/**
 * Builds the colour legend under the strip, ending with the « already debited » tick.
 * @param {object} block Timeline block (wire shape: groupes with couleur, nom).
 * @returns {HTMLElement}
 */
function timelineLegend(block) {
  const legend = el('div', 'repas-legende');
  const groups = block.groupes
    ? block.groupes.map((wireGroup) => ({ color: wireGroup.couleur, name: wireGroup.nom }))
    : TIMELINE_DEFAULT_GROUPS;
  groups.forEach(({ color, name }) => {
    const entry = el('span');
    const swatch = el('i');
    swatch.style.background = 'var(--' + color + ')';
    entry.appendChild(swatch);
    entry.appendChild(document.createTextNode(name));
    legend.appendChild(entry);
  });
  legend.appendChild(el('span', null, '✓ déjà prélevé'));
  return legend;
}

/**
 * Builds the strip header: month title, previous/next buttons, summary.
 * @param {function(number): void} onStep receives -1 or 1
 * @returns {{header: HTMLElement, title: HTMLElement, previous: HTMLButtonElement,
 *   next: HTMLButtonElement, summary: HTMLElement}}
 */
function timelineHeader(onStep) {
  const header = el('div', 'ag-tete calp-tete');
  const nav = el('div', 'ag-nav');
  const title = el('div', 'ag-titre');
  const [previous, next] = rkStepButtons({ labels: ['Mois précédent', 'Mois suivant'], onStep });
  nav.append(previous, next);
  header.appendChild(title);
  header.appendChild(nav);
  const summary = el('span', 'ag-outils frise-chiffre');
  header.appendChild(summary);
  return { header, title, previous, next, summary };
}

/**
 * Renders the monthly calendar of direct debits, browsable one month back and two ahead.
 * @param {object} block Timeline block (wire shape: items, groupes).
 * @param {object} brief Current day brief (its date is « today »).
 * @param {boolean} compact True in the Home vignette.
 * @returns {HTMLElement}
 */
function renderTimelineStripBlock(block, brief, compact) {
  const card = el('div', 'carte frise calp-carte');
  const today = new Date(brief.date + 'T12:00:00');
  const view = { year: today.getFullYear(), month: today.getMonth() };
  const { header, title, previous, next, summary } = timelineHeader((step) => {
    const month = view.year * TIMELINE_MONTHS_PER_YEAR + view.month + step;
    view.year = Math.floor(month / TIMELINE_MONTHS_PER_YEAR);
    view.month = month % TIMELINE_MONTHS_PER_YEAR;
    renderCells();
  });
  card.appendChild(header);
  const heads = el('div', 'calp-grille calp-ent');
  RK_WEEK_SHORT.forEach((name) => heads.appendChild(el('div', null, name)));
  heads.appendChild(el('div', null, compact ? '' : 'semaine'));
  card.appendChild(heads);
  const grid = el('div', 'calp-grille');
  card.appendChild(grid);
  const renderCells = () => {
    const current = view.year * TIMELINE_MONTHS_PER_YEAR + view.month;
    const reference = today.getFullYear() * TIMELINE_MONTHS_PER_YEAR + today.getMonth();
    const monthName = RK_MONTHS[view.month];
    title.textContent = '';
    title.appendChild(el('b', null, monthName.charAt(0).toUpperCase() + monthName.slice(1)));
    title.appendChild(el('span', null, String(view.year)));
    previous.disabled = current <= reference - TIMELINE_MONTHS_BEFORE;
    next.disabled = current >= reference + TIMELINE_MONTHS_AFTER;
    /* it.mois: debited in those months only (monthly taxes, January to October) */
    const items = timelineMonthItems(block, view, today);
    timelineFillSummary(summary, items, current - reference);
    timelineFillGrid(grid, { view, items, today, compact });
  };
  renderCells();
  if (!compact) card.appendChild(timelineLegend(block));
  return card;
}

/**
 * Builds one milestone row: pictogram, title, text date, status badge, optional link.
 * @param {object} milestone Milestone (wire shape: titre, date, etat, quand, detail, lien, picto,
 *   marque).
 * @returns {HTMLElement}
 */
function milestoneRow(milestone) {
  const url = safeUrl(milestone.lien);
  let badge = null;
  /* text date at the start of the line below, relative time after it (« Dates » charter) */
  const when =
    milestone.date && milestone.etat !== 'alerte'
      ? rkShortDate(milestone.date, 'date+rel')
      : milestone.quand || '';
  if (milestone.etat) {
    badge = el('span', 'ag-lh');
    badge.appendChild(
      rkStatusBadge(
        milestone.etat === 'livraison'
          ? 'Réception'
          : milestone.etat === 'alerte'
            ? 'En retard'
            : 'À faire',
        milestone.etat === 'alerte' ? 'rouge' : ''
      )
    );
  }
  const row = rkListRow({
    picture: milestone.picto || 'agenda',
    title: milestone.titre,
    subtitle: [when, milestone.detail].filter(Boolean).join(' · '),
    trailing: badge,
    onOpen: url
      ? (event) => {
          if (event) event.stopPropagation();
          window.open(url, '_blank', 'noopener');
        }
      : null,
  });
  if (typeof rkApplyBrandBadge === 'function') {
    rkApplyBrandBadge(
      row.querySelector('.rk-li-pic'),
      milestone.marque || (milestone.cat || '') + ' ' + (milestone.titre || '')
    );
  }
  return row;
}

/**
 * Renders the milestones list (deliveries, orders, alerts) with its status badge and link.
 * @param {object} block Milestones block (wire shape: items).
 * @returns {HTMLElement}
 */
function renderMilestonesBlock(block) {
  const card = el('div', 'carte jalons');
  const list = el('ul', 'rk-liste rk-jl');
  (block.items || []).forEach((milestone) => {
    list.appendChild(milestoneRow(milestone));
  });
  if ((block.items || []).length) card.appendChild(list);
  else card.appendChild(rkEmptyState('Rien à recevoir ni à commander dans les 10 jours.'));
  return card;
}

const MEALS_WEEKEND_FIRST_INDEX = 5;
const MEALS_SLOTS = ['midi', 'soir'];
/* on a phone the picture is all that says what covers a meal: it stays when no logo can be drawn */
const MEALS_PICTOGRAMS = {
  drive: 'courses',
  ubereats: 'rk-sac',
  hellofresh: 'rk-colis',
  prepmymeal: 'rk-assiette',
};

/**
 * Builds one meal slot chip of a day: brand logo or pictogram, label, « ✓ » when really ordered.
 * @param {object} day Day (wire shape: jour, num).
 * @param {object} slot Meal slot (wire shape: source, libelle, reel).
 * @param {string} name Slot name (« midi » or « soir »).
 * @returns {HTMLElement}
 */
function mealsSlotChip(day, slot, name) {
  const brand = rkResolveBrand(slot.source) || rkResolveBrand(slot.libelle);
  const chip = el('span', 'ag-ev ' + (slot.source === 'libre' ? 'budget' : 'sport') + ' rp');
  chip.title =
    day.jour +
    ' ' +
    day.num +
    ' ' +
    name +
    ' : ' +
    slot.libelle +
    (slot.reel ? ' (commande réelle)' : '');
  if (slot.source !== 'libre') {
    const { picture, logo } = rkRowPicture(brand, MEALS_PICTOGRAMS[slot.source] || 'courses');
    if (logo) picture.classList.add('ag-lg');
    chip.appendChild(logo ? picture : createIcon(picture));
  }
  chip.appendChild(el('span', null, slot.source === 'libre' ? name + ', à prévoir' : name));
  if (slot.reel) chip.appendChild(el('time', null, '✓'));
  return chip;
}

/**
 * Builds the column of one day of meals: day number and its lunch and dinner slots.
 * @param {object} day Day (wire shape: jour, num, passe, auj, cases).
 * @param {number} index Day rank in the week (weekend from the sixth).
 * @returns {HTMLElement}
 */
function mealsDayColumn(day, index) {
  const column = el(
    'div',
    'ag-j' +
      (day.passe ? ' passe' : '') +
      (day.auj ? ' auj' : '') +
      (index >= MEALS_WEEKEND_FIRST_INDEX ? ' we' : '')
  );
  const dayHead = el('span', 'ag-jh');
  const events = el('span', 'ag-evs');
  const free = day.cases.every((mealSlot) => mealSlot.source === 'libre');
  dayHead.appendChild(el('span', 'ag-num', String(day.num)));
  column.appendChild(dayHead);
  if (free) {
    MEALS_SLOTS.forEach((name) => {
      events.appendChild(el('span', 'ag-ev budget rp libre', name + ' \u00b7 libre'));
    });
  } else
    MEALS_SLOTS.forEach((name, slotIndex) => {
      events.appendChild(mealsSlotChip(day, day.cases[slotIndex], name));
    });
  column.appendChild(events);
  return column;
}

/**
 * Renders the week of meals: one column per day with its lunch and dinner slots.
 * @param {object} block Meals block (wire shape: titre, jours with cases).
 * @returns {HTMLElement}
 */
function renderMealsBlock(block) {
  const card = el('div', 'carte repas');
  const week = el('div', 'rk-sc-sem rk-rp');
  const heads = el('div', 'ag-ent');
  const columns = el('div', 'ag-mois');
  card.appendChild(el('h4', null, block.titre));
  (block.jours || []).forEach((day, index) => {
    heads.appendChild(el('span', null, day.jour));
    columns.appendChild(mealsDayColumn(day, index));
  });
  week.appendChild(heads);
  week.appendChild(columns);
  card.appendChild(week);
  return card;
}

const LIST_COPY_FEEDBACK_MS = 1500; // how long the copy button says « Copiée ✓ »

/**
 * Builds the shopping list header: title, checked count, copy button and optional store link.
 * @param {object} block List block (wire shape: titre, sous_titre, lien, lien_libelle).
 * @returns {{header: HTMLElement, count: HTMLElement, copy: HTMLElement}}
 */
function listHeader(block) {
  const header = el('div', 'liste-tete');
  const titleBox = el('div');
  titleBox.appendChild(el('h4', null, block.titre));
  header.appendChild(titleBox);
  const actions = el('div', 'liste-actions');
  const count = rkStatusBadge('');
  count.classList.add('liste-compte');
  const copy = rkButton('Copier la liste');
  actions.appendChild(count);
  actions.appendChild(copy);
  if (safeUrl(block.lien)) {
    actions.appendChild(
      rkButton(block.lien_libelle || 'Ouvrir', {
        primary: true,
        href: block.lien,
        target: '_blank',
      })
    );
  }
  header.appendChild(actions);
  return { header, count, copy };
}

/**
 * Builds one product row: a checkbox (state kept in the browser), quantity, name, history.
 * @param {object} model Aisles of the list and its check state (see listAisleZone).
 * @param {object} product Product (wire shape: nom, qte, fois, dernier, rythme_j).
 * @returns {HTMLElement}
 */
function listProductRow(model, product) {
  const row = el('label', 'liste-item');
  const checkbox = el('input');
  checkbox.type = 'checkbox';
  checkbox.checked = model.isChecked(product);
  if (!checkbox.checked) row.classList.add('off');
  checkbox.onchange = () => {
    writeStorage(model.storageKey(product), checkbox.checked ? '1' : '0');
    row.classList.toggle('off', !checkbox.checked);
    model.update();
  };
  row.appendChild(checkbox);
  row.appendChild(el('span', 'n', (product.qte > 1 ? product.qte + ' × ' : '') + product.nom));
  const pace = product.rythme_j ? 'tous les ' + product.rythme_j + ' jours' : '';
  const history = product.fois
    ? product.fois + ' fois · dernier ' + product.dernier
    : rkCapitalize(pace);
  row.appendChild(el('small', null, history));
  row.title = product.fois
    ? 'Acheté ' + product.fois + ' fois' + (pace && ', environ ' + pace)
    : 'Pas encore acheté';
  return row;
}

/**
 * Builds one aisle zone: a block per aisle with a checkbox row per product of `list`.
 * What to buy again stays in view, the other habits open in a sheet, « Autres habituels ».
 * @param {{aisles: Object<string, object[]>, order: string[], storageKey: Function,
 *   isChecked: Function, update: Function}} model Aisles of the list and its check state.
 * @param {object[]} list Products to show.
 * @returns {HTMLElement}
 */
function listAisleZone(model, list) {
  const zone = el('div', 'liste-rayons');
  model.order.forEach((aisle) => {
    const products = model.aisles[aisle].filter((product) => list.indexOf(product) >= 0);
    if (!products.length) return;
    const aisleBlock = el('div', 'liste-rayon');
    aisleBlock.appendChild(el('h5', null, aisle));
    products.forEach((product) => {
      aisleBlock.appendChild(listProductRow(model, product));
    });
    zone.appendChild(aisleBlock);
  });
  return zone;
}

/**
 * The checked products in the order of the aisles, one line each, « 2 × Lait ».
 * @param {{aisles: Object<string, object[]>, order: string[], isChecked: Function}} model
 * @returns {string[]}
 */
function listCheckedLines({ aisles, order, isChecked }) {
  return order
    .flatMap((aisle) => aisles[aisle].filter(isChecked))
    .map((product) => (product.qte > 1 ? product.qte + ' × ' : '') + product.nom);
}

/**
 * Copies the checked products, by aisle, to the clipboard (a prompt when it is unavailable).
 * @param {HTMLElement} button Copy button, which says « Copiée ✓ » for a moment.
 * @param {{aisles: Object<string, object[]>, order: string[], isChecked: Function}} model
 * @returns {void}
 */
function listCopyChecked(button, model) {
  const text = model.order
    .map((aisle) => {
      const checked = model.aisles[aisle].filter(model.isChecked);
      return checked.length
        ? aisle +
            '\n' +
            checked
              .map((product) => '- ' + (product.qte > 1 ? product.qte + ' × ' : '') + product.nom)
              .join('\n')
        : '';
    })
    .filter(Boolean)
    .join('\n\n');
  try {
    navigator.clipboard.writeText(text).then(() => {
      button.textContent = 'Copiée ✓';
      setTimeout(() => {
        button.textContent = 'Copier la liste';
      }, LIST_COPY_FEEDBACK_MS);
    });
  } catch (error) {
    window.prompt('Ta liste', text);
  }
}

/**
 * Renders the shopping list: products by aisle, checked state kept in the browser per batch.
 * @param {object} block List block (wire shape: items with rayon, nom, qte, du; lot, titre, note).
 * @param {object} brief Current day brief (its date keys the storage when there is no batch).
 * @returns {HTMLElement}
 */
function renderListBlock(block, brief) {
  const card = el('div', 'carte liste');
  const { header, count, copy } = listHeader(block);
  card.appendChild(header);
  const storageKey = (product) => 'perso:courses:' + (block.lot || brief.date) + ':' + product.nom;
  const isChecked = (product) => {
    const stored = readStorage(storageKey(product));
    return stored == null ? !!product.du : stored === '1';
  };
  const aisles = {};
  const order = [];
  (block.items || []).forEach((product) => {
    if (!aisles[product.rayon]) {
      aisles[product.rayon] = [];
      order.push(product.rayon);
    }
    aisles[product.rayon].push(product);
  });
  const update = () => {
    const checkedCount = (block.items || []).filter(isChecked).length;
    count.textContent = checkedCount + (checkedCount > 1 ? ' produits cochés' : ' produit coché');
  };
  const model = { aisles, order, storageKey, isChecked, update };
  const due = (block.items || []).filter((product) => product.du);
  const others = (block.items || []).filter((product) => !product.du);
  if (due.length && others.length) {
    card.appendChild(listAisleZone(model, due));
    card.appendChild(
      rkMoreList({
        label: 'Autres habituels',
        value: String(others.length),
        title: 'Autres habituels',
        content: listAisleZone(model, others),
      })
    );
  } else card.appendChild(listAisleZone(model, block.items || []));
  update();
  copy.onclick = (event) => {
    event.stopPropagation();
    listCopyChecked(copy, model);
  };
  if (SYNC_ENABLED) copy.after(groceryPlanButton(brief, () => listCheckedLines(model)));
  return card;
}

/* The calendar leads the card. The detailed order chart lives in the history sheet. */
/** Width of a first drawing, before its column is laid out (rkFitWidth). */
const DRIVE_FIRST_WIDTH_PX = 360;
/** Height of the order rhythm chart. */
const DRIVE_VISUAL_HEIGHT_PX = 176;
const DRIVE_RHYTHM = {
  side: 6,
  baseline: 146,
  headroom: 26,
  topPadding: 10,
  maxBarWidth: 48,
  barGap: 10,
  floorRatio: 0.45,
  maxOrders: 8,
  dateY: 168,
  valueGap: 6,
  dateMinWidth: 48,
  minSlot: 32,
  nextInset: 0.75,
};
/** Largest corner radius of a rhythm bar, in px. */
const DRIVE_BAR_MAX_RADIUS_PX = 7;
const DRIVE_BAR_COLOR = 'var(--rk-c-bleu)';
/** A bar sits in the middle of its slot. */
const DRIVE_SLOT_CENTER_RATIO = 0.5;
/** Half a pixel puts a one-pixel baseline on the pixel grid, so it stays sharp. */
const DRIVE_CRISP_LINE_OFFSET_PX = 0.5;
/** Use a single neutral tint. Each aisle is identified by its pictogram and accessible name. */
const DRIVE_AISLE_ICONS = {
  Épicerie: 'rk-sac',
  Boissons: 'rk-goutte',
  'Fruits et légumes': 'rk-assiette',
  Frais: 'rk-gateau',
  'Hygiène et soin': 'sante',
  Maison: 'accueil',
};
/** Map canonical aisle labels to calm, mostly-neutral CSS accent slugs. */
const DRIVE_AISLE_TONES = {
  Épicerie: 'epicerie',
  Boissons: 'boissons',
  'Fruits et légumes': 'fruits',
  Frais: 'frais',
  'Hygiène et soin': 'hygiene',
  Maison: 'maison',
};
/** Most rows of the aisle breakdown; smaller aisles beyond them are added up in the last one. */
const DRIVE_AISLE_MAX_ROWS = 5;
const DRIVE_BUDGET_TOLERANCE_EUR = 0.5;
const DRIVE_WEEK_DAYS = 7;
/** What an order picked up at the drive is called; an order delivered has other words. */
const DRIVE_WORDS = {
  done: 'Retrait du ',
  planned: 'À retirer le ',
  date: 'Retrait',
  day: 'Retrait',
};
/** Space between two bubbles, in the unit of a bubble of count 1 (radius 1). */
const DRIVE_BUBBLE_GAP = 0.12;
const DRIVE_BUBBLE_EPSILON = 1e-6;
/** Below this share of the largest count, a bubble drops its aisle name to stay legible. */
const DRIVE_BUBBLE_LABEL_SHARE = 0.45;

/**
 * Formats a Drive amount (rounded when estimated) with non-breaking spaces.
 * @param {number} value Amount in euros.
 * @param {boolean} estimated True when the amount is estimated from the products.
 * @returns {string}
 */
function driveFormatEuros(value, estimated) {
  return rkFormatNbsp(
    estimated ? formatNumber(Math.round(value)) + ' €' : formatNumber(value, 2) + ' €'
  );
}

/**
 * Creates the empty chart of a Drive column.
 * @param {number} width Frame width in px.
 * @returns {SVGElement}
 */
function driveRenderVisual(width) {
  return svg('svg', {
    viewBox: '0 0 ' + width + ' ' + DRIVE_VISUAL_HEIGHT_PX,
    class: 'rk-pc-viz',
    preserveAspectRatio: 'xMidYMid meet',
    role: 'img',
  });
}

/**
 * Gives an SVG node a tooltip.
 * @param {SVGElement} node
 * @param {string} text Tooltip text.
 * @returns {SVGElement} The same node.
 */
function driveFormatTooltip(node, text) {
  const title = svg('title', {});
  title.textContent = text;
  node.appendChild(title);
  return node;
}

/**
 * Appends a text label to a chart group.
 * @param {SVGElement} group Parent group or chart.
 * @param {{x: number, y: number|string, text: string, cls?: string, anchor?: string}} label
 * @returns {SVGElement} The text node.
 */
function driveAppendText(group, label) {
  const node = svg('text', {
    x: Number(label.x).toFixed(1),
    y: label.y,
    class: label.cls || 'leg',
    'text-anchor': label.anchor || 'middle',
  });
  node.textContent = label.text;
  group.appendChild(node);
  return node;
}

/**
 * Draws one past order of the rhythm chart: its bar (outlined when the amount is estimated),
 * its amount and, every other slot when they would touch, its date.
 * @param {{ chart: SVGElement, order: object, index: number, ctx: object }} options
 * @returns {void}
 */
function driveAppendOrderBar({ chart, order, index, ctx }) {
  const { barWidth, baseline, glass } = ctx;
  const height = order.montant != null ? ctx.barHeight(order.montant) : DRIVE_RHYTHM.topPadding;
  const centerX = ctx.centerX(index);
  const target = order.estime ? chart : glass.layer;
  target.appendChild(
    driveFormatTooltip(
      svg('rect', {
        x: (centerX - barWidth / 2).toFixed(1),
        y: (baseline - height).toFixed(1),
        width: barWidth.toFixed(1),
        height: height.toFixed(1),
        rx: Math.min(DRIVE_BAR_MAX_RADIUS_PX, barWidth / 2),
        ...(order.estime ? { class: 'est' } : { fill: glass.paint(DRIVE_BAR_COLOR) }),
      }),
      rkShortDate(order.retrait) +
        ' : ' +
        (order.montant != null
          ? driveFormatEuros(order.montant, order.estime)
          : 'montant pas encore connu') +
        ', ' +
        order.articles +
        ' articles'
    )
  );
  if (order.montant != null) {
    driveAppendText(chart, {
      x: centerX,
      y: (baseline - height - DRIVE_RHYTHM.valueGap).toFixed(1),
      text: formatNumber(Math.round(order.montant)),
      cls: 'val',
    });
  }
  if ((ctx.slots - 1 - index) % ctx.dateEvery === 0) {
    driveAppendText(chart, {
      x: centerX,
      y: DRIVE_RHYTHM.dateY,
      text: rkShortDate(order.retrait, 'court'),
      cls: 'leg',
    });
  }
}

/**
 * Draws the next, dashed, order at the average amount.
 * @param {SVGElement} chart Chart SVG.
 * @param {object} next Next order (wire shape: date, moyenne).
 * @param {object} ctx Rhythm geometry (past, barWidth, centerX, barHeight, baseline).
 * @returns {void}
 */
function driveAppendNextBar(chart, next, ctx) {
  const { barWidth, baseline } = ctx;
  const inset = DRIVE_RHYTHM.nextInset;
  const height = ctx.barHeight(next.moyenne);
  const centerX = ctx.centerX(ctx.past);
  chart.appendChild(
    driveFormatTooltip(
      svg('rect', {
        x: (centerX - barWidth / 2 + inset).toFixed(1),
        y: (baseline - height + inset).toFixed(1),
        width: (barWidth - 2 * inset).toFixed(1),
        height: (height - 2 * inset).toFixed(1),
        rx: Math.min(DRIVE_BAR_MAX_RADIUS_PX, barWidth / 2),
        class: 'suite',
      }),
      'Prochaine, vers le ' +
        rkShortDate(next.date) +
        ' : ' +
        formatNumber(next.moyenne) +
        ' € en moyenne'
    )
  );
  driveAppendText(chart, {
    x: centerX,
    y: (baseline - height - DRIVE_RHYTHM.valueGap).toFixed(1),
    text: formatNumber(Math.round(next.moyenne)),
    cls: 'val auj',
  });
  driveAppendText(chart, {
    x: centerX,
    y: DRIVE_RHYTHM.dateY,
    text: rkShortDate(next.date, 'court'),
    cls: 'leg auj',
  });
}

/**
 * Draws a minimal horizontal timeline when fewer than two past orders have known amounts.
 * @param {object} next Next order (wire shape: date).
 * @param {object[]} past Past orders with pickup dates, oldest first.
 * @returns {HTMLElement}
 */
function driveRenderTimeline(next, past) {
  const row = el('div', 'dv-timeline');
  const shown = past.slice(-2);
  shown.forEach((order, index) => {
    if (index > 0) row.appendChild(el('span', 'dv-tl-track'));
    const node = el('div', 'dv-tl-node');
    node.appendChild(el('i', 'dv-tl-dot'));
    node.appendChild(el('span', null, rkShortDate(order.retrait, 'court')));
    row.appendChild(node);
  });
  row.appendChild(el('span', 'dv-tl-track dashed'));
  const nextNode = el('div', 'dv-tl-node is-next');
  nextNode.appendChild(el('i', 'dv-tl-dot next'));
  nextNode.appendChild(el('span', null, rkShortDate(next.date, 'court')));
  row.appendChild(nextNode);
  return row;
}

/**
 * Draws the rhythm of the orders: one equal slot per order, the next one dashed at the average
 * amount. Falls back to a clean timeline when fewer than two past orders have a known amount.
 * @param {object} next Next order (wire shape: historique, date, moyenne).
 * @returns {HTMLElement|null}
 */
function driveRenderRhythm(next) {
  const past = (next.historique || [])
    .filter((pastOrder) => pastOrder.retrait)
    .slice(-DRIVE_RHYTHM.maxOrders);
  if (past.length < 2 || !next.date) return null;
  const priced = past.filter((pastOrder) => pastOrder.montant != null);
  if (priced.length < 2) return driveRenderTimeline(next, past);
  const box = el('div', 'dv-rythme');
  const draw = (width) => driveRhythmSvg(next, past, width);
  box.appendChild(draw(DRIVE_FIRST_WIDTH_PX));
  rkFitWidth(box, draw);
  return box;
}

/**
 * Draws the rhythm chart at a given width; a narrow column keeps the latest orders only.
 * @param {object} next Next order (wire shape: date, moyenne).
 * @param {object[]} orders Past orders, oldest first.
 * @param {number} width Frame width in px.
 * @returns {SVGElement}
 */
function driveRhythmSvg(next, orders, width) {
  const cfg = DRIVE_RHYTHM;
  const chart = driveRenderVisual(width);
  const past = orders.slice(1 - Math.floor((width - 2 * cfg.side) / cfg.minSlot));
  const slots = past.length + (next.moyenne ? 1 : 0);
  const slotWidth = (width - 2 * cfg.side) / slots;
  const amounts = past
    .map((pastOrder) => pastOrder.montant || 0)
    .filter(Boolean)
    .concat(next.moyenne ? [next.moyenne] : []);
  const top = Math.max.apply(null, amounts.concat([1]));
  const floor = Math.min.apply(null, amounts.concat([top])) * cfg.floorRatio;
  const ctx = {
    past: past.length,
    slots,
    baseline: cfg.baseline,
    barWidth: Math.min(cfg.maxBarWidth, slotWidth - cfg.barGap),
    centerX: (index) => cfg.side + slotWidth * (index + DRIVE_SLOT_CENTER_RATIO),
    barHeight: (value) =>
      cfg.topPadding +
      Math.max(0, (value - floor) / (top - floor || 1)) *
        (cfg.baseline - cfg.headroom - cfg.topPadding),
    dateEvery: Math.ceil(cfg.dateMinWidth / slotWidth),
    glass: barsGlassLayer(chart, { width, height: DRIVE_VISUAL_HEIGHT_PX }),
  };
  chart.appendChild(
    svg('line', {
      x1: 0,
      x2: width,
      y1: cfg.baseline + DRIVE_CRISP_LINE_OFFSET_PX,
      y2: cfg.baseline + DRIVE_CRISP_LINE_OFFSET_PX,
      class: 'base',
    })
  );
  past.forEach((order, index) => {
    driveAppendOrderBar({ chart, order, index, ctx });
  });
  if (next.moyenne) driveAppendNextBar(chart, next, ctx);
  return chart;
}

/**
 * Draws the week against the Alimentation budget as a sleek stacked horizontal gauge, or null
 * without a budget.
 * @param {object} week Week (wire shape: budget, drive, autres).
 * @returns {HTMLElement|null}
 */
function driveRenderWeek(week) {
  if (week.budget == null) return null;
  const drive = Math.max(0, week.drive || 0);
  const others = Math.max(0, week.autres || 0);
  const scale = Math.max(week.budget, drive + others, 1);
  const track = el('div', 'dv-week-gauge');
  if (drive + others > week.budget) {
    track.style.setProperty('--limit', (week.budget / scale) * 100 + '%');
  } else if (week.jours > 0) {
    track.style.setProperty('--elapsed', (1 - week.jours / DRIVE_WEEK_DAYS) * 100 + '%');
  }
  if (drive > 0) {
    const driveBar = el('span', 'dv-gauge-seg drive');
    driveBar.style.width = ((drive / scale) * 100).toFixed(2) + '%';
    track.appendChild(driveBar);
  }
  if (others > 0) {
    const otherBar = el('span', 'dv-gauge-seg autres');
    otherBar.style.width = ((others / scale) * 100).toFixed(2) + '%';
    track.appendChild(otherBar);
  }
  return track;
}

/** Keep the total exact when the five available slots cannot show every aisle. */
function driveDueAisles(reorder) {
  const aisles = (reorder.rayons || [])
    .filter(([, due]) => due > 0)
    .sort(([, dueA], [, dueB]) => dueB - dueA)
    .map(([label, due]) => ({ label, due }));
  if (aisles.length <= DRIVE_AISLE_MAX_ROWS) return aisles;
  const rest = aisles.splice(DRIVE_AISLE_MAX_ROWS - 1);
  const due = rest.reduce((sum, aisle) => sum + aisle.due, 0);
  return [...aisles, { label: 'Autres rayons', due }];
}

/** Spots of the two circles of radius `radius` that touch both `first` and `second`. */
function driveTangentSpots(first, second, radius) {
  const dx = second.x - first.x;
  const dy = second.y - first.y;
  const span = Math.hypot(dx, dy);
  const reachA = first.r + radius + DRIVE_BUBBLE_GAP;
  const reachB = second.r + radius + DRIVE_BUBBLE_GAP;
  if (!span || span > reachA + reachB) return [];
  const along = (reachA * reachA - reachB * reachB + span * span) / (2 * span);
  const across = Math.sqrt(Math.max(0, reachA * reachA - along * along));
  const midX = first.x + (dx * along) / span;
  const midY = first.y + (dy * along) / span;
  return [
    { x: midX - (dy * across) / span, y: midY + (dx * across) / span },
    { x: midX + (dy * across) / span, y: midY - (dx * across) / span },
  ];
}

function driveSpotIsFree(spot, radius, placed) {
  return placed.every(
    (circle) =>
      Math.hypot(spot.x - circle.x, spot.y - circle.y) >=
      circle.r + radius + DRIVE_BUBBLE_GAP - DRIVE_BUBBLE_EPSILON
  );
}

/** Area-weighted centre of the bubbles already placed, so the cluster grows round. */
function driveBubbleCentre(placed) {
  const area = placed.reduce((sum, c) => sum + c.r * c.r, 0);
  return {
    x: placed.reduce((sum, c) => sum + c.x * c.r * c.r, 0) / area,
    y: placed.reduce((sum, c) => sum + c.y * c.r * c.r, 0) / area,
  };
}

/** The free spot touching two placed bubbles that stays closest to the cluster's centre. */
function driveBubbleSpot(placed, radius) {
  if (placed.length === 1) {
    return { x: placed[0].r + radius + DRIVE_BUBBLE_GAP, y: 0 };
  }
  const centre = driveBubbleCentre(placed);
  let best = null;
  placed.forEach((first, index) => {
    placed.slice(index + 1).forEach((second) => {
      driveTangentSpots(first, second, radius).forEach((spot) => {
        if (!driveSpotIsFree(spot, radius, placed)) return;
        const distance = Math.hypot(spot.x - centre.x, spot.y - centre.y);
        if (!best || distance < best.distance) best = { ...spot, distance };
      });
    });
  });
  return best || { x: 0, y: placed.reduce((low, c) => Math.max(low, c.y + c.r), 0) + radius };
}

/**
 * Packs one bubble per count, its area proportional to the count, tightest first.
 * Pure, so the drawing is tested without a page.
 * @param {number[]} counts Counts, largest first.
 * @returns {{ ratio: number, circles: Array<{ x: number, y: number, size: number }> }}
 *   Centres and diameters as fractions of the box width (x, size) and height (y).
 */
function driveBubbleLayout(counts) {
  const placed = [];
  counts.forEach((count) => {
    const radius = Math.sqrt(Math.max(count, DRIVE_BUBBLE_EPSILON));
    const spot = placed.length ? driveBubbleSpot(placed, radius) : { x: 0, y: 0 };
    placed.push({ x: spot.x, y: spot.y, r: radius });
  });
  if (!placed.length) return { ratio: 1, circles: [] };
  const left = Math.min(...placed.map((c) => c.x - c.r));
  const right = Math.max(...placed.map((c) => c.x + c.r));
  const top = Math.min(...placed.map((c) => c.y - c.r));
  const bottom = Math.max(...placed.map((c) => c.y + c.r));
  const width = right - left;
  const height = bottom - top;
  const circles = placed.map((c) => ({
    x: (c.x - left) / width,
    y: (c.y - top) / height,
    size: (2 * c.r) / width,
  }));
  return { ratio: width / height, circles };
}

const DRIVE_PERCENT = 100;

/** One bubble per aisle still to buy, sized by its count: the shape of the next basket. */
function driveAisleBubbles(reorder) {
  const aisles = driveDueAisles(reorder);
  if (!aisles.length) return null;
  const layout = driveBubbleLayout(aisles.map(({ due }) => due));
  const largest = aisles[0].due;
  const cloud = el('div', 'dv-bubbles');
  cloud.style.setProperty('--dv-ratio', layout.ratio.toFixed(3));
  cloud.setAttribute('role', 'img');
  cloud.setAttribute(
    'aria-label',
    'À racheter par rayon : ' + aisles.map(({ label, due }) => label + ' ' + due).join(', ')
  );
  aisles.forEach(({ label, due }, index) => {
    const spot = layout.circles[index];
    const bubble = el('div', 'dv-bubble');
    bubble.setAttribute('data-rayon', DRIVE_AISLE_TONES[label] || 'autres');
    bubble.style.setProperty('left', (spot.x * DRIVE_PERCENT).toFixed(2) + '%');
    bubble.style.setProperty('top', (spot.y * DRIVE_PERCENT).toFixed(2) + '%');
    bubble.style.setProperty('width', (spot.size * DRIVE_PERCENT).toFixed(2) + '%');
    if (due / largest < DRIVE_BUBBLE_LABEL_SHARE) bubble.classList.add('dv-small');
    bubble.title = label + ' · ' + due;
    bubble.appendChild(createIcon(DRIVE_AISLE_ICONS[label] || 'rk-colis'));
    bubble.appendChild(el('b', null, String(due)));
    bubble.appendChild(el('small', null, label));
    cloud.appendChild(bubble);
  });
  return cloud;
}

/**
 * Renders every product on its own row, keeping the price beside the full name.
 * @param {Array} products Products as [name, quantity, unit price or null].
 * @returns {HTMLElement} Product list.
 */
function driveSheetProductRows(products) {
  const list = el('ul', 'rk-liste dv-products');
  products.forEach(([name, quantity, unitPrice]) => {
    const price =
      unitPrice != null ? driveFormatEuros(quantity * unitPrice, false) : 'prix inconnu';
    list.appendChild(
      rkListRow({
        title: (quantity > 1 ? quantity + ' × ' : '') + name,
        trailing: el('b', 'dv-product-price', price),
      })
    );
  });
  return list;
}

/**
 * Fills the last order's sheet: pickup, store, amount, count and products by aisle.
 * @param {HTMLElement} panel Sheet panel.
 * @param {object} last Last order (wire shape).
 * @returns {void}
 */
function driveFillSheet(panel, last) {
  rkSheetRows(panel, [
    {
      label: DRIVE_WORDS.date,
      value: rkShortDate(last.retrait, 'date+rel') + (last.creneau ? ', ' + last.creneau : ''),
    },
    { label: 'Magasin', value: last.magasin },
    {
      label: 'Montant',
      value:
        last.montant != null
          ? driveFormatEuros(last.montant, last.estime) +
            (last.estime ? ' · estimé d’après les produits' : '')
          : 'pas encore connu',
    },
    {
      label: 'Articles',
      value:
        last.articles +
        ' article' +
        (last.articles > 1 ? 's' : '') +
        ', ' +
        last.produits +
        ' produit' +
        (last.produits > 1 ? 's' : ''),
    },
  ]);
  (last.rayons || []).forEach(([aisle, products]) => {
    panel.appendChild(el('h3', null, aisle));
    panel.appendChild(driveSheetProductRows(products));
  });
}

/** Where the orders come from, under the title of their sheets. */
function driveSource() {
  return 'Drive Carrefour';
}

/**
 * Opens the last order's sheet: pickup, store, amount, count, products by aisle, and the mail
 * button in the sheet footer.
 * @param {object} block Drive block (wire shape: derniere).
 * @returns {void}
 */
function openDriveModal(block) {
  const last = block.derniere || {};
  const mailUrl = !PUBLIE ? safeUrl(last.lien) : null;
  rkOpenSheetModal({
    title: 'Commande du ' + rkShortDate(last.commande_le),
    subtitle: driveSource(last),
    className: 'dv-sheet',
    footer: mailUrl
      ? rkButton('Voir le mail de Carrefour', {
          href: mailUrl,
          target: '_blank',
        })
      : null,
    fill: (panel) => {
      driveFillSheet(panel, last);
    },
  });
}

/** Mark estimates without widening the article count on narrow screens. */
function driveHeadStat(last) {
  const count = last.articles || 0;
  const articles = count + ' article' + (count > 1 ? 's' : '');
  const stat = el('div', 'dv-head-stat');
  const unknown = last.montant == null;
  const value = unknown ? articles : driveFormatEuros(last.montant, last.estime);
  const price = el('b', null, value);
  if (!unknown && last.estime) price.appendChild(el('small', null, ' estimé'));
  stat.appendChild(price);
  stat.appendChild(el('small', null, unknown ? 'Prix inconnu' : articles));
  return stat;
}

/** Add the source to the shared frame header without replacing its menu or title. */
function driveFrameHeader(frame, block) {
  const header = frame.querySelector('.rk-cadre-t');
  const title = header?.querySelector('b');
  if (!title) return;
  const store = block.derniere?.magasin;
  const rhythm = block.prochaine?.rythme;
  header.prepend(rkLogo('carrefour.fr', 'Carrefour'));
  if (store) title.appendChild(el('small', null, store));
  if (rhythm) header.appendChild(rkStatusBadge('Tous les ' + rhythm + ' j'));
}

/** What a day of the order week holds; an empty day keeps a grey calendar, as a rest day in Forme. */
function driveDayContent(isOrder, isPickup) {
  if (isOrder) return { icon: 'courses', label: 'Commande' };
  if (isPickup) return { icon: 'rk-sac', label: DRIVE_WORDS.day };
  return { icon: 'agenda', label: '' };
}

/**
 * The days of the predicted order week, on the week track shared with the Forme programme,
 * including when the week crosses New Year.
 * @param {string} iso Predicted order day.
 * @param {string} today Today's ISO day.
 * @param {string} [pickup] ISO day of the last order's pickup, named when it falls in the week.
 */
function driveCalendar(iso, today, pickup) {
  const date = rkShortDateParse(iso, false);
  const offset = (date.getDay() + DRIVE_WEEK_DAYS - 1) % DRIVE_WEEK_DAYS;
  date.setDate(date.getDate() - offset);
  const track = el('ol', 'dv-calendar');
  track.setAttribute('aria-label', 'Semaine de la prochaine commande');
  const days = RK_WEEK_SHORT.map((name, index) => {
    const isoDay = rkIsoDay(date);
    const content = driveDayContent(index === offset, isoDay === pickup);
    const cell = el('li', index === offset ? 'choisi' : '');
    if (!content.label) cell.setAttribute('data-vide', '');
    track.appendChild(cell);
    const num = String(date.getDate());
    date.setDate(date.getDate() + 1);
    return { ...content, day: rkCapitalize(name), num, today: isoDay === today };
  });
  return rkFillWeekDays(track, days);
}

/** Preserve native keyboard activation on the whole area, including its pictogram. */
function driveAction(panel, title, action, container = panel) {
  const label = el('div', 'dv-label', title);
  rkMakeFocusableAction(container, action);
  label.appendChild(createIcon('chevron'));
  panel.appendChild(label);
}

/** Session-style heading of the middle tier: the next order day, opening the history. */
function driveNextPanel(next) {
  const panel = el('div', 'dv-next');
  driveAction(panel, 'Prochaine commande', () => driveOpenHistory(next));
  panel.appendChild(el('b', null, rkCapitalize(rkShortDate(next.date))));
  panel.appendChild(el('span', null, rkCapitalize(rkShortDate(next.date, 'rel'))));
  return panel;
}

/** Keep all order amounts and estimates available even when a narrow chart skips a date. */
function driveOpenHistory(next) {
  rkOpenSheetModal({
    title: 'Tes commandes',
    subtitle: driveSource(),
    className: 'dv-sheet',
    fill: (panel) => {
      if (next.date) {
        rkSheetRows(panel, [
          { label: 'Prochaine commande', value: rkShortDate(next.date, 'date+rel') },
          {
            label: 'Panier moyen',
            value: next.moyenne != null ? formatNumber(next.moyenne) + ' €' : null,
          },
        ]);
      }
      const chart = driveRenderRhythm(next);
      if (chart) panel.appendChild(chart);
      const rows = el('ul', 'rk-liste');
      (next.historique || [])
        .slice()
        .reverse()
        .forEach((order) => {
          rows.appendChild(
            rkListRow({
              title: rkShortDate(order.retrait),
              trailing: driveHeadStat(order),
            })
          );
        });
      panel.appendChild(rows);
    },
  });
}

/**
 * Keep pickup time and pending status visible, including when Carrefour has no price yet:
 * one value at the end of the row, as in the Forme programme; the article count is in the sheet.
 */
function driveHead(block) {
  const last = block.derniere;
  const day = rkShortDate(last.retrait, 'court');
  const title = (last.a_retirer ? DRIVE_WORDS.planned : DRIVE_WORDS.done) + day;
  const count = last.articles || 0;
  const articles = count + ' article' + (count > 1 ? 's' : '');
  const unknown = last.montant == null;
  const detail = [
    last.creneau,
    rkShortDate(last.retrait, 'rel'),
    unknown ? 'prix inconnu' : '',
    !unknown && last.estime ? 'estimé' : '',
  ];
  const value = unknown ? articles : driveFormatEuros(last.montant, last.estime);
  return rkListRow({
    picture: 'rk-ordo',
    className: last.a_retirer ? 'dv-pickup is-pending' : 'dv-pickup',
    title,
    subtitle: detail.filter(Boolean).join(' · '),
    trailing: el('b', null, value),
    onOpen: () => openDriveModal(block),
  });
}

function driveAverageRow(next) {
  const orders = next.historique || [];
  const amounts = orders.map((order) => order.montant);
  const count = next.moyenne == null ? orders.length : amounts.filter(Boolean).length;
  const amount = next.moyenne != null ? el('b', null, formatNumber(next.moyenne) + ' €') : null;
  return rkListRow({
    picture: 'rk-horloge',
    className: 'dv-history',
    title: amount ? 'Panier moyen' : 'Historique',
    subtitle: count + (count > 1 ? ' commandes' : ' commande'),
    trailing: amount,
    onOpen: () => driveOpenHistory(next),
  });
}

/** Show the weekly breakdown in the sheet so it stays readable on narrow screens. */
function driveOpenWeek(week) {
  rkOpenSheetModal({
    title: 'Budget alimentaire',
    subtitle: 'Cette semaine',
    className: 'dv-sheet',
    fill: (panel) => {
      rkSheetRows(panel, [
        { label: 'Budget', value: driveFormatEuros(week.budget, false) },
        {
          label: week.estime ? 'Drive estimé' : 'Drive',
          value: driveFormatEuros(week.drive || 0, week.estime),
        },
        {
          label: 'Autre alimentation',
          value: driveFormatEuros(Math.max(0, week.autres || 0), false),
        },
      ]);
      panel.appendChild(driveRenderWeek(week));
    },
  });
}

/** Remaining (or overrun) weekly food budget as a plain row; the gauge lives in its sheet. */
function driveWeekRow(week) {
  const sum = (week.drive || 0) + Math.max(0, week.autres || 0);
  const over = sum > week.budget + DRIVE_BUDGET_TOLERANCE_EUR;
  const balance = week.budget - sum;
  const remaining = Math.round(over ? -balance : Math.max(0, balance));
  const days =
    week.jours > 0
      ? 'encore ' + week.jours + (week.jours > 1 ? ' jours' : ' jour')
      : 'dernier jour';
  const spent = rkFormatNbsp(
    formatNumber(Math.round(sum)) + ' € sur ' + formatNumber(Math.round(week.budget)) + ' €'
  );
  const detail = [spent, week.estime ? 'estimé' : '', days].filter(Boolean).join(' · ');
  return rkListRow({
    picture: 'rk-tirelire',
    className: over ? 'dv-budget is-over' : 'dv-budget',
    title: over ? 'Dépassement' : 'Budget restant',
    subtitle: detail,
    trailing: el('b', null, formatNumber(remaining) + ' €'),
    onOpen: () => driveOpenWeek(week),
  });
}

/** How many usual products are due, leading to the shopping list further down the screen. */
function driveReorderRow(reorder, card) {
  const count = reorder.n || 0;
  return rkListRow({
    picture: 'courses',
    className: 'dv-due',
    title: count ? 'À racheter' : 'Rien à racheter',
    subtitle: 'Sur ' + reorder.habituels + ' habituels',
    trailing: count ? el('b', null, count + ' produit' + (count > 1 ? 's' : '')) : null,
    onOpen: () => {
      const shopping = card.closest('.diapo')?.querySelector('.carte.liste');
      if (shopping) shopping.scrollIntoView({ behavior: 'smooth', block: 'start' });
    },
  });
}

/** Middle tier: the next order as a heading, then every figure as one row. */
function driveSessionTier(block, card) {
  const next = block.prochaine || {};
  const reorder = block.racheter || {};
  const tier = el('div', 'dv-session');
  if (next.date) tier.appendChild(driveNextPanel(next));
  const rows = el('ul', 'rk-liste dv-orders');
  if (reorder.habituels) rows.appendChild(driveReorderRow(reorder, card));
  if (block.semaine?.budget != null) rows.appendChild(driveWeekRow(block.semaine));
  if (block.derniere?.retrait) rows.appendChild(driveHead(block));
  if (next.historique?.length) rows.appendChild(driveAverageRow(next));
  if (rows.children.length) tier.appendChild(rows);
  return tier;
}

function driveAisleTier(reorder) {
  const bubbles = reorder.habituels ? driveAisleBubbles(reorder) : null;
  if (!bubbles) return null;
  const tier = el('div', 'dv-basket');
  tier.appendChild(bubbles);
  tier.appendChild(el('small', null, 'Par rayon'));
  return tier;
}

/**
 * Three tiers like the Forme programme: the order week on the left, the next order and its figures
 * in the middle, the aisles still to buy as bubbles on the right.
 */
function renderCarrefourDriveBlock(block) {
  const card = el('div', 'carte dv');
  const next = block.prochaine || {};
  const tiers = el('div', 'dv-tiers');
  if (next.date) {
    const today = rkIsoDay(new Date());
    tiers.appendChild(driveCalendar(next.date, today, block.derniere?.retrait));
  }
  const session = driveSessionTier(block, card);
  if (session.children.length) tiers.appendChild(session);
  const aisles = driveAisleTier(block.racheter || {});
  if (aisles) tiers.appendChild(aisles);
  if (tiers.children.length) card.appendChild(tiers);
  return card;
}
