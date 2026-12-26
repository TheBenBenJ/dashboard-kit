function rkSetMenuOpen(menu, open) {
  menu.classList.toggle('ouvert', open);
  const trigger = menu.previousElementSibling;
  if (trigger) trigger.setAttribute('aria-expanded', open ? 'true' : 'false');
}
function rkCloseMenus(except) {
  document.querySelectorAll('.rk-menu.ouvert').forEach((menu) => {
    if (menu !== except) rkSetMenuOpen(menu, false);
  });
}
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
function rkMenuGlyph(glyph) {
  const holder = el('span');
  holder.innerHTML = rkSvg(glyph);
  return holder.firstElementChild;
}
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
function rkBuildMenuGroup(menu, rows) {
  const shown = rows.filter(Boolean);
  if (!shown.length) return;
  const group = el('div', 'rk-mn-g');
  shown.forEach((row) => {
    group.appendChild(row);
  });
  menu.appendChild(group);
}
function rkRequestRefresh() {
  fetch('/refresh', { method: 'POST' }).catch(() => {});
}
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
function rkBuildSettingsRow(menu) {
  if (!RK_OWNER.reglages) return null;
  return rkBuildMenuRow(menu, {
    icon: createIcon('tk-admin'),
    label: 'Services et réglages',
    onSelect: () => location.assign(RK_OWNER.reglages),
  });
}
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
function issueCountLabel(unseenCount) {
  return unseenCount ? unseenCount + '\u00a0problème' + (unseenCount > 1 ? 's' : '') : '';
}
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
