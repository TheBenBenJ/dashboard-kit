/*
 * Patrimoine › Emprunt maison: what is left to repay and its curve in one card, then the loans and
 * what each year costs, and the references behind three rows. It rearranges the framed blocks of
 * the part, whose data also feeds Home and the Reading view.
 */
const HOME_LOAN_PART = 'maison';
const HOME_LOAN_TITLES = {
  curve: 'Capital restant dû',
  payment: 'Profil de la mensualité',
  years: 'Capital remboursé et intérêts',
  loans: 'Les lignes de prêt',
  file: 'Le dossier',
};
const HOME_LOAN_INSURANCE = /^assurance /i;
const HOME_LOAN_STEP_POINT = 'Palier.';
const HOME_LOAN_PERCENT = 100;

/**
 * Lays out the part. Without its curve, its figures, its loans or its schedule, the blocks stay as
 * they are.
 *
 * @param {HTMLElement} section - the `.diapo` of the theme
 * @param {Theme} theme
 * @param {Array<HTMLElement>} wrappers - the blocks' wrappers, in the order of `theme.blocs`
 */
function layoutHomeLoan(section, theme, wrappers) {
  const cards = theme.blocs
    .map((block, index) => ({ block, wrapper: wrappers[index] }))
    .filter(({ block, wrapper }) => wrapper && block.partie === HOME_LOAN_PART);
  const typed = (type) => cards.find(({ block }) => block.type === type);
  const titled = (title) => cards.find(({ block }) => block.titre === title);
  const figures = typed('kpis');
  const schedule = typed('echeancier');
  const curve = titled(HOME_LOAN_TITLES.curve);
  const loans = titled(HOME_LOAN_TITLES.loans);
  if (!figures || !schedule || !curve || !loans) return;
  const reading = typed('analyse');
  const years = titled(HOME_LOAN_TITLES.years);
  const file = titled(HOME_LOAN_TITLES.file);
  const page = el('div', 'bk bk-acc pret');
  page.dataset.partie = HOME_LOAN_PART;
  section.insertBefore(page, cards[0].wrapper);
  page.appendChild(
    buildHomeLoanCard({
      figures: figures.block.items,
      schedule: schedule.block,
      curve: curve.block,
    })
  );
  const pair = el('div', 'pret-pied');
  const points = reading ? reading.block.points : [];
  const step = points.find((point) => point.titre === HOME_LOAN_STEP_POINT);
  pair.appendChild(buildHomeLoanLines(homeLoanLines(loans.block, schedule.block.prets, step)));
  if (years) pair.appendChild(buildHomeLoanYears(years.block, schedule.block));
  page.appendChild(pair);
  const scheduleCard = schedule.wrapper.querySelector('.carte');
  page.appendChild(buildHomeLoanReferences(scheduleCard, file ? file.block : null));
  const payment = titled(HOME_LOAN_TITLES.payment);
  [figures, schedule, curve, payment, loans, reading, years, file].forEach((card) => {
    if (card) card.wrapper.remove();
  });
}
/**
 * « Ton emprunt »: what is left, when it is paid, and the curve down to the last payment.
 *
 * @param {{figures: Array<KpiItem>, schedule: MortgageScheduleBlock, curve: AreaBlock}} parts -
 *   figures: balance, monthly payment, payments made, interest paid
 * @returns {HTMLElement}
 */
