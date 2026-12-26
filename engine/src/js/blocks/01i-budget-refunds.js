const BUDGET_REFUND_CHOICES = [
  { mark: 'auto', title: 'Automatique', subtitle: 'd’après les remboursements reçus' },
  { mark: 'attente', title: 'En attente de remboursement', subtitle: null },
  { mark: 'rembourse', title: 'Remboursé', subtitle: null },
  { mark: 'sans', title: 'Rien à attendre', subtitle: null },
];
const BUDGET_REFUND_STATE_LABELS = {
  attente: 'En attente',
  partiel: 'En partie',
  rembourse: 'Remboursé',
  sans: 'Rien à attendre',
};
const BUDGET_REFUND_AFTER_MARK = {
  auto: { etat: 'attente', texte: 'Recalculé à la prochaine mise à jour' },
  attente: { etat: 'attente', texte: 'En attente, pointé par toi' },
  rembourse: { etat: 'rembourse', texte: 'Remboursé, pointé par toi' },
  sans: { etat: 'sans', texte: 'Rien à attendre, pointé par toi' },
};
const BUDGET_REFUND_RECEIVED = 'recu';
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
const BUDGET_REFUNDS_SHOWN = 5;
const BUDGET_REFUND_NONE = '–';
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
