const RK_ADMIN = [];
const RK_MOVED_TABS = {};
const RK_LINK_OPENERS = {};
const RK_AFTER_RENDER = [];
function rkAddScreens({ ids, moved, openers, renderers, afterRender }) {
  RK_ADMIN.push(...ids);
  Object.assign(RK_MOVED_TABS, moved);
  Object.assign(RK_LINK_OPENERS, openers);
  Object.assign(BLOCK_RENDERERS, renderers);
  if (afterRender) RK_AFTER_RENDER.push(afterRender);
}
ICONS['tk-admin'] =
  '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94' +
  ' 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>';
ICONS['tk-retour'] = '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>';
function rkIsAdminTab(id) {
  return RK_ADMIN.indexOf(id) >= 0;
}
function rkNavigateToTabId(id) {
  const brief = briefs[dayIndex];
  const index = brief ? brief.themes.findIndex((theme) => theme.id === id) : -1;
  if (index < 0) return false;
  goToTheme(index);
  rkShowScreenTop();
  return true;
}
function rkSetAdminMode(on) {
  if (on) {
    const lastAdminTab = readStorage('rk:admin-onglet');
    if (!(rkIsAdminTab(lastAdminTab) && rkNavigateToTabId(lastAdminTab)))
      RK_ADMIN.some(rkNavigateToTabId);
    return;
  }
  const lastDashboardTab = readStorage('rk:dash-onglet');
  if (
    !(lastDashboardTab && !rkIsAdminTab(lastDashboardTab) && rkNavigateToTabId(lastDashboardTab))
  ) {
    goToTheme(0);
    rkShowScreenTop();
  }
}
function rkParseHashRoute() {
  const match = /^#([a-z0-9-]+)(?:\/(.*))?$/.exec(location.hash || '');
  if (!match) return null;
  let detail = '';
  try {
    detail = match[2] ? decodeURIComponent(match[2]) : '';
  } catch (error) {}
  return {
    id: RK_MOVED_TABS[match[1]] || match[1],
    detail: detail,
  };
}
function rkInitialTabId() {
  const route = rkParseHashRoute();
  if (route) return route.id;
  try {
    const session = sessionStorage.getItem('perso:onglet');
    if (session) return RK_MOVED_TABS[session] || session;
  } catch (error) {}
  return readStorage('rk:admin') === '1' ? readStorage('rk:admin-onglet') || RK_ADMIN[0] : null;
}
function rkSyncAdminButtons(id) {
  const on = rkIsAdminTab(id);
  const isHome = !!(briefs[dayIndex].themes.filter((theme) => theme.id === id)[0] || {}).accueil;
  document.body.classList.toggle('rk-admin', on);
  writeLocalStorage('rk:admin', on ? '1' : null);
  writeLocalStorage(on ? 'rk:admin-onglet' : 'rk:dash-onglet', id);
  const label = document.querySelector('.rk-menu .rk-admin-btn .lib');
  if (label) label.textContent = on ? 'Quitter le mode admin' : 'Mode admin';
  const route = rkParseHashRoute();
  const wantedHash = isHome ? '' : '#' + id;
  if (!(route && route.id === id) && location.hash !== wantedHash)
    try {
      history.replaceState(null, '', location.pathname + location.search + wantedHash);
    } catch (error) {}
}
function rkApplyHashRoute(route) {
  if (!route || !route.detail) return;
  const openLink = RK_LINK_OPENERS[route.id];
  if (openLink && openLink(route.detail) !== false) return;
  const section = document.querySelector('#scene .diapo[data-rub="' + route.id + '"]');
  if (section && section.rkPartie) section.rkPartie(route.detail);
}
window.addEventListener('hashchange', () => {
  const route = rkParseHashRoute();
  if (!route) return;
  if (route.id !== currentTabId()) rkNavigateToTabId(route.id);
  rkApplyHashRoute(route);
});
