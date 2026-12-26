/*
 * Chart primitives of the Dashboard: tooltips, sparklines, bar and line charts, area charts and the
 * axis helpers they share. Shared helpers (attachTooltip, rkFitWidth, rkTextWidth) are used by the
 * block files; the render* functions turn one block of build/ into a card.
 */

/**
 * Populates a chart tooltip bubble from either a plain string or a structured glass object
 * (`{ label, value, color, detail, rows }`).
 * @param {HTMLElement} bubble the `.bulle` node
 * @param {string|{ label?: string, value?: string, color?: string, detail?: string,
 *   rows?: Array<{ label?: string, value: string, color?: string }> }} content tooltip payload
 */
function tooltipFillBubble(bubble, content) {
  if (!content || typeof content !== 'object') {
    bubble.classList.remove('bulle-v2');
    bubble.textContent = String(content || '');
    return;
  }
  bubble.classList.add('bulle-v2');
  bubble.textContent = '';
  if (content.label) bubble.appendChild(el('small', 'bulle-d', content.label));
  const rows = content.rows || [{ value: content.value || '', color: content.color }];
  rows.forEach((row) => {
    const line = el('div', 'bulle-r');
    if (row.color) {
      const dot = el('i', 'bulle-dot');
      dot.style.background = row.color;
      line.appendChild(dot);
    }
    if (row.label) line.appendChild(el('span', 'bulle-k', row.label));
    line.appendChild(el('b', null, row.value));
    bubble.appendChild(line);
  });
  if (content.detail) bubble.appendChild(el('small', 'bulle-sub', content.detail));
}

/**
 * Adds the tooltip bubble of a chart to its container; the chart calls `tooltip.show(event, text)`
 * on hover and `tooltip.hide()` on leave, so every chart shows its values the same way.
 * @param {HTMLElement} container the card or chart box that holds the bubble
 * @returns {ChartTooltip} the bubble's controls
 */
function attachTooltip(container) {
  const bubble = el('div', 'bulle');
  container.appendChild(bubble);
  const tooltip = {
    show: (evt, content) => {
      const tooltipBox = container.getBoundingClientRect();
      tooltipFillBubble(bubble, content);
      const edgeMargin = Math.min(bubble.offsetWidth / 2, tooltipBox.width / 2);
      bubble.style.left =
        Math.max(
          edgeMargin,
          Math.min(tooltipBox.width - edgeMargin, evt.clientX - tooltipBox.left)
        ) + 'px';
      bubble.style.top = evt.clientY - tooltipBox.top + 'px';
      bubble.classList.add('vue');
    },
    hide: () => {
      bubble.classList.remove('vue');
    },
  };
  return tooltip;
}
const SPARK_WIDTH_PX = 200;
const SPARK_HEIGHT_PX = 46;
const SPARK_HEIGHT_LARGE_PX = 90;
const SPARK_PADDING_PX = 3;
/* foot of the area kept free for the dates a price card writes over it, in viewBox units */
const SPARK_DATES_ROOM_PX = 11;
const SPARK_AREA_OPACITY = 0.14;
const SPARK_STROKE_PX = 2;
/* a share of the drawing's height, which the card stretches: the blur follows it */
const SPARK_GLOW_BLUR_RATIO = 0.04;
const SPARK_LAST_DOT_PX = 8;
const SPARK_LAST_RING_PX = 14;

/**
 * Draws the last price of a curve: a dot in a pale ring. Both are zero-length strokes, which stay
 * round in a drawing stretched to its card, where a circle would become an oval.
 * @param {SVGElement} root the sparkline
 * @param {{ x: number, y: number }} point the last point, in viewBox units
 */
function sparkAppendLastDot(root, { x, y }) {
  [
    { size: SPARK_LAST_RING_PX, opacity: GLASS_LAST_RING_OPACITY },
    { size: SPARK_LAST_DOT_PX, opacity: 1 },
  ].forEach(({ size, opacity }) => {
    root.appendChild(
      svg('line', {
        x1: x,
        x2: x + RK_SPARK_DOT_LENGTH,
        y1: y,
        y2: y,
        stroke: 'var(--serie-1)',
        'stroke-width': size,
        'stroke-linecap': 'round',
        'stroke-opacity': opacity,
        'vector-effect': 'non-scaling-stroke',
      })
    );
  });
}

/**
 * The curve of a price (cards of blocCours): the smoothed line (rkCourbe) and, under it, its area
 * down to the bottom, flat in its colour, the drawing of rkSparkMini. The curve runs from one edge
 * of the drawing to the other.
 * @param {Array<Array>} series the price points, each `[date, price]` (wire shape of blocCours)
 * @param {object} [options]
 * @param {boolean} [options.large] true for the taller drawing
 * @param {boolean} [options.flush] true when the drawing touches the edges of its card: no last
 *   dot, which the card would cut in half
 * @param {boolean} [options.datesRoom] true to keep the foot of the area free for the dates
 * @returns {SVGElement} the sparkline
 */
function sparkline(series, { large = false, flush = false, datesRoom = false } = {}) {
  const width = SPARK_WIDTH_PX;
  const height = large ? SPARK_HEIGHT_LARGE_PX : SPARK_HEIGHT_PX;
  const prices = series.map((point) => point[1]);
  const lowest = Math.min.apply(null, prices);
  const highest = Math.max.apply(null, prices);
  const span = highest - lowest || 1;
  const foot = datesRoom ? SPARK_DATES_ROOM_PX : SPARK_PADDING_PX;
  const points = prices.map((price, i) => ({
    x: (i / (prices.length - 1)) * width,
    y: height - foot - ((price - lowest) / span) * (height - foot - SPARK_PADDING_PX),
  }));
  const path = rkSmoothPath(points);
  const root = svg('svg', {
    viewBox: '0 0 ' + width + ' ' + height,
    preserveAspectRatio: 'none',
    'aria-hidden': 'true',
    class: 'rk-cours-courbe',
  });
  root.appendChild(
    svg('path', {
      d: path + ' L' + width + ',' + height + ' L0,' + height + ' Z',
      fill: 'var(--serie-1)',
      opacity: SPARK_AREA_OPACITY,
    })
  );
  const { layer } = chartGlowLayer(root, { width, height, blur: height * SPARK_GLOW_BLUR_RATIO });
  layer.appendChild(
    svg('path', {
      d: path,
      class: 'rk-lisse',
      fill: 'none',
      stroke: 'var(--serie-1)',
      'stroke-width': SPARK_STROKE_PX,
      'stroke-linejoin': 'round',
      'stroke-linecap': 'round',
      'vector-effect': 'non-scaling-stroke',
    })
  );
  if (!flush) sparkAppendLastDot(root, points[points.length - 1]);
  return root;
}

const MARKETS_SCROLL_STEP_PX = 242;
const MARKETS_END_TOLERANCE_PX = 4;
const MARKETS_AUTOSCROLL_MS = 4500;

/**
 * The variations and the curve of a price card on one time scale: the curve takes the direction of
 * the variation written right above it, its dates at both ends under it (a green « 1 mois » used to
 * sit on a red curve, CAC 40). Without scales (older data), the day, the month and the 3 months the
 * series covers.
 * @param {HTMLElement} card the card, emptied of its former variations and curve
 * @param {object} item a `blocCours` item of build/
 * @param {string|undefined} periodId the scale's id
 */
function marketsDrawCard(card, item, periodId) {
  card.querySelectorAll('.cote-echelle, svg').forEach((node) => {
    node.remove();
  });
  const period = (item.periodes || []).find((entry) => entry.id === periodId);
  const rows = period
    ? [{ label: '', change: period.variation_pct }] /* the selector above names the scale */
    : item.periodes
      ? []
      : [
          { label: 'Jour', change: item.var_jour_pct },
          { label: '1 mois', change: item.var_1m_pct },
          { label: '3 mois', change: item.var_3m_pct },
        ];
  const points = period ? period.points : item.periodes ? [] : item.serie || [];
  const change = rows.length ? rows[rows.length - 1].change : 0;
  card.classList.toggle('hausse', change >= 0);
  card.classList.toggle('baisse', change < 0);
  const nodes = rows.map((row) => {
    /* `ligne-jour`: the row the live crypto prices rewrite (navUpdateCryptoCard) */
    const daily = periodId === '24h' || row.label === 'Jour';
    const line = el('div', 'lignes cote-echelle' + (daily ? ' ligne-jour' : ''));
    if (row.label) line.appendChild(el('span', null, row.label));
    line.appendChild(formatVariation(row.change));
    return line;
  });
  if (points.length > 2) {
    const axis = el('div', 'lignes cote-axe cote-echelle');
    [points[0], points[points.length - 1]].forEach(([stamp]) => {
      axis.appendChild(el('span', null, chartPeriodAxisLabel(stamp, periodId)));
    });
    nodes.push(sparkline(points, { flush: true, datesRoom: true }), axis);
  }
  const plan = card.querySelector('.cote-plan');
  nodes.forEach((node) => {
    card.insertBefore(node, plan);
  });
}

/**
 * Builds one card of the markets carousel: logo, name, price, variation and curve on the chosen
 * time scale, and the monthly plan when there is one.
 * @param {object} item a `blocCours` item of build/
 * @param {string|undefined} periodId the scale's id
 * @returns {HTMLElement} the card
 */
function marketsBuildCard(item, periodId) {
  const card = el('div', 'carte cote');
  card.dataset.sym = item.symbole;
  if (item.devise) card.dataset.devise = item.devise;
  const fallbackDomain = rkResolveBrand(item.nom);
  const logoUrl = safeUrl(item.logo)
    ? item.logo
    : fallbackDomain
      ? rkRenderBrandIcon(fallbackDomain)
      : null;
  if (logoUrl) rkPaintBackdrop(card, logoUrl, { logo: true });
  if (safeUrl(item.logo)) {
    const logo = el('img', 'logo-ligne');
    logo.src = item.logo;
    logo.alt = '';
    logo.onerror = () => {
      logo.remove();
      if (!fallbackDomain) rkPaintBackdrop(card, null);
    };
    card.appendChild(logo);
  }
  card.appendChild(el('div', 'nom', item.nom));
  card.title = [item.symbole, item.classe].filter(Boolean).join(' · ');
  card.appendChild(el('div', 'prix', formatPrice(item.dernier, item.devise)));
  if (item.mensualite) {
    const planLine = el('div', 'lignes cote-plan');
    planLine.appendChild(el('span', null, formatEuros(item.mensualite) + ' / mois'));
    card.appendChild(planLine);
  }
  marketsDrawCard(card, item, periodId);
  return card;
}

/**
 * Wires the arrows and the automatic scroll of the markets carousel (paused while hovered, off
 * for people who prefer reduced motion).
 * @param {HTMLElement} strip the carousel frame
 * @param {HTMLElement} track the scrolling track of cards
 * @returns {function(number): void} moves the track one step to the left (-1) or to the right (1)
 */
function marketsBindCarousel(strip, track) {
  function scrollStep(direction) {
    const end =
      track.scrollLeft + track.clientWidth >= track.scrollWidth - MARKETS_END_TOLERANCE_PX;
    if (direction > 0 && end) track.scrollTo({ left: 0 });
    else track.scrollBy({ left: direction * MARKETS_SCROLL_STEP_PX });
  }
  let paused = false;
  strip.addEventListener('mouseenter', () => {
    paused = true;
  });
  strip.addEventListener('mouseleave', () => {
    paused = false;
  });
  if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches)
    setInterval(() => {
      if (!paused && strip.offsetParent) scrollStep(1);
    }, MARKETS_AUTOSCROLL_MS);
  return scrollStep;
}

/**
 * Renders the carousel of price cards of a `blocCours` block.
 * @param {object} block the markets block of build/
 * @returns {HTMLElement} the carousel
 */
