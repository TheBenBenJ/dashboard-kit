const BUDGET_ACCOUNTS_EYEBROW = "Tes comptes aujourd'hui";
const BUDGET_DEBT_POINT_TITLE = 'Dette.';
const BUDGET_DEBT_KIND = 'Dette';
const BUDGET_MONTH_FIGURES = ['Marge par jour', 'Épargne du mois dernier'];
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
function buildBudgetAccountList(rows) {
  const list = el('ul', 'rk-liste');
  rows.forEach(([bank, account, kind, balance]) => {
    const domain = rkResolveBrand(bank);
    const named = kind === BUDGET_DEBT_KIND || account.toLowerCase().includes(kind.toLowerCase());
    list.appendChild(
      rkListRow({
        picture: domain ? rkImg(domain) : createIcon('euro'),
        logo: !!domain,
        title: bank,
        subtitle: [account, named ? '' : kind].filter(Boolean).join(' · '),
        trailing: el('b', null, balance),
      })
    );
  });
  return list;
}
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
