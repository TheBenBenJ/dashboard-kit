const RK_TAB_BAR_ITEMS = [
  { label: 'Accueil', icon: 'accueil' },
  { label: 'Argent', icon: 'budget' },
  { label: 'Vie', icon: 'rk-coeur' },
  { label: 'Outils', icon: 'vt-cle' },
];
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
  rkKeepOnScreen();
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
