/*
 * Freelance › Activité: what stays and what is about to go out side by side, then the year month
 * by month, and the references behind three lines. It rearranges the framed blocks of the part,
 * whose data also feeds Home and the Reading view.
 */
const FREELANCE_PART = 'activite';
const FREELANCE_TITLES = {
  revenue: "Chiffre d'affaires HT et revenu net",
  savings: 'Épargne en fin de mois',
  days: 'Jours facturés par mois',
  quarters: 'Déclarations trimestrielles',
};
const FREELANCE_YEAR_END_POINT = "Fin d'année.";

/**
 * Lays out the part. Without the months' chart (no reading of the Sheet), the blocks stay as they
 * are.
 *
 * @param {HTMLElement} section - the `.diapo` of the theme
 * @param {Theme} theme
 * @param {Array<HTMLElement>} wrappers - the blocks' wrappers, in the order of `theme.blocs`
 */
function layoutFreelance(section, theme, wrappers) {
  const cards = theme.blocs
    .map((block, index) => ({ block, wrapper: wrappers[index] }))
    .filter(({ block, wrapper }) => {
      return wrapper && (!block.partie || block.partie === FREELANCE_PART);
    });
  const typed = (type) => cards.find(({ block }) => block.type === type);
  const titled = (title) => cards.find(({ block }) => block.titre === title);
  const half = (test) => {
    const card = cards.find(({ block }) => block.type === 'deux' && block.blocs.some(test));
    if (!card) return null;
    const index = card.block.blocs.findIndex(test);
    const frame = card.wrapper.querySelector('.deux').children[index];
    return { block: card.block.blocs[index], chart: frame.querySelector('.carte') };
  };
  const revenue = half((block) => block.titre === FREELANCE_TITLES.revenue);
  if (!revenue) return;
  const savings = half((block) => block.titre === FREELANCE_TITLES.savings);
  const split = half((block) => block.type === 'repartition');
  const days = titled(FREELANCE_TITLES.days);
  const due = typed('echeances');
  const reading = typed('analyse');
  const quarters = titled(FREELANCE_TITLES.quarters);
  const link = typed('liens');
  const points = reading ? reading.block.points || [] : [];
  const yearEnd = points.find((point) => point.titre === FREELANCE_YEAR_END_POINT);
  const year = freelanceYear(revenue.block, days && days.block, savings && savings.block);
  const page = el('div', 'bk bk-acc pret');
  page.dataset.partie = FREELANCE_PART;
  section.insertBefore(page, cards[0].wrapper);
  const pair = el('div', 'pret-pied');
  pair.appendChild(buildFreelanceIncome(year, split ? split.chart : null));
  if (due || savings) pair.appendChild(buildFreelanceDue(due ? due.block.items : [], year));
  page.appendChild(pair);
  const linkItem = link ? link.block.items[0] : null;
  const named = linkItem ? linkItem.source : revenue.block.sous_titre;
  page.appendChild(buildFreelanceYear(year, named || '', yearEnd ? yearEnd.texte : ''));
  const table = quarters ? quarters.wrapper.querySelector('.carte') : null;
  const references = freelanceReferences({ table, savings, year, linkItem });
  if (references.length) page.appendChild(buildLoanReferences(references));
  cards.forEach((card) => card.wrapper.remove());
}
/**
 * @param {string} short - « janv », « mai »
 * @returns {string} « janvier », « mai »
 */
function freelanceMonth(short) {
  return rkMonthName(short);
}
/**
 * The months with their totals; the months from `billed` on are a forecast.
 *
 * @param {BarsBlock} revenue - series: billed excluding VAT, net income
 * @param {BarsBlock} [days]
 * @param {LineBlock} [savings]
 * @returns {{months: Array<{name: string, short: string, billed: number, net: number,
 *   days: number, savings: number|null}>, billed: number, colors: Array<string>}}
 */
function freelanceYear(revenue, days, savings) {
  const [billed, net] = revenue.series;
  const months = revenue.categories.map((short, index) => ({
    name: freelanceMonth(short),
    short,
    billed: billed.valeurs[index],
    net: net.valeurs[index],
    days: days ? days.series[0].valeurs[index] : 0,
    savings: savings ? savings.points[index][1] : null,
  }));
  const forecast = revenue.previsionnel_depuis;
  return {
    months,
    billed: forecast == null ? months.length : forecast,
    colors: [billed.couleur, net.couleur],
  };
}
/**
 * @param {Array<Object>} months - see freelanceYear
 * @param {string} key
 * @returns {number}
 */
function freelanceSum(months, key) {
  return months.reduce((sum, month) => sum + month[key], 0);
}
/**
 * « Ce que tu gagnes »: the mean net income of the billed months, and where 100 € billed go.
 *
 * @param {Object} year - see freelanceYear
 * @param {HTMLElement|null} chart - the split of 100 € already drawn
 * @returns {HTMLElement}
 */
function buildFreelanceIncome({ months, billed }, chart) {
  const done = months.slice(0, billed);
  const mean = done.length ? freelanceSum(done, 'net') / done.length : 0;
  const total = formatEuros(freelanceSum(months, 'net'));
  const content = el('div', 'rk-contenu');
  content.appendChild(freelanceLead(formatEuros(mean)));
  content.appendChild(el('p', 'note', 'par mois pour toi en moyenne, ' + total + ' sur l’année'));
  if (chart) content.appendChild(chart);
  return rkCard({ className: 'bk-ana', title: 'Ce que tu gagnes', content });
}
/**
 * @param {string} amount
 * @returns {HTMLElement}
 */
