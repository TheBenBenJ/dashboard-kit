/*
 * Budget blocks: Budget screen and its expense sheets (openBudgetExpenseSheet…), envelopes ring,
 * weeks chart; helpers for 01d and 03b (createBudgetToggle, openRecentExpenseSheet, bankCircle…).
 * Needs core/ and arc (01e).
 */
/** Below this many euros an amount counts as zero: what is left of a sum of cents. */
const BUDGET_ZERO_EUR = 0.005;
/**
 * Amounts under this many euros are noise: an overrun this small still counts as within the
 * budget, a spend this small does not show an envelope.
 */
const BUDGET_TOLERANCE_EUR = 0.5;
/** A whole in percent: a full gauge, and the factor from a share to a percentage. */
const BUDGET_PERCENT = 100;
const BUDGET_PENDING_TEXT = '…';
const BUDGET_SAVE_FAILED_TEXT = 'Pas enregistré, réessaie';
/** How long a failed switch shows its error before it settles back. */
const BUDGET_TOGGLE_FAIL_MS = 2500;
/**
 * Saves on the page server whether a budget line counts in its table's total.
 *
 * @param {Object} budgetLine - wire row with `groupe` and `libelle`
 * @param {boolean} counted - the new state of the line
 * @returns {Promise<boolean>} true when the server saved it; rejects when it cannot be reached
 */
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
/**
 * The switch « Compter … dans le total » of a budget line (01d tables): saved on the server
 * (POST /budget), reverted with an error on failure, read-only away from the page server.
 *
 * @param {Object} budgetLine - wire row with `groupe`, `libelle`, `compte`
 * @param {HTMLElement} row - the table row, marked `hors` when the line is not counted
 * @param {() => void} recount - recomputes the table total
 * @returns {HTMLButtonElement}
 */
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
      ? 'Réglable sur le Mac ou par Tailscale'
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
/** The picto of an envelope, by its name. */
const ENVELOPE_ICONS = [
  { pattern: /aliment/i, icon: 'rk-assiette' },
  { pattern: /paris/i, icon: 'rk-trophee' },
  { pattern: /sortie|loisir/i, icon: 'sparkles' },
  { pattern: /shopping/i, icon: 'rk-sac' },
  { pattern: /abonnement/i, icon: 'refresh' },
  { pattern: /transport|voyage/i, icon: 'voiture' },
  { pattern: /sant/i, icon: 'sante' },
  { pattern: /hors budget/i, icon: 'euro' },
  { pattern: /divers/i, icon: 'plus' },
  // fuel and charging: the Car cost pictos, for a fixed expense seen in Bankin' transactions
  { pattern: /carburant/i, icon: 'rk-carburant' },
  { pattern: /borne|recharge/i, icon: 'rk-eclair' },
];
/**
 * The picto of an envelope or budget category ('budget' when none matches).
 *
 * @param {string} name
 * @returns {string} an icon name for createIcon
 */
function envelopeIcon(name) {
  return (ENVELOPE_ICONS.find((rule) => rule.pattern.test(name)) || { icon: 'budget' }).icon;
}
/*
 * Budget envelopes: one ring, the same as « Tes charges fixes », over the week or the month,
 * animated on appearance; an envelope at 0 € with no spending is hidden; budgets are set in a
 * sheet.
 */
/** The text of the two lines inside the ring gets smaller past these lengths. */
const ENVELOPE_LONG_AMOUNT_CHARS = 5;
const ENVELOPE_VERY_LONG_AMOUNT_CHARS = 8;
const ENVELOPE_LONG_BUDGET_CHARS = 9;
/** Baselines of the two lines inside the ring, in the ring's SVG units. */
const ENVELOPE_AMOUNT_Y = 62;
const ENVELOPE_BUDGET_Y = 76;
/** Each arc of the ring starts its animation this much after the previous one. */
const ENVELOPE_ARC_DELAY_MS = 90;
/**
 * Whole euros for the envelopes ring and legend, where cents would only crowd the figures.
 *
 * @param {number} value
 * @returns {string}
 */
function envelopeEuros(value) {
  return formatNumber(Math.round(value)) + ' €';
}
/** Totals over the capped envelopes (and Hors budget) for one period. */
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
/**
 * « +20 € de trop » or « Dans le budget », then the margin and the days left, like « Tes semaines
 * contre le budget » and the summary title.
 */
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
/** An envelope shows when something was spent or it has a budget. */
function envelopeIsVisible(line, periodId) {
  const spend = line[periodId];
  return (
    spend.depense >= BUDGET_TOLERANCE_EUR ||
    (!line.hors && (spend.budget == null ? false : spend.budget > 0))
  );
}
/**
 * One legend row in fixed columns: dot and name, the bar (the envelope itself: full = the budget,
 * no black limit mark), spent, budget (« hors enveloppe » for 0 €, not « sur 0 € »), and the
 * overrun only when an envelope is exceeded; the margin is in the tooltip.
 */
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
/**
 * The Budget ring as on the phone: a small ring with its figures inside, the list beside it; arcs
 * animated one after the other.
 *
 * @param {HTMLElement} donut - from rkRenderDonut: its two centre texts (spent, then « sur … »)
 */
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
/** Draws the status and the ring of one period into the block's parts. */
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
  // same ring and legend as « Tes charges fixes »;
  // an uncapped envelope is listed without counting toward the total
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
/**
 * Renders the enveloppes block: the week / month switch, the status, « Régler » on the page
 * server, and the ring with its legend.
 *
 * @param {EnvelopesBlock} block
 * @returns {HTMLElement}
 */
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
  if (SYNC_ENABLED)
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
/** The picto of a bank category, before falling back to the envelope pictos. */
const BANK_ICONS = [
  { pattern: /logement/i, icon: 'rk-porte' },
  { pattern: /^voiture$/i, icon: 'voiture' },
  { pattern: /équipement|equipement/i, icon: 'mac' },
  { pattern: /^pro$/i, icon: 'freelance' },
  { pattern: /^abonnements$/i, icon: 'refresh' },
  { pattern: /rentr|revenu|salaire/i, icon: 'rk-pieces' },
  { pattern: /^santé$/i, icon: 'sante' },
];
/**
 * The picto of a bank category: the bank's own groups first, then the envelope pictos, so a
 * category named like an envelope looks the same everywhere.
 *
 * @param {string} name
 * @returns {string} an icon name for createIcon
 */
