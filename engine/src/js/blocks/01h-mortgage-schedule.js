/*
 * Interactive mortgage amortization schedule (`type: "echeancier"`), embedded in Patrimoine -> Emprunt maison.
 * Reuses the Dashboard design system: rkMiniSegments (Mensuel / Annuel), rkButton (Exporter CSV),
 * rkStatusBadge (Prochaine / Palier), table.t with transparent sticky header, and rkOpenSheetModal
 * + rkSheetRows for row details.
 * Exports: renderMortgageScheduleBlock (registered in 00-registry.js).
 */

const MORTGAGE_CENTS = 100;
const MORTGAGE_MONTHS_PER_YEAR = 12;

/**
 * Rounds a euro amount to the nearest cent, matching Python `round(x, 2)`.
 * @param {number} value
 * @returns {number}
 */
function mortgageRoundCent(value) {
  return Math.round(value * MORTGAGE_CENTS) / MORTGAGE_CENTS;
}

/**
 * Formats an amount in euros with two decimals and non-breaking spaces.
 * @param {number} value
 * @returns {string}
 */
function mortgageFormatEuros(value) {
  return formatNumber(mortgageRoundCent(value), 2) + '\u00a0€';
}

/**
 * Computes the month-by-month amortization schedule for one loan line.
 * Mirrors `build_amortization_schedule` in `build/wealth/mortgage.py`.
 * @param {MortgageLoanLine} loan
 * @returns {Array<{mois: number, debut: number, mensualite: number, capital: number, interets: number, fin: number}>}
 */
function mortgageAmortizeLoan(loan) {
  const monthlyRate = loan.taux / MORTGAGE_CENTS / MORTGAGE_MONTHS_PER_YEAR;
  const duration = loan.duree;
  const deferred = loan.differe || 0;
  let remaining = loan.capital;
  let fixedPayment = null;
  const rows = [];
  for (let monthIndex = 1; monthIndex <= duration; monthIndex++) {
    const interest = mortgageRoundCent(remaining * monthlyRate);
    let principal;
    if (monthIndex <= deferred) {
      principal = loan.capital_differe || 0;
    } else {
      if (fixedPayment === null) {
        const left = duration - monthIndex + 1;
        fixedPayment = monthlyRate
          ? mortgageRoundCent((remaining * monthlyRate) / (1 - Math.pow(1 + monthlyRate, -left)))
          : mortgageRoundCent(remaining / left);
      }
      principal = mortgageRoundCent(fixedPayment - interest);
    }
    if (monthIndex === duration || principal > remaining) principal = mortgageRoundCent(remaining);
    const startBalance = remaining;
    remaining = mortgageRoundCent(remaining - principal);
    rows.push({
      mois: monthIndex,
      debut: startBalance,
      mensualite: mortgageRoundCent(principal + interest),
      capital: principal,
      interets: interest,
      fin: remaining,
    });
  }
  return rows;
}

/**
 * Sums the per-loan schedules month by month, preserving each loan's row under `par`.
 * @param {Array<Array<object>>} loanSchedules
 * @returns {Array<object>}
 */
function mortgageConsolidateSchedules(loanSchedules) {
  const totalMonths = Math.max(0, ...loanSchedules.map((entries) => entries.length));
  const consolidated = [];
  for (let monthIndex = 1; monthIndex <= totalMonths; monthIndex++) {
    const sum = {
      mois: monthIndex,
      debut: 0,
      mensualite: 0,
      capital: 0,
      interets: 0,
      fin: 0,
      par: [],
    };
    loanSchedules.forEach((entries) => {
      const entry = entries[monthIndex - 1] || null;
      sum.par.push(entry);
      if (entry) {
        sum.debut = mortgageRoundCent(sum.debut + entry.debut);
        sum.mensualite = mortgageRoundCent(sum.mensualite + entry.mensualite);
        sum.capital = mortgageRoundCent(sum.capital + entry.capital);
        sum.interets = mortgageRoundCent(sum.interets + entry.interets);
        sum.fin = mortgageRoundCent(sum.fin + entry.fin);
      }
    });
    consolidated.push(sum);
  }
  return consolidated;
}

/**
 * Year and month label for a 1-based installment index from `YYYY-MM`.
 * @param {string} startYm
 * @param {number} monthNumber
 * @returns {{year: number, label: string}}
 */
