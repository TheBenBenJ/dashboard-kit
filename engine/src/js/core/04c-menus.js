/*
 * Drop-down menus of the page: the profile menu of the top bar and the ⋯ menu of the blocks.
 * One row drawing and one way to open and close for both, so that they look and answer alike.
 *
 * Declares: rkCloseMenus, rkBuildMenuRow, rkBuildMenuGroup, rkAttachMenu, rkBuildProfileMenu.
 */
/**
 * Opens or closes one menu; its trigger is the element just before it and says the state.
 *
 * @param {HTMLElement} menu
 * @param {boolean} open
 */
function rkSetMenuOpen(menu, open) {
  menu.classList.toggle('ouvert', open);
  const trigger = menu.previousElementSibling;
  if (trigger) trigger.setAttribute('aria-expanded', open ? 'true' : 'false');
}
/**
 * Closes the open header and kebab menus.
 *
 * @param {HTMLElement|null} except - a menu to leave open
 */
function rkCloseMenus(except) {
  document.querySelectorAll('.rk-menu.ouvert').forEach((menu) => {
    if (menu !== except) rkSetMenuOpen(menu, false);
  });
}
/** Binds, once for the page, what closes a menu from outside: a click elsewhere, Escape. */
function rkBindMenuDismiss() {
  if (window.__rkClic) return;
  window.__rkClic = true;
  document.addEventListener('click', () => rkCloseMenus(null));
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    const menu = document.querySelector('.rk-menu.ouvert');
    if (!menu) return;
    rkCloseMenus(null);
    if (menu.previousElementSibling) menu.previousElementSibling.focus();
  });
}
/**
 * Puts a menu behind its trigger, side by side in a wrapper: a menu inside the button itself
 * would nest buttons, which neither the keyboard nor a screen reader can walk through.
 *
 * @param {HTMLElement} wrapper - positioned parent of both
 * @param {HTMLButtonElement} trigger
 * @param {HTMLElement} menu
 * @param {function(): void} [onOpen] - brings the rows up to date each time the menu opens
 */
function rkAttachMenu(wrapper, trigger, menu, onOpen) {
  wrapper.appendChild(trigger);
  wrapper.appendChild(menu);
  trigger.setAttribute('aria-expanded', 'false');
  trigger.onclick = (event) => {
    event.stopPropagation();
    rkCloseMenus(menu);
    const open = !menu.classList.contains('ouvert');
    if (open && onOpen) onOpen();
    rkSetMenuOpen(menu, open);
  };
}
/**
 * A pictogram of a menu row drawn from a glyph of RK_GLYPHS.
 *
 * @param {string} glyph
 * @returns {HTMLElement}
 */
function rkMenuGlyph(glyph) {
  const holder = el('span');
  holder.innerHTML = rkSvg(glyph);
  return holder.firstElementChild;
}
/**
 * One row of a menu: pictogram on its neutral square, label, and a grey second line which takes
 * no room while its texts are empty. The menu closes on click unless `keepOpen`.
 *
 * @param {HTMLElement} menu
 * @param {MenuRowOptions} options
 * @returns {HTMLButtonElement}
 */
function rkBuildMenuRow(menu, { icon, label, details, onSelect, className, keepOpen }) {
  const row = el('button', 'rk-mn' + (className ? ' ' + className : ''));
  row.type = 'button';
  const picture = el('span', 'rk-mn-p');
  picture.appendChild(icon);
  row.appendChild(picture);
  const text = el('span', 'rk-mn-t');
  text.appendChild(el('span', 'lib', label));
  const secondLine = el('span', 'rk-mn-s');
  (details || []).forEach((detail) => {
    secondLine.appendChild(detail);
  });
  text.appendChild(secondLine);
  row.appendChild(text);
  row.onclick = (event) => {
    event.stopPropagation();
    if (!keepOpen) rkSetMenuOpen(menu, false);
    onSelect();
  };
  return row;
}
/**
 * Adds a group of rows to a menu; the groups are set apart by a thin line.
 *
 * @param {HTMLElement} menu
 * @param {Array<HTMLElement|null>} rows - the null ones are left out
 */
function rkBuildMenuGroup(menu, rows) {
  const shown = rows.filter(Boolean);
  if (!shown.length) return;
  const group = el('div', 'rk-mn-g');
  shown.forEach((row) => {
    group.appendChild(row);
  });
  menu.appendChild(group);
}
/** Asks the server for a full refresh; the journal of the refreshes tells how it went. */
function rkRequestRefresh() {
  fetch('/refresh', { method: 'POST' }).catch(() => {});
}
/**
 * « Mode sombre » row: a switch that says the current mode. The menu stays open, so that the
 * change is seen and can be undone at once.
 *
 * @param {HTMLElement} menu
 * @returns {{row: HTMLButtonElement, sync: function(): void}}
 */
