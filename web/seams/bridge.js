/* What the modules of `web/js/` see of the page: its components, its start and the hooks of the kit. */

for (const [name, picture] of Object.entries({
  services: 'prise',
  affichage: 'rk-oeil',
  traitement: 'rk-pilule',
  dossier: 'rk-stetho',
  fichiers: 'papiers',
})) {
  ICONS[name] = ICONS[picture];
  FILLED_ICONS[name] = FILLED_ICONS[picture];
}

/** A whole screen drawn by a module of the kit. */
BLOCK_RENDERERS.ecran = (block) => KIT.screens[block.nom](block);

/** Draws the page from the data of `/brief-data.json`, then follows what changes. */
function kitStart(data) {
  briefs = data.briefs;
  for (const { themes, lectures, seuls_reglages: hasNoDay } of briefs)
    if (!hasNoDay)
      themes.unshift({ id: 'accueil', titre: 'Accueil', accueil: true, blocs: lectures });
  syncCheckedStates(true);
  setInterval(syncCheckedStates, SYNC_INTERVAL_MS, false);
  renderBrief(rkInitialTabId());
  rkApplyHashRoute(rkParseHashRoute());
  initLiveSync();
}

window.DashboardPage = {
  kit: KIT,
  start: kitStart,
  redraw: (data) => navLiveApplyData({}, data),
  open: rkNavigateToTabId,
  ui: {
    createIcon,
    el,
    noteRenderContent,
    rkBuildCardPanel,
    rkButton,
    rkCard,
    rkCloseContextModal,
    rkCrossButton,
    rkEmptyState,
    rkImg,
    rkListRow,
    rkLogo,
    rkMiniSegments,
    rkMiniSwitch,
    rkMoreList,
    rkOpenSheetModal,
    rkSearchField,
    rkSheetRows,
    rkShortList,
    rkStatusBadge,
    rkUndoBar,
  },
};