function mortgageMonthInfo(startYm, monthNumber) {
  const parts = String(startYm || '2019-07').split('-');
  const total = Number(parts[1]) - 1 + (monthNumber - 1);
  const year = Number(parts[0]) + Math.floor(total / MORTGAGE_MONTHS_PER_YEAR);
  const monthZero =
    ((total % MORTGAGE_MONTHS_PER_YEAR) + MORTGAGE_MONTHS_PER_YEAR) % MORTGAGE_MONTHS_PER_YEAR;
  return { year, label: RK_MONTHS_SHORT[monthZero] + ' ' + year };
}

/**
 * Builds filtered monthly or yearly display rows for the current toolbar state.
 * @param {object} model computed schedules and metadata
 * @param {{view: string, line: string, year: string}} state active filters
 * @returns {Array<object>}
 */
function mortgageVisibleRows(model, state) {
  const source =
    state.line === 'tout' ? model.consolidated : model.loanSchedules[Number(state.line)] || [];
  const filtered = source.filter(
    (entry) =>
      state.year === 'tout' ||
      mortgageMonthInfo(model.start, entry.mois).year === Number(state.year)
  );
  if (state.view === 'mensuel') {
    return filtered.map((entry) => {
      const info = mortgageMonthInfo(model.start, entry.mois);
      return {
        label: info.label + ' · M' + entry.mois,
        debut: entry.debut,
        mensualite: entry.mensualite,
        capital: entry.capital,
        interets: entry.interets,
        fin: entry.fin,
        next: entry.mois === model.paidCount + 1,
        step: state.line === 'tout' && model.stepMonth > 0 && entry.mois === model.stepMonth + 1,
        par: entry.par || null,
      };
    });
  }
  const byYear = {};
  filtered.forEach((entry) => {
    const yearKey = String(mortgageMonthInfo(model.start, entry.mois).year);
    if (!byYear[yearKey]) {
      byYear[yearKey] = {
        label: yearKey,
        debut: entry.debut,
        mensualite: 0,
        capital: 0,
        interets: 0,
        fin: entry.fin,
        count: 0,
      };
    }
    const bucket = byYear[yearKey];
    bucket.mensualite = mortgageRoundCent(bucket.mensualite + entry.mensualite);
    bucket.capital = mortgageRoundCent(bucket.capital + entry.capital);
    bucket.interets = mortgageRoundCent(bucket.interets + entry.interets);
    bucket.fin = entry.fin;
    bucket.count += 1;
  });
  return Object.keys(byYear)
    .sort()
    .map((yearKey) => {
      const bucket = byYear[yearKey];
      if (bucket.count < MORTGAGE_MONTHS_PER_YEAR)
        bucket.label += ' (' + bucket.count + '\u00a0mois)';
      return bucket;
    });
}

/**
 * Opens the canonical Dashboard sheet modal for one installment or year row.
 * @param {object} row
 * @param {object} model
 * @param {string} lineFilter
 */
function mortgageOpenRowSheet(row, model, lineFilter) {
  const lineTitle =
    lineFilter === 'tout'
      ? 'Toutes les lignes'
      : (model.loans[Number(lineFilter)] && model.loans[Number(lineFilter)].nom) || 'Emprunt';
  rkOpenSheetModal({
    title: row.label,
    subtitle: lineTitle,
    fill: (area) => {
      const details = [
        { label: 'Mensualité', value: mortgageFormatEuros(row.mensualite) },
        { label: 'Amortissement', value: mortgageFormatEuros(row.capital) },
        { label: 'Intérêts', value: mortgageFormatEuros(row.interets) },
        { label: 'Restant dû', value: mortgageFormatEuros(row.fin) },
        { label: 'Capital début', value: mortgageFormatEuros(row.debut) },
      ];
      if (row.next) details.push({ label: 'Statut', value: rkStatusBadge('Prochaine échéance') });
      if (row.step)
        details.push({ label: 'Palier', value: rkStatusBadge('Fin des lignes 15 ans') });
      rkSheetRows(area, details);
      if (row.par && model.loans.length > 1) {
        area.appendChild(el('div', 'rk-col-t')).appendChild(el('b', null, 'Par ligne de prêt'));
        const list = el('ul', 'rk-liste');
        model.loans.forEach((loan, idx) => {
          const part = row.par[idx];
          list.appendChild(
            rkListRow({
              title: loan.nom,
              subtitle: part
                ? 'Capital ' +
                  mortgageFormatEuros(part.capital) +
                  ' · Intérêts ' +
                  mortgageFormatEuros(part.interets)
                : 'Ligne soldée',
              trailing: el(
                'span',
                'vt-montant',
                part ? mortgageFormatEuros(part.mensualite) : '0,00\u00a0€'
              ),
            })
          );
        });
        area.appendChild(list);
      }
    },
  });
}