function bankIcon(name) {
  const rule = BANK_ICONS.find((candidate) => candidate.pattern.test(name));
  return rule ? rule.icon : envelopeIcon(name);
}
/**
 * The round picto of a budget category on its colour (03b uses it in sheets too).
 *
 * @param {string} name - category name, picks the picto
 * @param {string} [color] - a colour token without `--` (default rk-bleu)
 * @param {string} [extraClass]
 * @returns {HTMLSpanElement}
 */
function bankCircle(name, color, extraClass) {
  const circle = el('span', 'bk-rond' + (extraClass ? ' ' + extraClass : ''));
  circle.style.setProperty('--bk-c', 'var(--' + (color || 'rk-bleu') + ')');
  if (color === 'rk-hors-budget') circle.classList.add('clair');
  circle.appendChild(createIcon(bankIcon(name)));
  return circle;
}
/** « 1 234,50 € » with no-break spaces and a true minus sign; `decimals` 0 drops the cents. */
function bankFormatEuros(value, decimals) {
  const amount = Math.abs(value) < BUDGET_ZERO_EUR ? 0 : value;
  return rkFormatNbsp(
    (amount < 0 ? '−' : '') + formatNumber(Math.abs(amount), decimals === 0 ? 0 : 2) + ' €'
  );
}
/** The envelopes sheet closes itself this long after a successful save. */
const ENVELOPE_SAVED_CLOSE_MS = 1500;
/** Saves the changed budgets one after the other (POST /budget-envelope), then closes. */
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
/**
 * Opens the sheet where the monthly budget of each envelope is set, from « Régler » on the month
 * card and the envelopes block, and from « Modifier les catégories ». Empty means no limit.
 *
 * @param {Array<BudgetCategoryMeta|EnvelopeRow>} envelopes - `budget_mois` is updated on save
 */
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
/**
 * The monthly budget field of one envelope; empty when the envelope has no limit.
 *
 * @param {BudgetCategoryMeta|EnvelopeRow} envelope
 * @returns {HTMLInputElement}
 */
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
/**
 * Fills the envelopes sheet: one field per capped envelope (Hors budget has no limit to set), the
 * hint and the status line.
 *
 * @param {Array<BudgetCategoryMeta|EnvelopeRow>} envelopes
 * @param {HTMLElement} panel - the sheet's content area
 * @param {{fields: Array<{envelope: BudgetCategoryMeta|EnvelopeRow, input: HTMLInputElement}>, status: HTMLElement}} state
 */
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
/**
 * What the expense sheets need from the budget block that opened them. They live at module level so
 * that another table of expenses can open the same sheets with its own context.
 *
 * @typedef {Object} BudgetSheetContext
 * @property {MonthlyBudgetBlock} block - the budget_mois block (categories, fixed groups, `auj`)
 * @property {Array<BudgetPeriodView>} months - `block.mois`: a moved expense is written back here
 * @property {Array<BudgetPeriodView>} weeks - `block.semaines`: same
 * @property {boolean} direct - served by the page server, so expenses can be changed
 * @property {(route: string, body: Object) => Promise<boolean>} post - POST helper, budgetPostJson
 * @property {() => void} rerender - redraws the block after a change
 * @property {Array<string>} [budgeted] - categories with an envelope, taken once when the block
 *   renders; only the block's own cards read it (spent against budget), the sheets do not
 */
/**
 * The category sheet an expense sheet returns to after an action.
 *
 * @typedef {Object} BudgetSheetOrigin
 * @property {string} name - category name, the sheet title
 * @property {Array<BudgetOperation>} ops - the operations listed in it
 * @property {BudgetPeriodView} period - the month or week shown
 * @property {() => void} [back] - where an action returns when the sheet was not opened from a
 *   category (« Tes dernières dépenses »): called in place of reopening the category sheet
 * @property {() => void} [reopen] - the sheet the category picker was opened from, when it is not
 *   the expense sheet (a Bankin' movement): shown again when the current category is picked
 */
/** « Compter en » offers the month of the expense and the six after it. */
const BUDGET_PICKER_MONTHS = 7;
const MONTHS_PER_YEAR = 12;
/** Days in a week; the budget's weeks start on Monday. */
const BUDGET_DAYS_PER_WEEK = 7;
/** A month id is "YYYY-MM": its length, the length of its year, where its month number starts. */
const BUDGET_MONTH_ID_CHARS = 7;
const BUDGET_YEAR_CHARS = 4;
const BUDGET_MONTH_NUMBER_AT = 5;
/**
 * The month an ISO date falls in, as the id of the block's months.
 *
 * @param {string} isoDate - "YYYY-MM-DD" (or already "YYYY-MM")
 * @returns {string} "YYYY-MM"
 */
function budgetMonthId(isoDate) {
  return isoDate.slice(0, BUDGET_MONTH_ID_CHARS);
}
/**
 * The year of a month id or ISO date, to compare it with the year being shown.
 *
 * @param {string} isoDate - "YYYY-MM" or "YYYY-MM-DD"
 * @returns {number}
 */
function budgetYearOf(isoDate) {
  return +isoDate.slice(0, BUDGET_YEAR_CHARS);
}
/**
 * The month number of a month id, to walk the months that follow it.
 *
 * @param {string} isoDate - "YYYY-MM" or "YYYY-MM-DD"
 * @returns {number} 1 to 12
 */
function budgetMonthNumber(isoDate) {
  return +isoDate.slice(BUDGET_MONTH_NUMBER_AT, BUDGET_MONTH_ID_CHARS);
}
/**
 * The day of the week counted from Monday, as the budget's weeks are (Date#getDay counts from
 * Sunday).
 *
 * @param {Date} date
 * @returns {number} 0 for Monday to 6 for Sunday
 */
function budgetWeekdayIndex(date) {
  return (date.getDay() + BUDGET_DAYS_PER_WEEK - 1) % BUDGET_DAYS_PER_WEEK;
}
/**
 * Money spent by one operation: an expense is a negative amount on the wire.
 *
 * @param {BudgetOperation} op
 * @returns {number} positive for an expense
 */
function budgetSpent(op) {
  return -op.m;
}
/** Money spent by a list of operations; a hidden expense does not count. */
function budgetSumSpent(ops) {
  return ops.reduce((sum, op) => (op.cache ? sum : sum + budgetSpent(op)), 0);
}
/**
 * The colour of a category or fixed-charge group, so an expense shows the colour of its envelope
 * in every list; a neutral text colour when the name is unknown.
 *
 * @param {MonthlyBudgetBlock} block
 * @param {string} name
 * @returns {string} a colour token without `--`
 */