function buildHomeLoanCard({ figures, schedule, curve }) {
  const [balance, payment, , interest] = figures;
  const content = el('div', 'rk-contenu bk-ana-in');
  const side = el('div');
  const lead = el('div', 'bk-gros');
  lead.appendChild(el('b', null, balance.valeur));
  side.appendChild(lead);
  side.appendChild(el('p', 'note', 'à rembourser, ' + balance.note));
  const months = curve.categories.length;
  const left = months - schedule.payees;
  side.appendChild(
    buildBudgetFigureRow([
      {
        label: 'Prochaine échéance',
        value: payment.valeur,
        note: (payment.note || '').replace(/^prochaine /, ''),
      },
      {
        label: 'Dernière échéance',
        value: homeLoanMonth(curve, months - 1),
        note: left > 0 ? 'encore ' + left + ' mois' : '',
      },
      { label: interest.libelle, value: interest.valeur, note: interest.note },
    ])
  );
  content.appendChild(side);
  content.appendChild(buildHomeLoanCurve(curve, schedule));
  return rkCard({ className: 'bk-ana', title: 'Ton emprunt', content });
}
/**
 * @param {AreaBlock} curve - categories « juin 2034 (M180) »
 * @param {number} index
 * @returns {string} « juin 2034 »
 */
function homeLoanMonth(curve, index) {
  return curve.categories[index].replace(/ \(M\d+\)$/, '');
}
/**
 * The curve of the home loan: all its loans together, today and the end of the short ones.
 *
 * @param {AreaBlock} curve - one series per loan, month by month
 * @param {MortgageScheduleBlock} schedule - `payees` months are behind, `palier` ends short loans
 * @returns {HTMLElement}
 */
function buildHomeLoanCurve(curve, { payees, palier }) {
  const months = curve.categories.length;
  const marks = [];
  if (payees > 0 && payees < months) {
    marks.push({ index: payees - 1, text: 'aujourd’hui', main: true });
  }
  if (palier > payees && palier < months) {
    marks.push({ index: palier - 1, text: homeLoanMonth(curve, palier - 1) });
  }
  return buildLoanCurve({
    balances: curve.categories.map((_, index) => {
      return curve.series.reduce((sum, series) => sum + series.valeurs[index], 0);
    }),
    today: Math.max(payees - 1, 0),
    marks,
    start: homeLoanMonth(curve, 0),
    end: homeLoanMonth(curve, months - 1),
    color: 'rk-c-violet',
  });
}
/**
 * The balance of a loan: solid up to today, dotted after. The names sit in the page, not in the
 * drawing, which stretches to its card.
 *
 * @param {{balances: Array<number>, today: number, start: string, end: string, color: string,
 *   marks: Array<{index: number, text: string, main?: boolean}>,
 *   final?: {value: string, text: string}}} loan - `today` is an index of `balances`; `final` is a
 *   last payment made at once, drawn as the fall at the end
 * @returns {HTMLElement}
 */
function buildLoanCurve({ balances, today, marks, start, end, color, final }) {
  const last = balances.length - 1;
  const highest = Math.max(...balances);
  /* a last payment made at once falls straight down at the end */
  const width = final && last > 1 ? last - 1 : last;
  const x = (index) => Math.min(index / width, 1) * HOME_LOAN_PERCENT;
  const y = (index) => (1 - balances[index] / highest) * HOME_LOAN_PERCENT;
  const path = (from, to) => {
    const points = balances.slice(from, to + 1).map((_, offset) => {
      return x(from + offset).toFixed(2) + ' ' + y(from + offset).toFixed(2);
    });
    return 'M' + points.join('L');
  };
  const area = (from, to) => path(from, to) + 'V100H' + x(from).toFixed(2) + 'Z';
  const box = el('div', 'pret-courbe');
  box.style.setProperty('--pret-c', 'var(--' + color + ')');
  const plot = el('div', 'pret-trace');
  const drawing = svg('svg', {
    viewBox: '0 0 100 100',
    preserveAspectRatio: 'none',
    role: 'img',
    'aria-label': 'Capital restant dû, de ' + start + ' à ' + end,
  });
  const draw = (d, className) => drawing.appendChild(svg('path', { d, class: className }));
  draw(area(0, last), 'fond');
  draw(area(0, today), 'fond paye');
  draw(path(today, final ? Math.max(last - 1, today) : last), 'reste');
  draw(path(0, today), 'paye');
  if (final && today < last) draw(path(last - 1, last), 'chute');
  plot.appendChild(drawing);
  marks.forEach(({ index, text, main }) => {
    const label = el('div', 'pret-repere' + (main ? ' moi' : ''));
    label.style.left = x(index) + '%';
    label.style.top = y(index) + '%';
    label.appendChild(el('b', null, formatEuros(balances[index])));
    label.appendChild(el('small', null, text));
    plot.appendChild(label);
  });
  if (final && today < last) {
    const label = el('div', 'pret-final');
    label.appendChild(el('b', null, final.value));
    label.appendChild(el('small', null, final.text));
    plot.appendChild(label);
  }
  box.appendChild(plot);
  const axis = el('div', 'pret-axe');
  axis.appendChild(el('span', null, start));
  axis.appendChild(el('span', null, end));
  box.appendChild(axis);
  return box;
}
/**
 * The loans, the biggest balance first.
 *
 * @param {TableBlock} table - Ligne, Capital, Taux, Durée, Mensualité, Intérêts, Restant dû, Fin
 * @param {Array<{couleur: string, differe?: number}>} lines - the same loans, in the same order
 * @param {AnalysisPoint} [step] - what happens when the short loans end
 * @returns {Array<{name: string, brand: string|null, color: string, note: string,
 *   balance: number, end: string, figures: Array<Object>, text: string}>}
 */
