/*
 * Budget › Comptes & Prélèvements: the balances and their curve in one card, the month beside the
 * fixed charges, the calendar of debits with its detail in a sheet. It rearranges the framed blocks
 * of the part, whose data also feeds Home and the Reading view.
 */
/** The eyebrow and titles that tell apart the blocks this layout looks for. */
const BUDGET_ACCOUNTS_EYEBROW = "Tes comptes aujourd'hui";
const BUDGET_DEBT_POINT_TITLE = 'Dette.';
const BUDGET_DEBT_KIND = 'Dette';
/** The figures kept under the month's ring; the others repeat the two rings. */
const BUDGET_MONTH_FIGURES = ['Marge par jour', 'Épargne du mois dernier'];

/**
 * Lays out the part. A block it does not know stays below, in its own card.
 *
 * @param {HTMLElement} section - the `.diapo` of the budget theme
 * @param {Theme} theme
 * @param {Array<HTMLElement>} wrappers - the blocks' wrappers, in the order of `theme.blocs`
 */
function layoutBudgetAccounts(section, theme, wrappers) {
  const cards = theme.blocs
    .map((block, index) => ({ block, wrapper: wrappers[index] }))
    .filter(({ block, wrapper }) => {
      return wrapper && block.partie === 'comptes' && !block.masque_rubrique;
    });
  if (!cards.length) return;
  const find = (test) => cards.find(({ block }) => test(block));
  const holds = (block, test) => block.type === 'deux' && block.blocs.some(test);
  const page = el('div', 'bk bk-acc');
  page.dataset.partie = 'comptes';
  section.insertBefore(page, cards[0].wrapper);
  cards.forEach(({ wrapper }) => {
    page.appendChild(wrapper);
  });
  budgetMergeAccounts(
    page,
    find((block) => holds(block, (child) => child.sur_titre === BUDGET_ACCOUNTS_EYEBROW)),
    find((block) => block.type === 'ligne')
  );
  budgetCompleteMonth(
    find((block) => holds(block, (child) => child.type === 'repartition')),
    find((block) => block.type === 'kpis')
  );
  budgetAttachDebits(
    find((block) => block.type === 'frise'),
    find((block) => block.type === 'table' && block.bascules)
  );
}
/**
 * « Tes comptes »: the reading, the balances and the 60-day curve become one card.
 *
 * @param {HTMLElement} page
 * @param {{block: Object, wrapper: HTMLElement}} [accounts]
 * @param {{block: Object, wrapper: HTMLElement}} [curve]
 */
function budgetMergeAccounts(page, accounts, curve) {
  if (!accounts) return;
  const reading = accounts.block.blocs.find((child) => child.type === 'analyse');
  const balances = accounts.block.blocs.find((child) => child.type === 'table');
  if (!reading || !balances) return;
  const card = rkCard({ className: 'bk-ana', title: 'Tes comptes' });
  const content = el('div', 'rk-contenu bk-ana-in');
  content.appendChild(buildBudgetBalances(reading, balances));
  const chart = curve && curve.wrapper.querySelector('.graphe');
  if (chart) {
    const side = el('div', 'bk-acc-courbe');
    side.appendChild(el('h4', 'bk-h', curve.block.titre));
    side.appendChild(chart);
    content.appendChild(side);
    curve.wrapper.remove();
  }
  card.appendChild(content);
  accounts.wrapper.remove();
  page.prepend(card);
}
/**
 * What is available, how it moved, then one row per account; the loans open from their sum.
 *
 * @param {AnalysisBlock} reading - its title starts with the amount
 * @param {TableBlock} balances - rows: Banque, Compte, Type, Solde
 * @returns {HTMLElement}
 */
