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
    ? 'Sans catégorie : à classer' + bankTxServiceText(' dans ')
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
function bankTxAppendSheetRows(sheet, movement, outside) {
  const envelope = movement.enveloppe;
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
    {
      label: 'Budget',
      value: outside
        ? 'Hors budget : rangée dans aucune enveloppe, elle compte en dépassement de la semaine'
        : envelope
          ? envelope.poste
            ? 'Charge fixe : ' + envelope.poste
            : 'Enveloppe ' + envelope.nom + (envelope.sans_limite ? ', sans limite' : '')
          : 'Pas compté : ' + (movement.hors_suivi || 'hors du suivi'),
    },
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
function openBankTxModal(movement) {
  const mailUrl = !PUBLIE ? safeUrl(movement.lien) : null;
  rkOpenSheetModal({
    title: movement.nom,
    subtitle: movement.source || 'Mouvement de ton compte',
    footer: mailUrl
      ? rkButton('Voir le relevé', {
          href: mailUrl,
          target: '_blank',
        })
      : null,
    fill: (sheet) => {
      const envelope = movement.enveloppe;
      const outside = !!(envelope && envelope.nom === 'Hors budget');
      bankTxAppendSheetRows(sheet, movement, outside);
      const todo = movement.a_faire || [];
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
function renderBankTxRow(movement, severalAccounts) {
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
      openBankTxModal(movement);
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
      list.appendChild(renderBankTxRow(movement, severalAccounts));
    });
    card.appendChild(list);
  });
  return card;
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
      '\n\nPas encore d’analyse.';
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
    source.textContent = 'Ouvrir la source';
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