function renderMarketsBlock(block) {
  const strip = el('div', 'bande');
  const track = el('div', 'piste');
  /* the scales of the line that has the most: one may lack a history */
  const periods = block.items
    .map((item) => item.periodes || [])
    .reduce((longest, entry) => (entry.length > longest.length ? entry : longest), [])
    /* a short line reads « Depuis AAAA » on its own card, never on the shared switch */
    .map(({ id, libelle }) => ({ id, libelle: CHART_PERIOD_LABELS[id] || libelle }));
  const shown = chartPeriodShown(block.titre, periods);
  const cards = block.items.map((item) => ({
    item,
    card: marketsBuildCard(item, shown ? shown.id : undefined),
  }));
  cards.forEach(({ card }) => {
    track.appendChild(card);
  });
  const scales = chartPeriodSwitch(block.titre, periods, (id) => {
    cards.forEach(({ item, card }) => {
      marketsDrawCard(card, item, id);
    });
  });
  if (scales) strip.appendChild(scales);
  const [previousButton, nextButton] = rkStepButtons({
    labels: ['Cours précédents', 'Cours suivants'],
    onStep: marketsBindCarousel(strip, track),
  });
  strip.appendChild(previousButton);
  strip.appendChild(track);
  strip.appendChild(nextButton);
  return strip;
}

const AXIS_SMALL_RATIO_MAX = 2;
const AXIS_MEDIUM_RATIO_MAX = 5;
const AXIS_STEP_SMALL = 0.5;
const AXIS_STEP_LARGE = 2;
const AXIS_EPSILON_RATIO = 0.01;
/** Ticks are 1, 2 or 5 times a power of this base, the base of the decimal numbers we read. */
const AXIS_DECIMAL_BASE = 10;

/**
 * The tick values of a value axis, from 0 up past `max` in round steps (1, 2 or 5 times a power
 * of ten), so grid lines of every chart land on readable numbers.
 * @param {number} max the largest value to show
 * @returns {number[]} the ticks, the last one at or above `max`
 */
function computeYAxis(max) {
  const power = Math.pow(AXIS_DECIMAL_BASE, Math.floor(Math.log10(max || 1)));
  const ratio = max / power;
  const stepSize =
    (ratio <= AXIS_SMALL_RATIO_MAX
      ? AXIS_STEP_SMALL
      : ratio <= AXIS_MEDIUM_RATIO_MAX
        ? 1
        : AXIS_STEP_LARGE) * power;
  const ticks = [];
  for (let tickValue = 0; tickValue <= max + stepSize * AXIS_EPSILON_RATIO; tickValue += stepSize)
    ticks.push(tickValue);
  if (ticks[ticks.length - 1] < max) ticks.push(ticks[ticks.length - 1] + stepSize);
  return ticks;
}

const BARS_BLOCK_DEFAULT_WIDTH_PX = 560;

/**
 * The « en chiffres » variant of a bars block: a flat banner of figures instead of a chart.
 * @param {object} block the bars block, with `en_chiffres` set
 * @returns {HTMLElement} the card
 */
function barsBuildFiguresCard(block) {
  const card = el('div', 'carte rk-chiffres');
  const banner = rkKpiBanner(
    block.categories.map((name, i) => ({
      libelle: name,
      valeur: formatNumber(block.valeurs[i], 2) + ' ' + (block.unite || ''),
      note: (block.notes || [])[i] || '',
      sans_visuel: true,
    })),
    'courses'
  );
  banner.classList.add('plat');
  card.appendChild(banner);
  return card;
}

/**
 * Appends the legends under a bars chart: one swatch per series, the forecast hint, and the
 * measured/estimated swatches of a monthly block.
 * @param {HTMLElement} card the chart card
 * @param {object} block the bars block
 */
function barsAppendLegends(card, block) {
  if (block.series.length > 1) {
    const legend = el('div', 'legende');
    block.series.forEach((dataSeries) => {
      const item = el('span');
      const swatch = el('i');
      swatch.style.background = 'var(--' + (dataSeries.couleur || 'serie-1') + ')';
      item.appendChild(swatch);
      item.appendChild(document.createTextNode(dataSeries.nom));
      legend.appendChild(item);
    });
    if (block.previsionnel_depuis != null)
      legend.appendChild(el('span', null, 'Teinte claire : prévisionnel'));
    card.appendChild(legend);
  } else if (block.previsionnel_depuis != null) {
    const forecastLegend = el('div', 'legende');
    forecastLegend.appendChild(el('span', null, 'Teinte claire : prévisionnel'));
    card.appendChild(forecastLegend);
  }
  if (block.estimes && block.estimes.some(Boolean)) {
    const estimateLegend = el('div', 'legende');
    const colour = 'var(--' + (block.series[0].couleur || 'serie-1') + ')';
    /* monthly block legend: solid measured, outlined estimated */
    [
      { label: 'Montre', estimated: false },
      { label: 'Estimé, jours sans montre', estimated: true },
    ].forEach(({ label, estimated }) => {
      const item = el('span');
      const swatch = el('i');
      if (estimated) {
        swatch.style.background = 'color-mix(in srgb,' + colour + ' 14%,transparent)';
        swatch.style.border = '1.5px solid ' + colour;
        swatch.style.boxSizing = 'border-box';
      } else swatch.style.background = colour;
      item.appendChild(swatch);
      item.appendChild(document.createTextNode(label));
      estimateLegend.appendChild(item);
    });
    card.appendChild(estimateLegend);
  }
}

/**
 * The bars of the chosen time scale, which replace the block's own (one scale per `periodes`).
 * @param {BarsBlock} block the bars block
 * @returns {{categories: string[], valeurs: number[]}|null} null when the block has no scale
 */
function barsPeriodValues(block) {
  const period = chartPeriodShown(block.titre, block.periodes);
  return period && { categories: period.categories, valeurs: period.valeurs };
}

/**
 * Renders a `blocBarres` block: vertical or horizontal bars drawn again at the card's own width
 * once it is laid out, plus its legends.
 * @param {object} block the bars block of build/
 * @returns {HTMLElement} the card
 */
function renderBarsBlock(block) {
  if (block.en_chiffres) return barsBuildFiguresCard(block);
  if (block.par_fournisseur) return barsBuildVendorsCard(block);
  const card = el('div', 'carte graphe');
  card.appendChild(el('h4', null, block.titre));
  const width = CHART_FULL_WIDTH || BARS_BLOCK_DEFAULT_WIDTH_PX;
  const horizontal = block.orientation === 'horizontale';
  const tooltip = attachTooltip(card);
  let chart;
  if (horizontal) {
    const draw = (drawWidth, heightOverride) =>
      rkHorizontalBarsSvg(
        { ...block, ...barsPeriodValues(block) },
        { width: drawWidth, tooltip, heightOverride }
      );
    const scales = chartPeriodSwitch(block.titre, block.periodes, () => {
      chartPeriodRedraw(card, draw);
    });
    if (scales) card.appendChild(scales);
    chart = draw(width, null);
    rkFitWidth(card, draw);
  } else {
    chart = rkBarsSvg(block, { width, tooltip, fit: false });
    rkFitWidth(card, (redrawWidth, redrawHeight) =>
      rkBarsSvg(block, { width: redrawWidth, tooltip, fit: true, heightOverride: redrawHeight })
    );
  }
  card.appendChild(chart);
  if (!horizontal) barsAppendLegends(card, block);
  return card;
}

const FIT_MIN_CARD_WIDTH_PX = 160;
const FIT_CHANGE_TOLERANCE_PX = 2;
const FIT_VIEWBOX_WIDTH_INDEX = 2;

/**
 * Redraws a chart at its card's inner width (capped by the svg's max-width).
 * @param {object} state the fitter state of rkFitWidth
 * @param {boolean} again true to redraw even when the width did not change
 */
function fitWidthInCard(state, again) {
  const { card } = state;
  const chart = card.querySelector(':scope > svg');
  if (!chart || !card.isConnected) return;
  const style = getComputedStyle(card);
  let width = card.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
  const maxWidthText = getComputedStyle(chart).maxWidth;
  const maxWidth = /px$/.test(maxWidthText) ? parseFloat(maxWidthText) : 0;
  if (maxWidth > 0) width = Math.min(width, maxWidth);
  /* a percentage (100 %) is no cap: read as 100 px it kept every .cf-mini at its first 180 px */
  width = Math.round(width);
  if (
    width < FIT_MIN_CARD_WIDTH_PX ||
    (!again && Math.abs(width - state.seenWidth) < FIT_CHANGE_TOLERANCE_PX)
  )
    return;
  state.seenWidth = width;
  const drawnWidth = parseFloat(
    (chart.getAttribute('viewBox') || '').split(' ')[FIT_VIEWBOX_WIDTH_INDEX]
  );
  if (!again && Math.abs(width - drawnWidth) < FIT_CHANGE_TOLERANCE_PX) return;
  const redrawn = state.redraw(width, null);
  if (redrawn) card.replaceChild(redrawn, chart);
  fitWidthWaitForFont(state);
}

/**
 * Labels are measured again once Geist has loaded: waits for the font, then redraws once.
 * @param {object} state the fitter state of rkFitWidth
 */
function fitWidthWaitForFont(state) {
  const font = rkTextWidth.labelFont;
  if (font && !state.waitsForFont && document.fonts && !document.fonts.check(font)) {
    state.waitsForFont = true;
    document.fonts.load(font).then(
      () => {
        fitWidthInCard(state, true);
      },
      () => {}
    );
  }
}

/**
 * A chart drawn at its card's own width: a fixed 560 or 980 frame stretched by CSS scaled its text
 * with the drawing (22 px for Déplacements, drawn after its fetch, out of SHP_W; 6.6 px on a phone;
 * 7.6 px for a 980 frame on the vertical screen). Once the card is laid out, redraw(w) gives the
 * svg for its width, so the text keeps 11.5 px.
 * @param {HTMLElement} card the card that holds the chart's svg
 * @param {(width: number, height: number|null) => (SVGElement|null)} redraw draws the chart
 */
function rkFitWidth(card, redraw) {
  if (typeof ResizeObserver === 'undefined') return;
  const state = {
    card,
    redraw,
    seenWidth: 0,
    waitsForFont: false,
  };
  const ruler = el('span', 'rk-regle');
  /*
   * a ruler of no height across the card is observed, not the card: the redraw changes the card's
   * height, never the ruler's size (no ResizeObserver loop error)
   */
  ruler.style.cssText =
    'position:absolute;left:0;right:0;top:0;height:0;visibility:hidden;pointer-events:none';
  card.appendChild(ruler);
  new ResizeObserver(() => {
    fitWidthInCard(state, false);
  }).observe(ruler);
}

const TEXT_DIGIT_WIDTH_PX = 6.9;

/**
 * The canvas that measures labels. One that belongs to no page when the browser has it: measuring in
 * a canvas of the page makes the browser compute the style of the whole page again, 6 ms per label.
 * @returns {CanvasRenderingContext2D|OffscreenCanvasRenderingContext2D}
 */
function textRuler() {
  if (typeof OffscreenCanvas !== 'undefined') {
    const context = new OffscreenCanvas(1, 1).getContext('2d');
    if (context) return context;
  }
  return document.createElement('canvas').getContext('2d');
}
/**
 * Measures a chart label at 11.5 px in the page's font (digits are tabular, 6.9 px each), so
 * labels can be laid out before they are drawn.
 * @param {string|number} labelText the label
 * @returns {number} its width in px
 */
