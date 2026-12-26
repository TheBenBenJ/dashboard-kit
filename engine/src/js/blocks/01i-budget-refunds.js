/*
 * Health refunds in the Budget. A movement of the health envelope carries `remb`, its refund state:
 * the expense sheet shows it in a « Remboursement » row; a care's row opens the check-off picker
 * (POST /expense-refund), a refund's row names the care it went to. The « Remboursements santé »
 * list opens the same expense sheet as « Tes dernières dépenses ».
 */
/** The check-off choices of a care, in the order of the picker; `auto` drops the hand mark. */
const BUDGET_REFUND_CHOICES = [
  { mark: 'auto', title: 'Automatique', subtitle: 'd’après les remboursements reçus' },
  { mark: 'attente', title: 'En attente de remboursement', subtitle: null },
  { mark: 'rembourse', title: 'Remboursé', subtitle: null },
  { mark: 'sans', title: 'Rien à attendre', subtitle: null },
];
/** The state shown on a row of the refunds list, by wire state. */
const BUDGET_REFUND_STATE_LABELS = {
  attente: 'En attente',
  partiel: 'En partie',
  rembourse: 'Remboursé',
  sans: 'Rien à attendre',
};
/** What the sheet shows right after a check-off, until the server's rebuild recalculates it. */
const BUDGET_REFUND_AFTER_MARK = {
  auto: { etat: 'attente', texte: 'Recalculé à la prochaine mise à jour' },
  attente: { etat: 'attente', texte: 'En attente, pointé par toi' },
  rembourse: { etat: 'rembourse', texte: 'Remboursé, pointé par toi' },
  sans: { etat: 'sans', texte: 'Rien à attendre, pointé par toi' },
};
/** The refund state of a care is never another kind of movement's. */
const BUDGET_REFUND_RECEIVED = 'recu';

/**
 * « Remboursement » row of an expense sheet: the state in a grey pill; a care's row opens the
 * check-off picker, a refund's row only says which care it went to.
 *
 * @param {BudgetSheetContext} ctx
 * @param {BudgetOperation} op - a movement of the health envelope (`remb` set)
 * @param {BudgetSheetOrigin} origin
 * @returns {{label: string, value: (string|HTMLElement), onOpen?: Function}}
 */
function budgetRefundRow(ctx, op, origin) {
  const label = 'Remboursement';
  if (op.remb.etat === BUDGET_REFUND_RECEIVED) return { label, value: op.remb.texte };
  return {
    label,
    value: rkStatusBadge(op.remb.texte),
    onOpen: () => {
      openBudgetRefundPicker(ctx, op, origin);
    },
  };
}
/**
 * Opens the check-off picker of a care: the four choices, the current one ticked.
 *
 * @param {BudgetSheetContext} ctx
 * @param {BudgetOperation} op
 * @param {BudgetSheetOrigin} origin
 */
function openBudgetRefundPicker(ctx, op, origin) {
  rkOpenSheetModal({
    title: 'Remboursement',
    subtitle: op.nom,
    fill: (panel) => {
      const status = el('p', 'note bk-op-st');
      const current = op.remb.pointage || 'auto';
      panel.appendChild(
        rkChoiceList(
          BUDGET_REFUND_CHOICES.map((choice) => ({
            title: choice.title,
            subtitle: choice.subtitle,
            selected: current === choice.mark,
            onSelect: () => {
              budgetPickRefundMark(
                { ctx, op, origin },
                { mark: choice.mark, isCurrent: current === choice.mark, status }
              );
            },
          })),
          { label: 'Remboursement' }
        )
      );
      panel.appendChild(status);
    },
  });
}
/**
 * A check-off picked: the current one goes back to the expense sheet; another is saved on the
 * server, shown on the care and its copies, then the sheet returns where it came from.
 *
 * @param {{ctx: BudgetSheetContext, op: BudgetOperation, origin: BudgetSheetOrigin}} picker
 * @param {{mark: string, isCurrent: boolean, status: HTMLElement}} pick
 */
function budgetPickRefundMark({ ctx, op, origin }, { mark, isCurrent, status }) {
  if (isCurrent) {
    openBudgetExpenseSheet(ctx, op, origin);
    return;
  }
  status.textContent = BUDGET_PENDING_TEXT;
  ctx.post('/expense-refund', { id: op.id, pointage: mark }).then((ok) => {
    if (!ok) {
      status.textContent = BUDGET_SAVE_FAILED_TEXT;
      return;
    }
    const refund = Object.assign({}, op.remb, BUDGET_REFUND_AFTER_MARK[mark], { pointage: mark });
    budgetOperationCopies(ctx, op.id)
      .concat([op])
      .forEach((copy) => {
        copy.remb = refund;
      });
    budgetReturnToCategory(ctx, origin);
  });
}
/** Cares listed at once; the older ones open in a sheet. */
const BUDGET_REFUNDS_SHOWN = 5;
/** What the « Remboursé » column holds while nothing came back. */
const BUDGET_REFUND_NONE = '–';
/**
 * « Remboursements santé », a table block marked `soins`, drawn as a list: one row per care, the
 * latest first, the older ones in a sheet.
 *
 * @param {TableBlock} block - rows: Soin, État, Jour, Payé, Remboursé; `ops` when they open
 * @returns {HTMLElement}
 */
function renderBudgetRefundsList(block) {
  const card = el('div', 'carte bk-remb');
  const cares = block.lignes.map((cells, index) => ({ cells, op: (block.ops || [])[index] }));
  card.appendChild(
    rkShortList({
      items: cares,
      build: ({ cells, op }) => buildBudgetRefundRow(cells, op),
      limit: BUDGET_REFUNDS_SHOWN,
      more: 'Tous les soins',
      title: block.titre,
    })
  );
  return card;
}
/**
 * One care: its state and day under its name, what was paid on the right with what came back when
 * it is another amount. It opens the care's expense sheet; after a check-off its state follows at once, the server
 * rebuilding the page meanwhile.
 *
 * @param {Array<string>} cells - the wire row
 * @param {BudgetOperation} [operation]
 * @returns {HTMLElement}
 */
function buildBudgetRefundRow(cells, operation) {
  const [care, state, day, paid, received] = cells;
  const note = (label) => label + ' · ' + day;
  const subtitle = el('small', null, note(state));
  const opens = operation && budgetPageContext && budgetPageContext.direct;
  const amounts = el('div', 'bk-remb-m');
  amounts.appendChild(el('b', null, paid));
  if (received !== BUDGET_REFUND_NONE && received !== paid)
    amounts.appendChild(el('small', null, received + ' reçus'));
  const row = rkListRow({
    picture: operation ? budgetOperationPicture(operation) : createIcon(bankIcon('Santé')),
    logo: !!(operation && operation.dom),
    title: care,
    subtitle,
    trailing: amounts,
    onOpen: opens
      ? () => {
          openRecentExpenseSheet(
            operation,
            (updated) => {
              if (updated.remb)
                subtitle.textContent = note(BUDGET_REFUND_STATE_LABELS[updated.remb.etat] || state);
            },
            'Remboursements santé'
          );
        }
      : null,
  });
  row.title = care;
  return row;
}