function freelanceLead(amount) {
  const lead = el('div', 'bk-gros');
  lead.appendChild(el('b', null, amount));
  return lead;
}
/**
 * « Ce qui va sortir »: the coming debits, with the savings the Sheet forecasts. It does not
 * subtract one from the other: the Sheet does not say whether its savings already count them.
 *
 * @param {Array<Object>} items - the deadlines (wire keys)
 * @param {Object} year - see freelanceYear
 * @returns {HTMLElement}
 */
function buildFreelanceDue(items, { months, billed }) {
  const content = el('div', 'rk-contenu');
  const total = items.reduce((sum, item) => sum + item.valeur, 0);
  const last = items[items.length - 1];
  content.appendChild(freelanceLead(formatEuros(total)));
  const until = last ? 'd’ici le ' + last.date_libelle : 'aucun prélèvement annoncé';
  content.appendChild(el('p', 'note', until));
  const list = el('ul', 'rk-liste pret-lignes');
  items.forEach((item) => {
    const amount = el('div', 'pret-montant');
    amount.appendChild(el('b', null, item.montant));
    amount.appendChild(el('small', null, rkShortDate(item.date, 'rel')));
    list.appendChild(
      rkListRow({
        ...loanPicture(item.libelle, 'euro'),
        title: item.libelle,
        subtitle: 'le ' + item.date_libelle,
        trailing: amount,
      })
    );
  });
  const month = months[Math.min(billed, months.length - 1)];
  if (month.savings != null) {
    list.appendChild(
      rkListRow({
        picture: 'rk-tirelire',
        title: 'Ton épargne',
        subtitle: (billed < months.length ? 'prévue fin ' : 'fin ') + month.name,
        trailing: el('b', null, formatEuros(month.savings)),
      })
    );
  }
  content.appendChild(list);
  return rkCard({ className: 'bk-ana', title: 'Ce qui va sortir', content });
}
/**
 * « Ton année »: what is billed and what is left, then a column per month.
 *
 * @param {Object} year - see freelanceYear
 * @param {string} source - what names the year: the Sheet's tab, or the months' chart
 * @param {string} note - a remark on the end of the year, or nothing
 * @returns {HTMLElement}
 */
function buildFreelanceYear({ months, billed, colors }, source, note) {
  const [year] = source.match(/\d{4}/) || [];
  const done = months.slice(0, billed);
  const ahead = months.slice(billed);
  const content = el('div', 'rk-contenu bk-ana-in');
  const side = el('div');
  side.appendChild(freelanceLead(formatEuros(freelanceSum(done, 'billed'))));
  const planned = formatEuros(freelanceSum(months, 'billed'));
  side.appendChild(el('p', 'note', 'facturés HT, sur ' + planned + ' prévus'));
  const figures = [];
  if (ahead.length) {
    figures.push({
      label: 'Reste à facturer',
      value: formatEuros(freelanceSum(ahead, 'billed')),
      note: ahead.length === 1 ? 'en ' + ahead[0].name : 'sur ' + ahead.length + ' mois',
    });
  }
  const daysDone = freelanceSum(done, 'days');
  if (daysDone) {
    const mean = daysDone / done.length;
    const value = formatNumber(mean, 0, 1) + ' par mois';
    figures.push({ label: 'Jours facturés', value, note: 'en moyenne' });
  }
  side.appendChild(buildBudgetFigureRow(figures));
  if (note) side.appendChild(el('p', 'note', note));
  content.appendChild(side);
  const [billedColor, netColor] = colors;
  const columns = months.map((month, index) => ({
    title: month.name + (index < billed ? '' : ' (prévu)'),
    text: month.days ? formatNumber(month.days, 0, 1) + ' jours' : '',
    forecast: index >= billed,
    parts: [
      { name: 'Facturé', color: billedColor, value: month.billed },
      { name: 'Pour toi', color: netColor, value: month.net },
    ],
    bars: [
      { color: billedColor, value: Math.max(month.billed - month.net, 0) },
      { color: netColor, value: Math.max(month.net, 0) },
    ],
  }));
  const axis = months.map((month) => month.short);
  const chart = buildPointedColumns({ columns, current: Math.max(billed - 1, 0), axis });
  content.appendChild(chart);
  return rkCard({ title: 'Ton année' + (year ? ' ' + year : ''), content });
}
/**
 * @param {{table: HTMLElement|null, savings: {chart: HTMLElement}|null, year: Object,
 *   linkItem: LinkItem|null}} parts
 * @returns {Array<Object>} see buildLoanReferences
 */
function freelanceReferences({ table, savings, year, linkItem }) {
  const references = [];
  if (table) {
    table.classList.add('pret-trimestres');
    references.push({
      title: 'Déclarations',
      subtitle: 'Par trimestre : chiffre d’affaires, URSSAF, TVA',
      fill: (area) => area.appendChild(table),
    });
  }
  if (savings) {
    const last = year.months[Math.max(year.billed - 1, 0)];
    references.push({
      title: 'Épargne',
      subtitle: 'Mois par mois, ' + formatEuros(last.savings) + ' fin ' + last.name,
      fill: (area) => area.appendChild(savings.chart),
    });
  }
  const url = linkItem ? safeUrl(linkItem.lien) : null;
  if (url) {
    references.push({
      title: linkItem.titre.replace(/^Ouvrir « (.*) »$/, '$1'),
      subtitle: linkItem.resume || linkItem.source,
      open: () => window.open(url, '_blank', 'noopener'),
    });
  }
  return references;
}