function homeLoanLines(table, lines, step) {
  return table.lignes
    .map(([name, capital, rate, duration, payment, interest, balance, end], index) => ({
      name: name.replace(/ \(.*\)$/, ''),
      brand: (table.marques || [])[index],
      color: lines[index].couleur,
      note: rate.replace(',00', '') + ', ' + payment + ' par mois',
      balance: rkParseNumber(balance),
      end,
      figures: [
        { label: 'Emprunté', value: capital },
        { label: 'Taux', value: rate },
        { label: 'Durée', value: duration },
        { label: 'Par mois', value: payment },
        { label: 'Intérêts en tout', value: interest },
        { label: 'Dernière échéance', value: end },
      ],
      text: lines[index].differe && step ? step.texte : '',
    }))
    .sort((a, b) => b.balance - a.balance);
}
/**
 * « Tes prêts »: a click opens the loan's sheet.
 *
 * @param {Array<Object>} lines - see homeLoanLines
 * @returns {HTMLElement}
 */
function buildHomeLoanLines(lines) {
  const list = el('ul', 'rk-liste rk-contenu pret-lignes');
  lines.forEach((line) => {
    const title = el('b');
    const dot = el('i', 'pret-point');
    dot.style.background = 'var(--' + line.color + ')';
    title.appendChild(dot);
    title.appendChild(document.createTextNode(line.name));
    const amount = el('div', 'pret-montant');
    amount.appendChild(el('b', null, formatEuros(line.balance)));
    amount.appendChild(el('small', null, 'jusqu’en ' + line.end));
    list.appendChild(
      rkListRow({
        ...loanPicture(line.brand, 'emprunt'),
        title,
        subtitle: line.note,
        trailing: amount,
        onOpen: () => {
          openHomeLoanSheet(line);
        },
      })
    );
  });
  return rkCard({ title: lines.length > 1 ? 'Tes prêts' : 'Ton prêt', content: list });
}
/**
 * @param {string|null} brand
 * @param {string} icon - shown without a known brand
 * @returns {{picture: string|HTMLElement, logo: boolean}} for rkListRow
 */
function loanPicture(brand, icon) {
  return rkRowPicture(brand ? rkResolveBrand(brand) : null, icon);
}
/** @param {Object} line - see homeLoanLines */
function openHomeLoanSheet(line) {
  rkOpenSheetModal({
    title: line.name,
    subtitle: 'À rembourser jusqu’en ' + line.end,
    className: 'bk-fiche',
    fill: (area) => {
      const lead = el('div', 'bk-gros');
      lead.appendChild(el('b', null, formatEuros(line.balance)));
      area.appendChild(lead);
      area.appendChild(buildBudgetFigureRow(line.figures));
      if (line.text) area.appendChild(el('p', 'note', line.text));
    },
  });
}
/**
 * « Ce que tu paies chaque année »: one column per year, this year in full colour. The line under
 * the title says the amounts of the year pointed or touched.
 *
 * @param {BarsBlock} block - series: capital, interest, year by year
 * @param {MortgageScheduleBlock} schedule - its start gives the first year
 * @returns {HTMLElement}
 */
