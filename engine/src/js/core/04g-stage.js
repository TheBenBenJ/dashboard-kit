/*
 * The stage: a phone lying on its stand. The first card of each section fills the screen
 * (94a-stage.css); opening a section there lands on that card, with the header and the bars just
 * above it, one swipe away.
 *
 * Declares: rkShowScreenTop, rkBindStage. Depends on RK_NAV_GROUPS (04-ranketta.js).
 */

/** A phone held sideways, as in 95-verre.css and 94a-stage.css. */
const STAGE_SCREEN = '(orientation: landscape) and (max-height: 500px)';
/** Air kept above the first card, in px: the margin of the floating menu beside it. */
const STAGE_GAP_PX = 14;
/** What a section shows above its first card: its parts, the search of Fichiers and of Notes. */
const STAGE_BARS = '.rk-parties, .fi-barre, .nt-barre';
/** A section that reads the server is drawn whole by then, in ms. */
const STAGE_SETTLE_MS = 4000;
/** What tells that the page is in use: from there on, it only moves under the finger. */
const STAGE_INPUTS = ['pointerdown', 'touchstart', 'wheel', 'keydown'];
/** `release` stops the hold in progress (stageHold). */
const STAGE_STATE = { isBound: false, portraitScroll: 0, theme: '', release: null };

/**
 * The first card on view of the open section.
 *
 * @returns {Element|null} null for the screens without a stage (admin) and before they are drawn
 */
function stageCard() {
  const theme = briefs[dayIndex]?.themes[themeIndex];
  if (!theme || !RK_NAV_GROUPS.some((group) => group.ids.includes(theme.id))) return null;
  const home = document.querySelector('#journal:not(.masque) .journee.hero');
  if (home) return home;
  const screen = document.querySelector('#scene .diapo.active');
  if (!screen) return null;
  const isShown = (element) => element.getClientRects().length > 0;
  const bar = [...screen.querySelectorAll(STAGE_BARS)].find(isShown);
  let card = bar ? bar.nextElementSibling : screen.firstElementChild;
  while (card && !isShown(card)) card = card.nextElementSibling;
  return card;
}

/**
 * Where a freshly opened screen starts, in px from the top of the page: 0, or the first card on a
 * phone held sideways.
 *
 * @returns {number}
 */
function stageTop() {
  if (!window.matchMedia(STAGE_SCREEN).matches) return 0;
  const card = stageCard();
  if (!card) return 0;
  return Math.max(0, card.getBoundingClientRect().top + window.scrollY - STAGE_GAP_PX);
}

/** Scrolls to the start of the screen on view: what every change of screen calls. */
function rkShowScreenTop() {
  window.scrollTo(0, stageTop());
  if (!window.matchMedia(STAGE_SCREEN).matches) return;
  stageRevealTab();
  stageHold();
}

/** The menu is taller than a phone held sideways: slides it until the open section is in sight. */
function stageRevealTab() {
  const menu = document.getElementById('onglets');
  const tab = menu?.querySelector('.onglet[aria-selected="true"]');
  if (tab) menu.scrollTop = tab.offsetTop - (menu.clientHeight - tab.offsetHeight) / 2;
}

/**
 * Keeps the first card in place while its section still reads the server and grows a bar above it,
 * until the page is touched or the section has had the time to settle.
 */
function stageHold() {
  STAGE_STATE.release?.();
  const land = () => window.scrollTo(0, stageTop());
  const watcher = new MutationObserver(() => requestAnimationFrame(land));
  const release = () => {
    watcher.disconnect();
    clearTimeout(timer);
    STAGE_INPUTS.forEach((name) => window.removeEventListener(name, release, true));
  };
  const timer = setTimeout(release, STAGE_SETTLE_MS);
  STAGE_INPUTS.forEach((name) => window.addEventListener(name, release, true));
  STAGE_STATE.release = release;
  watcher.observe(document.getElementById('scene'), { childList: true, subtree: true });
}

/**
 * Lands on the stage when the phone is laid down, and goes back to the line that was read when it
 * is held upright again on the same section. Nothing moves while a field is being typed in.
 */
function rkBindStage() {
  if (STAGE_STATE.isBound) return;
  STAGE_STATE.isBound = true;
  const query = window.matchMedia(STAGE_SCREEN);
  let lastPortraitScroll = window.scrollY;
  window.addEventListener(
    'scroll',
    () => {
      if (window.innerHeight > window.innerWidth) lastPortraitScroll = window.scrollY;
    },
    { passive: true }
  );
  const turn = () => {
    if (document.activeElement?.matches('input, textarea, [contenteditable]')) return;
    const theme = briefs[dayIndex]?.themes[themeIndex]?.id || '';
    if (query.matches) {
      STAGE_STATE.portraitScroll = lastPortraitScroll;
      STAGE_STATE.theme = theme;
      rkShowScreenTop();
    } else window.scrollTo(0, STAGE_STATE.theme === theme ? STAGE_STATE.portraitScroll : 0);
  };
  // the new layout is only measured once the browser has drawn it
  query.addEventListener('change', () => requestAnimationFrame(() => requestAnimationFrame(turn)));
  if (query.matches) requestAnimationFrame(rkShowScreenTop);
}