/**
 * Downloads the currently displayed schedule rows as a UTF-8 semicolon-separated CSV file.
 * @param {Array<object>} rows
 * @param {string} view
 */
function mortgageExportCsv(rows, view) {
  const header = 'Période;Capital début;Mensualité;Amortissement;Intérêts;Capital restant dû\n';
  const formatCsvNum = (val) => String(mortgageRoundCent(val)).replace('.', ',');
  const lines = rows.map((row) =>
    [
      row.label,
      formatCsvNum(row.debut),
      formatCsvNum(row.mensualite),
      formatCsvNum(row.capital),
      formatCsvNum(row.interets),
      formatCsvNum(row.fin),
    ].join(';')
  );
  const anchor = el('a');
  anchor.href =
    'data:text/csv;charset=utf-8,\ufeff' + encodeURIComponent(header + lines.join('\n'));
  anchor.download = 'echeancier-' + view + '.csv';
  anchor.click();
}

/**
 * Builds a single row element for the mortgage schedule table.
 * @param {object} row
 * @param {object} model
 * @param {string} lineFilter
 * @returns {HTMLTableRowElement}
 */
function mortgageBuildTableRow(row, model, lineFilter) {
  const tr = el('tr', 'ouvrable' + (row.next ? ' em-suivante' : ''));
  const periodCell = el('td', 'p em-per');
  periodCell.appendChild(el('span', 't-tx', row.label));
  if (row.next) periodCell.appendChild(rkStatusBadge('Prochaine'));
  if (row.step) periodCell.appendChild(rkStatusBadge('Palier'));
  tr.appendChild(periodCell);
  tr.appendChild(el('td', 'n em-col-deb', mortgageFormatEuros(row.debut)));
  tr.appendChild(el('td', 'n', mortgageFormatEuros(row.mensualite)));
  tr.appendChild(el('td', 'n em-col-cap', mortgageFormatEuros(row.capital)));
  tr.appendChild(el('td', 'n em-col-int', mortgageFormatEuros(row.interets)));
  tr.appendChild(el('td', 'n', mortgageFormatEuros(row.fin)));
  rkMakeFocusableAction(tr, () => mortgageOpenRowSheet(row, model, lineFilter));
  return tr;
}

/**
 * Builds the toolbar (Mensuel/Annuel segments, line filter, year filter, CSV export).
 * @param {object} model
 * @param {{view: string, line: string, year: string}} state
 * @param {() => void} onRefresh
 * @returns {HTMLElement}
 */
function mortgageBuildToolbar(model, state, onRefresh) {
  const bar = el('div', 'em-barre');
  bar.appendChild(
    rkMiniSegments(
      [
        { value: 'mensuel', label: 'Mensuel' },
        { value: 'annuel', label: 'Annuel' },
      ],
      state.view,
      (chosen) => {
        state.view = chosen;
        onRefresh();
      },
      { label: 'Périodicité de l’échéancier', className: 'em-seg' }
    )
  );
  const filters = el('div', 'em-outils');
  if (model.loans.length > 1) {
    const lineSelect = el('select', 'em-sel');
    lineSelect.setAttribute('aria-label', 'Ligne de prêt');
    lineSelect.appendChild(new Option('Toutes les lignes', 'tout'));
    model.loans.forEach((loan, idx) => {
      lineSelect.appendChild(new Option(loan.nom, String(idx)));
    });
    lineSelect.onchange = () => {
      state.line = lineSelect.value;
      onRefresh();
    };
    filters.appendChild(lineSelect);
  }
  const yearSelect = el('select', 'em-sel');
  yearSelect.setAttribute('aria-label', 'Année');
  yearSelect.appendChild(new Option('Toutes les années', 'tout'));
  const firstYear = mortgageMonthInfo(model.start, 1).year;
  const lastYear = mortgageMonthInfo(model.start, model.consolidated.length).year;
  for (let year = firstYear; year <= lastYear; year++) {
    yearSelect.appendChild(new Option(String(year), String(year)));
  }
  yearSelect.onchange = () => {
    state.year = yearSelect.value;
    onRefresh();
  };
  filters.appendChild(yearSelect);
  filters.appendChild(
    rkButton('Exporter CSV', {
      mini: true,
      onClick: () => mortgageExportCsv(mortgageVisibleRows(model, state), state.view),
    })
  );
  bar.appendChild(filters);
  return bar;
}

