const WEALTH_ROWS = {
  home: 'Immobilier net',
  savings: 'Épargne et trésorerie',
  investments: 'Placements financiers',
  carCredit: 'Crédit de la voiture',
  total: 'Patrimoine net total',
};
const WEALTH_PERCENT = 100;
const WEALTH_THOUSAND = 1000;
const WEALTH_WHOLE_FROM = 100;
function buildWealthCard({ figures, comparison, ring, assets }) {
  const content = el('div', 'rk-contenu bk-ana-in');
  const side = el('div');
  const [net] = figures;
  const lead = el('div', 'bk-gros');
  lead.appendChild(el('b', null, net.valeur));
  side.appendChild(lead);
  side.appendChild(el('p', 'note', net.note));
  const landmarks = wealthLandmarks(figures, comparison);
  if (landmarks.length) side.appendChild(buildBudgetFigureRow(landmarks));
  const legend = ring.querySelector('.cle');
  if (legend) legend.remove();
  ring.classList.add('pat-anneau');
  side.appendChild(ring);
  content.appendChild(side);
  const sum = assets.reduce((total, asset) => total + asset.amount, 0);
  const list = el('ul', 'rk-liste pat-biens');
  assets.forEach((asset) => {
    list.appendChild(buildWealthRow(asset, (asset.amount / sum) * WEALTH_PERCENT));
  });
  content.appendChild(list);
  return rkCard({ className: 'bk-ana', title: 'Ton patrimoine', content });
}
function wealthLandmarks(figures, comparison) {
  const landmarks = [];
  if (comparison) {
    const [own, median] = comparison.series[0].valeurs;
    landmarks.push({
      label: 'Médiane de ton âge',
      value: formatEuros(median),
      note: 'tu as ' + formatNumber(own / median, 1) + ' fois ce montant',
    });
  }
  const savings = figures.find((item) => item.libelle === WEALTH_ROWS.savings);
  const [, months, rest] = (savings && (savings.note || '').match(/^(\d+ mois) (.*)$/)) || [];
  if (months) landmarks.push({ label: 'Trésorerie', value: months, note: rest });
  return landmarks;
}
function buildWealthRow(asset, share) {
  const title = el('b');
  const dot = el('i', 'pat-point');
  dot.style.background = 'var(--' + asset.color + ')';
  title.appendChild(dot);
  title.appendChild(document.createTextNode(asset.name));
  return rkListRow({
    className: 'pat-bien',
    ...rkRowPicture(asset.brand ? rkResolveBrand(asset.brand) : null, 'patrimoine'),
    title,
    subtitle: asset.note,
    trailing: [
      el('span', 'pat-part', formatNumber(share, 0) + '\u00a0%'),
      el('b', null, asset.value),
    ],
    onOpen: () => {
      openWealthSheet(asset, share);
    },
  });
}
function buildWealthComparison(block) {
  const [own, median, low, high = low] = block.series[0].valeurs;
  const from = high === low ? '' : formatNumber(low / WEALTH_THOUSAND, 0) + ' à ';
  const columns = [
    { label: 'Médiane', value: median, text: wealthThousands(median) },
    { label: 'Toi', value: own, text: wealthThousands(own), main: true },
    { label: 'Moyenne', value: (low + high) / 2, text: from + wealthThousands(high) },
  ];
  return rkCard({
    title: block.titre,
    content: buildWealthChart(block.series[0].couleur, columns),
  });
}
function wealthThousands(value) {
  const thousands = value / WEALTH_THOUSAND;
  return formatNumber(thousands, 0, thousands < WEALTH_WHOLE_FROM ? 1 : 0) + '\u00a0k€';
}
function buildWealthChart(color, columns) {
  const chart = el('div', 'pat-cols');
  chart.style.setProperty('--pat-c', 'var(--' + color + ')');
  const highest = Math.max(1, ...columns.map((column) => column.value));
  columns.forEach(({ label, value, text, main, color: ownColor }) => {
    const column = el('div', main ? 'moi' : '');
    if (ownColor) column.style.setProperty('--pat-c', 'var(--' + ownColor + ')');
    const plot = el('div', 'pat-trace');
    const bar = el('i');
    bar.style.height = (Math.max(value, 0) / highest) * WEALTH_PERCENT + '%';
    plot.appendChild(el('b', null, text));
    plot.appendChild(bar);
    column.appendChild(plot);
    column.appendChild(el('small', null, label));
    chart.appendChild(column);
  });
  return chart;
}
