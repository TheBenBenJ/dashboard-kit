/*
 * Time scale of the market charts (24 h, 1 week, 1 month, 1 year, 5 years): the switch shared by
 * the quote cards, the bars and the curves of Finances, and the redraw of their chart. The choice
 * of each chart survives the page's refreshes (localStorage, kept in memory when it is refused).
 * Exports: chartPeriodSwitch, chartPeriodShown, chartPeriodRedraw, chartPeriodAxisLabel.
 */

const CHART_PERIOD_DEFAULT = '1m';
/** Names of the scales on a switch shared by several lines, whatever each line's history covers. */
const CHART_PERIOD_LABELS = {
  '24h': '24 h',
  '1s': '1 sem.',
  '1m': '1 mois',
  '1a': '1 an',
  '5a': '5 ans',
};
const CHART_PERIOD_STORAGE_PREFIX = 'rk-echelle-';
/** Scales over several months: a day and a month would read the same at both ends. */
const CHART_PERIOD_LONG = ['1a', '5a'];
const CHART_PERIOD_YEAR_END = 4;
const CHART_PERIOD_MONTH_START = 5;
const CHART_PERIOD_MONTH_END = 7;
const chartPeriodMemory = {};

/**
 * The scale last chosen for a chart.
 * @param {string} title the chart's title
 * @returns {string} the scale's id
 */
function chartPeriodStored(title) {
  if (chartPeriodMemory[title]) return chartPeriodMemory[title];
  try {
    return localStorage.getItem(CHART_PERIOD_STORAGE_PREFIX + title) || CHART_PERIOD_DEFAULT;
  } catch (error) {
    return CHART_PERIOD_DEFAULT;
  }
}

/**
 * The scale a chart shows: the chosen one, else the month, else the first it has.
 * @param {string} title the chart's title
 * @param {Array<ChartPeriod>} [periods] the scales of the chart
 * @returns {ChartPeriod|null} null when the chart has no scale
 */
function chartPeriodShown(title, periods) {
  if (!periods || !periods.length) return null;
  const chosen = chartPeriodStored(title);
  return (
    periods.find((period) => period.id === chosen) ||
    periods.find((period) => period.id === CHART_PERIOD_DEFAULT) ||
    periods[0]
  );
}

/**
 * The switch of the scales, or null without at least two scales.
 * @param {string} title the chart's title, the key of its stored choice
 * @param {Array<ChartPeriod>} [periods] the scales of the chart
 * @param {function(string): void} onChange receives the chosen scale's id
 * @returns {HTMLElement|null} the segmented control
 */
function chartPeriodSwitch(title, periods, onChange) {
  if (!periods || periods.length < 2) return null;
  return rkMiniSegments(
    periods.map((period) => ({ value: period.id, label: period.libelle })),
    chartPeriodShown(title, periods).id,
    (id) => {
      chartPeriodMemory[title] = id;
      try {
        localStorage.setItem(CHART_PERIOD_STORAGE_PREFIX + title, id);
      } catch (error) {
        /* refused storage: the choice stays in memory */
      }
      onChange(id);
    },
    { label: 'Échelle de temps', className: 'rk-echelle' }
  );
}

/**
 * Replaces the chart of a card by its drawing on the new scale, at the width already fitted.
 * @param {HTMLElement} card the card
 * @param {(width: number) => SVGElement} draw draws the chart
 */
function chartPeriodRedraw(card, draw) {
  const chart = card.querySelector(':scope > svg');
  if (chart) card.replaceChild(draw(chart.viewBox.baseVal.width), chart);
}

/**
 * The label of a point on the axis: a day and an hour over 24 h, a month and a year over the long scales.
 * @param {string} stamp ISO day or ISO minute
 * @param {string} [periodId] the scale's id
 * @returns {string} the label
 */
function chartPeriodAxisLabel(stamp, periodId) {
  if (periodId === '24h') return rkShortDate(stamp, 'axe') + ' ' + rkShortDate(stamp, 'heure');
  if (CHART_PERIOD_LONG.includes(periodId))
    return (
      stamp.slice(CHART_PERIOD_MONTH_START, CHART_PERIOD_MONTH_END) +
      '/' +
      stamp.slice(0, CHART_PERIOD_YEAR_END)
    );
  return rkShortDate(stamp, 'axe');
}