function budgetCategoryColor(block, name) {
  const category = (block.cats || [])
    .concat(block.fixes || [])
    .find((candidate) => candidate.nom === name);
  return category ? category.couleur : 'texte-3';
}
/** A budget in euros, without cents when it is a whole number. */
function bankFormatBudget(budget) {
  return bankFormatEuros(budget, Math.abs(budget - Math.round(budget)) < BUDGET_ZERO_EUR ? 0 : 2);
}
/*
 * Expense sheets. Clicking an expense opens its sheet: amount, day and bank label, then two rows
 * with a chevron, « Compter en » (POST /expense-deferral) and « Catégorie » (colour dots, switch «
 * aussi pour les prochaines dépenses de ce marchand », POST /expense-category), then the button «
 * Masquer cette dépense » (POST /expense-visibility). A row that cannot change says why instead of
 * its value; after an action, the category sheet opens again, recalculated.
 */
/** Every copy of an expense: it appears once in its month and once in its week. */
function budgetOperationCopies(ctx, id) {
  const copies = [];
  ctx.months.concat(ctx.weeks).forEach((period) => {
    period.ops.forEach((op) => {
      if (op.id === id) copies.push(op);
    });
  });
  return copies;
}
/**
 * Moves an expense to the month it now counts in, in the block's own lists, so the page shows the
 * change before it is rebuilt. Like effet_report on the server: it counts on the first Monday of
 * the chosen month, or back on its own date in its own month; a date after today drops it.
 *
 * @param {BudgetSheetContext} ctx
 * @param {BudgetOperation} op
 * @param {string} targetMonth - "YYYY-MM"
 */
