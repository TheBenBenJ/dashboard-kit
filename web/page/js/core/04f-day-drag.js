const DAY_DRAG_CLASS = 'rk-tri-en-cours';
const DAY_DRAG_GHOST_GAP_PX = 14;
const UNDO_BAR_MS = 8000;
function dayDragTray(days) {
  const tray = el('div', 'rk-day-tray');
  const targets = days.map((day) => {
    const node = tray.appendChild(el('div'));
    node.appendChild(el('small', null, day.day));
    node.appendChild(el('b', null, day.num));
    if (day.today) node.setAttribute('aria-current', 'date');
    if (day.disabled) node.dataset.vide = '';
    return { ...day, node };
  });
  document.body.appendChild(tray);
  return { tray, targets };
}
function rkDayDragStart({ label, days }) {
  const opened = days[0].node ? null : dayDragTray(days);
  const targets = (opened ? opened.targets : days).filter((day) => !day.disabled);
  const ghost = document.body.appendChild(el('div', 'rk-day-ghost', label));
  ghost.setAttribute('aria-hidden', 'true');
  ghost.hidden = true;
  targets.forEach(({ node }) => {
    node.classList.add('rk-day-target');
  });
  document.body.classList.add(DAY_DRAG_CLASS);
  let over = null;
  const aim = (target) => {
    if (over) over.node.classList.remove('rk-day-over');
    if (target) target.node.classList.add('rk-day-over');
    over = target;
  };
  const isUnder = (node, x, y) => {
    const box = node.getBoundingClientRect();
    return x >= box.left && x <= box.right && y >= box.top && y <= box.bottom;
  };
  const cancel = () => {
    aim(null);
    targets.forEach(({ node }) => {
      node.classList.remove('rk-day-target');
    });
    ghost.remove();
    if (opened) opened.tray.remove();
    document.body.classList.remove(DAY_DRAG_CLASS);
  };
  return {
    move(x, y) {
      aim(targets.find(({ node }) => isUnder(node, x, y)) || null);
      const inTray = Boolean(opened && isUnder(opened.tray, x, y));
      const above = inTray ? opened.tray.getBoundingClientRect().top : y;
      ghost.style.transform =
        'translate(' + x + 'px, ' + (above - DAY_DRAG_GHOST_GAP_PX) + 'px) translate(-50%, -100%)';
      ghost.hidden = Boolean(opened) && !inTray;
      return inTray || Boolean(over);
    },
    end() {
      const date = over ? over.date : null;
      cancel();
      return date;
    },
    cancel,
  };
}
function rkDayChoices(days, value, onChange) {
  const choices = days.map((day) => {
    const content = el('span');
    content.appendChild(el('span', null, day.day));
    content.appendChild(document.createTextNode(' '));
    content.appendChild(el('b', null, day.num));
    return {
      value: day.date,
      label: day.day + ' ' + day.num,
      content,
      disabled: day.disabled,
    };
  });
  return rkMiniSegments(choices, value, onChange, { className: 'rk-day-choices', label: 'Jour' });
}
function rkUndoBar(text, onUndo) {
  document.querySelector('.rk-undo')?.remove();
  const bar = el('div', 'rk-undo');
  bar.setAttribute('role', 'status');
  bar.appendChild(el('span', null, text));
  if (onUndo) {
    const undo = rkButton('Annuler', {
      mini: true,
      onClick: () => {
        bar.remove();
        onUndo();
      },
    });
    bar.appendChild(undo);
  }
  document.body.appendChild(bar);
  setTimeout(() => bar.remove(), UNDO_BAR_MS);
}