function rkTextWidth(labelText) {
  labelText = String(labelText);
  const context = rkTextWidth.canvasContext || (rkTextWidth.canvasContext = textRuler());
  const digitCount = (labelText.match(/\d/g) || []).length;
  /* a chart label at 11.5 px in the page's font, whose digits are tabular (6.9 px each) */
  if (!rkTextWidth.labelFont)
    rkTextWidth.labelFont =
      '11.5px ' +
      (getComputedStyle(document.body).getPropertyValue('--police').trim() || 'sans-serif');
  context.font = rkTextWidth.labelFont;
  return context.measureText(labelText.replace(/\d/g, '')).width + digitCount * TEXT_DIGIT_WIDTH_PX;
}
const HBARS_PALETTE = [
  'var(--rk-c-bleu)',
  'var(--rk-c-violet)',
  'var(--rk-c-orange)',
  'var(--rk-c-sarcelle)',
  'var(--rk-c-rose)',
  'var(--rk-c-cyan)',
  'var(--rk-c-jaune)',
];
const HBARS_BRAND_COLOURS = {
  hellofresh: '#7CB518',
  prepmymeal: '#14B8A6',
  ubereats: 'var(--marque-ubereats,#111827)',
  carrefour: '#2563EB',
  drive: '#2563EB',
};
const HBARS_LOGO_COLUMN_PX = 26;
const HBARS_PAIR_BAR_INSET_PX = 1;
const HBARS_NAME_PADDING_PX = 12;
const HBARS_NAME_MAX_SHARE = 0.45;
const HBARS_VALUE_PADDING_PX = 14;
const HBARS_BARS_MIN_WIDTH_PX = 110;
const HBARS_BARS_MIN_SHARE_DIVISOR = 3;
const HBARS_ROW_PAIR_PX = 40;
const HBARS_ROW_SINGLE_PX = 34;
const HBARS_ROW_PAIR_MIN_PX = 26;
const HBARS_ROW_SINGLE_MIN_PX = 18;
const HBARS_ROW_PAIR_MAX_PX = 52;
const HBARS_ROW_SINGLE_MAX_PX = 40;
const HBARS_FRAME_PADDING_PX = 8;
const HBARS_BAR_MIN_PX = 8;
const HBARS_BAR_PAIR_MAX_PX = 18;
const HBARS_BAR_PAIR_INSET_PX = 22;
const HBARS_BAR_SINGLE_MAX_PX = 22;
const HBARS_BAR_SINGLE_INSET_PX = 12;
const HBARS_BAR_PAIR_GAP_PX = 4;
const HBARS_VALUE_RIGHT_PX = 10;
const HBARS_TOP_MARGIN_PX = 4;
const HBARS_NAME_RIGHT_GAP_PX = 8;
const HBARS_TEXT_DROP_PX = 4;
const HBARS_PAIR_NAME_DROP_PX = 13;
const HBARS_ICON_PAIR_PX = 16;
const HBARS_ICON_SINGLE_PX = 18;
const HBARS_CORNER_RADIUS_PX = 6;
const HBARS_NEGATIVE_OPACITY = 0.85;
const HBARS_VALUE_GAP_PX = 6;

/**
 * The colour of a horizontal bar: the block's own colour, a brand colour when the name is a
 * known brand, else green/red by sign (moves of a price, the charter's rule for prices) or the
 * palette (a plain ranking).
 * @param {object} block the bars block
 * @param {object} options
 * @param {boolean} options.signed true when the bars are moves, up or down
 * @param {number} options.index the bar's position
 * @param {number} options.value the bar's value
 * @returns {string} a CSS colour
 */
function hbarsTint(block, { signed, index, value }) {
  const own = (block.couleurs || [])[index];
  if (own) return /^#/.test(own) ? own : 'var(--' + own + ')';
  const key = String(block.categories[index] || '')
    .toLowerCase()
    .replace(/[^a-z]/g, '');
  for (const brand in HBARS_BRAND_COLOURS)
    if (key.indexOf(brand) >= 0) return HBARS_BRAND_COLOURS[brand];
  if (!signed) return HBARS_PALETTE[index % HBARS_PALETTE.length];
  return value >= 0 ? 'var(--rk-vert,var(--bon))' : 'var(--rk-rouge,var(--mauvais))';
}

/**
 * The text written at the end of a horizontal bar: signed when the bars are moves.
 * @param {boolean} signed true when the bars are moves, up or down
 * @param {string} unit the block's unit
 * @param {number} value the bar's value
 * @returns {string} the value with its unit
 */
function hbarsValueText(signed, unit, { value, decimals = 1 }) {
  return (
    (signed && value >= 0 ? '+' : '') + formatNumber(value, decimals) + (unit ? ' ' + unit : '')
  );
}

/**
 * The height of a row and of its bar: fixed, or stretched to the height a vignette leaves.
 * @param {boolean} pair true when each name sits above its bar
 * @param {number} count the number of rows
 * @param {number} [heightOverride] the height a home vignette leaves the chart
 * @returns {{ rowHeight: number, barHeight: number }} the sizes in px
 */
function hbarsRowSizes(pair, count, heightOverride) {
  let rowHeight = pair ? HBARS_ROW_PAIR_PX : HBARS_ROW_SINGLE_PX;
  if (heightOverride)
    rowHeight = Math.max(
      pair ? HBARS_ROW_PAIR_MIN_PX : HBARS_ROW_SINGLE_MIN_PX,
      Math.min(
        pair ? HBARS_ROW_PAIR_MAX_PX : HBARS_ROW_SINGLE_MAX_PX,
        (heightOverride - HBARS_FRAME_PADDING_PX) / count
      )
    );
  const barHeight = pair
    ? Math.max(
        HBARS_BAR_MIN_PX,
        Math.min(HBARS_BAR_PAIR_MAX_PX, rowHeight - HBARS_BAR_PAIR_INSET_PX)
      )
    : Math.max(
        HBARS_BAR_MIN_PX,
        Math.min(HBARS_BAR_SINGLE_MAX_PX, rowHeight - HBARS_BAR_SINGLE_INSET_PX)
      );
  return { rowHeight, barHeight };
}

/**
 * Sizes the rows of the horizontal bars: whether names go above their bars, the row and bar
 * heights, the frame height and the zero line.
 * @param {object} block the bars block
 * @param {number} width the frame width
 * @param {number} [heightOverride] the height a home vignette leaves the chart
 * @returns {object} the layout
 */
function hbarsBuildLayout(block, width, heightOverride) {
  const count = block.categories.length;
  const values = block.valeurs;
  const unit = block.unite || '';
  const positive = values.every((amount) => amount >= 0);
  /* a day when every price rises is still made of moves, not a ranking */
  const signed = !!block.signe || !positive;
  const logos =
    typeof rkResolveBrand === 'function' &&
    block.categories.some((categoryName) => rkResolveBrand(categoryName));
  const logoColumn = logos ? HBARS_LOGO_COLUMN_PX : 0;
  const nameMax = Math.max.apply(
    null,
    block.categories.map((categoryName) => rkTextWidth(categoryName)).concat([0])
  );
  const valueMax = Math.max.apply(
    null,
    values
      .map((amount) =>
        rkTextWidth(hbarsValueText(signed, unit, { value: amount, decimals: block.decimales }))
      )
      .concat([0])
  );
  const nameColumn = Math.ceil(nameMax + logoColumn + HBARS_NAME_PADDING_PX);
  const pair =
    nameColumn > width * HBARS_NAME_MAX_SHARE ||
    width - nameColumn - valueMax - HBARS_VALUE_PADDING_PX <
      Math.max(HBARS_BARS_MIN_WIDTH_PX, width / HBARS_BARS_MIN_SHARE_DIVISOR);
  const { rowHeight, barHeight } = hbarsRowSizes(pair, count, heightOverride);
  const height =
    heightOverride && count * rowHeight + HBARS_FRAME_PADDING_PX <= heightOverride + 1
      ? heightOverride
      : Math.ceil(count * rowHeight + HBARS_FRAME_PADDING_PX);
  /* names above their bars: the bars start under the name (not under its logo), one px in for the
     negative bars' 1 px gap to the zero line, so the longest never leaves the frame */
  const barsLeft = pair ? logoColumn + HBARS_PAIR_BAR_INSET_PX : nameColumn;
  const barsRight = width - valueMax - HBARS_VALUE_RIGHT_PX;
  const lowest = Math.min(0, Math.min.apply(null, values));
  const highest = Math.max(0, Math.max.apply(null, values));
  return {
    block,
    count,
    values,
    unit,
    positive,
    signed,
    logos,
    logoColumn,
    nameColumn,
    pair,
    rowHeight,
    barHeight,
    height,
    width,
    zero:
      barsLeft +
      (highest === lowest ? 0 : (0 - lowest) / (highest - lowest)) * (barsRight - barsLeft),
    scale: (barsRight - barsLeft) / (highest - lowest || 1),
    ceiling: heightOverride ? (height - count * rowHeight) / 2 : HBARS_TOP_MARGIN_PX,
  };
}

/**
 * Draws the name of a row and its brand logo when it has one.
 * @param {object} layout the horizontal bars layout
 * @param {{ itemName: string, brand: object|null, y: number, barY: number }} row the row's
 *   name, brand and vertical positions
 */
function hbarsAppendName(layout, row) {
  const { root, pair, barHeight, nameColumn, logoColumn } = layout;
  const { itemName, brand, y, barY } = row;
  const nameText = svg(
    'text',
    pair
      ? {
          class: 'rk-hb-nm',
          x: logoColumn,
          y: y + HBARS_PAIR_NAME_DROP_PX,
          'text-anchor': 'start',
        }
      : {
          class: 'rk-hb-nm',
          x: nameColumn - HBARS_NAME_RIGHT_GAP_PX - logoColumn,
          y: barY + barHeight / 2 + HBARS_TEXT_DROP_PX,
          'text-anchor': 'end',
        }
  );
  nameText.textContent = itemName;
  root.appendChild(nameText);
  if (brand)
    root.appendChild(
      svg(
        'image',
        pair
          ? {
              href: rkRenderBrandIcon(brand),
              x: 0,
              y: y + 1,
              width: HBARS_ICON_PAIR_PX,
              height: HBARS_ICON_PAIR_PX,
            }
          : {
              href: rkRenderBrandIcon(brand),
              x: nameColumn - HBARS_NAME_RIGHT_GAP_PX - HBARS_ICON_SINGLE_PX,
              y: barY + barHeight / 2 - HBARS_ICON_SINGLE_PX / 2,
              width: HBARS_ICON_SINGLE_PX,
              height: HBARS_ICON_SINGLE_PX,
            }
      )
    );
}

/**
 * Draws one row of the horizontal bars: name, logo, bar, value, and the tooltip on the bar.
 * @param {object} layout the horizontal bars layout, with `root`, `glass` and `tooltip`
 * @param {number} value the row's value
 * @param {number} index the row's position
 */
function hbarsAppendRow(layout, value, index) {
  const { block, root, glass, tooltip, zero, scale, positive, signed, unit, logos } = layout;
  const { pair, rowHeight, barHeight, ceiling } = layout;
  const y = ceiling + index * rowHeight;
  const barY = pair
    ? y + rowHeight - barHeight - HBARS_BAR_PAIR_GAP_PX
    : y + (rowHeight - barHeight) / 2;
  const length = Math.abs(value) * scale;
  const x = value >= 0 ? zero + (positive ? 0 : 1) : zero - 1 - length;
  const itemName = block.categories[index];
  const brand = logos ? rkResolveBrand(itemName) : null;
  hbarsAppendName(layout, { itemName, brand, y, barY });
  const color = hbarsTint(block, { signed, index, value });
  const bar = svg('rect', {
    x: x,
    y: barY,
    width: Math.max(length, 1),
    height: barHeight,
    rx: Math.min(HBARS_CORNER_RADIUS_PX, barHeight / 2),
    fill: glass.paint(color),
    opacity: value >= 0 ? 1 : HBARS_NEGATIVE_OPACITY,
  });
  glass.layer.appendChild(bar);
  const valueText = svg('text', {
    x: value >= 0 ? x + length + HBARS_VALUE_GAP_PX : zero + HBARS_VALUE_GAP_PX,
    y: barY + barHeight / 2 + HBARS_TEXT_DROP_PX,
    'text-anchor': 'start',
    class: 'val',
  });
  valueText.textContent = hbarsValueText(signed, unit, { value, decimals: block.decimales });
  root.appendChild(valueText);
  bar.addEventListener('mousemove', (event) => {
    tooltip.show(event, {
      label: itemName,
      value: (value >= 0 ? '+' : '') + formatNumber(value, 2) + (unit ? '\u00a0' + unit : ''),
      color,
    });
  });
  bar.addEventListener('mouseleave', tooltip.hide);
}

/**
 * Horizontal bars in a frame `width` wide (rkFitWidth: the card's width; `heightOverride`: the
 * height a vignette of the home screen leaves them). One row per name: its logo, the name, the
 * bar from zero (all negative: from a zero line on the right, leftwards; mixed: from a zero line
 * where it falls), the value at the bar's end or right of the zero line. When the names beside
 * the bars would take more than 45 % of the width or leave the bars less than a third of it
 * (phone, narrow vignette: a fund with a long name), each name goes on its own line above
 * its bar and the bars take the whole width; the text keeps 11.5 px at every width.
 * @param {object} block the bars block of build/
 * @param {object} options
 * @param {number} options.width the frame width in px
 * @param {ChartTooltip} options.tooltip the chart's tooltip
 * @param {number} [options.heightOverride] the height a vignette leaves the chart
 * @returns {SVGElement} the chart
 */
