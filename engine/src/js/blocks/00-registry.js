// Registry of block renderers: maps each block type sent by build/ to the function that draws it.
// Exports the globals BLOCK_RENDERERS (read by 03-nav.js) and CHART_FULL_WIDTH (set by 03-nav.js).
// Depends on every renderXxx function of blocks/01 to 12, which are looked up when the page
// renders.

/**
 * Plot width of a chart that is alone on its row, in px. 0 means "use the default width", because
 * text gets oversized when a chart is drawn at full width. 03-nav.js sets it before each block.
 */
let CHART_FULL_WIDTH = 0;

/**
 * Block type (wire value from build/) -> renderer `(block, brief) => HTMLElement`.
 * Keys are French wire values, kept as they are: they are a contract with the Python builders.
 * @type {Record<string, (block: any, brief?: any) => HTMLElement>}
 */
const BLOCK_RENDERERS = {
  activite: renderActivityBlock,
  pacing_jour: renderPacingDayBlock,
  pacing_journee: renderPacingJournalBlock,
  pacing_frise: renderPacingAccessBlock,
  pacing_palier: renderPacingThresholdBlock,
  pacing_traitements: renderPacingTreatmentsBlock,
  pacing_dossier: renderPacingDossierBlock,
  pacing_recup: renderPacingRecoveryBlock,
  coeur_facile: renderEasyHeartBlock,
  sortie: renderRunBlock,
  sortie_lecture: renderAnalysisBlock,
  records: renderRecordsBlock,
  indice: renderMetricIndexBlock,
  barres_mois: renderMonthlyBarsBlock,
  muscu: renderStrengthBlock,
  maison: renderHomeControlBlock,
  batteries: renderBatteriesBlock,
  mode_jeu: renderGameModeBlock,
  voiture_commandes: renderCarCommandsBlock,
  voiture_tete: renderCarOverviewBlock,
  musique_lecteur: renderMusicPlayerBlock,
  musique_ecoutes: renderMusicHeardBlock,
  musique_chiffres: renderMusicStatsBlock,
  musique_playlists: renderMusicPlaylistsBlock,
  musique_suggestions: renderMusicSuggestionsBlock,
  musique_verifier: renderMusicReviewBlock,
  deplacements_chiffres: renderTripsStatsBlock,
  deplacements_jour: renderTripsDayBlock,
  deplacements_semaines: renderTripsWeeksBlock,
  deplacements_lieux: renderTripsPlacesBlock,
  papiers: renderFilesBlock,
  notes: renderNotesBlock,
  en_direct: () => el('div'), // drawn by layoutLive, which needs the whole section
  tv: renderTvBlock,
  aires: renderAreaBlock,
  frise: renderTimelineStripBlock,
  jalons: renderMilestonesBlock,
  repas: renderMealsBlock,
  liste: renderListBlock,
  drive_carrefour: renderCarrefourDriveBlock,
  programme: renderProgramBlock,
  allure: renderPaceBlock,
  calendrier: renderCalendarBlock,
  journee: renderTimelineDayBlock,
  analyse: renderAnalysisBlock,
  anneau: renderDonutBlock,
  repartition: renderBreakdownBlock,
  enveloppes: renderEnvelopesBlock,
  budget_mois: renderMonthlyBudgetBlock,
  semaines_budget: renderBudgetWeeksBlock,
  mouvements_banque: renderBankTransactionsBlock,
  lignes: renderLinesBlock,
  fourchettes: renderRangesBlock,
  match: renderMatchBlock,
  echeances: renderDeadlinesBlock,
  echeancier: renderMortgageScheduleBlock,
  items: renderItemsBlock,
  agenda: renderAgendaBlock,
  kpis: renderKpisBlock,
  cours: renderMarketsBlock,
  barres: renderBarsBlock,
  ligne: renderLineBlock,
  table: renderTableBlock,
  // Magazine layout when at least half of the links carry an image, plain list otherwise.
  liens: (block, brief) =>
    block.items.length &&
    block.items.filter((item) => item.image).length >= Math.ceil(block.items.length / 2)
      ? renderMagazineBlock(block)
      : renderLinksBlock(block),
  // Two blocks side by side in one row; the children are rendered by this same registry.
  deux: (block, brief) => {
    const row = el('div', 'deux' + (block.pile ? ' pile' : ''));
    block.blocs.forEach((child) => {
      row.appendChild(BLOCK_RENDERERS[child.type](child, brief));
    });
    return row;
  },
};
