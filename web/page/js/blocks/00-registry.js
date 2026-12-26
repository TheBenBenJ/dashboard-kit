let CHART_FULL_WIDTH = 0;
const BLOCK_RENDERERS = {
  traitements: renderTreatmentsBlock,
  papiers: renderFilesBlock,
  notes: renderNotesBlock,
  liste: renderListBlock,
  commandes: renderOrdersBlock,
  analyse: renderAnalysisBlock,
  anneau: renderDonutBlock,
  repartition: renderBreakdownBlock,
  enveloppes: renderEnvelopesBlock,
  budget_mois: renderMonthlyBudgetBlock,
  semaines_budget: renderBudgetWeeksBlock,
  mouvements_banque: renderBankTransactionsBlock,
  lignes: renderLinesBlock,
  items: renderItemsBlock,
  agenda: renderAgendaBlock,
  kpis: renderKpisBlock,
  barres: renderBarsBlock,
  ligne: renderLineBlock,
  table: renderTableBlock,
  liens: (block, brief) =>
    block.items.length &&
    block.items.filter((item) => item.image).length >= Math.ceil(block.items.length / 2)
      ? renderMagazineBlock(block)
      : renderLinksBlock(block),
  deux: (block, brief) => {
    const row = el('div', 'deux' + (block.pile ? ' pile' : ''));
    block.blocs.forEach((child) => {
      row.appendChild(BLOCK_RENDERERS[child.type](child, brief));
    });
    return row;
  },
};