function buildHomeLoanYears(block, schedule) {
  const [capital, interest] = block.series;
  const first = mortgageMonthInfo(schedule.debut, 1).year;
  const last = first + capital.valeurs.length - 1;
  const current = Math.min(mortgageMonthInfo(schedule.debut, schedule.payees + 1).year, last);
  const columns = capital.valeurs.map((paid, index) => ({
    title: String(first + index),
    parts: [
      { name: 'Capital', color: capital.couleur, value: paid },
      { name: 'Intérêts', color: interest.couleur, value: interest.valeurs[index] },
    ],
    bars: [
      { color: interest.couleur, value: interest.valeurs[index] },
      { color: capital.couleur, value: paid },
    ],
  }));
  const axis = [String(first), String(last)];
  const content = el('div', 'rk-contenu');
  content.appendChild(buildPointedColumns({ columns, current: current - first, axis }));
  return rkCard({ title: 'Ce que tu paies chaque année', content });
}
/**
 * Stacked columns of which one is in full colour: the line above says the amounts of the column
 * pointed or touched, that one otherwise.
 *
 * @param {{columns: Array<{title: string, text?: string, forecast?: boolean,
 *   parts: Array<{name: string, color: string, value: number}>,
 *   bars: Array<{color: string, value: number}>}>, current: number, axis: Array<string>}} chart -
 *   `parts` are written, `bars` are drawn from top to bottom, hatched for a `forecast`; `axis`: a name per column, or the
 *   first and the last
 * @returns {HTMLElement}
 */
function buildPointedColumns({ columns, current, axis }) {
  const heights = columns.map(({ bars }) => bars.reduce((sum, bar) => sum + bar.value, 0));
  const highest = Math.max(...heights, 1);
  const content = el('div');
  const legend = el('div', 'pret-cle');
  const chart = el('div', 'pret-annees');
  const show = ({ title, parts, text }) => {
    const keys = parts.map(({ name, color, value }) => homeLoanKey(color, name, value));
    if (text) keys.push(el('span', null, text));
    legend.replaceChildren(el('b', null, title), ...keys);
  };
  columns.forEach((entry, index) => {
    const column = el('div', index === current ? 'moi' : entry.forecast ? 'prevu' : '');
    entry.bars.forEach(({ value, color }) => {
      const bar = el('i');
      bar.style.height = (value / highest) * HOME_LOAN_PERCENT + '%';
      bar.style.background = 'var(--' + color + ')';
      column.appendChild(bar);
    });
    column.addEventListener('pointerenter', () => show(entry));
    column.addEventListener('click', () => show(entry));
    chart.appendChild(column);
  });
  chart.addEventListener('pointerleave', (event) => {
    if (event.pointerType === 'mouse') show(columns[current]);
  });
  show(columns[current]);
  content.appendChild(legend);
  content.appendChild(chart);
  const names = el('div', 'pret-axe' + (axis.length === columns.length ? ' noms' : ''));
  axis.forEach((name) => names.appendChild(el('span', null, name)));
  content.appendChild(names);
  return content;
}
/**
 * @param {string} color - a colour token
 * @param {string} name
 * @param {number} value - euros
 * @returns {HTMLElement}
 */