function rkBuildThemeRow(menu) {
  const knob = rkMiniSwitch({ mini: true, drawn: true });
  const row = rkBuildMenuRow(menu, {
    icon: createIcon('moon'),
    label: 'Mode sombre',
    keepOpen: true,
    onSelect: () => {
      rkToggleThemeMode();
      sync();
    },
  });
  const sync = () => {
    const dark = document.documentElement.dataset.theme === 'dark';
    knob.setOn(dark);
    row.setAttribute('aria-checked', dark ? 'true' : 'false');
  };
  row.setAttribute('role', 'switch');
  row.appendChild(knob);
  sync();
  return { row, sync };
}
/**
 * Row that folds or unfolds the desktop sidebar, named after what a click does.
 *
 * @param {HTMLElement} menu
 * @param {HTMLElement} sidebarToggle - the header button the row clicks
 * @returns {{row: HTMLButtonElement, sync: function(): void}}
 */
function rkBuildSidebarRow(menu, sidebarToggle) {
  const row = rkBuildMenuRow(menu, {
    icon: rkMenuGlyph(RK_GLYPHS.panel),
    label: 'Replier la barre latérale',
    className: 'rk-replier',
    onSelect: () => sidebarToggle.click(),
  });
  const sync = () => {
    const folded = document.body.classList.contains('rk-replie');
    row.querySelector('.lib').textContent = (folded ? 'Déplier' : 'Replier') + ' la barre latérale';
  };
  return { row, sync };
}
/**
 * Row to the settings of the program this page runs in (dashboard-kit: services, routines, display).
 *
 * @param {HTMLElement} menu
 * @returns {HTMLButtonElement|null} null when the page runs by itself
 */
function rkBuildSettingsRow(menu) {
  if (!RK_OWNER.reglages) return null;
  return rkBuildMenuRow(menu, {
    icon: createIcon('tk-admin'),
    label: 'Services et réglages',
    onSelect: () => location.assign(RK_OWNER.reglages),
  });
}
/**
 * Admin-mode row, with the counts of tickets for the owner and of open problems.
 *
 * @param {Brief} brief
 * @param {HTMLElement} menu
 * @returns {HTMLButtonElement|null} null when the page has no admin screen
 */
function rkBuildAdminRow(brief, menu) {
  if (!RK_ADMIN.some((id) => brief.themes.some((theme) => theme.id === id))) return null;
  const notifications = brief.themes.find((theme) => theme.id === 'notifications') || {};
  return rkBuildMenuRow(menu, {
    icon: createIcon('tk-admin'),
    label: document.body.classList.contains('rk-admin') ? 'Quitter le mode admin' : 'Mode admin',
    details: [
      el('small', 'tk-menu-n'),
      el('small', 'pb-menu-n', issueCountLabel(notifications.problemes || 0)),
    ],
    className: 'rk-admin-btn',
    onSelect: () => rkSetAdminMode(!document.body.classList.contains('rk-admin')),
  });
}
/**
 * Text of the unseen-issue count, empty for none.
 * @param {number} unseenCount
 * @returns {string}
 */
function issueCountLabel(unseenCount) {
  return unseenCount ? unseenCount + '\u00a0problème' + (unseenCount > 1 ? 's' : '') : '';
}
/**
 * The profile menu: display, refreshes, admin mode.
 *
 * @param {Brief} brief
 * @param {HTMLElement} sidebarToggle - the header button that folds the sidebar
 * @returns {{menu: HTMLElement, onOpen: function(): void}}
 */
function rkBuildProfileMenu(brief, sidebarToggle) {
  const menu = el('div', 'rk-menu');
  const theme = rkBuildThemeRow(menu);
  const sidebar = rkBuildSidebarRow(menu, sidebarToggle);
  const journalStatus = el('small');
  const stand =
    SYNC_ENABLED &&
    rkBuildMenuRow(menu, {
      icon: createIcon('rk-horloge'),
      label: 'Socle, bureau ou voiture',
      className: 'sk-open',
      onSelect: rkOpenStand,
    });
  rkBuildMenuGroup(menu, [theme.row, sidebar.row, stand]);
  rkBuildMenuGroup(menu, [
    SYNC_ENABLED &&
      rkBuildMenuRow(menu, {
        icon: createIcon('refresh'),
        label: 'Actualiser les relevés',
        onSelect: rkRequestRefresh,
      }),
    !PUBLIE &&
      rkBuildMenuRow(menu, {
        icon: createIcon('sparkles'),
        label: 'Relire mails et agenda',
        onSelect: rkRequestRefresh,
      }),
    SYNC_ENABLED &&
      rkBuildMenuRow(menu, {
        icon: createIcon('activite'),
        label: 'Journal des actualisations',
        details: [journalStatus],
        onSelect: rkOpenRefreshLogModal,
      }),
  ]);
  rkBuildMenuGroup(menu, [rkBuildSettingsRow(menu), rkBuildAdminRow(brief, menu)]);
  const onOpen = () => {
    theme.sync();
    sidebar.sync();
    if (SYNC_ENABLED) rkLogUpdateMenu(journalStatus);
  };
  return { menu, onOpen };
}
