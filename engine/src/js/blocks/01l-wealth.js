/*
 * Patrimoine › Bilan: the net worth, its ring and the list of what is owned in one card, then two
 * column charts. No gauge nor cursor. It rearranges the framed
 * blocks of the part, whose data also feeds Home and the Reading view.
 */
const WEALTH_DETAIL_TITLE = 'Détail des actifs et de la dette';
const WEALTH_FUND_TITLE = 'Ta trésorerie de précaution';
/** Rows of the detail table (wire labels) the list is made from. */
const WEALTH_ROWS = {
  home: 'Immobilier net',
  savings: 'Épargne et trésorerie',
  investments: 'Placements financiers',
  carCredit: 'Crédit de la voiture',
  total: 'Patrimoine net total',
};
/** Parts of the ring (wire names), whose colours the list takes. */
const WEALTH_PARTS = {
  home: 'Immobilier net',
  savings: 'Liquidités',
  investments: 'Bourse',
  goods: "Biens d'usage",
};
/** The investments in the list, whose amount follows the prices (02h2-live-worth.js). */
const WEALTH_INVESTED_NAME = 'Placements';
const WEALTH_PERCENT = 100;
const WEALTH_THOUSAND = 1000;
/** Thousands of euros from which the decimal goes. */
const WEALTH_WHOLE_FROM = 100;

/**
 * Lays out the part. Without its ring, its figures or its detail, the blocks stay as they are.
 *
 * @param {HTMLElement} section - the `.diapo` of the theme
 * @param {Theme} theme
 * @param {Array<HTMLElement>} wrappers - the blocks' wrappers, in the order of `theme.blocs`
 * @returns {Array<Object>|undefined} the assets of its list, in order (see wealthAssets)
 */
function layoutWealth(section, theme, wrappers) {
  const cards = theme.blocs.map((block, index) => ({ block, wrapper: wrappers[index] }));
  const inPart = cards.filter(({ block, wrapper }) => {
    return wrapper && (!block.partie || block.partie === 'bilan');
  });
  const find = (test) => inPart.find(({ block }) => test(block));
  const charts = find((block) => block.type === 'deux');
  const ringIndex = charts ? charts.block.blocs.findIndex((child) => child.type === 'anneau') : -1;
  const figures = find((block) => block.type === 'kpis');
  const detail = find((block) => block.titre === WEALTH_DETAIL_TITLE);
  if (ringIndex < 0 || !figures || !detail) return;
  const reading = find((block) => block.type === 'analyse');
  const fund = find((block) => block.titre === WEALTH_FUND_TITLE);
  const comparison = charts.block.blocs.find((child) => child.type === 'barres');
  const carLoan = theme.blocs.find((block) => block.type === 'kpis' && block.partie === 'voiture');
  const ring = charts.wrapper.querySelector('.deux').children[ringIndex].querySelector('.carte');
  const page = el('div', 'bk bk-acc pat');
  page.dataset.partie = 'bilan';
  section.insertBefore(page, inPart[0].wrapper);
  const assets = wealthAssets({
    rows: detail.block.lignes,
    brands: detail.block.marques || [],
    segments: charts.block.blocs[ringIndex].segments,
    points: reading ? reading.block.points : [],
    carLoan,
  });
  page.appendChild(buildWealthCard({ figures: figures.block.items, comparison, ring, assets }));
  const foot = el('div', 'pat-pied');
  if (comparison) foot.appendChild(buildWealthComparison(comparison));
  if (fund) foot.appendChild(buildWealthFund(fund.block));
  page.appendChild(foot);
  [charts, figures, detail, reading, fund].forEach((card) => {
    if (card) card.wrapper.remove();
  });
  return assets;
}
/**
 * What is owned, the biggest first, each with the colour of its part of the ring.
 *
 * @param {{rows: Array<Array<string>>, brands: Array<string|null>, segments: Array<Object>,
 *   points: Array<Object>, carLoan?: KpiBlock}} wealth - rows: Poste, Valeur, Source
 * @returns {Array<{name: string, brand: string|null, value: string, amount: number, color: string,
 *   note: string, figures: Array<Object>, text: string}>}
 */
function wealthAssets({ rows, brands, segments, points, carLoan }) {
  const indexOf = (name) => rows.findIndex(([label]) => label === name);
  const point = (title) => (points.find((entry) => entry.titre === title) || {}).texte || '';
  const colorOf = (name) => (segments.find((part) => part.nom === name) || {}).couleur;
  const plain = (index, more) => {
    const [name, value, source] = rows[index];
    const amount = rkParseNumber(value);
    return { name, brand: brands[index], value, amount, note: source, figures: [], ...more };
  };
  const assets = [];
  const home = indexOf(WEALTH_ROWS.home);
  if (home >= 2) {
    const [, estimate, source] = rows[home - 2];
    const debt = rows[home - 1][1].replace(/^\u2212\s*/, '');
    assets.push(
      plain(home, {
        name: rows[home - 2][0].split(',')[0],
        brand: brands[home - 2],
        color: colorOf(WEALTH_PARTS.home),
        note: estimate + ' estimés, ' + debt + ' à rembourser',
        figures: [
          { label: 'Estimation', value: estimate },
          { label: 'À rembourser', value: debt },
          ...wealthSpread(rows[home]),
        ],
        text: rows[home - 2][0] + '. ' + source + '.',
      })
    );
  }
  const savings = indexOf(WEALTH_ROWS.savings);
  const saved = { color: colorOf(WEALTH_PARTS.savings), text: point('Trésorerie de précaution.') };
  if (savings >= 0) assets.push(plain(savings, saved));
  const investments = indexOf(WEALTH_ROWS.investments);
  const invested = { name: WEALTH_INVESTED_NAME, color: colorOf(WEALTH_PARTS.investments) };
  if (investments >= 0)
    assets.push(plain(investments, { ...invested, text: point('Placements.') }));
  const total = indexOf(WEALTH_ROWS.total);
  const credit = indexOf(WEALTH_ROWS.carCredit);
  for (let index = Math.max(home, savings, investments) + 1; index < total; index += 1) {
    if (index === credit) continue;
    if (rows[index][1].startsWith('\u2212')) {
      assets.push(plain(index));
      continue;
    }
    const more = {
      color: colorOf(WEALTH_PARTS.goods),
      note: 'Bien d’usage, se déprécie',
      text: '',
    };
    const net = index + 1 === credit ? wealthNetOfCredit(rows[index], rows[credit], carLoan) : {};
    assets.push(plain(index, { ...more, ...net }));
  }
  return assets.sort((a, b) => b.amount - a.amount);
}
/**
 * @param {Array<string>} row - Poste, Valeur, Source of what the home is worth once repaid
 * @returns {Array<{label: string, value: string}>} the range of its estimate, when there is one
 */
