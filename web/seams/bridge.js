/* What the modules of `web/js/` see of the page: its components, its start and the hooks of the kit. */

for (const [name, picture] of Object.entries({ services: 'prise', affichage: 'rk-oeil' })) {
  ICONS[name] = ICONS[picture];
  FILLED_ICONS[name] = FILLED_ICONS[picture];
}

/** A whole screen drawn by a module of the kit. */
BLOCK_RENDERERS.ecran = (block) => {
  const host = el('div', 'kit-ecran');
  KIT.screens[block.nom]?.(host, block);
  return host;
};

/** Draws the page from the data of `/brief-data.json`, then follows what changes. */
function kitStart(data) {
  briefs = data.briefs;
  for (const { themes, lectures } of briefs)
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
  open: rkNavigateToTabId,
  ui: {
    createIcon,
    el,
    rkBuildCardPanel,
    rkButton,
    rkCard,
    rkCloseContextModal,
    rkCrossButton,
    rkEmptyState,
    rkImg,
    rkListRow,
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