function rkHorizontalBarsSvg(block, { width, tooltip, heightOverride = null }) {
  const layout = hbarsBuildLayout(block, width, heightOverride);
  layout.tooltip = tooltip;
  layout.root = svg('svg', {
    viewBox: '0 0 ' + width + ' ' + layout.height,
    role: 'img',
    'aria-label': block.titre,
  });
  /* in a vignette, the rows centred in the height they do not fill */
  if (!layout.positive)
    layout.root.appendChild(
      svg('line', {
        x1: layout.zero,
        x2: layout.zero,
        y1: layout.ceiling,
        y2: layout.ceiling + layout.count * layout.rowHeight,
        stroke: 'var(--trait)',
      })
    );
  layout.glass = barsGlassLayer(layout.root, { width, height: layout.height, horizontal: true });
  layout.values.forEach((value, index) => hbarsAppendRow(layout, value, index));
  return layout.root;
}
const BARS_MARGIN_LEFT_PX = 44;
const BARS_MARGIN_RIGHT_PX = 6;
const BARS_MARGIN_TOP_PX = 10;
const BARS_MARGIN_TOP_WITH_TAGS_PX = 22;
const BARS_MARGIN_BOTTOM_PX = 24;
const BARS_NARROW_WIDTH_PX = 500;
const BARS_HEIGHT_NARROW_PX = 200;
const BARS_HEIGHT_WIDE_PX = 230;
const BARS_LABEL_LINE_HEIGHT_PX = 13;
const BARS_LABEL_BASELINE_PX = 6;
const BARS_LABEL_MIN_GAP_PX = 8;
const BARS_NAMED_BARS_MAX = 6;
const BARS_OUTLIER_MIN_BARS = 8;
const BARS_OUTLIER_QUARTILE = 0.75;
const BARS_OUTLIER_FACTOR = 4;
const BARS_OUTLIER_SHARE_DIVISOR = 5;
const BARS_PEAK_OVER_CAP_FACTOR = 2;
const BARS_TAG_CHAR_WIDTH_PX = 6.9;
const BARS_TAG_GAP_PX = 6;
const BARS_TAG_TOUCH_PX = 5.5;
const BARS_TAG_OFFSET_PX = 6;
const BARS_BAND_HEIGHT_RATIO = 0.2;
const BARS_BAND_GAP_PX = 7;
const BARS_STACKED_WIDTH_MIN_PX = 2;
const BARS_WIDTH_MAX_PX = 120;
const BARS_GROUPED_WIDTH_MIN_PX = 1.5;
const BARS_GROUP_INSET_MAX_PX = 8;
const BARS_GROUP_INSET_RATIO = 0.22;
const BARS_BAR_GAP_PX = 2;
const BARS_CORNER_RADIUS_PX = 4;
const BARS_BREAK_SLANT_MAX_PX = 3;
const BARS_BREAK_SLANT_RATIO = 0.25;
const BARS_ESTIMATE_INSET_PX = 0.75;
const BARS_ESTIMATE_STROKE_PX = 1.5;
const BARS_FORECAST_OPACITY = 0.45;
const BARS_KILO = 1000;
const BARS_TICK_TEXT_GAP_PX = 6;
const BARS_TICK_TEXT_DROP_PX = 4;

/**
 * Splits a bar label on two lines at the space that makes both halves the narrowest, so the few
 * bars of a small chart keep every name; it records the new widest half in `labelWidth`.
 * @param {string[]} parts the label as one line (a one-element array)
 * @param {object} options
 * @param {number} options.index the category's position
 * @param {number[]} options.labelWidth the measured widths, updated in place
 * @param {number} options.groupWidth the width one category owns
 * @returns {string[]} one or two lines
 */
function barsSplitLabel(parts, { index, labelWidth, groupWidth }) {
  const words = parts[0].split(' ');
  let best = null;
  if (labelWidth[index] <= groupWidth - BARS_LABEL_MIN_GAP_PX || words.length < 2) return parts;
  for (let k = 1; k < words.length; k++) {
    const halves = [words.slice(0, k).join(' '), words.slice(k).join(' ')];
    const width = Math.max(rkTextWidth(halves[0]), rkTextWidth(halves[1]));
    if (!best || width < best.width) best = { halves, width };
  }
  labelWidth[index] = best.width;
  return best.halves;
}

/**
 * Finds the smallest step (one label every `step` bars, counted from the last one) at which the
 * labels of a long series no longer touch.
 * @param {number[]} labelWidth the measured widths
 * @param {number} groupWidth the width one category owns
 * @returns {number} the label step
 */
function barsLabelStep(labelWidth, groupWidth) {
  const count = labelWidth.length;
  let step = 1;
  for (; step < count; step++) {
    let fits = true;
    for (let k = count - 1; k - step >= 0; k -= step)
      if (step * groupWidth < (labelWidth[k] + labelWidth[k - step]) / 2 + BARS_LABEL_MIN_GAP_PX) {
        fits = false;
        break;
      }
    if (fits) break;
  }
  return step;
}

/**
 * Lays out the labels under the bars once the width is the card's: few bars wrap their names on
 * two lines, many bars skip labels.
 * @param {object} block the bars block
 * @param {number} groupWidth the width one category owns
 * @param {boolean} fit true when drawn at the card's width
 * @returns {{ lines: string[][], labelWidth: number[], step: number }} the label layout
 */
function barsLabelLayout(block, groupWidth, fit) {
  const lines = block.categories.map((categoryName) => [String(categoryName)]);
  if (!fit) return { lines, labelWidth: [], step: 1 };
  const labelWidth = block.categories.map(rkTextWidth);
  if (block.categories.length > BARS_NAMED_BARS_MAX)
    return { lines, labelWidth, step: barsLabelStep(labelWidth, groupWidth) };
  return {
    lines: lines.map((labelLines, i) =>
      barsSplitLabel(labelLines, { index: i, labelWidth, groupWidth })
    ),
    labelWidth,
    step: 1,
  };
}

/**
 * Finds the bars far above the others (a flight among drives): they go over a break so the scale
 * stays readable; none when the series does not qualify.
 * @param {object} block the bars block
 * @param {number[]} totals the stacked total of each category
 * @param {number} floor the lowest value of the scale
 * @returns {{ outliers: number[], cap: number, peak: number }} the indexes and the scale cap
 */
function barsFindOutliers(block, totals, floor) {
  const count = block.categories.length;
  let outliers = [];
  let cap = 0;
  let peak = 0;
  const qualifies =
    (block.empile || block.series.length === 1) &&
    floor >= 0 &&
    count >= BARS_OUTLIER_MIN_BARS &&
    !(block.estimes || []).some(Boolean);
  if (!qualifies) return { outliers, cap, peak };
  const positives = totals.filter((amount) => amount > 0).sort((first, second) => first - second);
  const q3 =
    positives.length >= BARS_OUTLIER_MIN_BARS
      ? positives[Math.floor(positives.length * BARS_OUTLIER_QUARTILE)]
      : 0;
  outliers = q3
    ? totals
        .map((categoryTotal, i) => (categoryTotal > BARS_OUTLIER_FACTOR * q3 ? i : -1))
        .filter((i) => i >= 0)
    : [];
  if (outliers.length && outliers.length <= Math.floor(count / BARS_OUTLIER_SHARE_DIVISOR)) {
    const ordinary = computeYAxis(
      Math.max.apply(
        null,
        totals.filter((categoryTotal, i) => outliers.indexOf(i) < 0)
      )
    );
    cap = ordinary[ordinary.length - 1] || 1;
    outliers = outliers.filter((i) => totals[i] > cap);
    peak = Math.max.apply(null, [0].concat(outliers.map((i) => totals[i])));
    if (peak < BARS_PEAK_OVER_CAP_FACTOR * cap) outliers = [];
  } else outliers = [];
  return { outliers, cap, peak };
}

/**
 * Centres a run of total tags on their bars, clamped to the frame and in their order.
 * @param {{ tagWidth: number, anchorX: number, x?: number }[]} run the tags that touch
 * @param {number} width the frame width
 * @returns {object[]} the same tags, with their `x` set
 */
function barsPlaceTagRun(run, width) {
  const runWidth =
    run.reduce((runningTotal, totalTag) => runningTotal + totalTag.tagWidth, 0) +
    BARS_TAG_GAP_PX * (run.length - 1);
  let x = Math.max(
    0,
    Math.min(
      width - runWidth,
      run.reduce((runningTotal, totalTag) => runningTotal + totalTag.anchorX, 0) / run.length -
        runWidth / 2
    )
  );
  run.forEach((placedTag) => {
    placedTag.x = x + placedTag.tagWidth / 2;
    x += placedTag.tagWidth + BARS_TAG_GAP_PX;
  });
  return run;
}

/**
 * Builds the totals of the outlier bars in one row above the plot: two that would touch move
 * apart around their bars, in their order.
 * @param {object} layout the bars layout (its `tags` are filled, each with an `x`)
 */
function barsSpreadTags(layout) {
  const { outliers, totals, unit, groupWidth, width } = layout;
  outliers.forEach((i) => {
    const label = formatNumber(totals[i]) + (unit ? ' ' + unit : '');
    layout.tags.push({
      tagText: label,
      tagWidth: label.length * BARS_TAG_CHAR_WIDTH_PX,
      anchorX: BARS_MARGIN_LEFT_PX + i * groupWidth + groupWidth / 2,
    });
  });
  const runs = layout.tags.map((totalTag) => barsPlaceTagRun([totalTag], width));
  for (let runIndex = 1; runIndex < runs.length; ) {
    const left = runs[runIndex - 1][runs[runIndex - 1].length - 1];
    const right = runs[runIndex][0];
    if (right.x - right.tagWidth / 2 < left.x + left.tagWidth / 2 + BARS_TAG_TOUCH_PX) {
      runs.splice(
        runIndex - 1,
        2,
        barsPlaceTagRun(runs[runIndex - 1].concat(runs[runIndex]), width)
      );
      runIndex = Math.max(1, runIndex - 1);
    } else runIndex++;
  }
}

/**
 * The highest value of the series, estimates included (the estimated no-watch days sit in the
 * scale).
 * @param {object} block the bars block
 * @param {object[]} series the series of the block
 * @returns {number} the maximum, stacked when the bars are
 */
function barsMaxValue(block, series) {
  let max = block.empile
    ? Math.max.apply(
        null,
        block.categories.map((_, i) =>
          series.reduce(
            (runningTotal, seriesEntry) => runningTotal + (seriesEntry.valeurs[i] || 0),
            0
          )
        )
      )
    : Math.max.apply(
        null,
        series.reduce((merged, seriesEntry) => merged.concat(seriesEntry.valeurs), [])
      );
  (block.estimes || []).forEach((estimateEntry) => {
    if (estimateEntry && estimateEntry.v > max) max = estimateEntry.v;
  });
  return max;
}

/**
 * The width of one bar: a single stacked bar per date, or the share of the group a series owns.
 * @param {object} layout the bars layout
 * @returns {number} the bar width in px
 */
function barsBarWidth(layout) {
  const { block, series, groupWidth } = layout;
  const isSingle = block.empile || series.length === 1;
  if (isSingle)
    return Math.max(
      BARS_STACKED_WIDTH_MIN_PX,
      Math.min(BARS_WIDTH_MAX_PX, groupWidth - BARS_BAR_GAP_PX)
    );
  const inset = Math.min(BARS_GROUP_INSET_MAX_PX, groupWidth * BARS_GROUP_INSET_RATIO);
  return Math.max(
    BARS_GROUPED_WIDTH_MIN_PX,
    Math.min(BARS_WIDTH_MAX_PX, (groupWidth - inset) / series.length - BARS_BAR_GAP_PX)
  );
}

/**
 * Computes the vertical scale of the plot: ticks, the room of the break band, the bar width and
 * where the zero line falls.
 * @param {object} layout the bars layout, completed in place
 */