/**
 * Draws the rows the first time the schedule is on view, or when `card.drawRows` asks for them:
 * the 300 months of a loan are most of the work of the screen, for a sheet that is rarely opened.
 * @param {HTMLElement & {drawRows?: function(): void}} card
 * @param {function(): void} redraw
 * @returns {void}
 */
function mortgageDrawWhenShown(card, redraw) {
  let isDrawn = false;
  card.drawRows = () => {
    if (isDrawn) return;
    isDrawn = true;
    redraw();
  };
  if (typeof ResizeObserver === 'undefined') {
    card.drawRows();
    return;
  }
  const observer = new ResizeObserver(() => {
    if (!card.clientWidth) return;
    observer.disconnect();
    card.drawRows();
  });
  observer.observe(card);
}

/**
 * Renders the interactive mortgage amortization schedule block inside Patrimoine.
 * @param {MortgageScheduleBlock} block
 * @returns {HTMLElement}
 */
function renderMortgageScheduleBlock(block) {
  const loans = block.prets || [];
  const loanSchedules = loans.map(mortgageAmortizeLoan);
  const consolidated = mortgageConsolidateSchedules(loanSchedules);
  const model = {
    loans,
    loanSchedules,
    consolidated,
    start: block.debut,
    paidCount: block.payees || 0,
    stepMonth: block.palier || 0,
  };
  const state = { view: 'mensuel', line: 'tout', year: 'tout' };
  const card = el('div', 'carte em-bloc');
  const table = el('table', 't t-echeancier');
  const thead = el('thead');
  const headRow = el('tr');
  const periodTh = el('th', null, 'Mois');
  headRow.appendChild(periodTh);
  headRow.appendChild(el('th', 'n em-col-deb', 'Capital début'));
  headRow.appendChild(el('th', 'n', 'Mensualité'));
  headRow.appendChild(el('th', 'n em-col-cap', 'Amortissement'));
  headRow.appendChild(el('th', 'n em-col-int', 'Intérêts'));
  headRow.appendChild(el('th', 'n', 'Restant dû'));
  thead.appendChild(headRow);
  const tbody = el('tbody');
  const tfoot = el('tfoot');
  table.appendChild(thead);
  table.appendChild(tbody);
  table.appendChild(tfoot);

  const redraw = () => {
    const rows = mortgageVisibleRows(model, state);
    periodTh.textContent = state.view === 'mensuel' ? 'Mois' : 'Année';
    tbody.replaceChildren(...rows.map((row) => mortgageBuildTableRow(row, model, state.line)));
    const totalPayment = rows.reduce((acc, row) => acc + row.mensualite, 0);
    const totalPrincipal = rows.reduce((acc, row) => acc + row.capital, 0);
    const totalInterest = rows.reduce((acc, row) => acc + row.interets, 0);
    const footRow = el('tr', 'total');
    footRow.appendChild(el('td', 'p', 'Total (' + rows.length + '\u00a0lignes)'));
    footRow.appendChild(el('td', 'n em-col-deb', ''));
    footRow.appendChild(el('td', 'n', mortgageFormatEuros(totalPayment)));
    footRow.appendChild(el('td', 'n em-col-cap', mortgageFormatEuros(totalPrincipal)));
    footRow.appendChild(el('td', 'n em-col-int', mortgageFormatEuros(totalInterest)));
    footRow.appendChild(el('td', 'n', ''));
    tfoot.replaceChildren(footRow);
  };

  card.appendChild(mortgageBuildToolbar(model, state, redraw));
  card.appendChild(table);
  mortgageDrawWhenShown(card, redraw);
  return card;
}
