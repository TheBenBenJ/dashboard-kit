const INVEST_LINES_TITLE = 'Mon portefeuille';
const INVEST_MARKS_TITLE = 'Repères de marché';
const INVEST_READING_TITLE = 'Lecture des marchés';
const INVEST_CURVE_MIN_POINTS = 3;
const INVEST_PERCENT = 100;
const INVEST_COLUMNS = ['Ligne', '3 mois', 'Cours', 'Jour', '1 mois', '3 mois', 'Valeur'];
function layoutInvestments(section, theme, wrappers) {
  const cards = theme.blocs.map((block, index) => ({ block, wrapper: wrappers[index] }));
  const find = (test) => cards.find(({ block, wrapper }) => wrapper && test(block));
  const quotes = (title) => find((block) => block.type === 'cours' && block.titre === title);
  const pair = (type) =>
    find((block) => block.type === 'deux' && block.blocs.some((child) => child.type === type));
  const lines = quotes(INVEST_LINES_TITLE);
  if (!lines || !lines.block.items.some((item) => item.valeur)) return;
  const allocation = find((block) => investChildIndex(block, /^Répartition/) >= 0);
  const monthly = pair('lignes');
  const reading = find((block) => block.type === 'analyse');
  const marks = quotes(INVEST_MARKS_TITLE);
  const page = el('div', 'bk bk-acc inv');
  if (theme.parties) page.dataset.partie = theme.parties[0].id;
  section.insertBefore(page, section.querySelector(':scope > .bloc'));
  page.appendChild(
    buildInvestPortfolioCard({ items: lines.block.items, allocation, monthly, reading })
  );
  page.appendChild(buildInvestLinesCard(lines.block.items));
  const foot = el('div', 'inv-pied');
  const payments = investTakeFrame(monthly, /^Où vont/);
  if (payments) foot.appendChild(payments);
  if (marks && marks.block.items.length) foot.appendChild(buildInvestMarksCard(marks.block.items));
  if (foot.children.length) page.appendChild(foot);
  const repeats = (block) =>
    block.type === 'kpis' ||
    (block.type === 'table' && block.titre === 'Détail des lignes') ||
    investChildIndex(block, /^Performance par ligne/) >= 0;
  const shown = [lines, allocation, monthly, reading, marks];
  cards.forEach((card) => {
    if (card.wrapper && (shown.includes(card) || repeats(card.block))) card.wrapper.remove();
  });
}
function investChildIndex(block, title) {
  if (block.type !== 'deux') return -1;
  return block.blocs.findIndex((child) => title.test(child.titre || ''));
}
function investTakeFrame(card, title) {
  const index = card ? investChildIndex(card.block, title) : -1;
  return index < 0 ? null : card.wrapper.querySelector('.deux').children[index];
}
function investTotals(items) {
  const held = items.filter((item) => item.valeur);
  const sum = (read) => held.reduce((total, item) => total + read(item), 0);
  const value = sum((item) => item.valeur);
  const gain = sum((item) => item.plus_value || 0);
  const before = sum((item) => item.valeur / (1 + (item.var_jour_pct || 0) / INVEST_PERCENT));
  const cost = value - gain;
  return {
    value,
    gain,
    gainPercent: cost > 0 ? (gain / cost) * INVEST_PERCENT : 0,
    day: value - before,
    dayPercent: before > 0 ? (value / before - 1) * INVEST_PERCENT : 0,
    date: held.map((item) => item.valorise_le || '').reduce((a, b) => (a > b ? a : b), ''),
  };
}
function investSigned(value, digits, unit) {
  return (value >= 0 ? '+' : '') + formatNumber(value, digits) + '\u00a0' + unit;
}
function buildInvestPortfolioCard({ items, allocation, monthly, reading }) {
  const totals = investTotals(items);
  const card = rkCard({ className: 'bk-ana', title: 'Ton portefeuille' });
  const content = el('div', 'rk-contenu bk-ana-in');
  const side = el('div');
  const lead = el('div', 'bk-gros');
  lead.appendChild(el('b', null, formatEuros(totals.value)));
  side.appendChild(lead);
  const gain = el('p', 'note');
  const gainText = investSigned(totals.gain, 0, '€');
  const gainPercent = investSigned(totals.gainPercent, 1, '%');
  gain.appendChild(investMove(totals.gain, gainText + ' (' + gainPercent + ')'));
  gain.appendChild(
    document.createTextNode(
      ' depuis l’achat' + (totals.date ? ', cours du ' + rkShortDate(totals.date, 'date') : '')
    )
  );
  side.appendChild(gain);
  side.appendChild(buildBudgetFigureRow(investFigures(totals, reading && reading.block)));
  const ring = investTakeFrame(allocation, /^Répartition/);
  if (ring) side.appendChild(ring.querySelector('.carte'));
  content.appendChild(side);
  const curve = investTakeFrame(monthly, /^ETF contre/);
  if (curve) {
    const box = el('div', 'bk-acc-courbe');
    box.appendChild(el('h4', 'bk-h', 'ETF contre cryptos, base 100'));
    box.appendChild(curve.querySelector('.carte'));
    content.appendChild(box);
  }
  card.appendChild(content);
  if (reading) card.appendChild(buildInvestReadingRow(reading));
  return card;
}
function investFigures(totals, reading) {
  const figures = [
    {
      label: 'Dernière séance',
      value: investSigned(totals.dayPercent, 1, '%'),
      note: investSigned(totals.day, 0, '€'),
    },
  ];
  const [, basket, reason] =
    (reading && reading.titre.match(/^(.*?%) sur le panier en 3 mois(?:, (.*))?$/)) || [];
  if (basket) figures.push({ label: 'Versements sur 3 mois', value: basket, note: reason });
  return figures;
}
function buildInvestReadingRow(reading) {
  const content = el('div', 'inv-lecture');
  const frame = reading.wrapper.querySelector('.rk-cadre');
  [].slice.call(frame.children).forEach((child) => {
    if (!child.classList.contains('rk-cadre-t')) content.appendChild(child);
  });
  return rkMoreList({
    className: 'bk-fiche',
    label: INVEST_READING_TITLE,
    title: INVEST_READING_TITLE,
    content,
  });
}
function buildInvestLinesCard(items) {
  const content = el('div', 'rk-contenu');
  const header = el('div', 'inv-tete');
  INVEST_COLUMNS.forEach((label) => {
    header.appendChild(el('span', null, label));
  });
  const list = el('ul', 'rk-liste');
  [...items]
    .sort((a, b) => (b.valeur || 0) - (a.valeur || 0))
    .forEach((item) => {
      const day = el('span', 'inv-c lignes ligne-jour');
      day.appendChild(formatVariation(item.var_jour_pct));
      const worth = item.valeur
        ? investPair(
            el('b', null, formatEuros(item.valeur)),
            investMove(item.plus_value || 0, investSigned(item.plus_value || 0, 0, '€'))
          )
        : investPair(el('b', null, '—'));
      list.appendChild(
        buildInvestRow(item, [
          el('b', 'inv-c prix', formatPrice(item.dernier, item.devise)),
          day,
          investCell(formatVariation(item.var_1m_pct)),
          investCell(formatVariation(item.var_3m_pct)),
          worth,
        ])
      );
    });
  content.appendChild(header);
  content.appendChild(list);
  return rkCard({ className: 'inv-lignes', title: 'Tes lignes', content });
}
function buildInvestMarksCard(items) {
  const content = el('div', 'rk-contenu');
  const list = el('ul', 'rk-liste');
  items.forEach((item) => {
    const price = el('b', 'prix', formatPrice(item.dernier, item.devise));
    list.appendChild(buildInvestRow(item, [investPair(price, formatVariation(item.var_jour_pct))]));
  });
  content.appendChild(list);
  return rkCard({ className: 'inv-reperes', title: INVEST_MARKS_TITLE, content });
}
function buildInvestRow(item, cells) {
  const curve = el('span', 'inv-courbe ' + (item.var_3m_pct < 0 ? 'baisse' : 'hausse'));
  if (item.serie && item.serie.length >= INVEST_CURVE_MIN_POINTS)
    curve.appendChild(sparkline(item.serie, { flush: true }));
  const logo = investLogo(item);
  const row = rkListRow({
    className: 'inv-li cote-ligne',
    picture: logo,
    logo: !!logo.querySelector('img'),
    title: el('b', 'nom', item.nom),
    subtitle: investPlan(item),
    trailing: [curve, ...cells],
    onOpen: () => {
      openInvestSheet(item);
    },
  });
  row.dataset.sym = item.symbole;
  if (item.devise) row.dataset.devise = item.devise;
  return row;
}
function investLogo(item) {
  const brand = safeUrl(item.logo) ? null : rkResolveBrand(item.nom);
  return tileMarketLogo(brand ? { ...item, logo: rkRenderBrandIcon(brand) } : item);
}
function investPlan(item) {
  return [item.classe, item.mensualite ? formatEuros(item.mensualite) + ' / mois' : '']
    .filter(Boolean)
    .join(' · ');
}
function investMove(direction, text) {
  return el('span', 'var ' + (direction < 0 ? 'moins' : 'plus'), text);
}
function investCell(node) {
  const cell = el('span', 'inv-c');
  cell.appendChild(node);
  return cell;
}
function investPair(main, under) {
  const cell = el('span', 'inv-v');
  cell.appendChild(main);
  if (under) cell.appendChild(under);
  return cell;
}
function openInvestSheet(item) {
  const chart = el('div', 'cote-ligne inv-graphe');
  chart.dataset.sym = item.symbole;
  if (item.devise) chart.dataset.devise = item.devise;
  chart.appendChild(el('div', 'prix', formatPrice(item.dernier, item.devise)));
  const shown = chartPeriodShown(INVEST_LINES_TITLE, item.periodes);
  marketsDrawCard(chart, item, shown ? shown.id : undefined);
  const scales = chartPeriodSwitch(INVEST_LINES_TITLE, item.periodes, (id) => {
    marketsDrawCard(chart, item, id);
  });
  rkOpenSheetModal({
    title: item.nom,
    subtitle: investPlan(item),
    picture: investLogo(item),
    className: 'bk-fiche inv-fiche',
    fill: (area) => {
      if (scales) area.appendChild(scales);
      area.appendChild(chart);
      area.appendChild(buildBudgetFigureRow(investSheetFigures(item)));
    },
  });
}
function investSheetFigures(item) {
  const percent = (value) => investSigned(value, 1, '%');
  const figures = [];
  if (item.valeur) {
    figures.push({ label: 'Valeur', value: formatEuros(item.valeur) });
    figures.push({
      label: 'Gain',
      value: investSigned(item.plus_value || 0, 0, '€'),
      note: percent(item.plus_value_pct || 0),
    });
  }
  figures.push(
    { label: 'Jour', value: percent(item.var_jour_pct) },
    { label: '1 mois', value: percent(item.var_1m_pct) },
    { label: '3 mois', value: percent(item.var_3m_pct) }
  );
  if (item.plus_haut_3m)
    figures.push({
      label: 'Plus haut',
      value: percent((item.dernier / item.plus_haut_3m - 1) * INVEST_PERCENT),
      note: 'écart sur 3 mois',
    });
  return figures;
}