function barsComputeScale(layout) {
  const hasBreak = layout.outliers.length > 0;
  const maxValue = barsMaxValue(layout.block, layout.series);
  layout.ticks = chartCompactTicks(
    computeYAxis(hasBreak ? layout.cap : maxValue),
    layout.floor >= 0
  );
  layout.top = layout.ticks[layout.ticks.length - 1] || 1;
  layout.plotHeight = layout.height - layout.marginTop - layout.marginBottom;
  layout.bandHeight = hasBreak ? Math.round(layout.plotHeight * BARS_BAND_HEIGHT_RATIO) : 0;
  layout.bandGap = hasBreak ? BARS_BAND_GAP_PX : 0;
  layout.bodyHeight = layout.plotHeight - layout.bandHeight - layout.bandGap;
  layout.barWidth = barsBarWidth(layout);
  layout.scale = layout.bodyHeight / (layout.top - layout.floor);
  layout.zero = layout.marginTop + layout.plotHeight + layout.floor * layout.scale;
}

/**
 * Gathers everything the drawing steps of the vertical bars need (sizes, label layout, outliers,
 * scale), so each step takes one object instead of thirty variables.
 * @param {object} block the bars block
 * @param {object} options
 * @param {number} options.width the frame width in px
 * @param {ChartTooltip} options.tooltip the chart's tooltip
 * @param {boolean} [options.fit] true when drawn at the card's width (labels laid out for it),
 *   false when drawn at the chart's own width
 * @param {number} [options.heightOverride] the height a home vignette leaves the chart
 * @returns {object} the layout
 */
function barsBuildLayout(block, { width, tooltip, fit = false, heightOverride = null }) {
  const height =
    heightOverride || (width < BARS_NARROW_WIDTH_PX ? BARS_HEIGHT_NARROW_PX : BARS_HEIGHT_WIDE_PX);
  const series = block.series;
  const count = block.categories.length;
  const groupWidth = (width - BARS_MARGIN_LEFT_PX - BARS_MARGIN_RIGHT_PX) / count;
  const labels = barsLabelLayout(block, groupWidth, fit);
  const wrapped = labels.lines.some((labelLines) => labelLines.length > 1);
  const totals = block.categories.map((_, i) =>
    series.reduce((runningTotal, seriesEntry) => runningTotal + (seriesEntry.valeurs[i] || 0), 0)
  );
  const floor = block.empile
    ? 0
    : Math.min.apply(
        null,
        [0].concat(
          series
            .reduce((merged, seriesEntry) => merged.concat(seriesEntry.valeurs), [])
            .filter((amount) => amount != null)
        )
      );
  const found = barsFindOutliers(block, totals, floor);
  const singleStats = barsSingleSeriesStats(block);
  const sparseX =
    count > BARS_NAMED_BARS_MAX ? chartSparseXIndices(count, GLASS_TIME_X_LABELS_TARGET) : null;
  const hasTopPill = Boolean(singleStats && singleStats.lastVal > 0);
  const layout = {
    ...labels,
    ...found,
    block,
    series,
    count,
    width,
    height,
    tooltip,
    fit,
    wrapped,
    totals,
    floor,
    groupWidth,
    singleStats,
    sparseX,
    tags: [],
    unit: block.unite || '',
    root: svg('svg', {
      viewBox: '0 0 ' + width + ' ' + height,
      role: 'img',
      'aria-label': block.titre,
    }),
    marginBottom: BARS_MARGIN_BOTTOM_PX + (wrapped ? BARS_LABEL_LINE_HEIGHT_PX : 0),
    marginTop:
      found.outliers.length || hasTopPill ? BARS_MARGIN_TOP_WITH_TAGS_PX + 6 : BARS_MARGIN_TOP_PX,
  };
  barsSpreadTags(layout);
  barsComputeScale(layout);
  return layout;
}

/**
 * The y of a value: above the break, what exceeds the scale is squeezed into the top band.
 * @param {object} layout the bars layout
 * @param {number} value the value to place
 * @returns {number} the y coordinate
 */
function barsValueY(layout, value) {
  const { outliers, top, zero, bodyHeight, bandGap, bandHeight, peak, scale } = layout;
  return outliers.length && value > top
    ? zero - bodyHeight - bandGap - ((value - top) / (peak - top)) * bandHeight
    : zero - value * scale;
}

/**
 * Draws one horizontal grid line and its value label (thousands as « 2 k »).
 * @param {object} layout the bars layout
 * @param {number} tick the value of the line
 */
function barsAppendGridTick(layout, tick) {
  const { root, zero, scale, width } = layout;
  const y = zero - tick * scale;
  root.appendChild(
    svg('line', {
      x1: BARS_MARGIN_LEFT_PX,
      x2: width - BARS_MARGIN_RIGHT_PX,
      y1: y,
      y2: y,
      stroke: 'var(--v-line,var(--trait))',
      'stroke-dasharray': tick ? '2 4' : '',
    })
  );
  const labelText = svg('text', {
    x: BARS_MARGIN_LEFT_PX - BARS_TICK_TEXT_GAP_PX,
    y: y + BARS_TICK_TEXT_DROP_PX,
    'text-anchor': 'end',
  });
  labelText.textContent =
    tick >= BARS_KILO
      ? formatNumber(tick / BARS_KILO, tick % BARS_KILO ? 1 : 0) + ' k'
      : formatNumber(tick);
  root.appendChild(labelText);
}

/**
 * Draws the horizontal grid lines and their value labels, so bar heights read against round values.
 * @param {object} layout the bars layout
 */
function barsAppendGrid(layout) {
  layout.ticks.forEach((tick) => barsAppendGridTick(layout, tick));
}

/**
 * Draws the outlined bar of an estimated no-watch day, over a light fill.
 * @param {object} layout the bars layout
 * @param {{ category: string, dataSeries: object, slot: number, groupX: number,
 *   estimate: object }} bar the bar to draw
 */
function barsAppendEstimate(layout, bar) {
  const { block, root, tooltip, scale, zero, barWidth } = layout;
  const { category, dataSeries, slot, groupX, estimate } = bar;
  const height = estimate.v * scale;
  const left = groupX + slot * (barWidth + BARS_BAR_GAP_PX) + BARS_ESTIMATE_INSET_PX;
  const top = zero - height + BARS_ESTIMATE_INSET_PX;
  const width = barWidth - BARS_ESTIMATE_STROKE_PX;
  const corner = Math.min(BARS_CORNER_RADIUS_PX, height - BARS_ESTIMATE_INSET_PX);
  const colourName = dataSeries.couleur || 'serie-1';
  const shape = svg('path', {
    d:
      'M' +
      left +
      ',' +
      zero +
      'V' +
      (top + corner) +
      'q0,' +
      -corner +
      ' ' +
      corner +
      ',' +
      -corner +
      'H' +
      (left + width - corner) +
      'q' +
      corner +
      ',0 ' +
      corner +
      ',' +
      corner +
      'V' +
      zero +
      'Z',
    style:
      'fill:color-mix(in srgb,var(--' +
      colourName +
      ') 14%,transparent);stroke:var(--' +
      colourName +
      ');stroke-width:1.5',
    class: 'estime',
  });
  root.appendChild(shape);
  shape.addEventListener('mousemove', (event) => {
    tooltip.show(event, {
      label: category + ' \u00b7 estim\u00e9',
      value: glassFormatValue(estimate.v, block.unite),
      color: 'var(--' + colourName + ')',
      detail:
        estimate.base +
        (estimate.detail && estimate.detail.length > 1
          ? ' (' + estimate.detail.join(', ') + ')'
          : ''),
    });
  });
  shape.addEventListener('mouseleave', tooltip.hide);
}

/**
 * Draws a hollow dashed capsule at the baseline for an empty or missing period (« en creux »).
 * @param {object} layout the bars layout
 * @param {{ category: string, slot: number, groupX: number }} bar the bar to draw
 */
function barsAppendMissing(layout, bar) {
  const { block, root, tooltip, zero, barWidth } = layout;
  const { category, slot, groupX } = bar;
  if (block.empile && slot > 0) return;
  const left = block.empile ? groupX : groupX + slot * (barWidth + BARS_BAR_GAP_PX);
  const shape = svg('rect', {
    x: left,
    y: zero - GLASS_EMPTY_BAR_HEIGHT_PX,
    width: barWidth,
    height: GLASS_EMPTY_BAR_HEIGHT_PX,
    rx: GLASS_EMPTY_BAR_RADIUS_PX,
    fill: 'none',
    stroke: 'var(--texte-3)',
    'stroke-dasharray': '2 2',
    'stroke-width': 1.2,
    class: 'rk-manque',
  });
  root.appendChild(shape);
  shape.addEventListener('mousemove', (event) => {
    tooltip.show(event, {
      label: category,
      value: block.manquant_libelle || 'pas de relevé',
      color: 'var(--texte-3)',
    });
  });
  shape.addEventListener('mouseleave', tooltip.hide);
}

/**
 * Draws one segment of a stacked bar: flat on the base, 1.5 px gap between segments, rounded top
 * on the highest non-zero segment.
 * @param {object} layout the bars layout
 * @param {{ category: string, dataSeries: object, slot: number, index: number, value: number,
 *   left: number }} bar the segment to draw
 */
function barsAppendStackedSegment(layout, bar) {
  const { series, root, glass, tooltip, barWidth, block } = layout;
  const { category, dataSeries, slot, index, value, left } = bar;
  let below = 0;
  for (let lowerIndex = 0; lowerIndex < slot; lowerIndex++)
    below += series[lowerIndex].valeurs[index] || 0;
  let isTop = true;
  for (let upperIndex = slot + 1; upperIndex < series.length; upperIndex++) {
    if ((series[upperIndex].valeurs[index] || 0) > 0) {
      isTop = false;
      break;
    }
  }
  const top = barsValueY(layout, below + value);
  const rawBottom = barsValueY(layout, below);
  const gap = below > 0 && rawBottom - top > 3 ? 1.5 : 0;
  const bottom = rawBottom - gap;
  const segHeight = Math.max(bottom - top, 0);
  if (segHeight <= 0) return;
  const color = 'var(--' + (dataSeries.couleur || 'serie-1') + ')';
  const shape = isTop
    ? svg('path', {
        d: chartRoundedBarPath({
          left,
          zero: bottom,
          width: barWidth,
          height: segHeight,
          radius: GLASS_BAR_CORNER_PX,
        }),
        fill: glass.paint(color),
      })
    : svg('rect', {
        x: left,
        y: top,
        width: barWidth,
        height: segHeight,
        fill: glass.paint(color),
      });
  root.appendChild(shape);
  shape.addEventListener('mousemove', (event) => {
    const total = series.reduce((sum, entry) => sum + (entry.valeurs[index] || 0), 0);
    tooltip.show(event, {
      label: category + ' \u00b7 ' + dataSeries.nom,
      value: glassFormatValue(value, block.unite),
      color,
      detail: 'total\u00a0' + glassFormatValue(total, block.unite),
    });
  });
  shape.addEventListener('mouseleave', tooltip.hide);
}

/**
 * Draws one bar of a grouped or single-series chart: rounded top, flat on the baseline; in a
 * single-series time chart, the current bar is full and glows, and earlier bars are muted.
 * @param {object} layout the bars layout
 * @param {{ category: string, dataSeries: object, index: number, value: number, left: number,
 *   height: number, forecast: boolean }} bar the bar to draw
 */
function barsAppendGroupedBar(layout, bar) {
  const { block, root, glass, tooltip, zero, barWidth, singleStats } = layout;
  const { category, dataSeries, index, value, left, height, forecast } = bar;
  const color = 'var(--' + (dataSeries.couleur || 'serie-1') + ')';
  const current = Boolean(singleStats) && index === singleStats.lastIdx && !forecast;
  let opacity = 1;
  if (forecast) opacity = BARS_FORECAST_OPACITY;
  else if (singleStats && !current) opacity = GLASS_BAR_MUTED_OPACITY;
  const shape = svg('path', {
    d: chartRoundedBarPath({
      left,
      zero,
      width: barWidth,
      height,
      radius: GLASS_BAR_CORNER_PX,
      downward: value < 0,
    }),
    /* a faded bar keeps its plain colour: pale and transparent at once, it turned grey */
    fill: opacity < 1 ? color : glass.paint(color),
    opacity,
  });
  (current ? glass.layer : root).appendChild(shape);
  shape.addEventListener('mousemove', (event) => {
    tooltip.show(event, {
      label: category + (layout.series.length > 1 ? ' \u00b7 ' + dataSeries.nom : ''),
      value:
        glassFormatValue(value, block.unite, singleStats ? singleStats.decimals : undefined) +
        (forecast ? ' (pr\u00e9vu)' : ''),
      color,
      detail: block.infos && block.infos[index] ? block.infos[index] : undefined,
    });
  });
  shape.addEventListener('mouseleave', tooltip.hide);
}