function budgetMoveOperation(ctx, op, targetMonth) {
  const originalDate = op.od || op.d;
  const template = Object.assign({}, op);
  let effectiveDate;
  if (targetMonth === budgetMonthId(originalDate)) effectiveDate = originalDate;
  else {
    // the first Monday of the target month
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
/**
 * Posts a JSON body to one of the page server's write routes.
 *
 * @param {string} route
 * @param {Object} body
 * @returns {Promise<boolean>} true when the server saved it; never rejects
 */
function budgetPostJson(route, body) {
  return fetch(route, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Dashboard': '1' },
    body: JSON.stringify(body),
  })
    .then((response) => response.json().then((json) => response.ok && json.ok))
    .catch(() => false);
}
/** « Mars », or « Mars 2027 » when the month is not in `baseYear`. */
function budgetMonthLabel(month, baseYear) {
  const monthIndex = budgetMonthNumber(month) - 1;
  const year = budgetYearOf(month);
  return rkCapitalize(RK_MONTHS[monthIndex]) + (year === baseYear ? '' : ' ' + year);
}
/** The merchant's logo, or the category picto when there is none or it fails to load. */
function budgetOperationPicture(op) {
  const picture = op.dom ? rkImg(op.dom) : createIcon(bankIcon(op.cat));
  if (op.dom)
    picture.onerror = () => {
      picture.replaceWith(createIcon(bankIcon(op.cat)));
    };
  return picture;
}
/**
 * The amount of an operation, an income marked « + » so it reads apart from the expenses.
 *
 * @param {BudgetOperation} op
 * @returns {HTMLElement}
 */
function budgetOperationAmount(op) {
  return el(
    'b',
    'bk-op-m' + (op.m > 0 ? ' plus' : ''),
    (op.m > 0 ? '+' : '') + bankFormatEuros(Math.abs(op.m))
  );
}
/** « 12 nov. » for an operation without a date: its day number and the month of the period. */
function budgetDayOfPeriod(op, period) {
  return rkFormatNbsp(op.j + ' ' + period.libelle.toLowerCase().split(' ')[0]);
}
/**
 * The day an expense was paid, whatever month it was moved to: « Compter en » tells that month.
 * Only « hier » and « aujourd’hui » are added: « il y a 2 jours » is too long for the top grid.
 *
 * @param {BudgetOperation} op
 * @param {BudgetPeriodView} period - for an operation without a date
 * @returns {string}
 */
function budgetOperationDay(op, period) {
  const date = op.od || op.d;
  if (!date) return budgetDayOfPeriod(op, period);
  const relative = rkShortDate(date, 'rel');
  return rkShortDate(date) + (/^(aujourd|hier)/.test(relative) ? ' · ' + relative : '');
}
/**
 * The month an expense belongs to and the month it counts in now ("YYYY-MM").
 *
 * @param {BudgetOperation} op
 * @returns {{original: string, current: string}}
 */
function budgetOperationMonths(op) {
  const original = budgetMonthId(op.od || op.d || '');
  return {
    original,
    current: op._targetMonth || (op.od ? budgetMonthId(op.d) : original),
  };
}
/** Newest first; on the same day, the biggest expense first. */
function budgetCompareOperations(opA, opB) {
  return (opB.d || '').localeCompare(opA.d || '') || opB.j - opA.j || opA.m - opB.m;
}
/** The summary on top of a category sheet: its round picto, spent / budget, operation count. */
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
/** One expense of a category sheet; on the page server it opens the expense's action sheet. */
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
/**
 * Opens the sheet of a category: the summary on top, then its operations in one list per day,
 * hidden ones last under « Masquées ».
 *
 * @param {BudgetSheetContext} ctx
 * @param {BudgetSheetOrigin} origin - the category, its operations and the period shown
 */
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
/**
 * The heading of a day in a category sheet: the month an expense was moved to, its long date, or
 * its day of the period when it has no date.
 *
 * @param {BudgetOperation} op
 * @param {BudgetPeriodView} period
 * @returns {string}
 */
function budgetOperationDayLabel(op, period) {
  return op._countedIn
    ? 'Compté en ' + op._countedIn.toLowerCase()
    : op.d
      ? rkShortDate(op.d, 'jour')
      : budgetDayOfPeriod(op, period);
}
/**
 * Appends operations already sorted newest first, one list per day under its heading.
 *
 * @param {HTMLElement} panel - the sheet's content area
 * @param {Array<BudgetOperation>} ops
 * @param {{ctx: BudgetSheetContext, origin: BudgetSheetOrigin}} sheet - what a row opens
 */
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
/**
 * Fills a category sheet: the visible operations by day, then the hidden ones under « Masquées »,
 * so a hidden expense can still be found and shown again.
 *
 * @param {BudgetSheetContext} ctx
 * @param {HTMLElement} panel - the sheet's content area
 * @param {BudgetSheetOrigin} origin - the category, its sorted operations and the period
 */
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
/**
 * After an action on an expense: redraws the block, then goes back where the sheet came from
 * (the category sheet, recalculated, or the caller's own return).
 *
 * @param {BudgetSheetContext} ctx
 * @param {BudgetSheetOrigin} origin
 */
function budgetReturnToCategory(ctx, origin) {
  ctx.rerender();
  if (origin.back) origin.back();
  else openBudgetCategorySheet(ctx, origin);
}
/**
 * The sheet context of the Budget block drawn on the page: « Tes dernières dépenses » opens its
 * expenses with it, so the categories, the server calls and the redrawn block are the same.
 *
 * @type {BudgetSheetContext|null}
 */
let budgetPageContext = null;
/**
 * Opens the expense sheet for a row of « Tes dernières dépenses », as a click on an expense of a
 * category does. The block's own copy of the expense is used when it holds one, so the block
 * follows the change; an expense moved to a coming month is not in the block and the row's
 * operation stands in. After an action the sheet closes and `onDone` redraws the row.
 *
 * @param {BudgetOperation} rowOp - the row's operation (`ops` of the table block)
 * @param {(op: BudgetOperation) => void} onDone - receives the row's operation, brought up to date
 * @param {string} [tableTitle] - the sheet's subtitle, the table the row belongs to
 * @returns {boolean} false when there is no Budget block to work with, or the page is read-only
 */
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
/** « Compter en »: opens the month picker when the expense can move, otherwise says why not. */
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
/** « Catégorie »: opens the category picker for an expense; an income has no envelope. */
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
/** « Masquer / Réafficher cette dépense »: saved on the server, then back to the category. */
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
/**
 * Opens the sheet of an expense: its facts, « Compter en », « Catégorie » and « Masquer cette
 * dépense ». After an action, the category sheet `origin` opens again.
 *
 * @param {BudgetSheetContext} ctx
 * @param {BudgetOperation} op - the expense, one of the block's own operations
 * @param {BudgetSheetOrigin} origin - the category sheet to return to
 */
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
/**
 * Fills the sheet of an expense like the Bankin' movement sheet: amount and day on top, then
 * label/value rows, the changeable ones with a chevron, and the status note.
 *
 * @param {HTMLElement} panel - the sheet's content area
 * @param {{ctx: BudgetSheetContext, op: BudgetOperation, origin: BudgetSheetOrigin, status: HTMLElement}} sheet
 */
function fillBudgetExpenseSheet(panel, { ctx, op, origin, status }) {
  rkSheetRows(panel, [
    { label: 'Montant', value: (op.m > 0 ? '+' : '') + bankFormatEuros(op.m) },
    { label: 'Jour', value: budgetOperationDay(op, origin.period) },
    { label: 'Libellé de la banque', value: op.lib },
    budgetCountInRow(ctx, op, origin),
    budgetCategoryRow(ctx, op, origin),
    op.remb ? budgetRefundRow(ctx, op, origin) : null,
  ]);
  panel.appendChild(status);
}
/**
 * Opens « Compter en »: the month of the expense and the six after it, the current one ticked.
 * Picking another month saves it on the server, moves the expense in the block and returns to the
 * category sheet; picking the current one goes back to the action sheet.
 *
 * @param {BudgetSheetContext} ctx
 * @param {BudgetOperation} op
 * @param {BudgetSheetOrigin} origin
 */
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
/**
 * What the « Compter en » picker works with, taken once when it opens.
 *
 * @typedef {Object} BudgetMonthPicker
 * @property {BudgetSheetContext} ctx
 * @property {BudgetOperation} op
 * @property {BudgetSheetOrigin} origin
 * @property {{original: string, current: string}} countMonth - from budgetOperationMonths
 * @property {number} year - year of the expense's own month
 * @property {number} month - the expense's own month, 1 to 12
 */
/**
 * Fills « Compter en » with the expense's month and the six after it, the month it counts in now
 * ticked, and the status line the choice reports to.
 *
 * @param {HTMLElement} panel - the sheet's content area
 * @param {BudgetMonthPicker} picker
 */
function fillBudgetMonthPicker(panel, picker) {
  const { countMonth, year, month } = picker;
  const status = el('p', 'note bk-op-st');
  const choices = [];
  for (let k = 0; k < BUDGET_PICKER_MONTHS; k++) {
    const targetYear = year + Math.floor((month - 1 + k) / MONTHS_PER_YEAR);
    const monthIndex = (month - 1 + k) % MONTHS_PER_YEAR;
    const target = targetYear + '-' + ('0' + (monthIndex + 1)).slice(-2);
    choices.push({
      title: budgetMonthLabel(target, year),
      subtitle: k === 0 ? 'le mois de la dépense' : null,
      selected: target === countMonth.current,
      onSelect: () => {
        budgetPickMonth(picker, { target, status });
      },
    });
  }
  panel.appendChild(rkChoiceList(choices, { label: 'Compter en' }));
  panel.appendChild(status);
}
/**
 * A month picked in « Compter en »: the current one goes back to the action sheet; another is
 * saved on the server, then the expense moves in the block and the category sheet opens again.
 *
 * @param {BudgetMonthPicker} picker
 * @param {{target: string, status: HTMLElement}} choice - the picked "YYYY-MM" and the status line
 */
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
/** Every category an expense can take: the envelopes, the fixed-charge-only groups (Logement,
 * Banque), then Hors budget. */
function budgetCategoryChoices(block) {
  const categories = block.cats || [];
  const offBudget = categories.filter((k) => k.hors);
  const envelopes = categories.filter((k) => !k.hors);
  const fixedOnly = (block.fixes || []).filter((k) => k.seule);
  return envelopes.concat(fixedOnly, offBudget);
}
/** Gives an expense and its copies a new category; a fixed-charge-only group makes it fixed. */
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
/** The « aussi pour les prochaines dépenses de ce marchand » switch: `choice.forMerchant`. */
function setupBudgetMerchantSwitch(merchantSwitch, choice) {
  merchantSwitch.onclick = () => {
    choice.forMerchant = !choice.forMerchant;
    merchantSwitch.setOn(choice.forMerchant);
  };
}
/**
 * Opens « Catégorie »: every category with its colour dot, the current one ticked, and a switch to
 * apply the choice to the merchant's next expenses. Picking another category saves it on the
 * server and returns to the category sheet; picking the current one goes back to the action sheet.
 *
 * @param {BudgetSheetContext} ctx
 * @param {BudgetOperation} op
 * @param {BudgetSheetOrigin} origin
 */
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
/**
 * What the « Catégorie » picker works with; `choice.forMerchant` follows the merchant switch.
 *
 * @typedef {Object} BudgetCategoryPicker
 * @property {BudgetSheetContext} ctx
 * @property {BudgetOperation} op
 * @property {BudgetSheetOrigin} origin
 * @property {{forMerchant: boolean}} choice
 */
/**
 * Fills « Catégorie »: one row per category, then the merchant switch, then the status line the
 * choice reports to.
 *
 * @param {HTMLElement} panel - the sheet's content area
 * @param {BudgetCategoryPicker} picker
 */
function fillBudgetCategoryPicker(panel, picker) {
  const { ctx, op, choice } = picker;
  const status = el('p', 'note bk-op-st');
  const merchantSwitch = rkMiniSwitch({
    label: 'Aussi pour les prochaines dépenses de ce marchand',
  });
  const choices = budgetCategoryChoices(ctx.block).map((category) => {
    const isCurrent = category.nom === op.cat && (category.seule ? !!op.fixe : !op.fixe);
    return {
      picture: bankCircle(category.nom, category.couleur),
      title: category.nom,
      selected: isCurrent,
      onSelect: () => {
        budgetPickCategory(picker, { category, isCurrent, status });
      },
    };
  });
  panel.appendChild(rkChoiceList(choices, { label: 'Catégorie' }));
  setupBudgetMerchantSwitch(merchantSwitch, choice);
  const merchantList = el('ul', 'rk-liste');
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
/**
 * A category picked: the current one goes back to the action sheet; another is saved on the
 * server (for the merchant's next expenses too when the switch is on), then applied in the block
 * and the category sheet opens again.
 *
 * @param {BudgetCategoryPicker} picker
 * @param {{category: Object, isCurrent: boolean, status: HTMLElement}} pick
 */
function budgetPickCategory({ ctx, op, origin, choice }, { category, isCurrent, status }) {
  if (isCurrent) {
    if (origin.reopen) origin.reopen();
    else openBudgetExpenseSheet(ctx, op, origin);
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
/*
 * The Budget screen, Bankin' style: the month with ‹ ›, the month card (spent in large type, a
 * thick bar and its %, Budget and Restant, the cumulative curve against the previous month and the
 * budget) with its thick ring, then the list by category (Entrées / Sorties / Récurrences). An
 * exception to the charter, documented in DESIGN_SYSTEM.md: colour dots, coloured amounts, cells
 * inside the month card. Data: the budget_mois block.
 */
/** Size of the cumulative curve and its plot padding, in SVG pixels. */
const BUDGET_CURVE_HEIGHT_PX = 170;
const BUDGET_CURVE_MIN_WIDTH_PX = 260;
const BUDGET_CURVE_FALLBACK_WIDTH_PX = 320;
const BUDGET_CURVE_PADDING_PX = { left: 6, right: 52, top: 12, bottom: 24 };
/** The highest value stays just under the top of the curve. */
const BUDGET_CURVE_HEADROOM = 1.04;
/** Spending this far over the budget adds a level above it. */
const BUDGET_CURVE_EXTRA_LEVEL_RATIO = 1.25;
/** Closer than this, the levels between the budget and zero lose their amount. */
const BUDGET_CURVE_CROWDED_PX = 54;
/** The curve is redrawn when its box changes width by more than this. */
const BUDGET_CURVE_RESIZE_STEP_PX = 4;
/** A single known day still draws a line: this short a step to the right of it. */
const BUDGET_CURVE_SINGLE_DAY_STEP_PX = 0.01;
/** Between zero and the budget, the levels split it in this many equal steps (its thirds). */
const BUDGET_CURVE_LEVEL_STEPS = 3;
/** Amounts sit this far below their level's line, so the line runs through their middle. */
const BUDGET_CURVE_LABEL_DROP_PX = 4;
/** Baseline of the day labels, above the bottom of the curve. */
const BUDGET_CURVE_DAY_LABEL_RISE_PX = 6;
/** Radius of the dot on today's spending. */
const BUDGET_CURVE_TODAY_DOT_PX = 4;
const BUDGET_WEEK_TICKS = [1, 2, 3, 4, 5, 6, 7];
const BUDGET_MONTH_TICKS = [1, 5, 10, 15, 20, 25, 30];
const BUDGET_WEEKDAY_LETTERS = 'LMMJVSD';
/** Analysis ring, in SVG units of its 200 × 200 view box. */
const BUDGET_RING = { size: 200, center: 100, radius: 80 };
/** Segments overlap by this angle so no gap shows between them. */
const BUDGET_RING_OVERLAP_RAD = 0.008;
/** A full ring stops just short of a full turn, which an SVG arc cannot draw. */
const BUDGET_RING_FULL_GAP_RAD = 0.001;
/** A segment gets its picto from this share of the ring. */
const BUDGET_RING_ICON_MIN_SHARE = 0.06;
/** Pictos sit on a circle of this radius, in % of the ring box, around its centre (50 %). */
const BUDGET_RING_ICON_RADIUS_PCT = 40;
const BUDGET_RING_CENTER_PCT = 50;
/** Under the ring's total, which also counts the fixed charges and what is off budget. */
const BUDGET_RING_CENTER_LABEL = 'Tout compris';
/** Day-by-day cumulative spending; null before tracking started and after today. */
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
/** The expenses that count against the envelopes: visible, not fixed, in a budgeted category. */
function budgetEnvelopeOperations(ctx, period) {
  return period.ops.filter(
    (op) => !op.cache && op.sens === 's' && !op.fixe && ctx.budgeted.indexOf(op.cat) >= 0
  );
}
/**
 * The total budget of a period, the sum of its envelopes, which the month card and the analysis
 * both compare spending with.
 *
 * @param {BudgetPeriodView} period
 * @returns {number} in euros
 */
function budgetTotal(period) {
  let sum = 0;
  for (const category in period.budgets) sum += period.budgets[category];
  return sum;
}
/** A cumulative curve: its line, and the area under it up to the last known day. */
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
/** The horizontal levels of the curve (the budget, its thirds, zero) and their amounts. */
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
/**
 * The amount of a level of the curve, in the right margin; the budget's own level stands out.
 *
 * @param {number} level - in euros
 * @param {{width: number, lineY: number, budget: number}} place - SVG width, the level's y
 * @returns {SVGTextElement}
 */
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
/** The day labels under the curve: every day of a week, every five days of a month. */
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
/**
 * Draws (or redraws) the cumulative curve of a period in `box`, at the box's width: spending day
 * by day against the budget, with the previous period for comparison.
 *
 * @param {HTMLElement} box
 * @param {{ctx: BudgetSheetContext, period: BudgetPeriodView, previous: BudgetPeriodView|null,
 *   budget: number, state: string}} curve - `state` is the card's 'ok' or 'trop'
 */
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
/**
 * What the curve shows, for a screen reader: the period, the one it is compared with, the budget.
 *
 * @param {BudgetPeriodView} period
 * @param {BudgetPeriodView|null} previous
 * @param {number} budget - in euros
 * @returns {string}
 */
function budgetCurveAriaLabel(period, previous, budget) {
  return (
    'Dépensé cumulé jour par jour, ' +
    period.libelle.toLowerCase() +
    (previous ? ', comparé à ' + previous.libelle.toLowerCase() : '') +
    ', budget ' +
    bankFormatEuros(budget, 0)
  );
}
/**
 * The amount spent in large type, the « € » apart so the figures carry the weight.
 *
 * @param {number} spent
 * @returns {HTMLElement}
 */
function buildBudgetHeroAmount(spent) {
  const amount = el('div', 'bk-gros');
  const digits = bankFormatEuros(spent).replace(/[\s\u00a0]€$/, '');
  amount.appendChild(el('b', null, digits));
  amount.appendChild(el('span', null, ' €'));
  return amount;
}
/**
 * The label under the amount, which says which period it covers (this week or month, or a past
 * one, with the day tracking started when it started late).
 *
 * @param {BudgetPeriodView} period
 * @returns {string}
 */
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
/**
 * Elapsed share of the current period (0–100) for the pace mark on a spending gauge, or null on a
 * past period.
 *
 * @param {BudgetPeriodView} period
 * @returns {number|null}
 */
function budgetPeriodPacePercent(period) {
  if (!period || !period.aujourdhui || !period.jours) return null;
  const pct = (period.aujourdhui / period.jours) * BUDGET_PERCENT;
  return pct > 0 && pct < BUDGET_PERCENT ? pct : null;
}
/**
 * Neutral frosted spending gauge. Up to 100 % it fills proportionally with a subtle pace tick on
 * the current period; above 100 % it rescales to the total spent, marks the 100 % budget cap and
 * hatches the overrun neutrally instead of saturating a solid blue bar.
 *
 * @param {number} percent - spent against the budget
 * @param {{pacePercent?: number|null}} [options]
 * @returns {HTMLElement}
 */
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
/**
 * The spending gauge of the hero card and its percentage at the end of the bar.
 *
 * @param {number} percent - spent against the budget
 * @param {BudgetPeriodView} period
 * @returns {HTMLElement}
 */
function buildBudgetHeroGauge(percent, period) {
  const wrapper = el('div', 'rk-viz bk-prog');
  const row = el('div', 'rk-prog-r');
  row.appendChild(buildBudgetGauge(percent, { pacePercent: budgetPeriodPacePercent(period) }));
  row.appendChild(el('b', null, formatNumber(Math.round(percent)) + ' %'));
  wrapper.appendChild(row);
  return wrapper;
}
/** Budget (with « Régler » on the page server) and Restant, or « Dépassé de ». */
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
/** « Cette semaine »: spent / budget, overrun and days left, on the current month only. */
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
/**
 * The legend of the current curve; a past week is named by its first day, like the week before.
 *
 * @param {BudgetPeriodView} period
 * @returns {string}
 */
function budgetPeriodLegendText(period) {
  return period.semaine && !period.aujourdhui
    ? 'Semaine du ' + period.libelle.split(' – ')[0]
    : period.libelle;
}
/**
 * The legend of the comparison curve, with the day tracking started when a month began late, so
 * a short curve is not read as a cheap month.
 *
 * @param {BudgetPeriodView} period
 * @param {BudgetPeriodView} previous
 * @returns {string}
 */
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
/**
 * The legend under the curve: this period, the previous one when it is drawn, the budget line.
 *
 * @param {BudgetPeriodView} period
 * @param {BudgetPeriodView|null} previous
 * @returns {HTMLElement}
 */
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
/** The cumulative curve of the month card, its title and legend; redrawn when the box resizes. */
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
/**
 * What the month card says beside its ring: spent in large type, the gauge, Budget and Restant,
 * this week's strip and the cumulative curve.
 *
 * @param {BudgetSheetContext} ctx
 * @param {BudgetPeriodView} period
 * @param {BudgetPeriodView|null} previous - the period before, drawn for comparison
 * @returns {HTMLElement}
 */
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
/**
 * The inside of the full-width « Ton mois » card: the ring of everything spent on the left, the
 * figures and the curve on the right.
 *
 * @param {BudgetSheetContext} ctx
 * @param {BudgetPeriodView} period
 * @param {BudgetPeriodView|null} previous
 * @returns {HTMLElement}
 */
function buildBudgetMonthContent(ctx, period, previous) {
  const content = el('div', 'rk-contenu bk-ana-in');
  const rows = budgetAnalysisRows(ctx, 's', period);
  content.appendChild(buildBudgetAnalysisRing(rows, budgetRowsTotal(rows)));
  content.appendChild(buildBudgetFigures(ctx, period, previous));
  return content;
}
/*
 * An analysis row keeps the wire shape of a category (`nom`, `couleur`) plus its total `v` and its
 * operations, the hidden ones apart (`caches`); a recurring debit row has `rec` and `groupe`.
 */
/** Recurring debits, one row per debit, biggest first. */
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
/**
 * The rows of the analysis by category, biggest first.
 *
 * @param {BudgetSheetContext} ctx
 * @param {'e'|'s'|'r'} direction - income, spending or recurring debits
 * @param {BudgetPeriodView} period
 * @returns {Array<Object>}
 */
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
/** The total of the analysis; a row that a refund turned negative counts for nothing. */
function budgetRowsTotal(rows) {
  return rows.reduce((sum, row) => sum + Math.max(0, row.v), 0);
}
/**
 * Adds an operation to its analysis row, creating the row the first time its name comes up; a
 * hidden operation is kept apart, and an entry without `op` only makes sure the row exists, so an
 * envelope with no spending is still listed.
 *
 * @param {{byName: Object, order: Array<string>}} rows - rows by name, names in first-seen order
 * @param {{name: string, color: string, op?: BudgetOperation, amount?: number}} entry
 */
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
/** The name that picks the picto of an analysis row: a debit takes its group's. */
function budgetAnalysisIcon(row) {
  return row.groupe || row.nom;
}
/**
 * The analysis ring, drawn like the other rings of the app (rkAnneau: arcs on the --surface-2
 * track, same colours) with contiguous square-ended segments: at this thickness round ends
 * overlapped into bubbles. No dark gap between segments.
 */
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
/**
 * One segment of the analysis ring and, when it is wide enough to hold one, its picto on the ring.
 *
 * @param {{glass: object, donut: HTMLElement}} parts - the arcs' layer (`ringGlassLayer`) and the
 *   ring's box (pictos)
 * @param {Object} row - an analysis row (`v`, `couleur`, `nom`)
 * @param {{start: number, total: number, overlap: boolean}} place - where the segment starts, as a
 *   share of the turn, the ring's total, and whether segments overlap (more than one)
 * @returns {number} where the next segment starts
 */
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
/**
 * The small line under an analysis row: its share of the total, then its count or, for a
 * recurring debit, its day and payee.
 *
 * @param {Object} row - an analysis row
 * @param {number} total - of the whole analysis
 * @returns {string}
 */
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
/**
 * The list by category, the empty ones behind one line that opens them in a sheet. A category opens its sheet, a recurring debit goes to the timeline of debits (« frise »).
 *
 * @param {BudgetSheetContext} ctx
 * @param {{period: BudgetPeriodView, rows: Array<Object>, total: number}} analysis
 * @returns {DocumentFragment}
 */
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
/**
 * One row of the analysis list: picto, name, share and count, amount.
 *
 * @param {BudgetSheetContext} ctx
 * @param {Object} row - an analysis row (`nom`, `couleur`, `v`, `ops` or `rec`)
 * @param {{period: BudgetPeriodView, total: number}} analysis
 * @returns {HTMLElement}
 */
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
/**
 * The « Par catégorie » card: income, spending or recurring debits, one row per category. The
 * switch writes `view.direction`, which outlives a redraw of the block.
 *
 * @param {BudgetSheetContext} ctx
 * @param {BudgetView} view
 * @param {BudgetPeriodView} period
 * @returns {HTMLElement}
 */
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
/**
 * The periods the view walks through with ‹ ›: the months or the weeks.
 *
 * @param {BudgetSheetContext} ctx
 * @param {BudgetView} view
 * @returns {Array<BudgetPeriodView>}
 */
function budgetCurrentList(ctx, view) {
  return view.span === 'mois' ? ctx.months : ctx.weeks;
}
/**
 * The period controls of the month card's title: the month / week switch and the ‹ period ›
 * navigation.
 *
 * @param {BudgetSheetContext} ctx
 * @param {BudgetView} view
 * @returns {{root: HTMLElement, span: HTMLElement, prev: HTMLButtonElement,
 *   next: HTMLButtonElement, label: HTMLElement}} the parts that a render updates
 */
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
/**
 * What the budget block shows, kept across its redraws.
 *
 * @typedef {Object} BudgetView
 * @property {'mois'|'semaine'} span - months or weeks (also the key of `index`)
 * @property {{mois: number, semaine: number}} index - the period shown in each list
 * @property {'e'|'s'|'r'} direction - analysis of income, spending or recurring debits
 */
/** The latest month, its spending. */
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
/**
 * Whether the spending of a category counts in the month: it has a budget, or is off every budget.
 *
 * @param {object} category
 * @returns {boolean}
 */
function budgetIsCounted(category) {
  return category.hors || category.budget_mois != null;
}

/**
 * Renders the budget_mois block. The view state (month or week, the index shown in each, the
 * analysis direction) lives in `view` and survives the redraws that the sheets ask for through
 * `ctx.rerender`. Only the slot of the two period cards is redrawn: the row of cards that
 * `rkLayoutBudgetTop` adds under it stays intact.
 *
 * @param {MonthlyBudgetBlock} block
 * @returns {HTMLElement}
 */
function renderMonthlyBudgetBlock(block) {
  const months = block.mois || [];
  const weeks = block.semaines || [];
  const view = budgetInitialView(months, weeks);
  const root = el('div', 'bk' + (RK_QUIET_REFRESH ? ' calme' : ''));
  /** @type {BudgetSheetContext} */
  const ctx = {
    block,
    months,
    weeks,
    direct: SYNC_ENABLED,
    post: budgetPostJson,
    rerender: render,
    budgeted: (block.cats || []).filter(budgetIsCounted).map((category) => category.nom),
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
/**
 * @param {BudgetPeriodView|undefined} period
 * @returns {string}
 */
function budgetPeriodTitle(period) {
  if (!period) return 'Ton budget';
  return period.semaine ? 'Ta semaine' : 'Ton mois';
}
/**
 * Draws the two cards of the period `view` points at and brings the controls in line with it
 * (label, disabled arrows, pressed switch).
 *
 * @param {BudgetSheetContext} ctx
 * @param {BudgetView} view
 * @param {{slot: HTMLElement, controls: Object}} parts
 */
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
/*
 * « Tes semaines contre le budget »: one grouped bar chart. One column per week, oldest to current,
 * across the width; in each, side by side, one bar per category spent that week in its budget
 * colour, on a single scale (three light gridlines, their amounts in the margin), the amount above
 * the bar and the category's budget as a short tick across it. Under each week: its dates, « 172 €
 * / 101 € » and the overrun as a red dot (rkEcart), never a badge. One legend of the categories
 * present. When the four weeks do not fit (phone), they scroll sideways, the current week visible
 * on open, the scale in the margin.
 */
/** The weeks drawn side by side; older ones fold under « Semaines d’avant ». */
const WEEKS_SHOWN = 4;
const WEEKS_CHART_HEIGHT_PX = 196;
/** Room above the highest gridline for the amounts over the bars. */
const WEEKS_CHART_TOP_PX = 24;
const WEEKS_AXIS_WIDTH_PX = 44;
const WEEKS_AXIS_LABEL_X_PX = 38;
/** Bar width when all the shown weeks fit in the card, and otherwise (portrait screen, phone). */
const WEEKS_BAR_WIDE_PX = 20;
const WEEKS_BAR_NARROW_PX = 16;
const WEEKS_BAR_GAP_PX = 4;
/** A week column is never narrower than this, and has this much room around its bars. */
const WEEKS_COLUMN_MIN_PX = 132;
const WEEKS_COLUMN_PADDING_PX = 16;
/** Gridlines at one, two and three steps of the scale. */
const WEEKS_GRID_LEVELS = [1, 2, 3];
/** The scale step is a round number: one of these times a power of ten. */
const WEEKS_ROUND_STEPS = [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];
/** Two amounts closer than this vertically, and overlapping horizontally, collide. */
const WEEKS_AMOUNT_COLLISION_PX = 13;
/** The scale runs from zero to this many steps, one gridline each (WEEKS_GRID_LEVELS). */
const WEEKS_SCALE_STEPS = 3;
/** Scale steps are round in base ten. */
const WEEKS_SCALE_BASE = 10;
/** Amounts of the axis sit this far below their gridline, so the line runs through them. */
const WEEKS_AXIS_LABEL_DROP_PX = 4;
/**
 * Radius of a bar's rounded top corners; the bar path's quadratic curves ('q0,-4 4,-4h' and
 * 'q4,0 4,4V') are written with the same 4 px.
 */
const WEEKS_BAR_CORNER_PX = 4;
/** The budget tick sticks out this far on each side of its bar. */
const WEEKS_BUDGET_TICK_OVERHANG_PX = 3;
/** Gap between the top of a bar (or its budget tick) and its amount. */
const WEEKS_AMOUNT_GAP_PX = 5;
/** The base line is drawn half a pixel up, so its 1 px stroke stays sharp. */
const WEEKS_BASELINE_INSET_PX = 0.5;
/**
 * Whole euros with no-break spaces, for the weeks chart where cents would crowd the columns.
 *
 * @param {number} value
 * @returns {string}
 */
function weeksEuros(value) {
  return rkFormatNbsp(formatNumber(Math.round(value)) + ' €');
}
/**
 * A day of a week from its Monday, at noon so a daylight-saving change cannot move it to another
 * date.
 *
 * @param {string} iso - "YYYY-MM-DD"
 * @param {number} [days] - added to the date
 * @returns {Date}
 */
function budgetShiftedDate(iso, days) {
  const date = new Date(iso + 'T12:00:00');
  date.setDate(date.getDate() + (days || 0));
  return date;
}
/** « 9 – 15 nov. », or « 27 oct. – 2 nov. » across two months. */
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
/** « Sorties » for « Sorties et loisirs ». */
function budgetShortName(name) {
  return String(name).split(' et ')[0];
}
/**
 * The smallest round number at or above `value`, so the gridlines fall on round amounts.
 *
 * @param {number} value - positive
 * @returns {number}
 */
function budgetRoundStep(value) {
  const power = Math.pow(WEEKS_SCALE_BASE, Math.floor(Math.log10(value)));
  const multiplier = WEEKS_ROUND_STEPS.find((candidate) => candidate * power >= value);
  return multiplier * power;
}
/** The narrowest a week column can be with `maxBars` bars of `barWidth`. */
function weeksColumnMinWidth(maxBars, barWidth) {
  return Math.max(
    WEEKS_COLUMN_MIN_PX,
    maxBars * (barWidth + WEEKS_BAR_GAP_PX) - WEEKS_BAR_GAP_PX + WEEKS_COLUMN_PADDING_PX
  );
}
/** The highest bar or budget, and the most bars in one week. */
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
/**
 * The amounts of the gridlines, in a margin of their own so they stay in sight when the weeks
 * scroll sideways.
 *
 * @param {number} step - euros between two gridlines
 * @param {(value: number) => number} toY
 * @returns {SVGElement}
 */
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
/**
 * The tooltip of a bar: the category, spent, and its budget or « hors enveloppe », since a bar
 * may have no amount written above it.
 *
 * @param {WeekBudgetCategory} category
 * @returns {string}
 */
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
/**
 * Draws the bars of one week, centred in `middle`, with their budget ticks.
 *
 * @returns {Array<{x: number, y: number, v: number}>} where each bar's amount would go
 */
function drawWeekBars(middle, categories, { barWidth, toY }) {
  const groupWidth = categories.length * (barWidth + WEEKS_BAR_GAP_PX) - WEEKS_BAR_GAP_PX;
  const amountSpots = [];
  categories.forEach((category, i) => {
    const barX = -groupWidth / 2 + i * (barWidth + WEEKS_BAR_GAP_PX);
    amountSpots.push(drawWeekBar(middle, category, { barX, barWidth, toY }));
  });
  return amountSpots;
}
/**
 * One bar with a rounded top, its tooltip, and the budget tick across it when the category has a
 * budget.
 *
 * @param {SVGElement} middle - the week's centred group
 * @param {WeekBudgetCategory} category
 * @param {{barX: number, barWidth: number, toY: (value: number) => number}} place
 * @returns {{x: number, y: number, v: number}} where the bar's amount would go
 */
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
/** Amounts above the bars; of two that would touch, the smaller gives way (to the tooltip). */
function placeWeekAmounts(middle, amountSpots) {
  const placed = [];
  amountSpots
    .slice()
    .sort((first, second) => second.v - first.v)
    .forEach((spot) => {
      placeWeekAmount(middle, placed, spot);
    });
}
/**
 * Writes one amount above its bar unless it would touch an amount already placed (bigger ones
 * are placed first).
 *
 * @param {SVGElement} middle - the week's centred group
 * @param {Array<{x: number, y: number, w: number}>} placed - amounts already written; grows
 * @param {{x: number, y: number, v: number}} spot - from drawWeekBar
 */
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
/** Under a week: its dates, spent / budget, the overrun, and for the current week the days left
 * (last, so the first three lines stay aligned from one week to the next). */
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
/** One week column: gridlines, bars and amounts, then its caption. */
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
/**
 * The grouped bar chart of some weeks. On a phone the current week is visible on open and a fade
 * marks the side of the hidden weeks.
 *
 * @param {Array<WeekBudgetEntry>} weeks
 * @param {{barWidth: number, daysLeft: number}} options - `daysLeft` of the current week
 * @returns {HTMLElement} with `mostBarsInAWeek`, for the resize check
 */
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
/** A single legend: the categories spent in the shown weeks, then the budget tick. */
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
/**
 * Renders the semaines_budget block: the last four weeks side by side, wide bars when they fit and
 * narrow ones otherwise (redrawn when the card resizes), the earlier weeks folded below.
 *
 * @param {WeeksBudgetBlock} block
 * @returns {HTMLElement}
 */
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
/*
 * The scissors picto (a hairdresser) of the Bankin' transactions table in 01d, where a merchant
 * without a logo shows its Bankin' category picto (MVB_PICTOS). Registered here, before 01d loads.
 */
ICONS['rk-ciseaux'] =
  '<circle cx="6" cy="6" r="3"/><path d="M8.12 8.12 12 12"/><path d="M20 4 8.12 15.88"/>' +
  '<circle cx="6" cy="18" r="3"/><path d="M14.8 14.8 20 20"/>';
