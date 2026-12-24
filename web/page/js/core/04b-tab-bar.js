const RK_TAB_BAR_LAST = {};
function rkTabBarGroupOf(themeId) {
  return RK_NAV_GROUPS.findIndex((group) => group.ids.includes(themeId));
}
function rkTabBarTarget({ ids, groupIds, last, active }) {
  if (groupIds[0] === 'budget' && ids.includes('budget')) return 'budget';
  if (!active && last && ids.includes(last)) return last;
  const linked = groupIds.filter((id) => ids.includes(id) && !RK_NO_LINK_TABS.includes(id));
  return linked[0] || groupIds.find((id) => ids.includes(id)) || null;
}
function rkTabBarButton({ label, icon }, onTap) {
  const button = el('button', 'rk-tb-btn');
  button.type = 'button';
  button.appendChild(createIcon(icon));
  button.appendChild(el('span', null, label));
  button.onclick = onTap;
  return button;
}
function rkTabBarOpenGroup(brief, groupIndex, button) {
  const ids = brief.themes.map((theme) => theme.id);
  const target = rkTabBarTarget({
    ids,
    groupIds: RK_NAV_GROUPS[groupIndex].ids,
    last: RK_TAB_BAR_LAST[groupIndex],
    active: button.getAttribute('aria-current') === 'page',
  });
  if (!target) return;
  goToTheme(ids.indexOf(target));
  rkShowScreenTop();
}
const RK_TAB_BAR_READING = { label: 'Lecture', icon: RK_READING_ICON };
function rkBuildTabBar(brief) {
  const previous = document.getElementById('rk-tabbar');
  if (previous) previous.remove();
  const bar = el('nav', 'rk-tabbar');
  bar.id = 'rk-tabbar';
  bar.setAttribute('aria-label', 'Catégories');
  const capsule = el('div', 'rk-tb-capsule');
  rkBuildTabBubble(capsule);
  const ids = brief.themes.map((theme) => theme.id);
  RK_TAB_BAR_ITEMS.forEach((item, groupIndex) => {
    if (!RK_NAV_GROUPS[groupIndex].ids.some((id) => ids.includes(id))) return;
    const button = rkTabBarButton(item, () => {
      rkTabBarOpenGroup(brief, groupIndex, button);
    });
    button.dataset.groupe = String(groupIndex);
    capsule.appendChild(button);
  });
  const reading = rkTabBarButton(RK_TAB_BAR_READING, () => {
    rkSetViewMode('lecture');
  });
  reading.classList.add('rk-tb-lecture');
  capsule.appendChild(reading);
  bar.appendChild(capsule);
  document.body.appendChild(bar);
  rkAttachGlassLens(capsule);
  rkBindKeyboardRealign();
}
const RK_VIEWPORT_SLACK_PX = 1;
const RK_VIEWPORT_ZOOM_TOLERANCE = 0.01;
const RK_KEYBOARD_CLOSE_MS = 400;
const RK_REALIGN_TRIES = 3;
let rkKeyboardRealignBound = false;
function rkPageLeftOffset({ offsetTop, height, scale, typing, page }) {
  if (Math.abs(scale - 1) > RK_VIEWPORT_ZOOM_TOLERANCE) return false;
  if (typing && offsetTop + height <= page + RK_VIEWPORT_SLACK_PX) return false;
  return offsetTop > RK_VIEWPORT_SLACK_PX;
}
function rkBindKeyboardRealign() {
  const viewport = window.visualViewport;
  if (rkKeyboardRealignBound || !viewport) return;
  rkKeyboardRealignBound = true;
  let tries = 0;
  let timer = 0;
  const realign = () => {
    const typing = Boolean(document.activeElement?.matches('input, textarea, [contenteditable]'));
    const { offsetTop, height, scale } = viewport;
    const page = document.documentElement.clientHeight;
    if (!rkPageLeftOffset({ offsetTop, height, scale, typing, page })) {
      tries = 0;
      return;
    }
    if (tries >= RK_REALIGN_TRIES) return;
    tries += 1;
    const { scrollX, scrollY } = window;
    window.scrollTo(scrollX, scrollY > 0 ? scrollY - 1 : 1);
    requestAnimationFrame(() => window.scrollTo(scrollX, scrollY));
  };
  const settle = () => {
    clearTimeout(timer);
    timer = setTimeout(realign, RK_KEYBOARD_CLOSE_MS);
  };
  const restart = () => {
    tries = 0;
    settle();
  };
  document.addEventListener('focusout', restart);
  document.addEventListener('visibilitychange', restart);
  viewport.addEventListener('resize', settle);
  viewport.addEventListener('scroll', settle);
}
function rkUpdateTabBar(themeId) {
  const bar = document.getElementById('rk-tabbar');
  if (!bar) return;
  const groupIndex = themeId == null ? -1 : rkTabBarGroupOf(themeId);
  if (themeId != null && groupIndex >= 0) RK_TAB_BAR_LAST[groupIndex] = themeId;
  bar.querySelectorAll('.rk-tb-btn[data-groupe]').forEach((button) => {
    if (Number(button.dataset.groupe) === groupIndex) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  });
  const reading = bar.querySelector('.rk-tb-lecture');
  if (themeId == null) reading.setAttribute('aria-current', 'page');
  else reading.removeAttribute('aria-current');
  rkPlaceTabBubble(bar);
}