/**
 * Draws the bar of one series on one date, picking the look that fits: estimate, missing reading,
 * stacked segment or grouped bar.
 * @param {object} layout the bars layout
 * @param {{ category: string, index: number, slot: number, groupX: number }} cell the date and
 *   the series slot to draw
 */
function barsAppendBar(layout, cell) {
  const { block, series, barWidth, zero, top } = layout;
  const { category, index, slot, groupX } = cell;
  const dataSeries = series[slot];
  const value = dataSeries.valeurs[index];
  if (value == null) return;
  const estimate = slot === 0 && !value && block.estimes && block.estimes[index];
  if (estimate) {
    barsAppendEstimate(layout, { category, dataSeries, slot, groupX, estimate });
    return;
  }
  if (block.manquants && block.manquants.indexOf(index) >= 0 && !value) {
    barsAppendMissing(layout, { category, slot, groupX });
    return;
  }
  const height =
    layout.outliers.length && value > top
      ? zero - barsValueY(layout, value)
      : Math.abs(value) * layout.scale;
  const left = block.empile ? groupX : groupX + slot * (barWidth + BARS_BAR_GAP_PX);
  const forecast = block.previsionnel_depuis != null && index >= block.previsionnel_depuis;
  const bar = { category, dataSeries, slot, index, value, left, height, forecast };
  if (block.empile) barsAppendStackedSegment(layout, bar);
  else barsAppendGroupedBar(layout, bar);
}

/**
 * Writes the label of a category under its bars (on two lines when it was wrapped), only every
 * `step` bars so labels never touch.
 * @param {object} layout the bars layout
 * @param {string} category the category's name
 * @param {number} index the category's position
 */
function barsAppendCategoryLabel(layout, category, index) {
  const { root, count, step, fit, labelWidth, lines, groupWidth, width, height, wrapped, sparseX } =
    layout;
  if (sparseX ? !sparseX.has(index) : (count - 1 - index) % step !== 0) return;
  let x = BARS_MARGIN_LEFT_PX + index * groupWidth + groupWidth / 2;
  if (fit && labelWidth[index])
    x = Math.max(labelWidth[index] / 2, Math.min(width - labelWidth[index] / 2, x));
  const text = svg('text', {
    x,
    y: height - BARS_LABEL_BASELINE_PX - (wrapped ? BARS_LABEL_LINE_HEIGHT_PX : 0),
    'text-anchor': 'middle',
  });
  if (lines[index].length > 1)
    lines[index].forEach((line, k) => {
      const span = svg('tspan', { x, dy: k ? BARS_LABEL_LINE_HEIGHT_PX : 0 });
      span.textContent = line;
      text.appendChild(span);
    });
  else text.textContent = category;
  root.appendChild(text);
}

/**
 * Draws the slanted band of the panel's colour across one outlier bar: the break of the scale.
 * @param {object} layout the bars layout
 * @param {number} i the outlier's category index
 */
function barsAppendBreak(layout, i) {
  const { root, groupWidth, barWidth, zero, bodyHeight, bandGap } = layout;
  const x = BARS_MARGIN_LEFT_PX + i * groupWidth + (groupWidth - barWidth) / 2;
  const y = zero - bodyHeight;
  const slant = Math.min(BARS_BREAK_SLANT_MAX_PX, barWidth * BARS_BREAK_SLANT_RATIO);
  root.appendChild(
    svg('polygon', {
      points:
        x -
        1 +
        ',' +
        (y + slant) +
        ' ' +
        (x + barWidth + 1) +
        ',' +
        (y - slant) +
        ' ' +
        (x + barWidth + 1) +
        ',' +
        (y - slant - bandGap) +
        ' ' +
        (x - 1) +
        ',' +
        (y + slant - bandGap),
      style: 'fill:var(--rk-panneau,var(--surface));pointer-events:none',
      class: 'rk-coupe',
    })
  );
}

/**
 * Draws the break of the scale across each outlier bar, so a reader sees those bars are cut.
 * @param {object} layout the bars layout
 */
function barsAppendBreaks(layout) {
  layout.outliers.forEach((i) => barsAppendBreak(layout, i));
}

/**
 * Draws the totals of the outlier bars above the plot.
 * @param {object} layout the bars layout
 */
function barsAppendTags(layout) {
  layout.tags.forEach((tag) => {
    const text = svg('text', {
      x: tag.x,
      y: layout.marginTop - BARS_TAG_OFFSET_PX,
      'text-anchor': 'middle',
      class: 'val',
    });
    text.textContent = tag.tagText;
    layout.root.appendChild(text);
  });
}

/**
 * The vertical bars of blocBarres in a frame `width` wide. Labels under the bars: one every few
 * bars when they would touch, counted from the last one. A bar above four times the third
 * quartile (the weeks of a flight among the drives; 8 bars or more, one in five at most, stacked
 * or a single series, no estimate) goes over a break: the scale is the ordinary bars' one, what
 * goes beyond it fills a band above the break, its total written above the plot (« 1 984 km »);
 * no bar ever leaves the frame.
 * @param {object} block the bars block of build/
 * @param {object} options
 * @param {number} options.width the frame width in px
 * @param {ChartTooltip} options.tooltip the chart's tooltip
 * @param {boolean} [options.fit] drawn at the card's width (labels laid out for it),
 *   false when drawn at the chart's own width
 * @param {number} [options.heightOverride] the height a vignette of the home screen leaves it
 * @returns {SVGElement} the chart
 */
function rkBarsSvg(block, { width, tooltip, fit = false, heightOverride = null }) {
  const layout = barsBuildLayout(block, { width, tooltip, fit, heightOverride });
  const { series, groupWidth, barWidth, singleStats } = layout;
  barsAppendGrid(layout);
  layout.glass = barsGlassLayer(layout.root, {
    width,
    height: layout.height,
    stacked: Boolean(block.empile),
  });
  block.categories.forEach((category, index) => {
    const groupX = block.empile
      ? BARS_MARGIN_LEFT_PX + index * groupWidth + (groupWidth - barWidth) / 2
      : BARS_MARGIN_LEFT_PX +
        index * groupWidth +
        (groupWidth - series.length * (barWidth + BARS_BAR_GAP_PX) + BARS_BAR_GAP_PX) / 2;
    series.forEach((_, slot) => barsAppendBar(layout, { category, index, slot, groupX }));
    barsAppendCategoryLabel(layout, category, index);
  });
  if (singleStats && singleStats.average > 0 && singleStats.average <= layout.top) {
    const avgY = barsValueY(layout, singleStats.average);
    const avgLine = svg('line', {
      x1: BARS_MARGIN_LEFT_PX,
      x2: width - BARS_MARGIN_RIGHT_PX,
      y1: avgY,
      y2: avgY,
      stroke: 'var(--' + (series[0].couleur || 'serie-1') + ')',
      'stroke-dasharray': '4 4',
      'stroke-width': 1.2,
      opacity: GLASS_AVG_LINE_OPACITY,
      class: 'rk-avg-line',
    });
    rkDrawBehind(layout.root, avgLine);
  }
  barsAppendBreaks(layout);
  barsAppendTags(layout);
  if (singleStats && singleStats.lastVal > 0 && !layout.outliers.includes(singleStats.lastIdx)) {
    const pillX = BARS_MARGIN_LEFT_PX + singleStats.lastIdx * groupWidth + groupWidth / 2;
    const pillY = barsValueY(layout, singleStats.lastVal);
    chartAppendValueLabel(layout.root, {
      anchorX: pillX,
      anchorY: pillY,
      text: glassFormatValue(singleStats.lastVal, block.unite, singleStats.decimals),
      width,
      marginLeft: BARS_MARGIN_LEFT_PX,
      marginRight: BARS_MARGIN_RIGHT_PX,
      marginTop: layout.marginTop,
    });
  }
  return layout.root;
}
const AXIS_LABEL_MIN_GAP_PX = 8;

/**
 * Labels of a time axis that never touch: one every step points, counted from the last one, 8 px
 * apart at least (the rule of the vertical bars).
 * @param {string[]} labels the axis labels
 * @param {number} stepSize the distance between two points in px
 * @returns {number} the label step (1 = every point)
 */
function rkAxisStep(labels, stepSize) {
  const labelWidth = labels.map((labelText) => rkTextWidth(labelText));
  const widest = Math.max.apply(null, labelWidth.concat([0]));
  let step = 1;
  while (step < labels.length && step * stepSize < widest + AXIS_LABEL_MIN_GAP_PX) step++;
  return step;
}

const LINE_MARGIN_LEFT_PX = 44;
const LINE_MARGIN_BOTTOM_PX = 24;
const LINE_MARGIN_TOP_PX = 26;
const LINE_MARGIN_RIGHT_PX = 14;
const LINE_NARROW_WIDTH_PX = 500;
const LINE_HEIGHT_NARROW_PX = 200;
const LINE_HEIGHT_WIDE_PX = 230;
const LINE_TICK_TARGET_COUNT = 3;
const LINE_NICE_STEPS = [1, 2, 2.5, 5];
const LINE_STEP_FALLBACK = 10;
const LINE_FLOOR_ROOM_RATIO = 0.1;
const LINE_CEILING_ROOM_RATIO = 0.25;
const LINE_TOP_EPSILON_RATIO = 0.0001;
const LINE_FORECAST_FILL_OPACITY = 0.45;
const LINE_STROKE_PX = 2.5;
const LINE_DOT_RADIUS_PX = 4;
const LINE_LABEL_BASELINE_PX = 6;
const LINE_TICK_TEXT_GAP_PX = 6;
const LINE_TICK_TEXT_DROP_PX = 4;

/**
 * Crops the value axis to the data (« Épargne en fin de mois » does not start at 0 with an empty
 * bottom), with headroom above for the last value.
 * @param {number[]} values the series values
 * @returns {{ floor: number, ticks: number[], top: number }} the axis
 */
function lineComputeAxis(values) {
  const lowest = Math.min.apply(null, values);
  const highest = Math.max.apply(null, values);
  const span = highest - lowest || Math.abs(highest) * LINE_FLOOR_ROOM_RATIO || 1;
  const power = Math.pow(AXIS_DECIMAL_BASE, Math.floor(Math.log10(span / LINE_TICK_TARGET_COUNT)));
  const ratio = span / LINE_TICK_TARGET_COUNT / power;
  const stepSize =
    (LINE_NICE_STEPS.find((niceStep) => ratio <= niceStep) || LINE_STEP_FALLBACK) * power;
  const floor = Math.floor((lowest - span * LINE_FLOOR_ROOM_RATIO) / stepSize) * stepSize;
  const rawTicks = [];
  for (
    let axisValue = floor;
    axisValue - stepSize < highest + span * LINE_CEILING_ROOM_RATIO;
    axisValue += stepSize
  )
    rawTicks.push(axisValue);
  const top = rawTicks[rawTicks.length - 1] + stepSize * LINE_TOP_EPSILON_RATIO;
  return { floor, ticks: chartCompactTicks(rawTicks, false), top };
}

/**
 * The x of a point of the line chart.
 * @param {object} layout the line layout
 * @param {number} index the point's position
 * @returns {number} x in px
 */
function lineX(layout, index) {
  return LINE_MARGIN_LEFT_PX + (index / Math.max(1, layout.points.length - 1)) * layout.plotWidth;
}

/**
 * The y of a value of the line chart.
 * @param {object} layout the line layout
 * @param {number} value the value
 * @returns {number} y in px
 */
function lineY(layout, value) {
  const { marginTop, plotHeight, floor, top } = layout;
  return marginTop + plotHeight - ((value - floor) / (top - floor)) * plotHeight;
}

