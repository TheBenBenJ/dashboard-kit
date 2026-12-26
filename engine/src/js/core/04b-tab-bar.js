/* Phone tab bar. Under 860 px a floating capsule of neutral liquid glass at the bottom
   (04d-glass-lens.js bends the page along its rim, 04e-tab-bubble.js moves its bubble) holds the
   four groups of RK_NAV_GROUPS, then « Lecture » right of Outils. The tabs of the group stay in the
   strip under the header. The desktop keeps its sidebar and its Tableau / Lecture switch. Exports
   rkBuildTabBar, rkUpdateTabBar, rkTabBarTarget; depends on RK_NAV_GROUPS, RK_NO_LINK_TABS
   (04-ranketta.js), goToTheme, rkSetViewMode and rkKeepOnScreen. */

/** The bar's buttons, one per group of RK_NAV_GROUPS (same order): label and filled pictogram. */
const RK_TAB_BAR_ITEMS = [
  { label: 'Accueil', icon: 'accueil' },
  { label: 'Argent', icon: 'budget' },
  { label: 'Vie', icon: 'rk-coeur' },
  { label: 'Outils', icon: 'vt-cle' },
];

/** Last section seen in each group (by group index), so that a group reopens where it was left. */
const RK_TAB_BAR_LAST = {};

/**
 * Index of the group of RK_NAV_GROUPS that lists a section, or -1 (admin screens, ungrouped).
 *
 * @param {string} themeId
 * @returns {number}
 */
function rkTabBarGroupOf(themeId) {
  return RK_NAV_GROUPS.findIndex((group) => group.ids.includes(themeId));
}

/**
 * Argent always opens Budget when available. Other groups reopen their last section unless already
 * on screen; a second tap opens their first available linked section.
 *
 * @param {{ ids: Array<string>, groupIds: Array<string>, last: (string|undefined),
 *   active: boolean }} spec - the day's section ids, the group's ids, its last section, whether
 *   the group is on screen
 * @returns {string|null} the section id, or null when the group has none today
 */
function rkTabBarTarget({ ids, groupIds, last, active }) {
  if (groupIds[0] === 'budget' && ids.includes('budget')) return 'budget';
  if (!active && last && ids.includes(last)) return last;
  const linked = groupIds.filter((id) => ids.includes(id) && !RK_NO_LINK_TABS.includes(id));
  return linked[0] || groupIds.find((id) => ids.includes(id)) || null;
}

/**
 * One button of the bar.
 *
 * @param {{ label: string, icon: string }} item
 * @param {function(): void} onTap
 * @returns {HTMLButtonElement}
 */
function rkTabBarButton({ label, icon }, onTap) {
  const button = el('button', 'rk-tb-btn');
  button.type = 'button';
  button.appendChild(createIcon(icon));
  button.appendChild(el('span', null, label));
  button.onclick = onTap;
  return button;
}

/**
 * Opens a group: its target section, on the board view.
 *
 * @param {Brief} brief
 * @param {number} groupIndex
 * @param {HTMLButtonElement} button - the group's button (pressed when its group is on screen)
 */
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

/** The reading view's button, last in the capsule: label and filled pictogram. */
const RK_TAB_BAR_READING = { label: 'Lecture', icon: RK_READING_ICON };

/**
 * Builds the bar once per render: the groups, then « Lecture ». Groups with no section today are
 * left out.
 *
 * @param {Brief} brief
 */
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

/**
 * Marks the group of the section on screen, or « Lecture » alone in the reading view, and
 * remembers the section as the last one of its group.
 *
 * @param {string|null} themeId - the section on screen; null in the reading view
 */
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