function homeLoanKey(color, name, value) {
  const key = el('span');
  const dot = el('i', 'pret-point');
  dot.style.background = 'var(--' + color + ')';
  key.appendChild(dot);
  key.appendChild(document.createTextNode(name + ' ' + formatEuros(value)));
  return key;
}
/**
 * The month by month schedule, the file and the insurances, each in its sheet.
 *
 * @param {HTMLElement} scheduleCard - the schedule already drawn, the same at each opening
 * @param {TableBlock|null} file - Élément, Détail
 * @returns {HTMLElement}
 */
function buildHomeLoanReferences(scheduleCard, file) {
  const rows = loanTableRows(file);
  const insurances = rows.filter((row) => HOME_LOAN_INSURANCE.test(row.name));
  const others = rows.filter((row) => !HOME_LOAN_INSURANCE.test(row.name));
  const named = insurances.map((row) => {
    return {
      ...row,
      name: homeLoanNames([{ name: row.name.replace(HOME_LOAN_INSURANCE, '') }]),
    };
  });
  const references = [
    {
      title: 'Échéancier',
      subtitle: 'Mois par mois, avec l’export CSV',
      fill: (area) => {
        area.appendChild(scheduleCard);
        scheduleCard.drawRows();
        requestAnimationFrame(() => showHomeLoanNextMonth(scheduleCard));
      },
    },
  ];
  [
    { title: 'Le dossier', list: others },
    { title: 'Assurances', list: named },
  ].forEach(({ title, list }) => {
    if (!list.length) return;
    const fill = (area) => fillLoanRows(area, list);
    references.push({ title, subtitle: homeLoanNames(list), fill });
  });
  return buildLoanReferences(references);
}
/**
 * The last card of a loan's screen: each line opens its sheet.
 *
 * @param {Array<{title: string, subtitle: string, fill?: Function, open?: Function}>} references -
 *   `open` replaces the sheet, for a page elsewhere
 * @returns {HTMLElement}
 */
function buildLoanReferences(references) {
  const list = el('ul', 'rk-liste pret-renvois');
  references.forEach(({ title, subtitle, fill, open }) => {
    const sheet = () => rkOpenSheetModal({ title, subtitle, className: 'bk-fiche', fill });
    const onOpen = open || sheet;
    list.appendChild(rkListRow({ title, subtitle, onOpen }));
  });
  return rkCard({ bare: true, content: list });
}
/**
 * @param {TableBlock|null} table - its first column names the row, its last one says it
 * @returns {Array<{name: string, text: string, brand?: string|null}>}
 */
function loanTableRows(table) {
  return (table ? table.lignes : []).map((cells, index) => {
    return {
      name: cells[0],
      text: cells[cells.length - 1],
      brand: (table.marques || [])[index],
    };
  });
}
/**
 * The schedule starts in the past: it opens on the next payment, the last one paid just above.
 *
 * @param {HTMLElement} scheduleCard
 */
function showHomeLoanNextMonth(scheduleCard) {
  const next = scheduleCard.querySelector('.em-suivante');
  if (!next) return;
  const months = next.parentElement;
  const first = next.previousElementSibling || next;
  months.scrollTop += first.getBoundingClientRect().top - months.getBoundingClientRect().top;
}
/**
 * @param {Array<{name: string}>} rows
 * @returns {string} « Banque, opération, copropriété »
 */
function homeLoanNames(rows) {
  const names = rows.map((row) => row.name).join(', ');
  return names.charAt(0).toUpperCase() + names.slice(1).toLowerCase();
}
/**
 * @param {HTMLElement} area
 * @param {Array<{name: string, text: string, brand?: string|null}>} rows
 * @param {{plain?: boolean}} [options] - `plain`: no pictogram, for short facts
 */
function fillLoanRows(area, rows, { plain = false } = {}) {
  const list = el('ul', 'rk-liste pret-dossier');
  rows.forEach(({ name, text, brand }) => {
    list.appendChild(
      rkListRow({
        ...(plain ? {} : loanPicture(brand, 'fichier')),
        title: name,
        subtitle: text,
      })
    );
  });
  area.appendChild(list);
}