/**
 * Draws one grid line of the line chart and its value label.
 * @param {object} layout the line layout
 * @param {number} tick the value of the line
 */
function lineAppendGridTick(layout, tick) {
  const { root, width } = layout;
  const y = lineY(layout, tick);
  root.appendChild(
    svg('line', {
      x1: LINE_MARGIN_LEFT_PX,
      x2: width - LINE_MARGIN_RIGHT_PX,
      y1: y,
      y2: y,
      stroke: 'var(--v-line,var(--trait))',
      'stroke-dasharray': '2 4',
    })
  );
  const labelText = svg('text', {
    x: LINE_MARGIN_LEFT_PX - LINE_TICK_TEXT_GAP_PX,
    y: y + LINE_TICK_TEXT_DROP_PX,
    'text-anchor': 'end',
  });
  labelText.textContent =
    Math.abs(tick) >= BARS_KILO
      ? formatNumber(tick / BARS_KILO, tick % BARS_KILO ? 1 : 0) + ' k'
      : formatNumber(tick);
  root.appendChild(labelText);
}

/**
 * Draws the grid lines and value labels of the line chart, so the curve reads against round values.
 * @param {object} layout the line layout
 */
function lineAppendGrid(layout) {
  layout.ticks.forEach((tick) => lineAppendGridTick(layout, tick));
}

/**
 * Draws the gradient-faded area and smoothed 2.5 px curve from `from` to `to`: the measured part
 * glows, the forecast is dashed and plain.
 * @param {object} layout the line layout
 * @param {object} options
 * @param {number} options.from the first point index
 * @param {number} options.to the last point index
 * @param {boolean} [options.dashed] true for the forecast part
 */
function lineAppendTrace(layout, { from, to, dashed = false }) {
  const { root, points, values, width, height, marginTop, plotHeight, areaFill } = layout;
  const pointList = [];
  for (let i = from; i <= to && i < points.length; i++)
    pointList.push({ x: lineX(layout, i), y: lineY(layout, values[i]) });
  if (pointList.length < 2) return;
  const curvePath = rkSmoothPath(pointList);
  const baseY = (marginTop + plotHeight).toFixed(1);
  const firstX = pointList[0].x.toFixed(1);
  const lastX = pointList[pointList.length - 1].x.toFixed(1);
  root.appendChild(
    svg('path', {
      d: curvePath + ' L' + lastX + ',' + baseY + ' L' + firstX + ',' + baseY + ' Z',
      fill: areaFill,
      'fill-opacity': dashed ? LINE_FORECAST_FILL_OPACITY : 1,
      stroke: 'none',
      class: 'rk-aire',
    })
  );
  const target = dashed
    ? root
    : chartGlowLayer(root, { width, height, blur: CURVE_GLOW_BLUR_PX }).layer;
  target.appendChild(
    svg('path', {
      d: curvePath,
      fill: 'none',
      stroke: 'var(--serie-1)',
      'stroke-width': LINE_STROKE_PX,
      'stroke-linejoin': 'round',
      'stroke-linecap': 'round',
      'stroke-dasharray': dashed ? '5 4' : '',
      class: 'rk-lisse',
    })
  );
}

/**
 * Picks at most 3 evenly spaced date labels (start, middle, end) for a clean glass time axis.
 * @param {object} layout the line layout
 * @returns {Set<number>} the indexes that get a label
 */
function lineLabelIndexes(layout) {
  return chartSparseXIndices(layout.points.length, GLASS_TIME_X_LABELS_TARGET);
}

/**
 * Writes the date label under a point; the first and last labels are anchored to their ends so
 * they never overflow the frame.
 * @param {object} layout the line layout
 * @param {Array} point the point, `[label, value]` (wire shape of blocCourbe)
 * @param {number} i the point's position
 */
function lineAppendPointLabel(layout, point, i) {
  const { root, points, height } = layout;
  const labelText = svg('text', {
    x: lineX(layout, i),
    y: height - LINE_LABEL_BASELINE_PX,
    'text-anchor': i === 0 ? 'start' : i === points.length - 1 ? 'end' : 'middle',
  });
  labelText.textContent = point[0];
  root.appendChild(labelText);
}

/**
 * Draws the dot of the focal point: marked by a pale ring when measured, hollow for a forecast.
 * @param {object} layout the line layout
 * @param {Array} point the point, `[label, value]` (wire shape of blocCourbe)
 * @param {number} i the point's position
 */
function lineAppendDot(layout, point, i) {
  const { root, cut } = layout;
  const x = lineX(layout, i);
  const y = lineY(layout, point[1]);
  if (i < cut) {
    chartAppendLastDot(root, { x, y, color: 'var(--serie-1)' });
    return;
  }
  root.appendChild(
    svg('circle', {
      cx: x,
      cy: y,
      r: LINE_DOT_RADIUS_PX,
      fill: 'var(--v-float,var(--surface))',
      stroke: 'var(--serie-1)',
      'stroke-width': LINE_STROKE_PX,
      class: 'rk-last-pt',
    })
  );
}

/**
 * Adds a dashed hover crosshair, active dot, and full-plot hover zone showing the two-line glass
 * tooltip for the nearest point.
 * @param {object} layout the line layout
 */
function lineAppendHover(layout) {
  const { root, points, tooltip, cut, block, marginTop, plotHeight, plotWidth, width } = layout;
  const cross = svg('line', {
    y1: marginTop,
    y2: marginTop + plotHeight,
    stroke: 'var(--texte-3)',
    'stroke-dasharray': '2 3',
    opacity: '0',
    class: 'rk-hover-guide',
  });
  const dot = svg('circle', {
    r: 4.5,
    fill: 'var(--serie-1)',
    stroke: 'var(--v-float,var(--surface))',
    'stroke-width': 2,
    opacity: '0',
    class: 'rk-hover-dot',
  });
  const zone = svg('rect', {
    x: LINE_MARGIN_LEFT_PX,
    y: marginTop,
    width: plotWidth,
    height: plotHeight,
    fill: 'transparent',
  });
  root.appendChild(cross);
  root.appendChild(dot);
  root.appendChild(zone);
  zone.addEventListener('mousemove', (event) => {
    const box = root.getBoundingClientRect();
    const relX = ((event.clientX - box.left) / box.width) * width;
    const i = Math.max(
      0,
      Math.min(
        points.length - 1,
        Math.round(((relX - LINE_MARGIN_LEFT_PX) / plotWidth) * (points.length - 1))
      )
    );
    const px = lineX(layout, i);
    const py = lineY(layout, points[i][1]);
    cross.setAttribute('x1', px);
    cross.setAttribute('x2', px);
    cross.setAttribute('opacity', '1');
    dot.setAttribute('cx', px);
    dot.setAttribute('cy', py);
    dot.setAttribute('opacity', '1');
    tooltip.show(event, {
      label: points[i][0] + (i >= cut ? ' (prévu)' : ''),
      value: glassFormatValue(points[i][1], block.unite),
      color: 'var(--serie-1)',
    });
  });
  zone.addEventListener('mouseleave', () => {
    tooltip.hide();
    cross.setAttribute('opacity', '0');
    dot.setAttribute('opacity', '0');
  });
}

/**
 * Draws the sparse date labels, the focal end dot(s), and the hover overlay.
 * @param {object} layout the line layout
 */
function lineAppendPoints(layout) {
  const { points, cut } = layout;
  const labelled = lineLabelIndexes(layout);
  points.forEach((point, i) => {
    if (labelled.has(i)) lineAppendPointLabel(layout, point, i);
  });
  const lastMeasured = Math.max(0, Math.min(points.length - 1, cut - 1));
  lineAppendDot(layout, points[lastMeasured], lastMeasured);
  if (cut < points.length) lineAppendDot(layout, points[points.length - 1], points.length - 1);
  lineAppendHover(layout);
}

/**
 * Draws a line chart at the given size; used for the first drawing and by rkFitWidth to redraw
 * at the card's width, and at a vignette's height: the text keeps 11.5 px.
 * @param {object} block the line block of build/
 * @param {object} options
 * @param {ChartTooltip} options.tooltip the chart's tooltip
 * @param {number} options.cut the index where the forecast starts
 * @param {number} options.width the frame width in px
 * @param {number|null} [options.heightOverride] the height a vignette leaves the chart
 * @returns {SVGElement} the chart
 */
function lineDraw(block, { tooltip, cut, width, heightOverride = null }) {
  const points = block.points;
  const values = points.map((point) => point[1]);
  const height =
    heightOverride || (width < LINE_NARROW_WIDTH_PX ? LINE_HEIGHT_NARROW_PX : LINE_HEIGHT_WIDE_PX);
  const axis = lineComputeAxis(values);
  const root = svg('svg', {
    viewBox: '0 0 ' + width + ' ' + height,
    role: 'img',
    'aria-label': block.titre,
  });
  const layout = {
    block,
    points,
    values,
    tooltip,
    cut,
    width,
    height,
    marginTop: LINE_MARGIN_TOP_PX,
    plotHeight: height - LINE_MARGIN_TOP_PX - LINE_MARGIN_BOTTOM_PX,
    plotWidth: width - LINE_MARGIN_LEFT_PX - LINE_MARGIN_RIGHT_PX,
    ...axis,
    root,
    areaFill: chartAppendAreaGradient(root, 'var(--serie-1)'),
  };
  lineAppendGrid(layout);
  lineAppendTrace(layout, { from: 0, to: cut - 1, dashed: false });
  lineAppendTrace(layout, { from: Math.max(cut - 1, 0), to: points.length - 1, dashed: true });
  lineAppendPoints(layout);
  const focalIdx = Math.max(0, Math.min(points.length - 1, cut - 1));
  chartAppendValueLabel(layout.root, {
    anchorX: lineX(layout, focalIdx),
    anchorY: lineY(layout, values[focalIdx]),
    text: glassFormatValue(values[focalIdx], block.unite),
    width,
    marginLeft: LINE_MARGIN_LEFT_PX,
    marginRight: LINE_MARGIN_RIGHT_PX,
    marginTop: LINE_MARGIN_TOP_PX,
  });
  return layout.root;
}

/**
 * Renders a `blocCourbe` block: a line chart with its forecast part dashed.
 * @param {object} block the line block of build/
 * @returns {HTMLElement} the card
 */
function renderLineBlock(block) {
  const card = el('div', 'carte graphe');
  card.appendChild(el('h4', null, block.titre));
  const tooltip = attachTooltip(card);
  const cut = block.previsionnel_depuis == null ? block.points.length : block.previsionnel_depuis;
  const draw = (width, heightOverride) => lineDraw(block, { tooltip, cut, width, heightOverride });
  card.appendChild(draw(CHART_FULL_WIDTH || BARS_BLOCK_DEFAULT_WIDTH_PX, null));
  rkFitWidth(card, draw);
  if (block.previsionnel_depuis != null) {
    const legend = el('div', 'legende');
    legend.appendChild(el('span', null, 'Trait plein : réalisé · pointillé : prévisionnel'));
    card.appendChild(legend);
  }
  return card;
}

const AREA_MARGIN_LEFT_PX = 46;
const AREA_MARGIN_BOTTOM_PX = 24;
const AREA_MARGIN_TOP_PX = 20;
const AREA_MARGIN_RIGHT_PX = 14;
const AREA_HEIGHT_NARROW_PX = 206;
const AREA_HEIGHT_WIDE_PX = 236;
const AREA_OPACITY = 0.85;
const AREA_MARK_LABEL_GAP_PX = 5;
const AREA_MARK_LABEL_DROP_PX = 7;
const AREA_MARK_ACCENT_STROKE_PX = 1.5;
const AREA_CURSOR_OPACITY = 0.45;

/**
 * The x of a category of the stacked area chart.
 * @param {object} layout the area layout
 * @param {number} index the category's position
 * @returns {number} x in px
 */
function areaX(layout, index) {
  return AREA_MARGIN_LEFT_PX + (index / Math.max(1, layout.count - 1)) * layout.plotWidth;
}

/**
 * The y of a value of the stacked area chart.
 * @param {object} layout the area layout
 * @param {number} value the value
 * @returns {number} y in px
 */
