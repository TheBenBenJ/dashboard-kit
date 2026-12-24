const BUDGET_ZERO_EUR = 0.005;
const BUDGET_TOLERANCE_EUR = 0.5;
const BUDGET_PERCENT = 100;
const BUDGET_PENDING_TEXT = '…';
const BUDGET_SAVE_FAILED_TEXT = 'Pas enregistré, réessaie';
const BUDGET_TOGGLE_FAIL_MS = 2500;
function budgetPostCounted(budgetLine, counted) {
  return fetch('/budget', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      groupe: budgetLine.groupe,
      libelle: budgetLine.libelle,
      compte: counted,
    }),
  }).then((response) => response.json().then((json) => response.ok && json.ok));
}
function createBudgetToggle(budgetLine, row, recount) {
  const toggle = rkMiniSwitch({
    mini: true,
    label: 'Compter ' + budgetLine.libelle + ' dans le total',
  });
  const direct = SYNC_ENABLED;
  function setCounted(counted) {
    budgetLine.compte = counted;
    toggle.classList.toggle('on', counted);
    toggle.setAttribute('aria-checked', counted ? 'true' : 'false');
    row.classList.toggle('hors', !counted);
    toggle.title = !direct
      ? 'Réglable sur ton Dashboard'
      : counted
        ? 'Compté dans le total'
        : 'Hors total';
    recount();
  }
  setCounted(budgetLine.compte);
  if (!direct) {
    toggle.disabled = true;
    return toggle;
  }
  function fail(message) {
    setCounted(!budgetLine.compte);
    toggle.classList.add('rate');
    toggle.title = message;
    setTimeout(() => {
      toggle.classList.remove('rate');
      setCounted(budgetLine.compte);
    }, BUDGET_TOGGLE_FAIL_MS);
  }
  toggle.onclick = () => {
    if (toggle.classList.contains('en-cours')) return;
    const target = !budgetLine.compte;
    toggle.classList.add('en-cours');
    setCounted(target);
    budgetPostCounted(budgetLine, target)
      .then((ok) => {
        toggle.classList.remove('en-cours');
        if (!ok) fail('Échec, rien n’a changé');
      })
      .catch(() => {
        toggle.classList.remove('en-cours');
        fail('Serveur injoignable');
      });
  };
  return toggle;
}
const ENVELOPE_ICONS = [
  { pattern: /aliment/i, icon: 'rk-assiette' },
  { pattern: /sortie|loisir/i, icon: 'sparkles' },
  { pattern: /shopping/i, icon: 'rk-sac' },
  { pattern: /abonnement/i, icon: 'refresh' },
  { pattern: /transport|voyage/i, icon: 'voiture' },
  { pattern: /sant/i, icon: 'sante' },
  { pattern: /hors budget/i, icon: 'euro' },
  { pattern: /divers/i, icon: 'plus' },
  { pattern: /carburant/i, icon: 'rk-carburant' },
  { pattern: /borne|recharge/i, icon: 'rk-eclair' },
];
function envelopeIcon(name) {
  return (ENVELOPE_ICONS.find((rule) => rule.pattern.test(name)) || { icon: 'budget' }).icon;
}
const ENVELOPE_LONG_AMOUNT_CHARS = 5;
const ENVELOPE_VERY_LONG_AMOUNT_CHARS = 8;
const ENVELOPE_LONG_BUDGET_CHARS = 9;
const ENVELOPE_AMOUNT_Y = 62;
const ENVELOPE_BUDGET_Y = 76;
const ENVELOPE_ARC_DELAY_MS = 90;
function envelopeEuros(value) {
  return formatNumber(Math.round(value)) + ' €';
}
function envelopeTotals(lines, periodId) {
  const totals = { spent: 0, budget: 0, overrun: 0 };
  lines.forEach((line) => {
    const spend = line[periodId];
    if (!line.hors && spend.budget == null) return;
    totals.spent += spend.depense;
    totals.budget += spend.budget || 0;
    totals.overrun += Math.max(0, spend.depense - (spend.budget || 0));
  });
  return totals;
}
function fillEnvelopeStatus(status, totals, period) {
  status.appendChild(
    totals.overrun > BUDGET_TOLERANCE_EUR
      ? rkGapText('+' + envelopeEuros(totals.overrun) + ' de trop')
      : rkStatusBadge('Dans le budget', 'vert')
  );
  status.appendChild(
    el(
      'small',
      null,
      (totals.overrun > BUDGET_TOLERANCE_EUR
        ? ''
        : envelopeEuros(totals.budget - totals.spent) + ' de marge · ') +
        (period.jours
          ? 'encore ' + period.jours + (period.jours > 1 ? ' jours' : ' jour')
          : 'dernier jour')
    )
  );
}
function envelopeIsVisible(line, periodId) {
  const spend = line[periodId];
  return (
    spend.depense >= BUDGET_TOLERANCE_EUR ||
    (!line.hors && (spend.budget == null ? false : spend.budget > 0))
  );
}
function buildEnvelopeLegendRow(line, periodId) {
  const spend = line[periodId];
  const budget = spend.budget;
  const uncapped = line.hors || budget == null || budget <= 0;
  const excess = line.hors || budget != null ? Math.max(0, spend.depense - (budget || 0)) : 0;
  const item = el('li');
  const nameCell = el('span', 'env-n');
  const dot = el('i');
  const bar = el('span', 'env-b rk-viz');
  dot.style.background = 'var(--' + (line.couleur || 'rk-bleu') + ')';
  nameCell.appendChild(dot);
  nameCell.appendChild(el('span', 'env-nt', line.nom));
  item.appendChild(nameCell);
  bar.style.setProperty('--c', 'var(--' + (line.couleur || 'rk-bleu') + ')');
  bar.appendChild(el('u', 'env-d')).style.width =
    (uncapped ? 0 : Math.min(1, spend.depense / budget) * BUDGET_PERCENT) + '%';
  if (uncapped) bar.classList.add('vide');
  item.appendChild(bar);
  item.appendChild(el('b', 'env-m', envelopeEuros(spend.depense)));
  item.appendChild(
    el(
      'span',
      'env-e',
      uncapped
        ? budget == null && !line.hors
          ? 'sans limite'
          : 'hors enveloppe'
        : 'sur ' + envelopeEuros(budget)
    )
  );
  const varianceCell = el('span', 'env-z');
  if (excess > BUDGET_TOLERANCE_EUR && !uncapped) {
    varianceCell.appendChild(rkGapText('+' + envelopeEuros(excess)));
    item.title = envelopeEuros(excess) + ' de trop';
  } else if (excess > BUDGET_TOLERANCE_EUR)
    item.title = envelopeEuros(excess) + ' de trop, hors enveloppe';
  else if (!uncapped) item.title = 'reste ' + envelopeEuros(budget - spend.depense);
  item.appendChild(varianceCell);
  return item;
}
function restyleEnvelopeDonut(donut) {
  const [amountText, budgetText] = donut.querySelectorAll('svg text');
  if (amountText) {
    amountText.setAttribute(
      'class',
      'env-c1' +
        (amountText.textContent.length > ENVELOPE_LONG_AMOUNT_CHARS ? ' long' : '') +
        (amountText.textContent.length > ENVELOPE_VERY_LONG_AMOUNT_CHARS ? ' tlong' : '')
    );
    amountText.setAttribute('y', ENVELOPE_AMOUNT_Y);
  }
  if (budgetText) {
    budgetText.setAttribute(
      'class',
      'env-c2' + (budgetText.textContent.length > ENVELOPE_LONG_BUDGET_CHARS ? ' long' : '')
    );
    budgetText.setAttribute('y', ENVELOPE_BUDGET_Y);
  }
  [].forEach.call(donut.querySelectorAll('svg path'), (arcPath, i) => {
    arcPath.setAttribute('pathLength', 1);
    arcPath.setAttribute('class', 'env-arc');
    arcPath.style.animationDelay = i * ENVELOPE_ARC_DELAY_MS + 'ms';
  });
}
function drawEnvelopes(block, periodId, { segment, status, body }) {
  body.textContent = '';
  status.textContent = '';
  segment.update(periodId);
  const period = block.periodes.find((candidate) => candidate.id === periodId);
  const totals = envelopeTotals(block.lignes, periodId);
  fillEnvelopeStatus(status, totals, period);
  const visible = block.lignes.filter((line) => envelopeIsVisible(line, periodId));
  if (!visible.length) {
    body.appendChild(el('p', 'note', 'Aucune dépense sur cette période.'));
    return;
  }
  const donut = rkRenderDonut(
    {
      titre: block.titre,
      total: Math.max(totals.budget, totals.spent) || 1,
      unite: '€',
      centre: envelopeEuros(totals.spent),
      centre_sous: 'sur ' + envelopeEuros(totals.budget),
      segments: visible.map((line) => ({
        nom: line.nom,
        valeur: line[periodId].depense,
        couleur: line.couleur || 'rk-bleu',
        legende_seule: !line.hors && line[periodId].budget == null,
      })),
    },
    body
  );
  const legend = el('ul', 'env-l');
  visible.forEach((line) => {
    legend.appendChild(buildEnvelopeLegendRow(line, periodId));
  });
  donut.querySelector('.cle').replaceWith(legend);
  restyleEnvelopeDonut(donut);
  body.appendChild(donut);
}
function renderEnvelopesBlock(block) {
  const card = el('div', 'carte env' + (RK_QUIET_REFRESH ? ' calme' : ''));
  const header = el('div', 'env-tete');
  const parts = {
    segment: el('div', 'rk-seg'),
    status: el('div', 'env-etat'),
    body: el('div', 'env-corps graphe'),
  };
  let periodId = block.periodes[0].id;
  rkMiniSegments(
    block.periodes.map((periodTab) => ({ value: periodTab.id, label: periodTab.libelle })),
    periodId,
    (value) => {
      periodId = value;
      drawEnvelopes(block, periodId, parts);
    },
    { into: parts.segment }
  );
  header.appendChild(parts.segment);
  header.appendChild(parts.status);
  if (location.port === '8765')
    header.appendChild(
      rkButton('Régler', {
        onClick: () => {
          openEnvelopeModal(block.lignes);
        },
      })
    );
  card.appendChild(header);
  card.appendChild(parts.body);
  drawEnvelopes(block, periodId, parts);
  rkObserveAnimations(card);
  return card;
}
const BANK_ICONS = [
  { pattern: /logement/i, icon: 'rk-porte' },
  { pattern: /^voiture$/i, icon: 'voiture' },
  { pattern: /équipement|equipement/i, icon: 'mac' },
  { pattern: /^pro$/i, icon: 'freelance' },
  { pattern: /^abonnements$/i, icon: 'refresh' },
  { pattern: /rentr|revenu|salaire/i, icon: 'rk-pieces' },
  { pattern: /^santé$/i, icon: 'sante' },
];
function bankIcon(name) {
  const rule = BANK_ICONS.find((candidate) => candidate.pattern.test(name));
  return rule ? rule.icon : envelopeIcon(name);
}
function bankCircle(name, color, extraClass) {
  const circle = el('span', 'bk-rond' + (extraClass ? ' ' + extraClass : ''));
  circle.style.setProperty('--bk-c', 'var(--' + (color || 'rk-bleu') + ')');
  if (color === 'rk-hors-budget') circle.classList.add('clair');
  circle.appendChild(createIcon(bankIcon(name)));
  return circle;
}
function bankFormatEuros(value, decimals) {
  const amount = Math.abs(value) < BUDGET_ZERO_EUR ? 0 : value;
  return rkFormatNbsp(
    (amount < 0 ? '−' : '') + formatNumber(Math.abs(amount), decimals === 0 ? 0 : 2) + ' €'
  );
}
const ENVELOPE_SAVED_CLOSE_MS = 1500;
function saveEnvelopeBudgets(fields, { button, status, close }) {
  const changes = [];
  for (let k = 0; k < fields.length; k++) {
    const text = fields[k].input.value.trim();
    const target = text === '' ? null : +text;
    if (target !== null && !(target >= 0)) {
      status.textContent = 'Montant invalide : ' + fields[k].envelope.nom;
      return;
    }
    if (target !== fields[k].envelope.budget_mois)
      changes.push({ envelope: fields[k].envelope, target });
  }
  if (!changes.length) {
    close();
    return;
  }
  button.disabled = true;
  status.textContent = BUDGET_PENDING_TEXT;
  changes
    .reduce(
      (chain, change) =>
        chain.then(() =>
          fetch('/budget-envelope', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ nom: change.envelope.nom, mois: change.target }),
          }).then((response) =>
            response.json().then((json) => {
              if (!response.ok || !json.ok) throw 0;
              change.envelope.budget_mois = change.target;
            })
          )
        ),
      Promise.resolve()
    )
    .then(() => {
      button.textContent = 'Enregistré';
      status.textContent = 'La page se met à jour d’elle-même.';
      setTimeout(close, ENVELOPE_SAVED_CLOSE_MS);
    })
    .catch(() => {
      button.disabled = false;
      status.textContent = BUDGET_SAVE_FAILED_TEXT;
    });
}
function openEnvelopeModal(envelopes) {
  const fields = [];
  const status = el('p', 'note');
  rkOpenSheetModal({
    title: 'Tes enveloppes',
    subtitle: 'Budget par mois',
    footer: (close) =>
      rkButton('Enregistrer', {
        primary: true,
        onClick: (button) => {
          saveEnvelopeBudgets(fields, { button, status, close });
        },
      }),
    fill: (panel) => {
      fillEnvelopeModal(envelopes, panel, { fields, status });
    },
  });
}
function buildEnvelopeBudgetInput(envelope) {
  const input = el('input', 'env-champ');
  input.type = 'number';
  input.min = '0';
  input.step = '1';
  input.inputMode = 'decimal';
  input.placeholder = 'sans limite';
  input.value = envelope.budget_mois == null ? '' : envelope.budget_mois;
  input.setAttribute('aria-label', 'Budget par mois : ' + envelope.nom);
  return input;
}
function fillEnvelopeModal(envelopes, panel, { fields, status }) {
  const list = el('ul', 'rk-liste rk-f-form');
  envelopes
    .filter((envelope) => !envelope.hors)
    .forEach((envelope) => {
      const input = buildEnvelopeBudgetInput(envelope);
      fields.push({ envelope, input });
      list.appendChild(
        rkListRow({ picture: envelopeIcon(envelope.nom), title: envelope.nom, trailing: input })
      );
    });
  panel.appendChild(list);
  panel.appendChild(el('p', 'note', 'Vide : sans limite.'));
  panel.appendChild(status);
}
const BUDGET_PICKER_MONTHS = 7;
const MONTHS_PER_YEAR = 12;
const BUDGET_DAYS_PER_WEEK = 7;
const BUDGET_MONTH_ID_CHARS = 7;
const BUDGET_YEAR_CHARS = 4;
const BUDGET_MONTH_NUMBER_AT = 5;
function budgetMonthId(isoDate) {
  return isoDate.slice(0, BUDGET_MONTH_ID_CHARS);
}
function budgetYearOf(isoDate) {
  return +isoDate.slice(0, BUDGET_YEAR_CHARS);
}
function budgetMonthNumber(isoDate) {
  return +isoDate.slice(BUDGET_MONTH_NUMBER_AT, BUDGET_MONTH_ID_CHARS);
}
function budgetWeekdayIndex(date) {
  return (date.getDay() + BUDGET_DAYS_PER_WEEK - 1) % BUDGET_DAYS_PER_WEEK;
}
function budgetSpent(op) {
  return -op.m;
}
function budgetSumSpent(ops) {
  return ops.reduce((sum, op) => (op.cache ? sum : sum + budgetSpent(op)), 0);
}
function budgetCategoryColor(block, name) {
  const category = (block.cats || [])
    .concat(block.fixes || [])
    .find((candidate) => candidate.nom === name);
  return category ? category.couleur : 'texte-3';
}
function bankFormatBudget(budget) {
  return bankFormatEuros(budget, Math.abs(budget - Math.round(budget)) < BUDGET_ZERO_EUR ? 0 : 2);
}
function budgetOperationCopies(ctx, id) {
  const copies = [];
  ctx.months.concat(ctx.weeks).forEach((period) => {
    period.ops.forEach((op) => {
      if (op.id === id) copies.push(op);
    });
  });
  return copies;
}
function budgetMoveOperation(ctx, op, targetMonth) {
  const originalDate = op.od || op.d;
  const template = Object.assign({}, op);
  let effectiveDate;
  if (targetMonth === budgetMonthId(originalDate)) effectiveDate = originalDate;
  else {
    const firstDay = new Date(targetMonth + '-01T12:00:00');
    firstDay.setDate(
      firstDay.getDate() +
        ((BUDGET_DAYS_PER_WEEK - budgetWeekdayIndex(firstDay)) % BUDGET_DAYS_PER_WEEK)
    );
    effectiveDate = rkIsoDay(firstDay);
  }
  ctx.months.concat(ctx.weeks).forEach((period) => {
    period.ops = period.ops.filter((other) => other.id !== op.id);
  });
  if (effectiveDate > ctx.block.auj) return;
  const day = new Date(effectiveDate + 'T12:00:00');
  const monday = new Date(day);
  monday.setDate(day.getDate() - budgetWeekdayIndex(day));
  const monthCopy = Object.assign({}, template, { d: effectiveDate, j: day.getDate() });
  const weekCopy = Object.assign({}, template, {
    d: effectiveDate,
    j: budgetWeekdayIndex(day) + 1,
  });
  [monthCopy, weekCopy].forEach((copy) => {
    if (effectiveDate === originalDate) delete copy.od;
    else copy.od = originalDate;
  });
  ctx.months.forEach((period) => {
    if (period.id === budgetMonthId(effectiveDate)) period.ops.push(monthCopy);
  });
  ctx.weeks.forEach((period) => {
    if (period.id === rkIsoDay(monday)) period.ops.push(weekCopy);
  });
}
function budgetPostJson(route, body) {
  return fetch(route, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Dashboard': '1' },
    body: JSON.stringify(body),
  })
    .then((response) => response.json().then((json) => response.ok && json.ok))
    .catch(() => false);
}
function budgetMonthLabel(month, baseYear) {
  const monthIndex = budgetMonthNumber(month) - 1;
  const year = budgetYearOf(month);
  return rkCapitalize(RK_MONTHS[monthIndex]) + (year === baseYear ? '' : ' ' + year);
}
function budgetOperationPicture(op) {
  const picture = op.dom ? rkImg(op.dom) : createIcon(bankIcon(op.cat));
  if (op.dom)
    picture.onerror = () => {
      picture.replaceWith(createIcon(bankIcon(op.cat)));
    };
  return picture;
}
function budgetOperationAmount(op) {
  return el(
    'b',
    'bk-op-m' + (op.m > 0 ? ' plus' : ''),
    (op.m > 0 ? '+' : '') + bankFormatEuros(Math.abs(op.m))
  );
}
function budgetDayOfPeriod(op, period) {
  return rkFormatNbsp(op.j + ' ' + period.libelle.toLowerCase().split(' ')[0]);
}
function budgetOperationDay(op, period) {
  const date = op.od || op.d;
  if (!date) return budgetDayOfPeriod(op, period);
  const relative = rkShortDate(date, 'rel');
  return rkShortDate(date) + (/^(aujourd|hier)/.test(relative) ? ' · ' + relative : '');
}
function budgetOperationMonths(op) {
  const original = budgetMonthId(op.od || op.d || '');
  return {
    original,
    current: op._targetMonth || (op.od ? budgetMonthId(op.d) : original),
  };
}
function budgetCompareOperations(opA, opB) {
  return (opB.d || '').localeCompare(opA.d || '') || opB.j - opA.j || opA.m - opB.m;
}
function buildBudgetCategorySummary(ctx, { name, ops, period }) {
  const category = (ctx.block.cats || []).find((candidate) => candidate.nom === name);
  const visibleCount = ops.filter((op) => !op.cache).length;
  const total = budgetSumSpent(ops);
  const budget =
    category && !category.hors && category.budget_mois != null ? period.budgets[name] || 0 : null;
  const summary = el('div');
  summary.appendChild(bankCircle(name, budgetCategoryColor(ctx.block, name)));
  summary.appendChild(el('div', 'rk-f-res-v', bankFormatEuros(total)));
  summary.appendChild(
    el(
      'div',
      'rk-f-res-s',
      (budget == null ? '' : 'sur ' + bankFormatBudget(budget) + ' · ') +
        visibleCount +
        (visibleCount > 1 ? ' opérations' : ' opération')
    )
  );
  return summary;
}
function buildBudgetOperationRow(ctx, op, origin) {
  const row = rkListRow({
    picture: budgetOperationPicture(op),
    title: op.nom,
    subtitle: op.lib && op.lib !== op.nom ? op.lib : null,
    trailing: budgetOperationAmount(op),
  });
  row.title = op.lib;
  if (op.cache) row.classList.add('bk-op-cache');
  if (ctx.direct && op.id)
    rkMakeFocusableAction(row, () => {
      openBudgetExpenseSheet(ctx, op, origin);
    });
  return row;
}
function openBudgetCategorySheet(ctx, origin) {
  const { name, period } = origin;
  const sorted = origin.ops.slice().sort(budgetCompareOperations);
  const back = { name, ops: sorted, period };
  const summary = buildBudgetCategorySummary(ctx, back);
  rkOpenSheetModal({
    title: name,
    subtitle: period.libelle,
    summary,
    fill: (panel) => {
      fillBudgetCategorySheet(ctx, panel, back);
    },
  });
}
function budgetOperationDayLabel(op, period) {
  return op._countedIn
    ? 'Compté en ' + op._countedIn.toLowerCase()
    : op.d
      ? rkShortDate(op.d, 'jour')
      : budgetDayOfPeriod(op, period);
}
function appendBudgetDayGroups(panel, ops, { ctx, origin }) {
  let list = null;
  let day = null;
  ops.forEach((op) => {
    const dayLabel = budgetOperationDayLabel(op, origin.period);
    if (dayLabel !== day) {
      day = dayLabel;
      panel.appendChild(el('h3', 'rk-f-jour', dayLabel));
      list = el('ul', 'rk-liste bk-ops');
      panel.appendChild(list);
    }
    list.appendChild(buildBudgetOperationRow(ctx, op, origin));
  });
}
function fillBudgetCategorySheet(ctx, panel, origin) {
  const visible = origin.ops.filter((op) => !op.cache);
  const hidden = origin.ops.filter((op) => op.cache);
  if (visible.length) appendBudgetDayGroups(panel, visible, { ctx, origin });
  else panel.appendChild(el('p', 'note', 'Aucune opération sur cette période.'));
  if (hidden.length) {
    panel.appendChild(el('h4', 'bk-h', 'Masquées'));
    appendBudgetDayGroups(panel, hidden, { ctx, origin });
  }
}
function budgetReturnToCategory(ctx, origin) {
  ctx.rerender();
  if (origin.back) origin.back();
  else openBudgetCategorySheet(ctx, origin);
}
let budgetPageContext = null;
function openRecentExpenseSheet(rowOp, onDone, tableTitle) {
  const ctx = budgetPageContext;
  if (!ctx || !ctx.direct) return false;
  const own = ctx.months
    .flatMap((period) => period.ops)
    .find((candidate) => candidate.id === rowOp.id);
  const op = own || rowOp;
  const month = budgetMonthId(op.d || '');
  const period =
    ctx.months.find((candidate) => candidate.id === month) || ctx.months[ctx.months.length - 1];
  openBudgetExpenseSheet(ctx, op, {
    name: tableTitle || 'Tes dernières dépenses',
    ops: [],
    period,
    back: () => {
      const sheet = document.getElementById('rk-lecteur');
      if (sheet && sheet.__close) sheet.__close();
      if (op !== rowOp) {
        delete rowOp._targetMonth;
        delete rowOp._countedIn;
        Object.assign(rowOp, op);
      }
      onDone(rowOp);
    },
  });
  return true;
}
function budgetCountInRow(ctx, op, origin) {
  const label = 'Compter en';
  if (!op.rep)
    return {
      label,
      value:
        op.sens === 's' && op.m < 0
          ? 'Un prélèvement compte sur son mois'
          : 'Une rentrée compte le jour où elle arrive',
    };
  const countMonth = budgetOperationMonths(op);
  return {
    label,
    value: budgetMonthLabel(countMonth.current, budgetYearOf(countMonth.original)),
    onOpen: () => {
      openBudgetMonthPicker(ctx, op, origin);
    },
  };
}
function budgetCategoryRow(ctx, op, origin) {
  const label = 'Catégorie';
  if (op.sens !== 's') return { label, value: 'Une rentrée n’a pas d’enveloppe' };
  const value = el('span', 'rk-f-cat');
  value.appendChild(bankCircle(op.cat, budgetCategoryColor(ctx.block, op.cat), 'rk-f-cat-ic'));
  value.appendChild(document.createTextNode(op.cat + (op.fixe ? ', charge fixe' : '')));
  return {
    label,
    value,
    onOpen: () => {
      openBudgetCategoryPicker(ctx, op, origin);
    },
  };
}
function buildBudgetHideButton(ctx, { op, origin, status }) {
  return rkButton(op.cache ? 'Réafficher cette dépense' : 'Masquer cette dépense', {
    onClick: () => {
      status.textContent = BUDGET_PENDING_TEXT;
      return ctx.post('/expense-visibility', { id: op.id, masque: !op.cache }).then((ok) => {
        if (!ok) {
          status.textContent = BUDGET_SAVE_FAILED_TEXT;
          return;
        }
        const hidden = !op.cache;
        budgetOperationCopies(ctx, op.id).forEach((copy) => {
          if (hidden) copy.cache = true;
          else delete copy.cache;
        });
        op.cache = hidden;
        budgetReturnToCategory(ctx, origin);
      });
    },
  });
}
function openBudgetExpenseSheet(ctx, op, origin) {
  const status = el('p', 'note bk-op-st');
  rkOpenSheetModal({
    title: op.nom,
    subtitle: origin.name,
    footer: buildBudgetHideButton(ctx, { op, origin, status }),
    fill: (panel) => {
      fillBudgetExpenseSheet(panel, { ctx, op, origin, status });
    },
  });
}
function fillBudgetExpenseSheet(panel, { ctx, op, origin, status }) {
  rkSheetRows(panel, [
    { label: 'Montant', value: (op.m > 0 ? '+' : '') + bankFormatEuros(op.m) },
    { label: 'Jour', value: budgetOperationDay(op, origin.period) },
    { label: 'Libellé de la banque', value: op.lib },
    budgetCountInRow(ctx, op, origin),
    budgetCategoryRow(ctx, op, origin),
  ]);
  panel.appendChild(status);
}
function openBudgetMonthPicker(ctx, op, origin) {
  const countMonth = budgetOperationMonths(op);
  const year = budgetYearOf(countMonth.original);
  const month = budgetMonthNumber(countMonth.original);
  rkOpenSheetModal({
    title: 'Compter en',
    subtitle: op.nom,
    fill: (panel) => {
      fillBudgetMonthPicker(panel, { ctx, op, origin, countMonth, year, month });
    },
  });
}
function fillBudgetMonthPicker(panel, picker) {
  const { countMonth, year, month } = picker;
  const list = el('ul', 'rk-liste bk-acts bk-pick-m');
  const status = el('p', 'note bk-op-st');
  for (let k = 0; k < BUDGET_PICKER_MONTHS; k++) {
    const targetYear = year + Math.floor((month - 1 + k) / MONTHS_PER_YEAR);
    const monthIndex = (month - 1 + k) % MONTHS_PER_YEAR;
    const target = targetYear + '-' + ('0' + (monthIndex + 1)).slice(-2);
    list.appendChild(
      rkListRow({
        picture: 'agenda',
        title: budgetMonthLabel(target, year),
        subtitle: k === 0 ? 'le mois de la dépense' : null,
        trailing: target === countMonth.current ? createIcon('nt-coche', 'bk-coche') : null,
        onOpen: () => {
          budgetPickMonth(picker, { target, status });
        },
      })
    );
  }
  panel.appendChild(list);
  panel.appendChild(status);
}
function budgetPickMonth({ ctx, op, origin, countMonth, year }, { target, status }) {
  if (target === countMonth.current) {
    openBudgetExpenseSheet(ctx, op, origin);
    return;
  }
  status.textContent = BUDGET_PENDING_TEXT;
  ctx.post('/expense-deferral', { id: op.id, mois: target }).then((ok) => {
    if (!ok) {
      status.textContent = BUDGET_SAVE_FAILED_TEXT;
      return;
    }
    budgetMoveOperation(ctx, op, target);
    op._targetMonth = target;
    op._countedIn = target === countMonth.original ? null : budgetMonthLabel(target, year);
    budgetReturnToCategory(ctx, origin);
  });
}
function budgetCategoryChoices(block) {
  const categories = block.cats || [];
  const offBudget = categories.filter((k) => k.hors);
  const envelopes = categories.filter((k) => !k.hors);
  const fixedOnly = (block.fixes || []).filter((k) => k.seule);
  return envelopes.concat(fixedOnly, offBudget);
}
function budgetApplyCategory(ctx, op, category) {
  budgetOperationCopies(ctx, op.id)
    .concat([op])
    .forEach((copy) => {
      copy.cat = category.nom;
      if (category.seule) {
        copy.fixe = true;
        delete copy.rep;
      } else {
        delete copy.fixe;
        copy.rep = true;
      }
    });
}
function setupBudgetMerchantSwitch(merchantSwitch, choice) {
  merchantSwitch.onclick = () => {
    choice.forMerchant = !choice.forMerchant;
    merchantSwitch.setOn(choice.forMerchant);
  };
}
function openBudgetCategoryPicker(ctx, op, origin) {
  const choice = { forMerchant: false };
  rkOpenSheetModal({
    title: 'Catégorie',
    subtitle: op.nom,
    fill: (panel) => {
      fillBudgetCategoryPicker(panel, { ctx, op, origin, choice });
    },
  });
}
function fillBudgetCategoryPicker(panel, picker) {
  const { ctx, op, choice } = picker;
  const list = el('ul', 'rk-liste bk-acts bk-pick');
  const status = el('p', 'note bk-op-st');
  const merchantSwitch = rkMiniSwitch({
    label: 'Aussi pour les prochaines dépenses de ce marchand',
  });
  budgetCategoryChoices(ctx.block).forEach((category) => {
    list.appendChild(buildBudgetCategoryChoiceRow(picker, { category, status }));
  });
  panel.appendChild(list);
  setupBudgetMerchantSwitch(merchantSwitch, choice);
  const merchantList = el('ul', 'rk-liste bk-acts');
  merchantList.appendChild(
    rkListRow({
      picture: 'refresh',
      title: 'Aussi pour les prochaines dépenses de ce marchand',
      subtitle: op.nom,
      trailing: merchantSwitch,
    })
  );
  panel.appendChild(merchantList);
  panel.appendChild(status);
}
function buildBudgetCategoryChoiceRow(picker, { category, status }) {
  const { op } = picker;
  const isCurrent = category.nom === op.cat && (category.seule ? !!op.fixe : !op.fixe);
  return rkListRow({
    picture: bankCircle(category.nom, category.couleur),
    title: category.nom,
    trailing: isCurrent ? createIcon('nt-coche', 'bk-coche') : null,
    onOpen: () => {
      budgetPickCategory(picker, { category, isCurrent, status });
    },
  });
}
function budgetPickCategory({ ctx, op, origin, choice }, { category, isCurrent, status }) {
  if (isCurrent) {
    openBudgetExpenseSheet(ctx, op, origin);
    return;
  }
  status.textContent = BUDGET_PENDING_TEXT;
  ctx
    .post('/expense-category', {
      id: op.id,
      categorie: category.nom,
      marchand: choice.forMerchant,
    })
    .then((ok) => {
      if (!ok) {
        status.textContent = BUDGET_SAVE_FAILED_TEXT;
        return;
      }
      budgetApplyCategory(ctx, op, category);
      budgetReturnToCategory(ctx, origin);
    });
}
const BUDGET_CURVE_HEIGHT_PX = 170;
const BUDGET_CURVE_MIN_WIDTH_PX = 260;
const BUDGET_CURVE_FALLBACK_WIDTH_PX = 320;
const BUDGET_CURVE_PADDING_PX = { left: 6, right: 52, top: 12, bottom: 24 };
const BUDGET_CURVE_HEADROOM = 1.04;
const BUDGET_CURVE_EXTRA_LEVEL_RATIO = 1.25;
const BUDGET_CURVE_CROWDED_PX = 54;
const BUDGET_CURVE_RESIZE_STEP_PX = 4;
const BUDGET_CURVE_SINGLE_DAY_STEP_PX = 0.01;
const BUDGET_CURVE_LEVEL_STEPS = 3;
const BUDGET_CURVE_LABEL_DROP_PX = 4;
const BUDGET_CURVE_DAY_LABEL_RISE_PX = 6;
const BUDGET_CURVE_TODAY_DOT_PX = 4;
const BUDGET_WEEK_TICKS = [1, 2, 3, 4, 5, 6, 7];
const BUDGET_MONTH_TICKS = [1, 5, 10, 15, 20, 25, 30];
const BUDGET_WEEKDAY_LETTERS = 'LMMJVSD';
const BUDGET_RING = { size: 200, center: 100, radius: 80 };
const BUDGET_RING_OVERLAP_RAD = 0.008;
const BUDGET_RING_FULL_GAP_RAD = 0.001;
const BUDGET_RING_ICON_MIN_SHARE = 0.06;
const BUDGET_RING_ICON_RADIUS_PCT = 40;
const BUDGET_RING_CENTER_PCT = 50;
const BUDGET_RING_CENTER_LABEL = 'Tout compris';
function budgetCumulative(period, ops) {
  const totals = [];
  let sum = 0;
  const lastDay = period.aujourdhui || period.jours;
  const byDay = {};
  ops.forEach((op) => {
    byDay[op.j] = (byDay[op.j] || 0) + budgetSpent(op);
  });
  for (let day = 1; day <= period.jours; day++) {
    if (day < period.depuis || day > lastDay) {
      totals.push(null);
      continue;
    }
    sum += byDay[day] || 0;
    totals.push(sum);
  }
  return totals;
}
function budgetEnvelopeOperations(ctx, period) {
  return period.ops.filter(
    (op) => !op.cache && op.sens === 's' && !op.fixe && ctx.budgeted.indexOf(op.cat) >= 0
  );
}
function budgetTotal(period) {
  let sum = 0;
  for (const category in period.budgets) sum += period.budgets[category];
  return sum;
}
function budgetDrawCurve(root, values, { x: toX, y: toY, className, area: withArea }) {
  const points = [];
  values.forEach((value, i) => {
    if (value != null) points.push({ x: toX(i + 1), y: toY(value) });
  });
  if (!points.length) return;
  if (points.length === 1)
    points.push({ x: points[0].x + BUDGET_CURVE_SINGLE_DAY_STEP_PX, y: points[0].y });
  const path = 'M' + points.map((point) => point.x.toFixed(1) + ',' + point.y.toFixed(1)).join('L');
  if (withArea) {
    const first = points[0];
    const last = points[points.length - 1];
    const area = svg('path', {
      d:
        path +
        'L' +
        last.x.toFixed(1) +
        ',' +
        toY(0).toFixed(1) +
        'L' +
        first.x.toFixed(1) +
        ',' +
        toY(0).toFixed(1) +
        'Z',
      class: className + '-a',
    });
    root.appendChild(area);
  }
  root.appendChild(
    svg('path', { d: path, class: className, 'vector-effect': 'non-scaling-stroke' })
  );
}
function budgetDrawCurveLevels(root, { width, left, right, budget, max, y: toY }) {
  const levels =
    budget > 0
      ? [budget, (budget * 2) / BUDGET_CURVE_LEVEL_STEPS, budget / BUDGET_CURVE_LEVEL_STEPS, 0]
      : [0];
  if (max > budget * BUDGET_CURVE_EXTRA_LEVEL_RATIO)
    levels.unshift(Math.round(max / BUDGET_CURVE_HEADROOM));
  const crowded = budget > 0 && toY(0) - toY(budget) < BUDGET_CURVE_CROWDED_PX;
  levels.forEach((level, k) => {
    const lineY = toY(level);
    root.appendChild(
      svg('line', {
        x1: left,
        x2: right,
        y1: lineY,
        y2: lineY,
        class: level === budget && budget > 0 ? 'bk-bud' : 'bk-fil',
      })
    );
    if (crowded && level > 0 && level !== budget && k > 0) return;
    root.appendChild(budgetCurveLevelLabel(level, { width, lineY, budget }));
  });
}
function budgetCurveLevelLabel(level, { width, lineY, budget }) {
  const label = svg('text', {
    x: width - 2,
    y: lineY + BUDGET_CURVE_LABEL_DROP_PX,
    class: 'bk-y' + (level === budget && budget > 0 ? ' fort' : ''),
    'text-anchor': 'end',
  });
  label.textContent = formatNumber(Math.round(level)) + ' €';
  return label;
}
function budgetDrawCurveDays(root, { period, height, x: toX }) {
  (period.semaine ? BUDGET_WEEK_TICKS : BUDGET_MONTH_TICKS)
    .filter((day) => day <= period.jours)
    .forEach((day) => {
      const label = svg('text', {
        x: toX(day),
        y: height - BUDGET_CURVE_DAY_LABEL_RISE_PX,
        class: 'bk-x' + (period.semaine && day === period.aujourdhui ? ' fort' : ''),
        'text-anchor': day === 1 ? 'start' : day === period.jours ? 'end' : 'middle',
      });
      label.textContent = period.semaine ? BUDGET_WEEKDAY_LETTERS[day - 1] : day;
      root.appendChild(label);
    });
}
function budgetDrawPeriodCurve(box, { ctx, period, previous, budget, state }) {
  const width = Math.max(
    BUDGET_CURVE_MIN_WIDTH_PX,
    box.clientWidth || BUDGET_CURVE_FALLBACK_WIDTH_PX
  );
  const height = BUDGET_CURVE_HEIGHT_PX;
  const root = svg('svg', {
    viewBox: '0 0 ' + width + ' ' + height,
    width,
    height,
    class: 'bk-courbe ' + state,
    role: 'img',
  });
  const left = BUDGET_CURVE_PADDING_PX.left;
  const right = width - BUDGET_CURVE_PADDING_PX.right;
  const top = BUDGET_CURVE_PADDING_PX.top;
  const bottom = height - BUDGET_CURVE_PADDING_PX.bottom;
  const current = budgetCumulative(period, budgetEnvelopeOperations(ctx, period));
  const previousValues = previous
    ? budgetCumulative(previous, budgetEnvelopeOperations(ctx, previous))
    : [];
  const max =
    Math.max.apply(
      null,
      [budget, 1].concat(current.filter(Number.isFinite), previousValues.filter(Number.isFinite))
    ) * BUDGET_CURVE_HEADROOM;
  const toX = (day) => left + ((day - 1) / (period.jours - 1)) * (right - left);
  const toY = (value) => bottom - (value / max) * (bottom - top);
  budgetDrawCurveLevels(root, { width, left, right, budget, max, y: toY });
  budgetDrawCurveDays(root, { period, height, x: toX });
  if (previous)
    budgetDrawCurve(
      root,
      previousValues
        .slice(0, period.jours)
        .concat(new Array(Math.max(0, period.jours - previousValues.length)).fill(null)),
      { x: toX, y: toY, className: 'bk-prev', area: false }
    );
  budgetDrawCurve(root, current, { x: toX, y: toY, className: 'bk-cur', area: true });
  const lastDay = period.aujourdhui || period.jours;
  if (current[lastDay - 1] != null)
    root.appendChild(
      svg('circle', {
        cx: toX(lastDay),
        cy: toY(current[lastDay - 1]),
        r: BUDGET_CURVE_TODAY_DOT_PX,
        class: 'bk-pt',
      })
    );
  root.setAttribute('aria-label', budgetCurveAriaLabel(period, previous, budget));
  box.textContent = '';
  box.appendChild(root);
}
function budgetCurveAriaLabel(period, previous, budget) {
  return (
    'Dépensé cumulé jour par jour, ' +
    period.libelle.toLowerCase() +
    (previous ? ', comparé à ' + previous.libelle.toLowerCase() : '') +
    ', budget ' +
    bankFormatEuros(budget, 0)
  );
}
function buildBudgetHeroAmount(spent) {
  const amount = el('div', 'bk-gros');
  const digits = bankFormatEuros(spent).replace(/[\s\u00a0]€$/, '');
  amount.appendChild(el('b', null, digits));
  amount.appendChild(el('span', null, ' €'));
  return amount;
}
function budgetHeroLabel(period) {
  return period.semaine
    ? period.aujourdhui
      ? 'Dépensé cette semaine'
      : 'Dépensé du ' + period.libelle
    : period.aujourdhui
      ? 'Dépensé ce mois-ci'
      : 'Dépensé en ' +
        period.libelle.toLowerCase() +
        (period.depuis > 1 ? ' (depuis le ' + period.depuis + ')' : '');
}
function budgetPeriodPacePercent(period) {
  if (!period || !period.aujourdhui || !period.jours) return null;
  const pct = (period.aujourdhui / period.jours) * BUDGET_PERCENT;
  return pct > 0 && pct < BUDGET_PERCENT ? pct : null;
}
function buildBudgetGauge(percent, { pacePercent = null } = {}) {
  const safePercent = Math.max(0, percent || 0);
  const over = safePercent > BUDGET_PERCENT;
  const gauge = el('span', 'bk-jauge' + (over ? ' trop' : ' ok'));
  gauge.setAttribute('role', 'progressbar');
  gauge.setAttribute('aria-valuemin', '0');
  gauge.setAttribute('aria-valuemax', String(BUDGET_PERCENT));
  gauge.setAttribute('aria-valuenow', String(Math.round(safePercent)));
  const fill = el('i', 'bk-g-fill');
  if (over) {
    const capPct = (BUDGET_PERCENT / safePercent) * BUDGET_PERCENT;
    fill.style.width = capPct.toFixed(1) + '%';
    const overrun = el('span', 'bk-g-trop');
    overrun.style.left = capPct.toFixed(1) + '%';
    const cap = el('i', 'bk-g-cap');
    cap.style.left = capPct.toFixed(1) + '%';
    cap.title = 'Budget (100 %)';
    gauge.appendChild(fill);
    gauge.appendChild(overrun);
    gauge.appendChild(cap);
  } else {
    fill.style.width = Math.min(BUDGET_PERCENT, safePercent).toFixed(1) + '%';
    gauge.appendChild(fill);
    if (pacePercent != null) {
      const pace = el('i', 'bk-g-repere');
      pace.style.left = pacePercent.toFixed(1) + '%';
      pace.title = 'Rythme du mois';
      gauge.appendChild(pace);
    }
  }
  return gauge;
}
function buildBudgetHeroGauge(percent, period) {
  const wrapper = el('div', 'rk-viz bk-prog');
  const row = el('div', 'rk-prog-r');
  row.appendChild(buildBudgetGauge(percent, { pacePercent: budgetPeriodPacePercent(period) }));
  row.appendChild(el('b', null, formatNumber(Math.round(percent)) + ' %'));
  wrapper.appendChild(row);
  return wrapper;
}
function buildBudgetHeroCells(ctx, budget, remaining) {
  const cells = el('div', 'bk-sous');
  const budgetCell = el('div', 'bk-sc');
  const remainingCell = el('div', 'bk-sc');
  const budgetTitle = el('div', 'bk-sc-t');
  budgetTitle.appendChild(el('span', null, 'Budget'));
  if (ctx.direct)
    budgetTitle.appendChild(
      rkButton('Régler', {
        onClick: () => {
          openEnvelopeModal(ctx.block.cats);
        },
      })
    );
  budgetCell.appendChild(budgetTitle);
  budgetCell.appendChild(el('b', null, bankFormatBudget(budget)));
  remainingCell.appendChild(el('div', 'bk-sc-t', remaining < 0 ? 'Dépassé de' : 'Restant'));
  remainingCell.appendChild(
    el('b', remaining < 0 ? 'trop' : 'ok', bankFormatEuros(Math.abs(remaining)))
  );
  cells.appendChild(budgetCell);
  cells.appendChild(remainingCell);
  return cells;
}
function buildBudgetWeekStrip(week) {
  const over = week.trop > BUDGET_TOLERANCE_EUR;
  const strip = el('div', 'bk-semaine');
  strip.appendChild(el('i', 'bk-pt-etat ' + (over ? 'trop' : 'ok')));
  strip.appendChild(el('b', null, 'Cette semaine'));
  strip.appendChild(
    el(
      'span',
      null,
      rkFormatNbsp(bankFormatEuros(week.depense, 0) + ' / ' + bankFormatEuros(week.budget, 0)) +
        ' · ' +
        (over ? rkFormatNbsp(bankFormatEuros(week.trop, 0)) + ' de trop' : 'dans le budget') +
        ' · ' +
        (week.jours
          ? 'encore ' + week.jours + (week.jours > 1 ? ' jours' : ' jour')
          : 'dernier jour')
    )
  );
  strip.title = (week.depasse || [])
    .map((overrun) => overrun.nom + ' +' + bankFormatEuros(overrun.valeur, 0))
    .join(', ');
  return strip;
}
function budgetPeriodLegendText(period) {
  return period.semaine && !period.aujourdhui
    ? 'Semaine du ' + period.libelle.split(' – ')[0]
    : period.libelle;
}
function budgetPreviousLegendText(period, previous) {
  return (
    (period.semaine && previous.semaine
      ? previous.aujourdhui
        ? previous.libelle
        : 'Semaine du ' + previous.libelle.split(' – ')[0]
      : previous.libelle) +
    (!period.semaine && previous.depuis > 1 ? ' (depuis le ' + previous.depuis + ')' : '')
  );
}
function buildBudgetCurveLegend(period, previous) {
  const legend = el('div', 'bk-leg');
  [
    { key: 'cur', text: budgetPeriodLegendText(period) },
    { key: 'prev', text: previous ? budgetPreviousLegendText(period, previous) : null },
    { key: 'bud', text: 'Budget' },
  ].forEach(({ key, text }) => {
    if (!text) return;
    const item = el('span');
    item.appendChild(el('i', 'bk-lg-' + key));
    item.appendChild(document.createTextNode(text));
    legend.appendChild(item);
  });
  return legend;
}
function appendBudgetHeroCurve(card, curve) {
  const { period, previous } = curve;
  card.appendChild(
    el(
      'h4',
      'bk-h',
      period.semaine
        ? previous
          ? 'Comparez avec la semaine précédente'
          : 'Ta semaine jour par jour'
        : previous
          ? 'Comparez avec le mois précédent'
          : 'Ton mois jour par jour'
    )
  );
  const box = el('div', 'bk-courbe-box');
  card.appendChild(box);
  const draw = () => {
    budgetDrawPeriodCurve(box, curve);
  };
  draw();
  if (window.ResizeObserver) {
    let lastWidth = 0;
    new ResizeObserver(() => {
      if (box.clientWidth && Math.abs(box.clientWidth - lastWidth) > BUDGET_CURVE_RESIZE_STEP_PX) {
        lastWidth = box.clientWidth;
        draw();
      }
    }).observe(box);
  }
  card.appendChild(buildBudgetCurveLegend(period, previous));
}
function buildBudgetFigures(ctx, period, previous) {
  const content = el('div', 'bk-hero-in');
  const ops = budgetEnvelopeOperations(ctx, period);
  const spent = budgetSumSpent(ops);
  const budget = budgetTotal(period);
  const remaining = budget - spent;
  const percent = budget > 0 ? (spent / budget) * BUDGET_PERCENT : spent > 0 ? BUDGET_PERCENT : 0;
  const over = spent > budget + BUDGET_TOLERANCE_EUR;
  const state = over ? 'trop' : 'ok';
  content.appendChild(el('small', 'bk-l', budgetHeroLabel(period)));
  content.appendChild(buildBudgetHeroAmount(spent));
  content.appendChild(buildBudgetHeroGauge(percent, period));
  content.appendChild(buildBudgetHeroCells(ctx, budget, remaining));
  if (period.aujourdhui && !period.semaine && ctx.block.semaine)
    content.appendChild(buildBudgetWeekStrip(ctx.block.semaine));
  if (period.jours > 1) appendBudgetHeroCurve(content, { ctx, period, previous, budget, state });
  return content;
}
function buildBudgetMonthContent(ctx, period, previous) {
  const content = el('div', 'rk-contenu bk-ana-in');
  const rows = budgetAnalysisRows(ctx, 's', period);
  content.appendChild(buildBudgetAnalysisRing(rows, budgetRowsTotal(rows)));
  content.appendChild(buildBudgetFigures(ctx, period, previous));
  return content;
}
function budgetRecurrenceRows(period) {
  const byName = {};
  const order = [];
  (period.recurrences || []).forEach((recurrence) => {
    const key = recurrence.libelle;
    if (!byName[key]) {
      byName[key] = {
        nom: key,
        couleur: recurrence.couleur,
        v: 0,
        ops: [],
        rec: [],
        groupe: recurrence.groupe,
      };
      order.push(key);
    }
    byName[key].v += recurrence.montant;
    byName[key].rec.push(recurrence);
  });
  return order.map((rowName) => byName[rowName]).sort((rowA, rowB) => rowB.v - rowA.v);
}
function budgetAnalysisRows(ctx, direction, period) {
  if (direction === 'r') return budgetRecurrenceRows(period);
  const rows = { byName: {}, order: [] };
  period.ops.forEach((op) => {
    if (op.sens !== direction) return;
    const income = direction === 'e';
    budgetAddAnalysisEntry(rows, {
      name: op.cat,
      color: income ? 'serie-3' : budgetCategoryColor(ctx.block, op.cat),
      op,
      amount: income ? op.m : -op.m,
    });
  });
  if (direction === 's')
    (ctx.block.cats || []).concat(ctx.block.fixes || []).forEach((category) => {
      budgetAddAnalysisEntry(rows, { name: category.nom, color: category.couleur });
    });
  return rows.order.map((rowName) => rows.byName[rowName]).sort((rowA, rowB) => rowB.v - rowA.v);
}
function budgetRowsTotal(rows) {
  return rows.reduce((sum, row) => sum + Math.max(0, row.v), 0);
}
function budgetAddAnalysisEntry(rows, { name, color, op, amount }) {
  const { byName, order } = rows;
  if (!byName[name]) {
    byName[name] = {
      nom: name,
      couleur: color,
      v: 0,
      ops: [],
      caches: [],
    };
    order.push(name);
  }
  if (op && op.cache) {
    byName[name].caches.push(op);
    return;
  }
  if (op) {
    byName[name].v += amount;
    byName[name].ops.push(op);
  }
}
function budgetAnalysisIcon(row) {
  return row.groupe || row.nom;
}
function buildBudgetAnalysisRing(rows, total) {
  const { size, center, radius } = BUDGET_RING;
  const filled = rows.filter((row) => row.v > BUDGET_ZERO_EUR);
  const donut = el('div', 'bk-donut');
  let start = 0;
  const ring = svg('svg', {
    viewBox: '0 0 ' + size + ' ' + size,
    class: 'bk-anneau',
    'aria-hidden': 'true',
  });
  ring.appendChild(svg('circle', { cx: center, cy: center, r: radius, class: 'bk-an-fond' }));
  const glass = ringGlassLayer(ring, size);
  filled.forEach((row) => {
    start = appendBudgetRingSegment({ glass, donut }, row, {
      start,
      total,
      overlap: filled.length > 1,
    });
  });
  donut.insertBefore(ring, donut.firstChild);
  const centerText = el('div', 'bk-centre');
  centerText.appendChild(el('b', null, bankFormatEuros(total)));
  centerText.appendChild(el('span', null, BUDGET_RING_CENTER_LABEL));
  donut.appendChild(centerText);
  return donut;
}
function appendBudgetRingSegment({ glass, donut }, row, { start, total, overlap }) {
  const { center, radius } = BUDGET_RING;
  const share = row.v / total;
  const segment = svg('path', {
    d: arc(
      center,
      center,
      radius,
      start * 2 * Math.PI,
      Math.min(
        (start + share) * 2 * Math.PI + (overlap ? BUDGET_RING_OVERLAP_RAD : 0),
        start * 2 * Math.PI + Math.PI * 2 - BUDGET_RING_FULL_GAP_RAD
      )
    ),
    class: 'bk-an-seg',
  });
  segment.style.stroke = glass.paint('var(--' + row.couleur + ')');
  glass.layer.appendChild(segment);
  if (share >= BUDGET_RING_ICON_MIN_SHARE) {
    const angle = (start + share / 2) * 2 * Math.PI - Math.PI / 2;
    const icon = bankCircle(budgetAnalysisIcon(row), row.couleur, 'sur');
    icon.style.left =
      (BUDGET_RING_CENTER_PCT + BUDGET_RING_ICON_RADIUS_PCT * Math.cos(angle)).toFixed(2) + '%';
    icon.style.top =
      (BUDGET_RING_CENTER_PCT + BUDGET_RING_ICON_RADIUS_PCT * Math.sin(angle)).toFixed(2) + '%';
    donut.appendChild(icon);
  }
  return start + share;
}
function budgetAnalysisRowNote(row, total) {
  const count = row.ops.length;
  return (
    (total > 0 ? Math.round((Math.max(0, row.v) / total) * BUDGET_PERCENT) : 0) +
    ' % • ' +
    (row.rec
      ? (row.rec[0].jour ? 'le ' + row.rec[0].jour : 'jour variable') +
        (row.rec[0].organisme ? ' · ' + row.rec[0].organisme : '')
      : count + (count > 1 ? ' transactions' : ' transaction'))
  );
}
function buildBudgetAnalysisList(ctx, { period, rows, total }) {
  const parts = document.createDocumentFragment();
  const isEmpty = (row) => !row.rec && !row.ops.length;
  const listOf = (listed) => {
    const list = el('ul', 'rk-liste bk-liste');
    listed.forEach((row) => {
      list.appendChild(buildBudgetAnalysisItem(ctx, row, { period, total }));
    });
    return list;
  };
  const empty = rows.filter(isEmpty);
  parts.appendChild(listOf(rows.filter((row) => !isEmpty(row))));
  if (empty.length) {
    const label = empty.length + (empty.length > 1 ? ' catégories' : ' catégorie');
    parts.appendChild(
      rkMoreList({
        className: 'bk-fiche',
        label: label + ' sans dépense',
        title: 'Sans dépense',
        subtitle: period.libelle,
        content: listOf(empty),
      })
    );
  }
  return parts;
}
function buildBudgetAnalysisItem(ctx, row, { period, total }) {
  const onOpen = () => {
    if (row.rec) {
      const timeline = document.querySelector('.diapo .bloc[data-type="frise"]');
      if (!timeline) return;
      const section = timeline.closest('.diapo');
      if (section.rkPartie) section.rkPartie(timeline.dataset.partie);
      timeline.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else
      openBudgetCategorySheet(ctx, {
        name: row.nom,
        ops: row.ops.concat(row.caches || []),
        period,
      });
  };
  return rkListRow({
    picture: bankCircle(budgetAnalysisIcon(row), row.couleur),
    title: row.nom,
    subtitle: budgetAnalysisRowNote(row, total),
    trailing: el('b', 'bk-li-m', bankFormatEuros(row.v)),
    onOpen,
  });
}
const BUDGET_DIRECTIONS = [
  { value: 'e', label: 'Entrées' },
  { value: 's', label: 'Sorties' },
  { value: 'r', label: 'Récurrences' },
];
function buildBudgetCategories(ctx, view, period) {
  const content = el('div', 'rk-contenu');
  const directionSwitch = rkMiniSegments(BUDGET_DIRECTIONS, view.direction, (value) => {
    view.direction = value;
    draw();
  });
  const card = rkCard({
    className: 'bk-cats',
    title: 'Par catégorie',
    side: directionSwitch,
    content,
  });
  function draw() {
    const rows = budgetAnalysisRows(ctx, view.direction, period);
    content.replaceChildren(
      rows.length
        ? buildBudgetAnalysisList(ctx, { period, rows, total: budgetRowsTotal(rows) })
        : el(
            'p',
            'note',
            (view.direction === 'e' ? 'Aucune rentrée' : 'Rien') + ' sur cette période.'
          )
    );
  }
  draw();
  return card;
}
const BUDGET_SPANS = [
  { value: 'mois', label: 'Mois' },
  { value: 'semaine', label: 'Semaine' },
];
function budgetCurrentList(ctx, view) {
  return view.span === 'mois' ? ctx.months : ctx.weeks;
}
function buildBudgetControls(ctx, view) {
  const root = el('div', 'bk-tete');
  const nav = el('div', 'bk-nav');
  const label = el('b', 'bk-mois');
  const [prev, next] = rkStepButtons({
    labels: ['Période précédente', 'Période suivante'],
    onStep: (step) => {
      const index = view.index[view.span] + step;
      if (index < 0 || index >= budgetCurrentList(ctx, view).length) return;
      view.index[view.span] = index;
      ctx.rerender();
    },
  });
  const span = rkMiniSegments(BUDGET_SPANS, view.span, (value) => {
    view.span = value;
    ctx.rerender();
  });
  nav.append(prev, label, next);
  root.appendChild(span);
  root.appendChild(nav);
  return { root, span, prev, next, label };
}
function budgetInitialView(months, weeks) {
  return {
    span: 'mois',
    index: {
      mois: months.length - 1,
      semaine: weeks.length - 1,
    },
    direction: 's',
  };
}
function renderMonthlyBudgetBlock(block) {
  const months = block.mois || [];
  const weeks = block.semaines || [];
  const view = budgetInitialView(months, weeks);
  const root = el('div', 'bk' + (RK_QUIET_REFRESH ? ' calme' : ''));
  const ctx = {
    block,
    months,
    weeks,
    direct: SYNC_ENABLED,
    post: budgetPostJson,
    rerender: render,
    budgeted: (block.cats || [])
      .filter(
        (category, _index, all) =>
          category.budget_mois != null || all.every((other) => other.budget_mois == null)
      )
      .map((category) => category.nom),
  };
  budgetPageContext = ctx;
  const controls = buildBudgetControls(ctx, view);
  const slot = el('div', 'bk-corps');
  root.appendChild(slot);
  function render() {
    renderBudgetPeriod(ctx, view, { slot, controls });
  }
  render();
  rkObserveAnimations(root);
  return root;
}
function budgetPeriodTitle(period) {
  if (!period) return 'Ton budget';
  return period.semaine ? 'Ta semaine' : 'Ton mois';
}
function renderBudgetPeriod(ctx, view, { slot, controls }) {
  const periods = budgetCurrentList(ctx, view);
  const index = view.index[view.span];
  const period = periods[index];
  controls.span.update(view.span);
  controls.label.textContent = period ? period.libelle : '';
  controls.prev.disabled = index <= 0;
  controls.next.disabled = index >= periods.length - 1;
  const month = rkCard({
    className: 'bk-ana',
    title: budgetPeriodTitle(period),
    side: controls.root,
    content: period
      ? buildBudgetMonthContent(ctx, period, periods[index - 1] || null)
      : el('p', 'rk-contenu note', 'Pas encore de dépense suivie.'),
  });
  slot.replaceChildren(month);
  if (period) slot.appendChild(buildBudgetCategories(ctx, view, period));
  moneyPaintHalos(slot);
}
const WEEKS_SHOWN = 4;
const WEEKS_CHART_HEIGHT_PX = 196;
const WEEKS_CHART_TOP_PX = 24;
const WEEKS_AXIS_WIDTH_PX = 44;
const WEEKS_AXIS_LABEL_X_PX = 38;
const WEEKS_BAR_WIDE_PX = 20;
const WEEKS_BAR_NARROW_PX = 16;
const WEEKS_BAR_GAP_PX = 4;
const WEEKS_COLUMN_MIN_PX = 132;
const WEEKS_COLUMN_PADDING_PX = 16;
const WEEKS_GRID_LEVELS = [1, 2, 3];
const WEEKS_ROUND_STEPS = [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
const WEEKS_AMOUNT_COLLISION_PX = 13;
const WEEKS_SCALE_STEPS = 3;
const WEEKS_SCALE_BASE = 10;
const WEEKS_AXIS_LABEL_DROP_PX = 4;
const WEEKS_BAR_CORNER_PX = 4;
const WEEKS_BUDGET_TICK_OVERHANG_PX = 3;
const WEEKS_AMOUNT_GAP_PX = 5;
const WEEKS_BASELINE_INSET_PX = 0.5;
function weeksEuros(value) {
  return rkFormatNbsp(formatNumber(Math.round(value)) + ' €');
}
function budgetShiftedDate(iso, days) {
  const date = new Date(iso + 'T12:00:00');
  date.setDate(date.getDate() + (days || 0));
  return date;
}
function budgetWeekDates(week) {
  const monday = budgetShiftedDate(week.lundi);
  const sunday = budgetShiftedDate(week.lundi, BUDGET_DAYS_PER_WEEK - 1);
  return rkFormatNbsp(
    monday.getDate() +
      (monday.getMonth() === sunday.getMonth() ? '' : ' ' + RK_MONTHS_SHORT[monday.getMonth()]) +
      ' – ' +
      sunday.getDate() +
      ' ' +
      RK_MONTHS_SHORT[sunday.getMonth()]
  );
}
function budgetShortName(name) {
  return String(name).split(' et ')[0];
}
function budgetRoundStep(value) {
  const power = Math.pow(WEEKS_SCALE_BASE, Math.floor(Math.log10(value)));
  const multiplier = WEEKS_ROUND_STEPS.find((candidate) => candidate * power >= value);
  return multiplier * power;
}
function weeksColumnMinWidth(maxBars, barWidth) {
  return Math.max(
    WEEKS_COLUMN_MIN_PX,
    maxBars * (barWidth + WEEKS_BAR_GAP_PX) - WEEKS_BAR_GAP_PX + WEEKS_COLUMN_PADDING_PX
  );
}
function budgetWeeksScale(weeks) {
  let max = 1;
  let maxBars = 1;
  weeks.forEach((week) => {
    let count = 0;
    (week.cats || []).forEach((category) => {
      if (category.depense > BUDGET_TOLERANCE_EUR) {
        count++;
        max = Math.max(max, category.depense, category.budget || 0);
      }
    });
    maxBars = Math.max(maxBars, count);
  });
  return { max, maxBars };
}
function buildWeeksAxis(step, toY) {
  const axis = svg('svg', {
    class: 'bsg-axe',
    width: WEEKS_AXIS_WIDTH_PX,
    height: WEEKS_CHART_HEIGHT_PX,
    'aria-hidden': 'true',
  });
  WEEKS_GRID_LEVELS.forEach((level) => {
    const label = svg('text', {
      x: WEEKS_AXIS_LABEL_X_PX,
      y: toY(level * step) + WEEKS_AXIS_LABEL_DROP_PX,
      'text-anchor': 'end',
      class: 'bsg-ax',
    });
    label.textContent = formatNumber(Math.round(level * step)) + ' €';
    axis.appendChild(label);
  });
  return axis;
}
function weekBarTooltip(category) {
  return (
    budgetShortName(category.nom) +
    ' : ' +
    formatNumber(Math.round(category.depense)) +
    ' €' +
    (category.budget > 0
      ? ' sur ' + formatNumber(Math.round(category.budget)) + ' €'
      : category.budget != null
        ? ', hors enveloppe'
        : '')
  );
}
function drawWeekBars(middle, categories, { barWidth, toY }) {
  const groupWidth = categories.length * (barWidth + WEEKS_BAR_GAP_PX) - WEEKS_BAR_GAP_PX;
  const amountSpots = [];
  categories.forEach((category, i) => {
    const barX = -groupWidth / 2 + i * (barWidth + WEEKS_BAR_GAP_PX);
    amountSpots.push(drawWeekBar(middle, category, { barX, barWidth, toY }));
  });
  return amountSpots;
}
function drawWeekBar(middle, category, { barX, barWidth, toY }) {
  const height = WEEKS_CHART_HEIGHT_PX;
  const barTop = toY(category.depense);
  const group = svg('g', {});
  const tooltip = svg('title', {});
  tooltip.textContent = weekBarTooltip(category);
  group.appendChild(tooltip);
  group.appendChild(
    svg('path', {
      d:
        'M' +
        barX +
        ',' +
        (height - 1) +
        'V' +
        (barTop + WEEKS_BAR_CORNER_PX) +
        'q0,-4 4,-4h' +
        (barWidth - 2 * WEEKS_BAR_CORNER_PX) +
        'q4,0 4,4V' +
        (height - 1) +
        'Z',
      style: 'fill:var(--' + category.couleur + ')',
      class: 'bsg-bar',
    })
  );
  if (category.budget > 0)
    group.appendChild(
      svg('line', {
        x1: barX - WEEKS_BUDGET_TICK_OVERHANG_PX,
        x2: barX + barWidth + WEEKS_BUDGET_TICK_OVERHANG_PX,
        y1: toY(category.budget),
        y2: toY(category.budget),
        class: 'bsg-env',
      })
    );
  middle.appendChild(group);
  return {
    x: barX + barWidth / 2,
    y: Math.min(barTop, category.budget > 0 ? toY(category.budget) : barTop) - WEEKS_AMOUNT_GAP_PX,
    v: category.depense,
  };
}
function placeWeekAmounts(middle, amountSpots) {
  const placed = [];
  amountSpots
    .slice()
    .sort((first, second) => second.v - first.v)
    .forEach((spot) => {
      placeWeekAmount(middle, placed, spot);
    });
}
function placeWeekAmount(middle, placed, spot) {
  const text = formatNumber(Math.round(spot.v));
  const textWidth = rkTextWidth(text);
  if (
    placed.some(
      (other) =>
        Math.abs(other.x - spot.x) < (other.w + textWidth) / 2 + 2 &&
        Math.abs(other.y - spot.y) < WEEKS_AMOUNT_COLLISION_PX
    )
  )
    return;
  placed.push({ x: spot.x, y: spot.y, w: textWidth });
  const label = svg('text', {
    x: spot.x,
    y: spot.y,
    'text-anchor': 'middle',
    class: 'bsg-v',
  });
  label.textContent = text;
  middle.appendChild(label);
}
function buildWeekCaption(week, { over, daysLeft }) {
  const caption = el('div', 'bsg-cap');
  const titleLine = el('div', 'bsg-t');
  const amountLine = el('div', 'bsg-ch');
  titleLine.appendChild(el('b', null, week.en_cours ? 'Cette semaine' : budgetWeekDates(week)));
  caption.appendChild(titleLine);
  amountLine.appendChild(el('b', null, weeksEuros(week.depense)));
  amountLine.appendChild(el('span', null, ' / ' + weeksEuros(week.budget)));
  caption.appendChild(amountLine);
  const variance = over
    ? rkGapText('+' + weeksEuros(week.trop))
    : el('span', 'rk-ecart ok', 'dans le budget');
  caption.appendChild(variance);
  if (week.en_cours)
    caption.appendChild(
      el(
        'small',
        'bsg-enc',
        daysLeft > 0 ? 'encore ' + daysLeft + (daysLeft > 1 ? ' jours' : ' jour') : 'dernier jour'
      )
    );
  return caption;
}
function buildWeekColumn(week, { barWidth, step, toY, daysLeft }) {
  const height = WEEKS_CHART_HEIGHT_PX;
  const column = el('div', 'bsg-g' + (week.en_cours ? ' cours' : ''));
  const chart = svg('svg', { width: '100%', height, 'aria-hidden': 'true' });
  const middle = svg('svg', { x: '50%', y: 0, overflow: 'visible' });
  const spentCategories = (week.cats || []).filter(
    (category) => category.depense > BUDGET_TOLERANCE_EUR
  );
  const over = week.trop >= BUDGET_TOLERANCE_EUR;
  WEEKS_GRID_LEVELS.forEach((level) => {
    chart.appendChild(
      svg('line', {
        x1: 0,
        x2: '100%',
        y1: toY(level * step),
        y2: toY(level * step),
        class: 'bsg-grille',
      })
    );
  });
  chart.appendChild(
    svg('line', {
      x1: 0,
      x2: '100%',
      y1: height - WEEKS_BASELINE_INSET_PX,
      y2: height - WEEKS_BASELINE_INSET_PX,
      class: 'bsg-base',
    })
  );
  const amountSpots = drawWeekBars(middle, spentCategories, { barWidth, toY });
  placeWeekAmounts(middle, amountSpots);
  chart.appendChild(middle);
  column.appendChild(chart);
  column.appendChild(buildWeekCaption(week, { over, daysLeft }));
  column.setAttribute(
    'aria-label',
    (week.en_cours ? 'Cette semaine, ' : '') +
      budgetWeekDates(week) +
      ' : ' +
      weeksEuros(week.depense) +
      ' sur ' +
      weeksEuros(week.budget) +
      (over ? ', ' + weeksEuros(week.trop) + ' de trop' : ', dans le budget') +
      '. ' +
      spentCategories
        .map((category) => budgetShortName(category.nom) + ' ' + weeksEuros(category.depense))
        .join(', ')
  );
  return column;
}
function buildBudgetWeeksChart(weeks, { barWidth, daysLeft }) {
  const height = WEEKS_CHART_HEIGHT_PX;
  const { max, maxBars } = budgetWeeksScale(weeks);
  const step = budgetRoundStep(max / WEEKS_SCALE_STEPS);
  const top = step * WEEKS_SCALE_STEPS;
  const toY = (value) => height - 1 - (value / top) * (height - 1 - WEEKS_CHART_TOP_PX);
  const wrap = el('div', 'bsg');
  const axis = buildWeeksAxis(step, toY);
  const columns = el('div', 'bsg-r');
  wrap.style.setProperty('--bsg-min', weeksColumnMinWidth(maxBars, barWidth) + 'px');
  wrap.mostBarsInAWeek = maxBars;
  wrap.appendChild(axis);
  weeks.forEach((week) => {
    columns.appendChild(buildWeekColumn(week, { barWidth, step, toY, daysLeft }));
  });
  wrap.appendChild(columns);
  function updateEdges() {
    const overflow = columns.scrollWidth - columns.clientWidth;
    columns.classList.toggle('g', columns.scrollLeft > 2);
    columns.classList.toggle('d', columns.scrollLeft < overflow - 2);
  }
  columns.addEventListener('scroll', updateEdges, { passive: true });
  requestAnimationFrame(() => {
    requestAnimationFrame(() => {
      columns.scrollLeft = columns.scrollWidth;
      updateEdges();
    });
  });
  return wrap;
}
function buildBudgetWeeksLegend(shown) {
  const legend = el('div', 'legende bs-leg');
  const present = {};
  shown.forEach((week) => {
    (week.cats || []).forEach((category) => {
      if (category.depense > BUDGET_TOLERANCE_EUR) present[category.nom] = 1;
    });
  });
  ((shown[shown.length - 1] || {}).cats || []).forEach((category) => {
    if (present[category.nom]) {
      const item = el('span');
      const dot = el('i');
      dot.style.background = 'var(--' + category.couleur + ')';
      item.appendChild(dot);
      item.appendChild(document.createTextNode(budgetShortName(category.nom)));
      legend.appendChild(item);
    }
  });
  const budgetKey = el('span', 'bs-rep');
  budgetKey.appendChild(el('i', 'bs-trait'));
  budgetKey.appendChild(document.createTextNode('Enveloppe'));
  legend.appendChild(budgetKey);
  return legend;
}
function renderBudgetWeeksBlock(block) {
  const card = el('div', 'carte bs' + (RK_QUIET_REFRESH ? ' calme' : ''));
  const weeks = block.semaines || [];
  const daysLeft = block.jours;
  const shown = weeks.slice(-WEEKS_SHOWN);
  const earlier = weeks.slice(0, -WEEKS_SHOWN);
  const legend = buildBudgetWeeksLegend(shown);
  let shownBarWidth = WEEKS_BAR_WIDE_PX;
  let chart = buildBudgetWeeksChart(shown, { barWidth: WEEKS_BAR_WIDE_PX, daysLeft });
  card.appendChild(legend);
  card.appendChild(chart);
  if (typeof ResizeObserver !== 'undefined')
    new ResizeObserver(() => {
      const available = chart.clientWidth - WEEKS_AXIS_WIDTH_PX;
      const fittingBarWidth =
        weeksColumnMinWidth(chart.mostBarsInAWeek, WEEKS_BAR_WIDE_PX) * shown.length <= available
          ? WEEKS_BAR_WIDE_PX
          : WEEKS_BAR_NARROW_PX;
      if (available > 0 && fittingBarWidth !== shownBarWidth) {
        shownBarWidth = fittingBarWidth;
        const redrawn = buildBudgetWeeksChart(shown, { barWidth: fittingBarWidth, daysLeft });
        card.replaceChild(redrawn, chart);
        chart = redrawn;
      }
    }).observe(legend);
  if (earlier.length) {
    card.appendChild(
      rkMoreList({
        label: 'Semaines d’avant',
        value: String(earlier.length),
        title: 'Semaines d’avant',
        className: 'bs-avant',
        fill: (area) => {
          const past = buildBudgetWeeksChart(earlier, { barWidth: WEEKS_BAR_NARROW_PX, daysLeft });
          area.append(buildBudgetWeeksLegend(earlier), past);
        },
      })
    );
  }
  rkObserveAnimations(card);
  return card;
}
ICONS['rk-ciseaux'] =
  '<circle cx="6" cy="6" r="3"/><path d="M8.12 8.12 12 12"/><path d="M20 4 8.12 15.88"/>' +
  '<circle cx="6" cy="18" r="3"/><path d="M14.8 14.8 20 20"/>';
