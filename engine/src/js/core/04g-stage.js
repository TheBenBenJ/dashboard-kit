const STAGE_SCREEN = '(orientation: landscape) and (max-height: 500px)';
const STAGE_GAP_PX = 14;
const STAGE_BARS = '.rk-parties, .fi-barre, .nt-barre';
const STAGE_SETTLE_MS = 4000;
const STAGE_INPUTS = ['pointerdown', 'touchstart', 'wheel', 'keydown'];
const STAGE_STATE = { isBound: false, portraitScroll: 0, theme: '', release: null };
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
function stageTop() {
  if (!window.matchMedia(STAGE_SCREEN).matches) return 0;
  const card = stageCard();
  if (!card) return 0;
  return Math.max(0, card.getBoundingClientRect().top + window.scrollY - STAGE_GAP_PX);
}
function rkShowScreenTop() {
  window.scrollTo(0, stageTop());
  if (!window.matchMedia(STAGE_SCREEN).matches) return;
  stageRevealTab();
  stageHold();
}
function stageRevealTab() {
  const menu = document.getElementById('onglets');
  const tab = menu?.querySelector('.onglet[aria-selected="true"]');
  if (tab) menu.scrollTop = tab.offsetTop - (menu.clientHeight - tab.offsetHeight) / 2;
}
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
  query.addEventListener('change', () => requestAnimationFrame(() => requestAnimationFrame(turn)));
  if (query.matches) requestAnimationFrame(rkShowScreenTop);
}