function areaY(layout, value) {
  return AREA_MARGIN_TOP_PX + layout.plotHeight - (value / layout.top) * layout.plotHeight;
}

/**
 * Draws one grid line of the area chart and its value label.
 * @param {object} layout the area layout
 * @param {number} tick the value of the line
 */
function areaAppendGridTick(layout, tick) {
  const { root, width } = layout;
  root.appendChild(
    svg('line', {
      x1: AREA_MARGIN_LEFT_PX,
      x2: width - AREA_MARGIN_RIGHT_PX,
      y1: areaY(layout, tick),
      y2: areaY(layout, tick),
      stroke: 'var(--v-line,var(--trait))',
      'stroke-dasharray': tick ? '2 4' : '',
    })
  );
  const labelText = svg('text', {
    x: AREA_MARGIN_LEFT_PX - LINE_TICK_TEXT_GAP_PX,
    y: areaY(layout, tick) + LINE_TICK_TEXT_DROP_PX,
    'text-anchor': 'end',
  });
  labelText.textContent =
    tick >= BARS_KILO
      ? formatNumber(tick / BARS_KILO, tick % BARS_KILO ? 1 : 0) + ' k'
      : formatNumber(tick);
  root.appendChild(labelText);
}

/**
 * Draws the grid lines and value labels of the area chart, so the stack reads against round values.
 * @param {object} layout the area layout
 */
function areaAppendGrid(layout) {
  layout.ticks.forEach((tick) => areaAppendGridTick(layout, tick));
}

/**
 * Draws the band of one series on top of the bands below it.
 * @param {object} layout the area layout
 * @param {object} dataSeries the series to draw (wire shape: valeurs, couleur)
 * @param {number[]} base the top of the bands below, per category
 * @returns {number[]} the top of this band, the base of the next one
 */
function areaAppendBand(layout, dataSeries, base) {
  const { root } = layout;
  const ceiling = base.map((baseValue, i) => baseValue + (dataSeries.valeurs[i] || 0));
  const areaPath =
    'M' +
    areaX(layout, 0).toFixed(1) +
    ',' +
    areaY(layout, base[0]).toFixed(1) +
    ' ' +
    ceiling
      .map(
        (amount, i) => 'L' + areaX(layout, i).toFixed(1) + ',' + areaY(layout, amount).toFixed(1)
      )
      .join(' ') +
    ' ' +
    base
      .map((amount, i) => [areaX(layout, i), areaY(layout, amount)])
      .reverse()
      .map(([x, y]) => 'L' + x.toFixed(1) + ',' + y.toFixed(1))
      .join(' ') +
    'Z';
  root.appendChild(
    svg('path', {
      d: areaPath,
      fill: 'var(--' + (dataSeries.couleur || 'serie-1') + ')',
      opacity: AREA_OPACITY,
    })
  );
  return ceiling;
}

/**
 * Draws the stacked bands of the area chart, from the first series up.
 * @param {object} layout the area layout
 */
function areaAppendBands(layout) {
  let base = layout.block.categories.map(() => 0);
  layout.series.forEach((dataSeries) => {
    base = areaAppendBand(layout, dataSeries, base);
  });
}

/**
 * Writes the x labels of the area chart; from the last one, a label that would touch the next
 * is left out.
 * @param {object} layout the area layout
 */
function areaAppendXLabels(layout) {
  const { root, block, height } = layout;
  let lastEdge = Infinity;
  (block.etiquettes_x || [])
    .slice()
    .reverse()
    .forEach((entry) => {
      const [index, label] = entry;
      const labelWidth = rkTextWidth(label);
      const x = areaX(layout, index);
      if (x + labelWidth / 2 > lastEdge - AXIS_LABEL_MIN_GAP_PX) return;
      lastEdge = x - labelWidth / 2;
      const xLabel = svg('text', {
        x: x,
        y: height - LINE_LABEL_BASELINE_PX,
        'text-anchor': 'middle',
      });
      xLabel.textContent = label;
      root.appendChild(xLabel);
    });
}

/**
 * Draws the vertical marks (milestones) of the area chart; a mark's name stays inside the plot,
 * never over the axis (« Fin des lignes 15 ans (M180) » on a narrow card).
 * @param {object} layout the area layout
 */
function areaAppendMarks(layout) {
  (layout.block.reperes || []).forEach((mark) => areaAppendMark(layout, mark));
}

/**
 * Draws one vertical mark of the area chart and its name, kept inside the plot.
 * @param {object} layout the area layout
 * @param {{ i: number, libelle: string, accent?: boolean }} mark the mark (wire shape of blocAire)
 */
function areaAppendMark(layout, mark) {
  const { root, width, plotHeight } = layout;
  const x = areaX(layout, mark.i);
  root.appendChild(
    svg('line', {
      x1: x,
      x2: x,
      y1: AREA_MARGIN_TOP_PX,
      y2: AREA_MARGIN_TOP_PX + plotHeight,
      stroke: mark.accent ? 'var(--accent)' : 'var(--texte-3)',
      'stroke-dasharray': mark.accent ? '' : '4 4',
      'stroke-width': mark.accent ? AREA_MARK_ACCENT_STROKE_PX : 1,
    })
  );
  const labelWidth = rkTextWidth(mark.libelle);
  if (mark.accent) {
    const padX = 8;
    const pillW = labelWidth + padX * 2;
    const pillH = 20;
    const pillX = Math.max(
      AREA_MARGIN_LEFT_PX,
      Math.min(width - AREA_MARGIN_RIGHT_PX - pillW, x - pillW / 2)
    );
    const pillY = Math.max(2, AREA_MARGIN_TOP_PX - pillH - 2);
    const pill = svg('g', { class: 'rk-g-pill' });
    const textEl = svg('text', {
      x: pillX + pillW / 2,
      y: pillY + 13.5,
      'text-anchor': 'middle',
    });
    textEl.textContent = mark.libelle;
    pill.appendChild(textEl);
    root.appendChild(pill);
    return;
  }
  const labelText = svg('text', {
    x: x + AREA_MARK_LABEL_GAP_PX,
    y: AREA_MARGIN_TOP_PX - AREA_MARK_LABEL_DROP_PX,
  });
  labelText.textContent = mark.libelle;
  if (x + AREA_MARK_LABEL_GAP_PX + labelWidth > width - AREA_MARGIN_RIGHT_PX) {
    labelText.setAttribute('text-anchor', 'end');
    labelText.setAttribute(
      'x',
      Math.max(
        x - AREA_MARK_LABEL_GAP_PX,
        Math.min(width - AREA_MARGIN_RIGHT_PX, AREA_MARGIN_LEFT_PX + labelWidth)
      )
    );
  }
  root.appendChild(labelText);
}

/**
 * Adds the hover cursor and zone of the area chart: a vertical line and a tooltip with the total
 * and each series' share at the pointed category.
 * @param {object} layout the area layout
 */
function areaAppendHover(layout) {
  const { root, tooltip, plotWidth, plotHeight } = layout;
  const cursor = svg('line', {
    x1: 0,
    x2: 0,
    y1: AREA_MARGIN_TOP_PX,
    y2: AREA_MARGIN_TOP_PX + plotHeight,
    stroke: 'var(--texte)',
    opacity: 0,
  });
  root.appendChild(cursor);
  const zone = svg('rect', {
    x: AREA_MARGIN_LEFT_PX,
    y: AREA_MARGIN_TOP_PX,
    width: plotWidth,
    height: plotHeight,
    fill: 'transparent',
  });
  root.appendChild(zone);
  zone.addEventListener('mousemove', (event) => {
    const i = areaHoverIndex(layout, event);
    cursor.setAttribute('x1', areaX(layout, i));
    cursor.setAttribute('x2', areaX(layout, i));
    cursor.setAttribute('opacity', AREA_CURSOR_OPACITY);
    tooltip.show(event, areaTooltipPayload(layout, i));
  });
  zone.addEventListener('mouseleave', () => {
    tooltip.hide();
    cursor.setAttribute('opacity', 0);
  });
}

/**
 * The category under the pointer, clamped to the chart, so the cursor snaps to a real date.
 * @param {object} layout the area layout
 * @param {MouseEvent} event the pointer move
 * @returns {number} the category index
 */
function areaHoverIndex(layout, event) {
  const { root, width, count, plotWidth } = layout;
  const box = root.getBoundingClientRect();
  const pointed = Math.round(
    ((((event.clientX - box.left) / box.width) * width - AREA_MARGIN_LEFT_PX) / plotWidth) *
      (count - 1)
  );
  return Math.max(0, Math.min(count - 1, pointed));
}

/**
 * The structured tooltip of the area chart at one category: the total, then each series from the
 * top of the stack down.
 * @param {object} layout the area layout
 * @param {number} i the category index
 * @returns {{ label: string, rows: Array<{ label: string, value: string, color?: string }> }}
 */
function areaTooltipPayload(layout, i) {
  const { block, series, total } = layout;
  const rows = [
    { label: 'Total', value: glassFormatValue(total[i], block.unite) },
    ...series
      .slice()
      .reverse()
      .map((seriesEntry) => ({
        label: seriesEntry.nom,
        value: glassFormatValue(seriesEntry.valeurs[i] || 0, block.unite),
        color: 'var(--' + (seriesEntry.couleur || 'serie-1') + ')',
      })),
  ];
  return { label: block.categories[i], rows };
}

/**
 * Draws a stacked area chart at the given size; used for the first drawing and by rkFitWidth to
 * redraw at the card's width, and at a vignette's height: the text keeps 11.5 px.
 * @param {object} model the block with its precomputed `count`, `series`, `total`, `ticks`, `top`
 * @param {object} options
 * @param {ChartTooltip} options.tooltip the chart's tooltip
 * @param {number} options.width the frame width in px
 * @param {number|null} [options.heightOverride] the height a vignette leaves the chart
 * @returns {SVGElement} the chart
 */
function areaDraw(model, { tooltip, width, heightOverride = null }) {
  const height =
    heightOverride || (width < LINE_NARROW_WIDTH_PX ? AREA_HEIGHT_NARROW_PX : AREA_HEIGHT_WIDE_PX);
  const layout = {
    ...model,
    tooltip,
    width,
    height,
    plotHeight: height - AREA_MARGIN_TOP_PX - AREA_MARGIN_BOTTOM_PX,
    plotWidth: width - AREA_MARGIN_LEFT_PX - AREA_MARGIN_RIGHT_PX,
    root: svg('svg', {
      viewBox: '0 0 ' + width + ' ' + height,
      role: 'img',
      'aria-label': model.block.titre,
    }),
  };
  areaAppendGrid(layout);
  areaAppendBands(layout);
  areaAppendXLabels(layout);
  areaAppendMarks(layout);
  areaAppendHover(layout);
  return layout.root;
}

/**
 * Renders a `blocAire` block: stacked areas with their legend, in the order of the stack.
 * @param {object} block the area block of build/
 * @returns {HTMLElement} the card
 */
function renderAreaBlock(block) {
  const card = el('div', 'carte graphe');
  card.appendChild(el('h4', null, block.titre));
  const series = block.series;
  const tooltip = attachTooltip(card);
  const total = block.categories.map((_, i) =>
    series.reduce((runningTotal, seriesEntry) => runningTotal + (seriesEntry.valeurs[i] || 0), 0)
  );
  const ticks = chartCompactTicks(computeYAxis(Math.max.apply(null, total)), true);
  const model = {
    block,
    series,
    total,
    ticks,
    count: block.categories.length,
    top: ticks[ticks.length - 1],
  };
  const draw = (width, heightOverride) => areaDraw(model, { tooltip, width, heightOverride });
  card.appendChild(draw(CHART_FULL_WIDTH || BARS_BLOCK_DEFAULT_WIDTH_PX, null));
  rkFitWidth(card, draw);
  const legend = el('div', 'legende');
  series
    .slice()
    .reverse()
    .forEach((dataSeries) => {
      const item = el('span');
      const swatch = el('i');
      swatch.style.background = 'var(--' + (dataSeries.couleur || 'serie-1') + ')';
      item.appendChild(swatch);
      item.appendChild(document.createTextNode(dataSeries.nom));
      legend.appendChild(item);
    });
  card.appendChild(legend);
  return card;
}