function wealthSpread([, , source]) {
  const spread = source.match(/^fourchette (.*)$/);
  return spread ? [{ label: 'À toi, selon l’estimation', value: spread[1] }] : [];
}
/**
 * The car is worth its estimate minus what its loan still costs, like the flat.
 *
 * @param {Array<string>} good - Poste, Valeur, Source
 * @param {Array<string>} credit - the row of its loan
 * @param {KpiBlock} [carLoan] - the figures of the « Emprunt voiture » tab, the balance first
 * @returns {{amount: number, value: string, note: string, figures: Array<Object>}}
 */
function wealthNetOfCredit([, estimate], [, credit], carLoan) {
  const debt = credit.replace(/^\u2212\s*/, '');
  const amount = rkParseNumber(estimate) - rkParseNumber(debt);
  const others = carLoan ? carLoan.items.slice(1) : [];
  return {
    amount,
    value: formatEuros(amount),
    note: estimate + ' estimés, ' + debt + ' à rembourser',
    figures: [
      { label: 'Estimation', value: estimate },
      { label: 'À rembourser', value: debt },
      ...others.map((item) => {
        return { label: item.libelle, value: item.valeur, note: item.note };
      }),
    ],
  };
}
/**
 * « Ton patrimoine »: the total, two landmarks and the ring beside the list, which is its legend.
 *
 * @param {{figures: Array<KpiItem>, comparison?: BarsBlock, ring: HTMLElement,
 *   assets: Array<Object>}} parts
 * @returns {HTMLElement}
 */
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
/**
 * @param {Array<KpiItem>} figures
 * @param {BarsBlock} [comparison] - its first value is the owner's, the second the median
 * @returns {Array<{label: string, value: string, note: string}>}
 */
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
/**
 * @param {Object} asset - see wealthAssets
 * @param {number} share - percent of the total
 * @returns {HTMLElement}
 */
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
/**
 * @param {Object} asset - see wealthAssets
 * @param {number} share - percent of the total
 */
function openWealthSheet(asset, share) {
  const part = { label: 'Part du patrimoine', value: formatNumber(share, 0) + '\u00a0%' };
  rkOpenSheetModal({
    title: asset.name,
    subtitle: asset.note,
    className: 'bk-fiche pat-fiche',
    fill: (area) => {
      const lead = el('div', 'bk-gros');
      lead.appendChild(el('b', null, asset.value));
      area.appendChild(lead);
      area.appendChild(buildBudgetFigureRow([...asset.figures, part]));
      if (asset.text) area.appendChild(el('p', 'note', asset.text));
    },
  });
}
/**
 * « Face aux Français »: the median, the owner, and the average, drawn at its middle when it is a range.
 *
 * @param {BarsBlock} block - values: the owner's, the median, the average or its two ends
 * @returns {HTMLElement}
 */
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
/**
 * « Ta trésorerie de précaution »: the median and six months of fixed charges when they are known.
 *
 * @param {BarsBlock} block - values: the owner's, then the landmarks named by `categories`
 * @returns {HTMLElement}
 */
function buildWealthFund(block) {
  const [own] = block.series[0].valeurs;
  const pickValue = (start) => {
    return block.series[0].valeurs[block.categories.findIndex((name) => name.startsWith(start))];
  };
  const [median, charges] = [pickValue('Épargne médiane'), pickValue('6 mois')];
  const columns = [{ label: 'Toi', value: own, text: wealthThousands(own), main: true }];
  if (median)
    columns.unshift({
      label: 'Médiane de ton âge',
      value: median,
      text: wealthThousands(median),
    });
  if (charges)
    columns.push({ label: '6 mois de charges', value: charges, text: wealthThousands(charges) });
  return rkCard({
    title: block.titre,
    content: buildWealthChart(block.series[0].couleur, columns),
  });
}
/**
 * @param {number} value - euros
 * @returns {string} « 11,3 k€ », « 135 k€ » from 100 k€, like the centre of the ring
 */
function wealthThousands(value) {
  const thousands = value / WEALTH_THOUSAND;
  return formatNumber(thousands, 0, thousands < WEALTH_WHOLE_FROM ? 1 : 0) + '\u00a0k€';
}
/**
 * Columns with their amount above; the owner's own is in full colour.
 *
 * @param {string} color - a colour token
 * @param {Array<{label: string, value: number, text: string, main?: boolean,
 *   color?: string}>} columns - `color` replaces the others' for one column
 * @returns {HTMLElement}
 */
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
