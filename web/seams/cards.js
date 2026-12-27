/* How the blocks of the kit become cards: the frames, the layout of each screen and the pictures of the home page. */

/** Blocks that draw their own cards, or a whole screen. */
const KIT_BARE_TYPES = ['ecran', 'papiers'];
/** Blocks that come back with their own frame and its title. */
const KIT_FRAMED_TYPES = ['budget_mois', 'musique', 'seances', 'patrimoine', 'credit', 'voiture'];

/** The layout of a screen once its blocks are drawn. */
const KIT_LAYOUTS = {
  'a-traiter': (section) => inboxOverview(section),
  actu: newsOverview,
  fichiers: kitLayoutFiles,
  musique: kitLayoutMusic,
  sante: healthOverview,
  budget: (section, theme, wrappers) => {
    rkLayoutBudgetTop(section);
    layoutBudgetAccounts(section, theme, wrappers);
  },
};

/** What some cards have of their own. */
function rkDressFrame(frame, { block }) {
  if (block.type === 'pacing_traitements') {
    pacingPharmacyHeader(frame, block);
    rkPaintHalo(frame, 'traitement');
  }
  if (block.type === 'drive_carrefour') kitOrdersHeader(frame, block);
}

/** No reading of the kit has a backdrop. */
function rkDressPlainBlock() {}

function rkLayoutScreen(section, theme, wrappers) {
  rkMoveKpisToTop(section);
  KIT_LAYOUTS[theme.id]?.(section, theme, wrappers);
  rkBuildCheckerboard(section, theme, wrappers);
}

function rkWrapBlock(wrapper, block, theme) {
  const { type } = block;
  if (KIT_BARE_TYPES.includes(type) || block.masque_rubrique) return;
  const render = () => BLOCK_RENDERERS[type](block);
  if (RK_TITLED_FRAME_TYPES.includes(type))
    rkReplaceWithFrame(wrapper, render, { block, title: block.titre });
  else if (KIT_FRAMED_TYPES.includes(type)) wrapper.replaceChildren(render());
  else if (type === 'kpis') rkWrapKpisBlock(wrapper, block, theme);
  else if (type === 'deux') rkWrapTwoColumnsBlock(wrapper, block);
  else rkWrapPlainBlock(wrapper, block, theme);
}

/** The first articles with a picture, side by side under the day. */
function homePictures(brief) {
  if (!brief.photos) return [];
  const stories = homeStories(brief.themes.find((theme) => theme.id === 'actu'));
  return stories.slice(0, HOME_PICTURES).map((story) => homeStoryCard('Actu', story));
}

/** The share of the week's budget already spent, on the money card. */
function homeCardVisual(theme) {
  const week = theme.blocs?.find((block) => block.type === 'budget_mois')?.semaine;
  return week?.budget ? homeGauge((week.depense / week.budget) * HOME_GAUGE_FULL_PERCENT) : null;
}

/** The mails still to read. */
function countThemeItems(theme, brief) {
  const items = (theme.blocs || []).filter((block) => block.type === 'items');
  const isLeft = (item) => {
    const key = item.cle || item.id;
    return !isItemDone(key, brief.date) && readStorage(`perso:${brief.date}:${key}`) !== '1';
  };
  return items.flatMap((block) => block.items).filter(isLeft).length || null;
}

/** The logo of a company, asked by its domain, unless the person turned logos off. */
function rkRenderBrandIcon(domain) {
  if (/^(https:|data:|\/)/.test(domain)) return domain;
  return KIT.profile.logos
    ? `${FAVICON_SERVICE + encodeURIComponent(domain)}&sz=${FAVICON_SIZE_PX}`
    : KIT_NO_LOGO;
}
/** An address that fails at once: the pictogram under the logo stays. */
const KIT_NO_LOGO = 'data:,';

function rkApplyBrandBadge(tile, text, { domain } = {}) {
  const resolved = domain || rkResolveBrand(text);
  if (!resolved || !KIT.profile.logos) return false;
  const previous = [...tile.childNodes];
  const image = rkImg(resolved);
  image.onerror = () => {
    tile.classList.remove('rk-a-logo');
    tile.replaceChildren(...previous);
  };
  tile.classList.add('rk-a-logo');
  tile.replaceChildren(image);
  tile.title = resolved;
  return true;
}

function rkKpiBrandDomain(item) {
  const isNamed = item.marque && KIT.profile.logos;
  return isNamed ? rkResolveBrand(item.marque) || rkResolveMerchant(item.marque) : null;
}

/** The charts of the kit keep the colours of the theme. */
function rkChartTint() {}

/** The reminders of the kit are ticked with their task or their mail. */
function navTodoSendReminder() {}

/** No tile of the kit has a scene of its own. */
function rkKpiApplyScene() {}
function rkTodayVisual() {}
function rkResolveClub() {}
