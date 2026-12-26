const BANK_TX_ICONS = [
  { pattern: /coiff|esth[ée]ti/i, icon: 'rk-ciseaux' },
  { pattern: /restau|fast ?food/i, icon: 'rk-assiette' },
  { pattern: /supermarch|[ée]picerie/i, icon: 'courses' },
  { pattern: /carburant/i, icon: 'rk-carburant' },
  { pattern: /transports en commun|train/i, icon: 'dp-train' },
  { pattern: /voyage|vacances|h[ôo]tel/i, icon: 'dp-avion' },
  { pattern: /sports? d.hiver|\bski\b/i, icon: 'rk-montagne' },
  { pattern: /m[ée]decin|dentiste/i, icon: 'rk-stetho' },
  { pattern: /pharmacie/i, icon: 'rk-pilule' },
  { pattern: /emprunt/i, icon: 'emprunt' },
  { pattern: /assurance|mutuelle/i, icon: 'rk-bouclier' },
  { pattern: /[ée]lectricit/i, icon: 'rk-eclair' },
  { pattern: /entretien v[ée]hicule/i, icon: 'vt-cle' },
  { pattern: /virement/i, icon: 'euro' },
];
function bankTxFormatEuros(amount) {
  return rkFormatNbsp(formatNumber(Math.abs(amount), 2) + ' €');
}
function bankTxSignedAmount(amount) {
  return (amount > 0 ? '+' : amount < 0 ? '−' : '') + bankTxFormatEuros(amount);
}
function bankTxIcon(movement) {
  const envelope = movement.enveloppe;
  const known = BANK_TX_ICONS.filter(({ pattern }) => pattern.test(movement.categorie || ''))[0];
  return known
    ? known.icon
    : envelope && !/^(divers|hors budget)$/i.test(envelope.nom)
      ? envelopeIcon(envelope.poste || envelope.nom)
      : 'euro';
}
function bankTxServiceText(before) {
  const { service } = RK_OWNER.banques;
  return service ? before + service.replace("'", '’') : '';
}
function bankTxClassify(movement) {
  return movement.a_ranger === 'categorie'
    ? 'Sans catégorie : à classer' + (movement.id ? '' : bankTxServiceText(' dans '))
    : (movement.categorie || 'Sa catégorie') + ' : à ajouter au Budget';
}
function bankTxBuildAccount(movement) {
  const account = el('span', 'mvb-fcpt');
  const domain = rkResolveBrand(movement.banque);
  if (domain) account.appendChild(rkLogo(domain, movement.banque, 'mini'));
  account.appendChild(
    document.createTextNode([movement.banque, movement.compte].filter(Boolean).join(' · '))
  );
  return account;
}
function bankTxBudgetOperation(ctx, movement) {
  const own = ctx.months
    .flatMap((period) => period.ops)
    .find((operation) => operation.id === movement.id);
  if (own) return own;
  const { nom: category, poste: fixedItem } = movement.enveloppe;
  return {
    id: movement.id,
    nom: movement.nom,
    lib: movement.libelle,
    m: movement.montant,
    cat: category,
    sens: 's',
    fixe: !!fixedItem,
  };
}
function bankTxApplyCategory(movement, category) {
  const unlimited = !category.seule && !category.hors && category.budget_mois == null;
  movement.enveloppe = {
    nom: category.nom,
    couleur: category.couleur,
    sans_limite: unlimited,
    poste: category.seule ? category.nom : null,
  };
  if (!category.hors) delete movement.a_ranger;
  else if (!movement.a_ranger) movement.a_ranger = movement.categorie ? 'enveloppe' : 'categorie';
}
function bankTxCategoryRow(movement, redraw) {
  const ctx = budgetPageContext;
  if (!ctx || !ctx.direct || !movement.id || !movement.enveloppe || movement.montant >= 0)
    return null;
  const operation = bankTxBudgetOperation(ctx, movement);
  const reopen = () => {
    openBankTxModal(movement, redraw);
  };
  const back = () => {
    const picked = budgetCategoryChoices(ctx.block).find(({ nom }) => nom === operation.cat);
    if (picked) bankTxApplyCategory(movement, picked);
    redraw();
    reopen();
  };
  const origin = { name: movement.nom, ops: [], period: null, back, reopen };
  return { ...budgetCategoryRow(ctx, operation, origin), label: 'Budget' };
}
function bankTxBudgetText(movement, outside) {
  const envelope = movement.enveloppe;
  if (outside)
    return 'Hors budget : rangée dans aucune enveloppe, elle compte en dépassement de la semaine';
  if (!envelope) return 'Pas compté : ' + (movement.hors_suivi || 'hors du suivi');
  return envelope.poste
    ? 'Charge fixe : ' + envelope.poste
    : 'Enveloppe ' + envelope.nom + (envelope.sans_limite ? ', sans limite' : '');
}
function bankTxAppendSheetRows(sheet, movement, budgetRow) {
  rkSheetRows(sheet, [
    {
      label: 'Montant',
      value:
        bankTxSignedAmount(movement.montant || 0) +
        (movement.en_attente
          ? ', en attente : le paiement n’est pas encore passé, son montant peut changer'
          : ''),
    },
    { label: 'Jour', value: movement.date ? rkShortDate(movement.date, 'date+rel') : '' },
    { label: 'Compte', value: bankTxBuildAccount(movement) },
    { label: 'Libellé de la banque', value: movement.libelle },
    {
      label: 'Catégorie' + bankTxServiceText(' '),
      value: movement.a_ranger === 'categorie' ? 'Aucune (« à catégoriser »)' : movement.categorie,
    },
    budgetRow,
    {
      label: 'Chaque mois',
      value: movement.mensuel
        ? (movement.mensuel.depuis
            ? 'Depuis le ' + rkShortDate(movement.mensuel.depuis) + ', '
            : '') +
          movement.mensuel.fois +
          ' fois de suite, au même montant'
        : '',
    },
  ]);
}
function bankTxFileSentence(movement) {
  const app = bankTxServiceText('dans l’app ');
  if (!app)
    return (
      'Ouvre-la depuis « Ton budget » et choisis sa catégorie, pour elle seule ou pour toutes les ' +
      'dépenses de cette enseigne.'
    );
  return movement.a_ranger === 'categorie'
    ? 'Donne-lui une catégorie ' +
        app +
        ' : les prochaines dépenses de cette enseigne ' +
        'la garderont et seront rangées dans l’enveloppe qui suit cette catégorie. ' +
        'Celle-ci reste comptée hors budget, sauf si un mot de son libellé est ajouté à une ' +
        'enveloppe (à demander à l’agent cloud).'
    : 'Ajouter « ' +
        movement.categorie +
        ' » à une enveloppe du Budget (à demander à l’agent cloud), ' +
        'ou lui donner une autre catégorie ' +
        app +
        ' pour les prochaines.';
}
function bankTxTodo(movement, outside) {
  const todo = [];
  if (outside) todo.push(bankTxFileSentence(movement));
  if (movement.mensuel)
    todo.push(
      'Un abonnement, sans doute : s’il n’est pas voulu, il se résilie sur le site de ' +
        movement.nom +
        '.'
    );
  return todo;
}
function openBankTxModal(movement, redraw) {
  const mailUrl = !PUBLIE ? safeUrl(movement.lien) : null;
  rkOpenSheetModal({
    title: movement.nom,
    subtitle: 'Mouvement signalé par ' + (bankTxServiceText('') || 'ta banque'),
    footer: mailUrl
      ? rkButton('Voir le mail' + bankTxServiceText(' de '), {
          href: mailUrl,
          target: '_blank',
        })
      : null,
    fill: (sheet) => {
      const envelope = movement.enveloppe;
      const categoryRow = bankTxCategoryRow(movement, redraw);
      const offBudget = !!(envelope && envelope.nom === 'Hors budget');
      const outside = offBudget && !categoryRow;
      const budgetRow = categoryRow || {
        label: 'Budget',
        value: bankTxBudgetText(movement, offBudget),
      };
      bankTxAppendSheetRows(sheet, movement, budgetRow);
      const todo = bankTxTodo(movement, outside);
      if (todo.length) {
        sheet.appendChild(el('h3', null, 'À faire'));
        todo.forEach((sentence) => {
          sheet.appendChild(el('p', null, sentence));
        });
      }
    },
  });
}
function bankTxBuildTrailing(movement, outside) {
  const envelope = movement.enveloppe;
  const trailing = el('span', 'ag-lh');
  trailing.appendChild(el('b', null, bankTxSignedAmount(movement.montant || 0)));
  if (outside) {
    trailing.appendChild(rkStatusBadge('Hors budget', 'ambre'));
    return trailing;
  }
  const badge = el('small', 'mvb-env');
  if (envelope) {
    const dot = el('i');
    dot.style.background = 'var(--' + envelope.couleur + ')';
    badge.appendChild(dot);
    badge.appendChild(document.createTextNode(String(envelope.nom).split(' et ')[0]));
    badge.title = envelope.poste
      ? 'Charge fixe du Budget : ' + envelope.poste
      : envelope.sans_limite
        ? envelope.nom + ', enveloppe sans limite'
        : 'Enveloppe ' + envelope.nom;
  } else {
    badge.appendChild(document.createTextNode('pas dans le Budget'));
    if (movement.hors_suivi)
      badge.title = movement.hors_suivi.charAt(0).toUpperCase() + movement.hors_suivi.slice(1);
  }
  trailing.appendChild(badge);
  return trailing;
}
function bankTxFillTitle(row, movement) {
  const title = row.querySelector('.rk-li-tx>b');
  title.textContent = '';
  title.appendChild(el('span', 'mvb-nom', movement.nom));
  if (movement.en_attente) title.appendChild(rkStatusBadge('En attente', 'bleu'));
  if (movement.mensuel) {
    const monthly = rkStatusBadge('Chaque mois');
    monthly.title =
      'Revient chaque mois' +
      (movement.mensuel.depuis ? ' depuis le ' + rkShortDate(movement.mensuel.depuis) : '') +
      ', ' +
      movement.mensuel.fois +
      ' fois de suite au même montant';
    title.appendChild(monthly);
  }
}
function bankTxBuildSubline(movement, parts, severalAccounts) {
  const subline = el('small', 'mvb-sous');
  if (severalAccounts) {
    const domain = rkResolveBrand(movement.banque);
    if (domain) {
      const logo = rkLogo(domain, movement.banque, 'mini');
      logo.classList.add('mvb-lg');
      logo.title = [movement.banque, movement.compte].filter(Boolean).join(' · ');
      subline.appendChild(logo);
    }
    if (!parts.length) parts.push(movement.banque);
  }
  subline.appendChild(el('span', null, parts.join(' · ')));
  return subline;
}
function renderBankTxRow(movement, severalAccounts, redraw) {
  const envelope = movement.enveloppe;
  const outside = !!(envelope && envelope.nom === 'Hors budget');
  const category = movement.categorie || '';
  const parts = [];
  const trailing = bankTxBuildTrailing(movement, outside);
  if (outside) parts.push(bankTxClassify(movement));
  else if (category && movement.nom.indexOf(category) !== 0) parts.push(category);
  const row = rkListRow({
    picture: bankTxIcon(movement),
    title: movement.nom,
    trailing,
    subject: envelope && envelope.couleur ? envelope.nom : undefined,
    tint: envelope && envelope.couleur ? envelope.couleur : undefined,
    onOpen: () => {
      openBankTxModal(movement, redraw);
    },
  });
  rkApplyBrandBadge(row.querySelector('.rk-li-pic'), movement.libelle, {
    domain:
      rkResolveBrand(movement.libelle) || rkResolveMerchant(movement.libelle) || movement.domaine,
  });
  bankTxFillTitle(row, movement);
  if (severalAccounts || parts.length)
    row
      .querySelector('.rk-li-tx')
      .appendChild(bankTxBuildSubline(movement, parts, severalAccounts));
  row.title =
    movement.libelle +
    (severalAccounts ? ' · ' + [movement.banque, movement.compte].filter(Boolean).join(' ') : '');
  return row;
}
function bankTxSum(movements) {
  return movements.reduce((total, movement) => total + Math.abs(movement.montant || 0), 0);
}
function bankTxCount(count, one, many) {
  return count + ' ' + (count > 1 ? many : one);
}
function bankTxAddMovement(groups, movement) {
  const { accounts, byAccount, bankCounts, days, order } = groups;
  const accountKey = (movement.banque || '') + '|' + (movement.compte || '');
  const dayKey = movement.date || '';
  if (!byAccount[accountKey]) {
    byAccount[accountKey] = {
      bankName: movement.banque || movement.compte || 'Compte',
      accountName: movement.compte,
      outgoing: 0,
    };
    accounts.push(byAccount[accountKey]);
    bankCounts[byAccount[accountKey].bankName] =
      (bankCounts[byAccount[accountKey].bankName] || 0) + 1;
  }
  if (movement.montant < 0 && !movement.hors_suivi)
    byAccount[accountKey].outgoing -= movement.montant;
  if (!(dayKey in days)) {
    days[dayKey] = [];
    order.push(dayKey);
  }
  days[dayKey].push(movement);
}
function bankTxGroup(movements) {
  const groups = { accounts: [], byAccount: {}, bankCounts: {}, days: {}, order: [] };
  movements.forEach((movement) => {
    bankTxAddMovement(groups, movement);
  });
  const { accounts, bankCounts, days, order } = groups;
  order.sort().reverse();
  return { accounts, bankCounts, days, order };
}
function bankTxSummary(kinds, order) {
  const { spend, other, credit } = kinds;
  const parts = [
    spend.length ? bankTxCount(spend.length, 'dépense', 'dépenses') : null,
    other.length
      ? spend.length
        ? bankTxCount(other.length, 'autre débit', 'autres débits')
        : bankTxCount(other.length, 'débit', 'débits')
      : null,
    credit.length
      ? bankTxCount(credit.length, 'rentrée', 'rentrées') +
        (spend.length || other.length ? ' de ' + bankTxFormatEuros(bankTxSum(credit)) : '')
      : null,
  ].filter(Boolean);
  return rkFormatNbsp(
    (parts.length > 1
      ? parts.slice(0, -1).join(', ') + ' et ' + parts[parts.length - 1]
      : parts.join('')) +
      (order.length > 1
        ? ' en ' + order.length + ' jours'
        : order[0]
          ? ' le ' + rkShortDate(order[0], 'date+rel')
          : '')
  );
}
function bankTxBuildHeader(data) {
  const { kinds, grouped, movements } = data;
  const { spend, other, credit } = kinds;
  const { accounts, bankCounts, order } = grouped;
  const severalAccounts = accounts.length > 1;
  const outsideCount = movements.filter(
    (movement) => movement.enveloppe && movement.enveloppe.nom === 'Hors budget'
  ).length;
  const header = el('div', 'mvb-tete');
  const lead = el('div', 'rk-lc-tete');
  const accountChips = el('div', 'rk-lc-items mvb-cptes');
  lead.appendChild(
    el(
      'b',
      null,
      spend.length
        ? bankTxFormatEuros(bankTxSum(spend))
        : other.length
          ? bankTxFormatEuros(bankTxSum(other))
          : bankTxSignedAmount(bankTxSum(credit))
    )
  );
  lead.appendChild(el('span', null, bankTxSummary(kinds, order)));
  accounts.forEach((account) => {
    const chip = el('span', 'rk-lc-item');
    const domain = rkResolveBrand(account.bankName);
    if (domain) chip.appendChild(rkLogo(domain, account.bankName, 'mini'));
    chip.appendChild(
      document.createTextNode(
        bankCounts[account.bankName] > 1 && account.accountName
          ? account.bankName + ' · ' + account.accountName
          : account.bankName
      )
    );
    if (severalAccounts && account.outgoing)
      chip.appendChild(el('b', null, bankTxFormatEuros(account.outgoing)));
    chip.title = [account.bankName, account.accountName].filter(Boolean).join(' · ');
    accountChips.appendChild(chip);
  });
  header.appendChild(lead);
  if (outsideCount) header.appendChild(rkStatusBadge(outsideCount + ' hors budget', 'ambre'));
  header.appendChild(accountChips);
  return header;
}
function renderBankTransactionsBlock(block) {
  const card = el('div', 'carte mvb');
  bankTxFillCard(card, block);
  return card;
}
function bankTxFillCard(card, block) {
  const redraw = () => {
    bankTxFillCard(card, block);
  };
  card.replaceChildren();
  const movements = block.mouvements || [];
  const kinds = {
    spend: movements.filter((movement) => movement.montant < 0 && !movement.hors_suivi),
    other: movements.filter((movement) => movement.montant < 0 && movement.hors_suivi),
    credit: movements.filter((movement) => movement.montant > 0),
  };
  const grouped = bankTxGroup(movements);
  const severalAccounts = grouped.accounts.length > 1;
  card.appendChild(bankTxBuildHeader({ kinds, grouped, movements }));
  grouped.order.forEach((dayKey) => {
    const list = el('ul', 'rk-liste');
    if (grouped.order.length > 1) {
      const dayTitle = el('div', 'rk-col-t mvb-jt');
      dayTitle.appendChild(el('b', null, dayKey ? rkDayTitle(dayKey) : 'Sans date'));
      card.appendChild(dayTitle);
    }
    grouped.days[dayKey].forEach((movement) => {
      list.appendChild(renderBankTxRow(movement, severalAccounts, redraw));
    });
    card.appendChild(list);
  });
}
function renderTableSection(row, brand, columnCount) {
  const [label, value] = row;
  const tr = el('tr', 'rk-t-partie');
  const cell = el('td');
  const head = el('div', 'rk-t-tete');
  const text = el('div', 'rk-lc-tete');
  const domain = rkResolveBrand(brand);
  cell.colSpan = columnCount;
  if (domain) head.appendChild(rkLogo(domain, brand));
  text.appendChild(el('b', null, value));
  text.appendChild(el('span', null, label));
  head.appendChild(text);
  cell.appendChild(head);
  tr.appendChild(cell);
  return tr;
}
const TABLE_PILL_MAX_LENGTH = 18;
const TABLE_PILL_MIN_ROWS = 4;
const TABLE_PILL_MAX_DISTINCT = 6;
const TABLE_PILL_MIN_REPEATS = 2;
function tablePillColumns(block, body) {
  return block.colonnes.map((col, i) => {
    if (col.num || i === 0 || body.length < TABLE_PILL_MIN_ROWS) return false;
    const seen = {};
    let filled = 0;
    body.forEach((row) => {
      const value = row[i];
      if (value != null && value !== '' && String(value).length <= TABLE_PILL_MAX_LENGTH) {
        seen[value] = 1;
        filled++;
      }
    });
    const distinct = Object.keys(seen).length;
    return (
      filled === body.length &&
      distinct > 1 &&
      distinct <= TABLE_PILL_MAX_DISTINCT &&
      distinct * TABLE_PILL_MIN_REPEATS <= body.length &&
      !body.every((row) => /^(le\s+)?\d/i.test(String(row[i])))
    );
  });
}
function tableBuildHead(block, table) {
  const row = el('tr');
  block.colonnes.forEach((col) => {
    row.appendChild(el('th', col.num ? 'n' : null, col.libelle));
  });
  if (block.bascules) {
    row.appendChild(el('th', 'bascule-th', 'Dans le total'));
    table.classList.add('t-bascules');
  }
  if (block.reports) {
    row.appendChild(el('th', null, 'Mois'));
    table.classList.add('t-reports');
  }
  if (
    !block.bascules &&
    !block.reports &&
    !block.titres &&
    block.colonnes.length === 3 &&
    !block.colonnes[0].num &&
    block.colonnes[1].num &&
    !block.colonnes[2].num
  ) {
    table.classList.add('t-detail');
  }
  const head = el('thead');
  head.appendChild(row);
  return head;
}
function tableBuildCell(table, spot) {
  const { block, pill } = table;
  const { row, rowIndex, col, colIndex, total } = spot;
  const text = row[colIndex] == null ? '' : String(row[colIndex]);
  const cell = el('td', col.num ? 'n' : colIndex === 0 ? 'p' : 's');
  if (pill[colIndex] && text && !total) {
    const color = block.couleurs && block.couleurs[text];
    const point = el('span', 'pastille-t' + (color ? ' c' : ''), text);
    if (color) point.style.setProperty('--c', 'var(--' + color + ')');
    cell.appendChild(point);
    return cell;
  }
  if (block.reports && !col.num) cell.appendChild(el('span', 't-tx', text));
  else cell.textContent = text;
  if (col.num && !total && /^[+\-\u2212]\s*\d/.test(text.trim())) {
    cell.classList.add(text.trim().startsWith('+') ? 't-pos' : 't-neg');
  }
  if (colIndex === 0 && !total && text && typeof rkResolveBrand === 'function') {
    const brand = block.marques && block.marques[rowIndex];
    const domain =
      rkResolveBrand(brand) ||
      rkResolveBrand(text) ||
      (block.enseignes
        ? rkResolveMerchant(text) || (block.domaines && block.domaines[rowIndex])
        : null);
    if (domain) {
      cell.insertBefore(rkLogo(domain, brand || text, 'mini'), cell.firstChild);
      cell.classList.add('avec-logo');
    }
  }
  return cell;
}
function tableAlignLogoColumn(tbody) {
  const rows = [...tbody.querySelectorAll('tr:not(.total):not(.rk-t-partie)')];
  const cells = rows.map((row) => row.querySelector('td:first-child'));
  if (!cells.some((cell) => cell && cell.classList.contains('avec-logo'))) return;
  cells.forEach((cell) => {
    if (!cell || cell.classList.contains('avec-logo')) return;
    const space = el('span', 'rk-marque mini rk-marque-initiale');
    space.textContent = (cell.textContent.trim().charAt(0) || '·').toUpperCase();
    space.setAttribute('aria-hidden', 'true');
    cell.insertBefore(space, cell.firstChild);
    cell.classList.add('avec-logo');
  });
}
function tableRenderCountedIn(cell, report, operation) {
  const month = operation ? budgetOperationMonths(operation).current : report.mois;
  const choice = report.options.filter((option) => option[0] === month)[0];
  const label = choice ? choice[1] : month;
  cell.textContent = '';
  if (operation && operation.cache) cell.appendChild(rkStatusBadge('Masquée'));
  else if (month !== report.options[0][0]) cell.appendChild(rkStatusBadge(label));
  else cell.textContent = label;
}
function tableBindRecentExpense(row, report, operation) {
  const envelopeCell = row.children[1];
  const countCell = row.lastElementChild;
  tableRenderCountedIn(countCell, report, operation);
  if (!operation || !budgetPageContext || !budgetPageContext.direct) return;
  const chevron = () => countCell.appendChild(createIcon('chevron', 'bk-chev'));
  chevron();
  rkMakeFocusableAction(row, () => {
    openRecentExpenseSheet(operation, (updated) => {
      (envelopeCell.querySelector('.pastille-t, .t-tx') || envelopeCell).textContent = updated.cat;
      row.classList.toggle('bk-op-cache', !!updated.cache);
      tableRenderCountedIn(countCell, report, updated);
      chevron();
    });
  });
}
function tableRecountTotal(block, totalCell) {
  if (!totalCell) return;
  let sum = 0;
  block.bascules.forEach((toggle) => {
    if (toggle.compte && toggle.ce_mois) sum += toggle.montant;
  });
  totalCell.textContent = formatEuros(Math.round(sum));
}
const TABLE_TOTAL_ROW_PATTERN = /^(?:total\b|.*\btotal$)/i;
function tableBuildBodyRow(shared, row, rowIndex) {
  const { block, totals, recount } = shared;
  const total = TABLE_TOTAL_ROW_PATTERN.test(String(row[0] || '').trim());
  const tr = el('tr', total ? 'total' : null);
  block.colonnes.forEach((col, colIndex) => {
    const cell = tableBuildCell(shared, { row, rowIndex, col, colIndex, total });
    tr.appendChild(cell);
    if (total && col.num) totals.cell = cell;
  });
  if (block.bascules) {
    const toggleCell = el('td', 'bascule-td');
    const toggle = !total && block.bascules[rowIndex];
    if (toggle) toggleCell.appendChild(createBudgetToggle(toggle, tr, recount));
    tr.appendChild(toggleCell);
  }
  if (block.reports) {
    tr.appendChild(el('td', 'compte-en'));
    if (block.reports[rowIndex])
      tableBindRecentExpense(tr, block.reports[rowIndex], block.ops && block.ops[rowIndex]);
  }
  return tr;
}
function buildTableCard(block) {
  const card = el('div', 'carte defile' + (block.fixe ? ' t-fixe' : ''));
  const table = el('table', 't');
  const head = tableBuildHead(block, table);
  if (!block.titres) table.appendChild(head);
  const tbody = el('tbody');
  const totals = { cell: null };
  const recount = () => {
    tableRecountTotal(block, totals.cell);
  };
  const body = block.lignes.filter(
    (row) => !TABLE_TOTAL_ROW_PATTERN.test(String(row[0] || '').trim())
  );
  const pill = tablePillColumns(block, body);
  const shared = { block, pill, totals, recount };
  block.lignes.forEach((row, rowIndex) => {
    if (block.titres && block.titres.indexOf(rowIndex) >= 0) {
      tbody.appendChild(
        renderTableSection(row, block.marques && block.marques[rowIndex], block.colonnes.length)
      );
      return;
    }
    tbody.appendChild(tableBuildBodyRow(shared, row, rowIndex));
  });
  tableAlignLogoColumn(tbody);
  table.appendChild(tbody);
  card.appendChild(table);
  return card;
}
const TABLE_ROWS_MAX = 14;
const TABLE_ROWS_SHOWN = 7;
function renderTableBlock(block) {
  if (block.soins) return renderBudgetRefundsList(block);
  const card = buildTableCard(block);
  const rows = [...card.querySelectorAll('tbody tr:not(.total):not(.rk-t-partie)')];
  const isWhole = block.bascules || block.reports || block.titres;
  if (isWhole || rows.length <= TABLE_ROWS_MAX) return card;
  rows.slice(TABLE_ROWS_SHOWN).forEach((row) => row.remove());
  card.appendChild(
    rkMoreList({
      label: 'Tout voir',
      value: String(rows.length),
      title: block.titre || 'Le détail',
      className: 'bk-fiche',
      fill: (area) => area.appendChild(buildTableCard(block)),
    })
  );
  return card;
}
function rkRenderLinksList(block) {
  const list = el('ul', 'rk-liste rk-jl');
  const sameSource =
    block.items.length > 1 && block.items.every((item) => item.source === block.items[0].source);
  block.items.forEach((item) => {
    list.appendChild(linksBuildListRow(item, sameSource));
  });
  return list;
}
function linksBuildListRow(item, sameSource) {
  const link = safeUrl(item.lien);
  let trailing = null;
  if (item.source && !sameSource) {
    trailing = el('span', 'ag-lh');
    trailing.appendChild(el('small', null, item.source + (link ? ' ↗' : '')));
  }
  const row = rkListRow({
    picture: 'fichier',
    title: item.titre,
    subtitle: [sameSource ? item.source : '', item.resume || ''].filter(Boolean).join(' · '),
    trailing,
    onOpen: link
      ? (event) => {
          if (event) event.stopPropagation();
          if (item.lien_relatif && /^https?:$/.test(location.protocol))
            window.open(item.lien_relatif, '_self');
          else window.open(link, '_blank', 'noopener');
        }
      : null,
  });
  const iconBox = row.querySelector('.rk-li-pic');
  if (/spreadsheets/.test(item.lien || '')) {
    const image = rkImg('sheets.google.com');
    image.onerror = () => {
      image.remove();
      iconBox.appendChild(createIcon('fichier'));
    };
    iconBox.textContent = '';
    iconBox.classList.add('rk-a-logo');
    iconBox.appendChild(image);
  } else if (item.source) rkApplyBrandBadge(iconBox, item.source);
  return row;
}
const OFFERS_REMOTE_PATTERN = /télétravail/i;
function offersApplyLogo(row, offer, name) {
  const picture = row.querySelector('.rk-li-pic');
  const before = [].slice.call(picture.childNodes);
  const logo = el('img');
  logo.alt = '';
  logo.loading = 'lazy';
  logo.decoding = 'async';
  logo.onerror = () => {
    picture.classList.remove('rk-a-logo');
    picture.textContent = '';
    before.forEach((node) => {
      picture.appendChild(node);
    });
  };
  logo.src = offer.logo;
  picture.textContent = '';
  picture.classList.add('rk-a-logo');
  picture.appendChild(logo);
  picture.title = name;
}
function offersBuildRow(offer, allRemote) {
  const bullets = offer.puces || [];
  const rate = bullets.filter((bullet) => /TJM|€/.test(bullet))[0] || '';
  const detail = bullets
    .filter(
      (bullet) =>
        bullet !== rate &&
        !/non précisé/i.test(bullet) &&
        !(allRemote && OFFERS_REMOTE_PATTERN.test(bullet))
    )
    .map((bullet) => bullet.replace(/^1 ans$/, '1 an'));
  const link = safeUrl(offer.lien);
  const trailing = el('span', 'ag-lh');
  const itemName = offer.resume || offer.titre;
  trailing.appendChild(
    /non précisé/i.test(rate) || !rate ? el('small', null, 'TJM non précisé') : el('b', null, rate)
  );
  if (offer.date) trailing.appendChild(el('small', null, offer.date));
  const brand = rkResolveBrand(itemName);
  const row = rkListRow({
    picture: 'freelance',
    title: offer.titre,
    subtitle: [itemName].concat(detail).join(' · '),
    trailing,
    onOpen: link
      ? () => {
          window.open(link, '_blank', 'noopener');
        }
      : null,
  });
  if (safeUrl(offer.logo)) offersApplyLogo(row, offer, itemName);
  else if (brand) rkApplyBrandBadge(row.querySelector('.rk-li-pic'), itemName);
  return row;
}
function renderOffersBlock(block) {
  const card = el('div', 'carte rk-of');
  const allRemote =
    block.items.length &&
    block.items.every((offer) =>
      (offer.puces || []).some((bullet) => OFFERS_REMOTE_PATTERN.test(bullet))
    );
  const list = el('ul', 'rk-liste rk-jl deux');
  if (!block.items.length) {
    card.appendChild(rkEmptyState(block.vide || 'Rien à signaler.'));
    return card;
  }
  block.items.forEach((offer) => {
    list.appendChild(offersBuildRow(offer, allRemote));
  });
  card.appendChild(list);
  return card;
}
const BET_TONES = {
  favorable: 'vert',
};
const BET_PERCENT = 100;
const BET_DAY_KEY_LENGTH = 10;
function betFormatNumber(value) {
  return value == null ? '—' : Number(value).toFixed(2).replace('.', ',');
}
function betFormatPercent(ratio) {
  const percent = Math.round(ratio * BET_PERCENT);
  return (percent > 0 ? '+' : percent < 0 ? '−' : '') + Math.abs(percent) + '\u00a0%';
}
function betRenderCrest(itemName, url) {
  const crest = el('span', 'pr-ecu');
  const club = url ? null : rkResolveClub(itemName);
  crest.title = itemName || '';
  function neutral() {
    crest.textContent = '';
    crest.classList.add('neutre');
    crest.appendChild(createIcon('rk-bouclier'));
  }
  if (url || club) {
    const image = url ? el('img') : rkImg(club);
    if (url) {
      image.alt = '';
      image.loading = 'lazy';
      image.decoding = 'async';
      image.referrerPolicy = 'no-referrer';
      image.src = url;
    }
    image.onerror = neutral;
    crest.appendChild(image);
  } else neutral();
  return crest;
}
function betEdgeText(edge) {
  if (edge == null) return '';
  const percent = Math.round(Math.abs(edge) * BET_PERCENT);
  if (!percent) return 'au niveau de la cote juste';
  return percent + '\u00a0% de ' + (edge > 0 ? 'plus' : 'moins') + ' que la cote juste';
}
function betHeadline(bet) {
  const point = String(bet.pari || bet.titre || '');
  const operator = bet.operateur ? ' chez ' + bet.operateur : '';
  return (
    point.charAt(0).toUpperCase() +
    point.slice(1) +
    (bet.cote ? ', à\u00a0' + betFormatNumber(bet.cote) + operator : '')
  );
}
function betSheetRows(bet) {
  const others = (bet.autres || []).map(
    ([operator, odds]) => operator + ' ' + betFormatNumber(odds)
  );
  const confidence = String(bet.confiance || '');
  const check = String(bet.a_verifier || '').replace(/^À vérifier\s*:\s*/, '');
  return [
    { label: 'Cote juste', value: bet.cote_juste ? betFormatNumber(bet.cote_juste) : '' },
    {
      label: 'Chances estimées',
      value: bet.p == null ? '' : Math.round(bet.p * BET_PERCENT) + '\u00a0%',
    },
    { label: 'Confiance', value: confidence.charAt(0).toUpperCase() + confidence.slice(1) },
    { label: 'Ailleurs', value: others.join(', ') },
    {
      label: 'À vérifier',
      value: check.charAt(0).toUpperCase() + check.slice(1).replace(/\.$/, ''),
    },
  ];
}
function betAppendAnalysis(sheet, analysis) {
  String(analysis || '')
    .split(/\n\s*\n/)
    .forEach((paragraph) => {
      paragraph = paragraph.trim();
      if (!paragraph) return;
      const heading = paragraph.match(/^\*\*([^*]+?)\.?\*\*\s*([\s\S]*)$/);
      if (heading) {
        sheet.appendChild(el('h3', null, heading[1]));
        paragraph = heading[2];
      }
      const element = el('p');
      paragraph.split(/\*\*/).forEach((segment, i) => {
        if (segment)
          element.appendChild(
            i % 2 ? el('strong', null, segment) : document.createTextNode(segment)
          );
      });
      sheet.appendChild(element);
    });
}
function betTeams(bet) {
  if (bet.equipes && bet.equipes[0]) return { home: bet.equipes[0], away: bet.equipes[1] };
  return (
    tvExtractTeams((bet.titre || '').split(/\s*:\s*/)[0]) || { home: bet.titre || '', away: '' }
  );
}
function betFindProgramme(team) {
  const programmes = window.BRIEF_COURANT ? indexTvMatches(window.BRIEF_COURANT) : [];
  return programmes.filter((entry) => tvIsSameMatch(entry.teamPair, team))[0] || null;
}
function betBuildSheetFooter(options, dismiss) {
  const { bet, team } = options;
  const hasDetail = !!(bet.analyse || (bet.calcul && bet.calcul.length));
  const programme = betFindProgramme(team);
  const link = safeUrl(bet.lien);
  if (!programme && !link && !hasDetail) return null;
  const actions = document.createDocumentFragment();
  if (hasDetail)
    actions.appendChild(
      rkButton('Le calcul et l’analyse', {
        onClick: () => {
          dismiss();
          openBetDetailModal(options);
        },
      })
    );
  if (programme)
    actions.appendChild(
      rkButton(['Programme TV', programme.item.chaine].filter(Boolean).join(' · '), {
        onClick: () => {
          dismiss();
          navigateToItem(programme.id, isFullTvGuide);
        },
      })
    );
  if (link) {
    const operator = /winamax/i.test(link) ? 'Winamax' : 'Betclic';
    actions.appendChild(
      rkButton('Les cotes du match chez ' + operator, {
        href: link,
        target: '_blank',
      })
    );
  }
  return actions;
}
function openBetModal(options) {
  const { bet, team, when } = options;
  const { home, away } = team;
  const logos = bet.logos || [];
  const channel = betFindProgramme(team)?.item?.chaine || bet.chaine;
  const crests = el('span', 'tv-vis pr-f-duo');
  crests.setAttribute('aria-hidden', 'true');
  crests.appendChild(sportEventCrest({ name: home, logo: logos[0] }));
  if (away) crests.appendChild(sportEventCrest({ name: away, logo: logos[1] }));
  rkOpenSheetModal({
    title: [home, away].filter(Boolean).join(' – '),
    subtitle: [when, channel].filter(Boolean).join(' · '),
    picture: crests,
    footer: (dismiss) => betBuildSheetFooter(options, dismiss),
    fill: (sheet) => {
      betFillSheet(sheet, bet);
    },
  });
}
function openBetDetailModal(options) {
  const { bet } = options;
  rkOpenSheetModal({
    title: 'Le calcul et l’analyse',
    subtitle: betHeadline(bet),
    footer: (dismiss) =>
      rkButton('Revenir au pari', {
        primary: true,
        onClick: () => {
          dismiss();
          openBetModal(options);
        },
      }),
    fill: (sheet) => {
      const lines = bet.calcul || [];
      const rows = lines.map((entry) => {
        const [label, ...rest] = String(entry).split(/\s:\s|\s*:\s/);
        return { label, value: rest.join(' : ') };
      });
      sheet.classList.add('pr-f');
      rkSheetRows(sheet, rows, { list: true });
      betAppendAnalysis(sheet, bet.analyse);
      if (bet.source) sheet.appendChild(el('p', 'pr-f-src', rkFormatNbsp(bet.source)));
    },
  });
}
function betFillSheet(sheet, bet) {
  const verdict = [bet.etiquette || 'Sans référence', betEdgeText(bet.ecart)];
  sheet.classList.add('pr-f');
  sheet.appendChild(el('p', 'pr-f-pari', betHeadline(bet)));
  sheet.appendChild(
    rkStatusBadge(verdict.filter(Boolean).join(', '), BET_TONES[bet.verdict] || null)
  );
  if (bet.resume) sheet.appendChild(el('p', 'pr-f-resume', bet.resume));
  rkSheetRows(sheet, betSheetRows(bet), { list: true });
}
const BET_ISO_DATE_LENGTH = 10;
function renderBetRow(options) {
  const { bet, index, oneDay } = options;
  const team = betTeams(bet);
  const logos = bet.logos || [];
  const point = String(bet.pari || bet.titre || '');
  const programme = betFindProgramme(team);
  const channelName = (programme && programme.item && programme.item.chaine) || bet.chaine || '';
  const competition = (programme && programme.item && programme.item.sous_titre) || '';
  const detail = [
    competition,
    competition ? point : point.charAt(0).toUpperCase() + point.slice(1),
    bet.debut && !oneDay ? rkShortDate(bet.debut.slice(0, BET_ISO_DATE_LENGTH)) : '',
    bet.cote
      ? 'cote ' + betFormatNumber(bet.cote) + (bet.operateur ? ' chez ' + bet.operateur : '')
      : '',
    bet.ecart != null ? 'écart ' + betFormatPercent(bet.ecart) : '',
  ]
    .filter(Boolean)
    .join(' · ');
  const row = sportEventRow({
    sides: team.away
      ? [
          { name: team.home, logo: logos[0] },
          { name: team.away, logo: logos[1] },
        ]
      : null,
    picture: team.away ? null : betRenderCrest(team.home, logos[0]),
    home: team.away ? team.home : '',
    away: team.away || '',
    title: team.home,
    subtitle: rkFormatNbsp(detail),
    chips: [
      rkStatusBadge(bet.etiquette || 'Sans référence', BET_TONES[bet.verdict] || null),
      channelName ? tvRenderChannel(channelName) : null,
    ],
    right: bet.debut ? rkShortDate(bet.debut, 'heure') : '',
    onOpen: () => {
      openBetModal({ bet, team, when: bet.debut ? rkShortDate(bet.debut) : '' });
    },
    className: 'pr-ev',
  });
  row.id = bet._id || 'pari-' + index;
  if (bet.verdict) row.dataset.verdict = bet.verdict;
  return row;
}
function renderBetsBlock(block) {
  const card = el('div', 'carte pr');
  const bets = block.items || [];
  const verdict = block.tete || {};
  if (!bets.length) {
    card.appendChild(rkEmptyState(block.vide || 'Aucun match à proposer.'));
    return card;
  }
  const header = el('div', 'pr-tete');
  const picture = el('i', 'pr-pic');
  const lead = el('div', 'rk-lc-tete');
  picture.appendChild(createIcon('rk-pieces'));
  if (verdict.ton) header.dataset.ton = verdict.ton;
  const headline = el('b', null, verdict.titre || 'Paris du soir');
  if (verdict.ton) headline.insertBefore(el('i', 'rk-lc-etat'), headline.firstChild);
  lead.appendChild(headline);
  if (verdict.sous) lead.appendChild(el('span', null, rkFormatNbsp(verdict.sous)));
  header.appendChild(picture);
  header.appendChild(lead);
  card.appendChild(header);
  const days = {};
  bets.forEach((bet) => {
    if (bet.debut) days[String(bet.debut).slice(0, BET_DAY_KEY_LENGTH)] = 1;
  });
  const oneDay = Object.keys(days).length < 2;
  const list = el('ul', 'rk-liste rk-jl pr-liste');
  bets.forEach((bet, index) => {
    list.appendChild(renderBetRow({ bet, index, oneDay }));
  });
  card.appendChild(list);
  return card;
}
function linksBuildAnalysis(item, block, link) {
  const analysis = el('div', 'analyse');
  if (item.calcul && item.calcul.length) {
    const list = el('dl', 'calcul');
    item.calcul.forEach((entry) => {
      const [label, ...rest] = String(entry).split(/\s:\s|\s*:\s/);
      list.appendChild(el('dt', null, label));
      list.appendChild(el('dd', null, rest.join(' : ') || ''));
    });
    analysis.appendChild(list);
  }
  let text = item.analyse || '';
  if (!text) {
    text =
      (item.resume || '') +
      (block.note ? '\n\n' + block.note : '') +
      "\n\nLa routine du matin n'a pas encore écrit l'analyse détaillée pour ce pari : " +
      'elle le fera au prochain passage.';
  }
  text.split(/\n\s*\n/).forEach((paragraph) => {
    if (!paragraph.trim()) return;
    const element = el('p');
    paragraph
      .trim()
      .split(/\*\*/)
      .forEach((segment, i) => {
        if (!segment) return;
        element.appendChild(i % 2 ? el('strong', null, segment) : document.createTextNode(segment));
      });
    analysis.appendChild(element);
  });
  if (link) {
    const source = el('a', 'source');
    source.href = link;
    source.target = '_blank';
    source.rel = 'noopener';
    source.textContent = 'Ouvrir la source (cotes, compos)';
    analysis.appendChild(source);
  }
  return analysis;
}
function linksBindToggle(card, opens) {
  function toggle() {
    const open = !card.classList.contains('ouvert');
    card.classList.toggle('ouvert', open);
    card.setAttribute('aria-expanded', open ? 'true' : 'false');
    opens.firstChild.textContent = open ? 'Replier' : "Voir l'analyse";
  }
  card.addEventListener('click', (event) => {
    if (event.target.closest('a')) return;
    toggle();
  });
  card.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      toggle();
    }
  });
}
function linksBuildCard(item, block) {
  const link = safeUrl(item.lien);
  const collapsible = item.analyse || (item.calcul && item.calcul.length);
  const card = el(
    link && !collapsible ? 'a' : 'div',
    'carte lien' + (item.cat ? ' ' + item.cat : '') + (collapsible ? ' depliable' : '')
  );
  if (link && !collapsible) {
    card.href = link;
    card.target = '_blank';
    card.rel = 'noopener';
  }
  if (item.lien_relatif && /^https?:$/.test(location.protocol) && link) {
    card.href = item.lien_relatif;
    card.target = '_self';
  }
  if (item.etiquette)
    card.appendChild(el('span', 'etiquette ' + (item.cat || 'autre'), item.etiquette));
  card.appendChild(el('b', null, item.titre));
  if (item.trace) {
    const route = renderRouteSvg(item.trace);
    if (route) card.appendChild(route);
  }
  if (item.resume) card.appendChild(el('p', null, item.resume));
  if (item.puces && item.puces.length) {
    const bullets = el('div', 'puces');
    item.puces.forEach((bullet) => {
      bullets.appendChild(el('span', 'puce', bullet));
    });
    card.appendChild(bullets);
  }
  const caption = [item.source, item.date].filter(Boolean).join(' · ');
  if (caption) card.appendChild(el('small', null, caption));
  if (collapsible) {
    card.setAttribute('role', 'button');
    card.tabIndex = 0;
    card.setAttribute('aria-expanded', 'false');
    const opens = el('span', 'ouvre');
    opens.appendChild(document.createTextNode("Voir l'analyse"));
    opens.appendChild(createIcon('chevron'));
    card.appendChild(opens);
    card.appendChild(linksBuildAnalysis(item, block, link));
    linksBindToggle(card, opens);
  }
  return card;
}
function renderLinksBlock(block) {
  if (block.style === 'offres') return renderOffersBlock(block);
  if (block.titre === 'Paris du soir') return renderBetsBlock(block);
  if (
    block.items.length &&
    block.items.every((item) => !item.image && !item.trace && !item.analyse && !item.calcul)
  )
    return rkRenderLinksList(block);
  const wrap = el('div');
  if (!block.items.length) {
    wrap.appendChild(el('div', 'carte vide', block.vide || 'Rien à signaler.'));
    return wrap;
  }
  block.items.forEach((item) => {
    wrap.appendChild(linksBuildCard(item, block));
  });
  return wrap;
}