function buildBudgetBalances(reading, balances) {
  const box = el('div');
  const [, amount, rest] = reading.titre.match(/^([^€]*€)\s*(.*)$/) || [null, reading.titre, ''];
  const lead = el('div', 'bk-gros');
  lead.appendChild(el('b', null, amount));
  box.appendChild(lead);
  if (rest) box.appendChild(el('p', 'note', rest));
  const debt = reading.points.find((point) => point.titre === BUDGET_DEBT_POINT_TITLE);
  const moves = reading.points.filter((point) => point !== debt && point.valeur);
  if (moves.length)
    box.appendChild(
      buildBudgetFigureRow(
        moves.map((point) => {
          return { label: point.titre.replace(/\.$/, ''), value: point.valeur, title: point.sous };
        })
      )
    );
  const isDebt = (cells) => cells[2] === BUDGET_DEBT_KIND;
  box.appendChild(buildBudgetAccountList(balances.lignes.filter((cells) => !isDebt(cells))));
  const loans = balances.lignes.filter(isDebt);
  if (loans.length)
    box.appendChild(
      rkMoreList({
        className: 'bk-fiche',
        label: loans.length + (loans.length > 1 ? ' prêts' : ' prêt'),
        value: debt ? debt.valeur : '',
        title: 'Tes prêts',
        subtitle: debt ? debt.valeur + ' à rembourser' : '',
        content: buildBudgetAccountList(loans),
      })
    );
  return box;
}
/**
 * One row per account: the bank's logo and name, the account under it, its balance.
 *
 * @param {Array<Array<string>>} rows - Banque, Compte, Type, Solde
 * @returns {HTMLElement}
 */
function buildBudgetAccountList(rows) {
  const list = el('ul', 'rk-liste');
  rows.forEach(([bank, account, kind, balance]) => {
    const named = kind === BUDGET_DEBT_KIND || account.toLowerCase().includes(kind.toLowerCase());
    list.appendChild(
      rkListRow({
        ...rkRowPicture(rkResolveBrand(bank), 'euro'),
        title: bank,
        subtitle: [account, named ? '' : kind].filter(Boolean).join(' · '),
        trailing: el('b', null, balance),
      })
    );
  });
  return list;
}
/**
 * A row of small figures at the bottom of a card: label, amount, and what it means under it.
 *
 * @param {Array<{label: string, value: string, note?: string, title?: string}>} figures
 * @returns {HTMLElement}
 */
function buildBudgetFigureRow(figures) {
  const row = el('div', 'bk-chiffres');
  figures.forEach(({ label, value, note, title }) => {
    const cell = el('div');
    cell.appendChild(el('span', null, label));
    cell.appendChild(el('b', null, value));
    if (note) cell.appendChild(el('small', null, note));
    if (title) cell.title = title;
    row.appendChild(cell);
  });
  return row;
}
/**
 * The month's split comes first, with the daily margin and last month's savings under its ring;
 * the strip of figures goes away.
 *
 * @param {{block: Object, wrapper: HTMLElement}} [month] - the two rings side by side
 * @param {{block: KpiBlock, wrapper: HTMLElement}} [strip]
 */
function budgetCompleteMonth(month, strip) {
  if (!month || !strip) return;
  const columns = month.wrapper.querySelector('.deux');
  const index = month.block.blocs.findIndex((child) => child.type === 'repartition');
  const frame = columns.children[index];
  const kept = strip.block.items.filter((item) => BUDGET_MONTH_FIGURES.includes(item.libelle));
  frame.appendChild(
    buildBudgetFigureRow(
      kept.map((item) => ({ label: item.libelle, value: item.valeur, note: item.note }))
    )
  );
  columns.prepend(frame);
  strip.wrapper.remove();
}
/**
 * The detail of the debits, with its « Dans le total » switches, opens from under their calendar.
 *
 * @param {{wrapper: HTMLElement}} [calendar]
 * @param {{block: TableBlock, wrapper: HTMLElement}} [detail]
 */
function budgetAttachDebits(calendar, detail) {
  if (!calendar || !detail) return;
  const count = detail.block.bascules.length + ' prélèvements';
  calendar.wrapper.querySelector('.rk-cadre').appendChild(
    rkMoreList({
      className: 'bk-fiche',
      label: 'Détail et réglages des ' + count,
      title: detail.block.titre,
      subtitle: count,
      content: detail.wrapper.querySelector('.carte'),
    })
  );
  detail.wrapper.remove();
}
