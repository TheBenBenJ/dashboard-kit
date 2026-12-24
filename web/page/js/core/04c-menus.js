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
