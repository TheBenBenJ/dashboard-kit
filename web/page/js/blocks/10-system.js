const SYS_PICTO_PATHS = {
  serveur:
    '<rect width="20" height="8" x="2" y="2" rx="2"/>' +
    '<rect width="20" height="8" x="2" y="14" rx="2"/><path d="M6 6h.01M6 18h.01"/>',
  puce:
    '<rect width="16" height="16" x="4" y="4" rx="2"/>' +
    '<rect width="6" height="6" x="9" y="9" rx="1"/>' +
    '<path d="M15 2v2M15 20v2M2 15h2M2 9h2M20 15h2M20 9h2M9 2v2M9 20v2"/>',
  memoire:
    '<path d="M6 19v-3M10 19v-3M14 19v-3M18 19v-3M8 11V9M16 11V9M12 11V9M2 15h20"/>' +
    '<path d="M2 7a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v1.1a2 2 0 0 0 0 3.84V17a2 2 0 0 1-2' +
    ' 2H4a2 2 0 0 1-2-2v-5.06a2 2 0 0 0 0-3.84Z"/>',
  disque:
    '<path d="M22 12H2"/>' +
    '<path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0' +
    ' 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/><path d="M6 16h.01M10 16h.01"/>',
  tm:
    '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/>' +
    '<path d="M12 7v5l4 2"/>',
  gpu:
    '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M11 9h4a2 2 0 0 0 2-2V3"/>' +
    '<circle cx="9" cy="9" r="2"/><path d="M7 21v-4a2 2 0 0 1 2-2h4"/>' +
    '<circle cx="15" cy="15" r="2"/>',
  cle:
    '<path d="M2.59 17.41A2 2 0 0 0 2 18.83V21a1 1 0 0 0 1 1h3a1 1 0 0 0 1-1v-1a1 1 0 0 1' +
    ' 1-1h1a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h.17a2 2 0 0 0 1.42-.59l.81-.81a6.5 6.5 0 1' +
    ' 0-4-4z"/><circle cx="16.5" cy="7.5" r=".5"/>',
  reseau:
    '<circle cx="12" cy="12" r="10"/>' +
    '<path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20M2 12h20"/>',
};
ICONS.systeme = SYS_PICTO_PATHS.serveur;
ICONS.tickets =
  '<path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2' +
  ' 0 0 0-2-2H4a2 2 0 0 0-2 2Z"/><path d="M13 5v2M13 11v2M13 17v2"/>';
ICONS.routines =
  '<path d="M21 7.5V6a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h3.5"/>' +
  '<path d="M16 2v4M8 2v4M3 10h5"/><path d="M17.5 17.5 16 16.3V14"/>' +
  '<circle cx="16" cy="16" r="6"/>';
ICONS.workflows =
  '<rect width="8" height="8" x="3" y="3" rx="2"/><path d="M7 11v4a2 2 0 0 0 2 2h4"/>' +
  '<rect width="8" height="8" x="13" y="13" rx="2"/>';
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
window.addEventListener('hashchange', () => {
  const route = rkParseHashRoute();
  if (!route) return;
  if (route.id !== currentTabId()) rkNavigateToTabId(route.id);
  rkApplyHashRoute(route);
});
