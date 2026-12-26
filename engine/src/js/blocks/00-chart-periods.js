const CHART_PERIOD_DEFAULT = '1m';
const CHART_PERIOD_LABELS = {
  '24h': '24 h',
  '1s': '1 sem.',
  '1m': '1 mois',
  '1a': '1 an',
  '5a': '5 ans',
};
const CHART_PERIOD_STORAGE_PREFIX = 'rk-echelle-';
const CHART_PERIOD_LONG = ['1a', '5a'];
const CHART_PERIOD_YEAR_END = 4;
const CHART_PERIOD_MONTH_START = 5;
const CHART_PERIOD_MONTH_END = 7;
const chartPeriodMemory = {};
function chartPeriodStored(title) {
  if (chartPeriodMemory[title]) return chartPeriodMemory[title];
  try {
    return localStorage.getItem(CHART_PERIOD_STORAGE_PREFIX + title) || CHART_PERIOD_DEFAULT;
  } catch (error) {
    return CHART_PERIOD_DEFAULT;
  }
}
function chartPeriodShown(title, periods) {
  if (!periods || !periods.length) return null;
  const chosen = chartPeriodStored(title);
  return (
    periods.find((period) => period.id === chosen) ||
    periods.find((period) => period.id === CHART_PERIOD_DEFAULT) ||
    periods[0]
  );
}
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
      }
      onChange(id);
    },
    { label: 'Échelle de temps', className: 'rk-echelle' }
  );
}
function chartPeriodRedraw(card, draw) {
  const chart = card.querySelector(':scope > svg');
  if (chart) card.replaceChild(draw(chart.viewBox.baseVal.width), chart);
}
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
