/*
 * Admin mode: the sidebar shows only those screens and « Retour au Dashboard », the profile menu
 * says « Mode admin » or « Quitter le mode admin »; the mode is saved on the device (rk:admin,
 * rk:admin-onglet) and a URL with #<screen>, #tickets/<n> or #workflows/<unit> opens the requested
 * screen.
 */
const RK_ADMIN = [];
/** Screens that joined another one: their old address and the last screen kept on a device. */
const RK_MOVED_TABS = {};
/** Screen id -> what opens the detail of a link to it (`#tickets/12`); false when it did nothing. */
const RK_LINK_OPENERS = {};
/** Run after each render of the page, with the day on view. */
const RK_AFTER_RENDER = [];
/**
 * Declares the screens of an added module (`addons/<name>/js`): the program names none of them, so
 * the same page works without the module.
 * @param {object} screens
 * @param {string[]} screens.ids admin screens, in the order of the menu
 * @param {Record<string, string>} [screens.moved] former screen id -> the screen it joined
 * @param {Record<string, function(string): (boolean|void)>} [screens.openers] see RK_LINK_OPENERS
 * @param {Record<string, function(object): (Node|null)>} [screens.renderers] block type -> builder
 * @param {function(Brief): void} [screens.afterRender] see RK_AFTER_RENDER
 * @returns {void}
 */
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
/**
 * Whether a screen id belongs to the admin mode.
 * @param {string} id
 * @returns {boolean}
 */
function rkIsAdminTab(id) {
  return RK_ADMIN.indexOf(id) >= 0;
}
/**
 * Goes to a screen by id, back to the top of the page.
 * @param {string} id
 * @returns {boolean} false when the day has no such screen
 */
function rkNavigateToTabId(id) {
  const brief = briefs[dayIndex];
  const index = brief ? brief.themes.findIndex((theme) => theme.id === id) : -1;
  if (index < 0) return false;
  goToTheme(index);
  rkShowScreenTop();
  return true;
}
/**
 * Enters or leaves the admin mode: enter on the last admin screen viewed; leave on the last
 * Dashboard screen, otherwise Home.
 * @param {boolean} on
 * @returns {void}
 */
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
/**
 * Reads the URL hash: `#tickets/12` is screen `tickets`, detail `12`.
 * @returns {{id: string, detail: string} | null} null when the hash is not a screen
 */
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
/**
 * The screen to open on load: URL hash, then session screen, then admin mode stored on the
 * device.
 * @returns {string | null}
 */
function rkInitialTabId() {
  const route = rkParseHashRoute();
  if (route) return route.id;
  try {
    const session = sessionStorage.getItem('perso:onglet');
    if (session) return RK_MOVED_TABS[session] || session;
  } catch (error) {}
  return readStorage('rk:admin') === '1' ? readStorage('rk:admin-onglet') || RK_ADMIN[0] : null;
}
/**
 * After each screen change: mode class, persisted state, URL hash (#screen, empty for Home),
 * profile menu label.
 * @param {string} id the screen now shown
 * @returns {void}
 */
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
/**
 * Opens what a URL hash points at inside its screen: a ticket, a workflow, or a cloud agent's
 * sign-in (`#systeme/reconnexion/claude`, the link of a « grant » problem).
 * @param {{id: string, detail: string} | null} route
 * @returns {void}
 */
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
