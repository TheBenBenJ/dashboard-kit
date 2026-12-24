const TASKS_VISIBLE_ROWS = 5;
const TASKS_GROUP_REORDER_DELAY_MS = 450;
const TASKS_SETTLE_ANIMATION_MS = 220;
const TASKS_SWAP_ANIMATION_MS = 130;
const TASKS_DROP_ANIMATION_MS = 140;
const TASKS_CLICK_SUPPRESS_MS = 300;
const TASKS_LONG_PRESS_MS = 300;
const TASKS_MOUSE_DRAG_THRESHOLD_PX = 5;
const TASKS_TOUCH_CANCEL_THRESHOLD_PX = 8;
const TASKS_AUTOSCROLL_TOP_EDGE_PX = 130;
const TASKS_AUTOSCROLL_BOTTOM_EDGE_PX = 70;
const TASKS_AUTOSCROLL_BOTTOM_LIST_MARGIN_PX = 20;
const TASKS_AUTOSCROLL_STEP_PX = 7;
const TASKS_ADD_ROW_CLASS = 'tache-nouvelle';
let RK_LAST_SELF_EDIT_MS = 0;
function tasksRows(list) {
  return [].slice.call(list.ul.children).filter((row) => row.dataset.tri);
}
function tasksIsDone(row) {
  return row.classList.contains('fait');
}
function tasksKeys(list) {
  return JSON.stringify(tasksRows(list).map((row) => row.dataset.tri));
}
function tasksOrder(list) {
  const rank = Object.create(null);
  const rows = tasksRows(list);
  let next = 0;
  try {
    JSON.parse(readStorage(list.storageKey) || '[]').forEach((key, position) => {
      rank[key] = position;
    });
  } catch (error) {}
  const known = rows
    .filter((row) => rank[row.dataset.tri] != null)
    .sort((first, second) => rank[first.dataset.tri] - rank[second.dataset.tri]);
  const sorted = rows.map((row) => (rank[row.dataset.tri] != null ? known[next++] : row));
  const doneRows = sorted.filter(tasksIsDone);
  const addRow = [].find.call(list.ul.children, (row) =>
    row.classList.contains(TASKS_ADD_ROW_CLASS)
  );
  sorted
    .filter((row) => !tasksIsDone(row))
    .forEach((row) => {
      list.ul.insertBefore(row, addRow || null);
    });
  doneRows.forEach((row) => {
    list.ul.insertBefore(row, null);
  });
  if (!doneRows.length) {
    if (list.doneGroup) {
      list.doneGroup.remove();
      list.doneGroup = null;
    }
    return;
  }
  if (!list.doneGroup) list.doneGroup = el('li', 'rk-faites');
  list.doneGroup.textContent = 'Traitées · ' + doneRows.length;
  list.ul.insertBefore(list.doneGroup, doneRows[0]);
}
function tasksRegroup(list) {
  if (list.dragged) return;
  const before = tasksRows(list)
    .filter((row) => row.offsetHeight > 0)
    .map((row) => ({ row, top: row.offsetTop }));
  tasksOrder(list);
  tasksFold(list);
  before.forEach(({ row, top }) => {
    const shift = top - row.offsetTop;
    if (shift && row.offsetHeight && row.animate)
      row.animate([{ transform: 'translateY(' + shift + 'px)' }, { transform: 'none' }], {
        duration: TASKS_SETTLE_ANIMATION_MS,
        easing: 'ease-out',
      });
  });
}
function tasksFold(list) {
  const rows = tasksRows(list);
  const ranked = rows.filter((row) => !tasksIsDone(row)).concat(rows.filter(tasksIsDone));
  const isWhole = list.standIn || rows.length <= list.visibleRows;
  const seen = isWhole ? rows : ranked.slice(0, list.visibleRows);
  if (rows.includes(list.latest) && !seen.includes(list.latest)) seen.splice(-1, 1, list.latest);
  rows.forEach((row) => {
    row.classList.toggle('plie', !seen.includes(row));
  });
  if (list.doneGroup) list.doneGroup.classList.toggle('plie', !seen.some(tasksIsDone));
  if (list.more) list.more.remove();
  list.more = null;
  if (isWhole) return;
  list.more = rkMoreList({
    label: 'Tout voir',
    value: String(rows.length),
    title: list.title,
    fill: (area) => tasksOpen(list, area),
    onClose: () => tasksClose(list),
  });
  list.ul.after(list.more);
}
function tasksOpen(list, area) {
  const { ul, frames } = list;
  list.standIn = ul.cloneNode(true);
  ul.replaceWith(list.standIn);
  const inner = frames.reduce((parent, className) => {
    const frame = el('div', className);
    parent.appendChild(frame);
    return frame;
  }, area);
  inner.appendChild(ul);
  const { more } = list;
  tasksFold(list);
  list.standIn.after(more);
  list.more = more;
}
function tasksClose(list) {
  if (!list.standIn) return;
  list.standIn.replaceWith(list.ul);
  list.standIn = null;
  tasksFold(list);
}
function tasksTarget(list, node) {
  if (node.nodeType !== 1) node = node.parentNode;
  if (node.closest('input,button,a,label,select,textarea')) return null;
  const row = node.closest('li[data-tri]');
  return row && row.parentNode === list.ul && !tasksIsDone(row) ? row : null;
}
function tasksFollow(list) {
  const { ul, dragged } = list;
  list.overDays = Boolean(list.dayDrag?.move(list.pointerX, list.pointerY));
  if (list.overDays) return;
  const others = tasksRows(list).filter(
    (row) => row !== dragged && row.offsetHeight > 0 && !tasksIsDone(row)
  );
  const pointerPage = list.pointerY + window.scrollY;
  list.offsetY = pointerPage - list.baseY;
  const middle = dragged.offsetTop + list.offsetY + dragged.offsetHeight / 2;
  let before = null;
  let index;
  for (index = 0; index < others.length; index++) {
    if (middle < others[index].offsetTop + others[index].offsetHeight / 2) {
      before = others[index];
      break;
    }
  }
  let following = dragged.nextElementSibling;
  while (following && (!following.dataset.tri || tasksIsDone(following) || !following.offsetHeight))
    following = following.nextElementSibling;
  if (before !== following && others.length) {
    const positions = others.map((row) => row.offsetTop);
    const topBefore = dragged.offsetTop;
    ul.insertBefore(dragged, before || others[others.length - 1].nextSibling);
    list.baseY += dragged.offsetTop - topBefore;
    list.offsetY = pointerPage - list.baseY;
    others.forEach((row, position) => {
      const shift = positions[position] - row.offsetTop;
      if (shift && row.animate)
        row.animate([{ transform: 'translateY(' + shift + 'px)' }, { transform: 'none' }], {
          duration: TASKS_SWAP_ANIMATION_MS,
          easing: 'ease-out',
        });
    });
  }
  const all = others.concat(dragged);
  const top = Math.min.apply(
    null,
    all.map((row) => row.offsetTop)
  );
  const bottom = Math.max.apply(
    null,
    all.map((row) => row.offsetTop + row.offsetHeight)
  );
  list.offsetY = Math.max(
    top - dragged.offsetTop,
    Math.min(bottom - dragged.offsetTop - dragged.offsetHeight, list.offsetY)
  );
  dragged.style.transform = 'translateY(' + list.offsetY + 'px)';
}
function tasksAutoScroll(list) {
  if (!list.dragged || list.standIn) return;
  const box = list.ul.getBoundingClientRect();
  const height = window.innerHeight;
  const direction =
    list.pointerY < TASKS_AUTOSCROLL_TOP_EDGE_PX && box.top < TASKS_AUTOSCROLL_TOP_EDGE_PX
      ? -1
      : list.pointerY > height - TASKS_AUTOSCROLL_BOTTOM_EDGE_PX &&
          box.bottom > height - TASKS_AUTOSCROLL_BOTTOM_LIST_MARGIN_PX
        ? 1
        : 0;
  if (direction && !list.overDays) {
    window.scrollBy(0, direction * TASKS_AUTOSCROLL_STEP_PX);
    tasksFollow(list);
  }
  list.frame = requestAnimationFrame(() => {
    tasksAutoScroll(list);
  });
}
function tasksTake(list, row, pointerY) {
  list.dragged = row;
  list.pointerY = pointerY;
  list.baseY = pointerY + window.scrollY;
  list.offsetY = 0;
  list.orderBefore = tasksKeys(list);
  list.nextBefore = row.nextSibling;
  const days = list.dayDrop?.daysOf(row.dataset.tri);
  if (days) list.dayDrag = rkDayDragStart({ label: row.querySelector('b').textContent, days });
  row.classList.add('rk-glisse');
  document.body.classList.add('rk-tri-en-cours');
  try {
    getSelection().removeAllRanges();
  } catch (error) {}
  list.frame = requestAnimationFrame(() => {
    tasksAutoScroll(list);
  });
}
function tasksDrop(list) {
  if (!list.dragged) return;
  cancelAnimationFrame(list.frame);
  const row = list.dragged;
  const shift = list.offsetY;
  list.dragged = null;
  list.dragEndedAt = Date.now();
  row.style.transform = '';
  row.classList.remove('rk-glisse');
  document.body.classList.remove('rk-tri-en-cours');
  const date = list.dayDrag?.end();
  list.dayDrag = null;
  if (date) {
    list.ul.insertBefore(row, list.nextBefore);
    tasksFold(list);
    list.dayDrop.onDrop(row.dataset.tri, date);
    return;
  }
  if (shift && row.animate)
    row.animate([{ transform: 'translateY(' + shift + 'px)' }, { transform: 'none' }], {
      duration: TASKS_DROP_ANIMATION_MS,
      easing: 'ease-out',
    });
  if (tasksKeys(list) !== list.orderBefore) writeStorage(list.storageKey, tasksKeys(list));
  tasksFold(list);
}
function tasksOnMouseDown(list, event) {
  if (event.button) return;
  const row = tasksTarget(list, event.target);
  if (!row) return;
  const startX = event.clientX;
  const startY = event.clientY;
  function moved(moveEvent) {
    list.pointerX = moveEvent.clientX;
    list.pointerY = moveEvent.clientY;
    if (list.dragged) {
      moveEvent.preventDefault();
      tasksFollow(list);
    } else if (
      Math.abs(moveEvent.clientY - startY) > TASKS_MOUSE_DRAG_THRESHOLD_PX ||
      Math.abs(moveEvent.clientX - startX) > TASKS_MOUSE_DRAG_THRESHOLD_PX
    ) {
      tasksTake(list, row, startY);
      list.pointerY = moveEvent.clientY;
      tasksFollow(list);
    }
  }
  function release() {
    document.removeEventListener('mousemove', moved);
    document.removeEventListener('mouseup', release);
    tasksDrop(list);
  }
  document.addEventListener('mousemove', moved);
  document.addEventListener('mouseup', release);
}
function tasksOnTouchStart(list, event) {
  if (event.touches.length !== 1) return;
  const row = tasksTarget(list, event.target);
  if (!row) return;
  list.touchX = event.touches[0].clientX;
  list.touchY = event.touches[0].clientY;
  list.pressTimer = setTimeout(() => {
    list.pressTimer = null;
    tasksTake(list, row, list.touchY);
  }, TASKS_LONG_PRESS_MS);
}
function tasksOnTouchMove(list, event) {
  const touch = event.touches[0];
  if (list.dragged) {
    event.preventDefault();
    list.pointerX = touch.clientX;
    list.pointerY = touch.clientY;
    tasksFollow(list);
  } else if (
    list.pressTimer &&
    (Math.abs(touch.clientX - list.touchX) > TASKS_TOUCH_CANCEL_THRESHOLD_PX ||
      Math.abs(touch.clientY - list.touchY) > TASKS_TOUCH_CANCEL_THRESHOLD_PX)
  ) {
    clearTimeout(list.pressTimer);
    list.pressTimer = null;
  }
}
function tasksEndTouch(list, event) {
  if (list.pressTimer) {
    clearTimeout(list.pressTimer);
    list.pressTimer = null;
  }
  if (list.dragged) {
    if (event.cancelable) event.preventDefault();
    if (event.type === 'touchcancel') {
      list.dayDrag?.cancel();
      list.dayDrag = null;
    }
    tasksDrop(list);
  }
}
function tasksOnMutations(list, mutations) {
  if (
    mutations.some(
      (mutation) =>
        mutation.target.parentNode === list.ul &&
        mutation.target.dataset.tri &&
        /(^|\s)fait(\s|$)/.test(mutation.oldValue || '') !== tasksIsDone(mutation.target)
    )
  ) {
    clearTimeout(list.groupTimer);
    list.groupTimer = setTimeout(() => {
      tasksRegroup(list);
    }, TASKS_GROUP_REORDER_DELAY_MS);
  }
}
function tasksBindEvents(list) {
  const { ul } = list;
  ul.addEventListener('dragstart', (event) => {
    event.preventDefault();
  });
  ul.addEventListener(
    'click',
    (event) => {
      if (Date.now() - list.dragEndedAt < TASKS_CLICK_SUPPRESS_MS) {
        event.stopPropagation();
        event.preventDefault();
      }
    },
    true
  );
  ul.addEventListener('mousedown', (event) => {
    tasksOnMouseDown(list, event);
  });
  ul.addEventListener(
    'touchstart',
    (event) => {
      tasksOnTouchStart(list, event);
    },
    { passive: true }
  );
  ul.addEventListener(
    'touchmove',
    (event) => {
      tasksOnTouchMove(list, event);
    },
    { passive: false }
  );
  ul.addEventListener('touchend', (event) => {
    tasksEndTouch(list, event);
  });
  ul.addEventListener('touchcancel', (event) => {
    tasksEndTouch(list, event);
  });
  ul.addEventListener('contextmenu', (event) => {
    if (list.pressTimer || list.dragged) event.preventDefault();
  });
}
function rkSetupTaskList(
  ul,
  storageKey,
  { title, frames, visibleRows = TASKS_VISIBLE_ROWS, dayDrop = null }
) {
  const list = {
    ul,
    storageKey,
    title,
    frames,
    visibleRows,
    dayDrop,
    dayDrag: null,
    overDays: false,
    nextBefore: null,
    more: null,
    standIn: null,
    latest: null,
    doneGroup: null,
    groupTimer: 0,
    dragged: null,
    pointerX: 0,
    pointerY: 0,
    baseY: 0,
    offsetY: 0,
    frame: 0,
    pressTimer: null,
    touchX: 0,
    touchY: 0,
    dragEndedAt: 0,
    orderBefore: '',
  };
  tasksBindEvents(list);
  function onSync(event) {
    if (!ul.isConnected) {
      document.removeEventListener('perso:coche', onSync);
      return;
    }
    if (event.detail === storageKey && !list.dragged) {
      tasksOrder(list);
      tasksFold(list);
    }
  }
  new MutationObserver((mutations) => {
    tasksOnMutations(list, mutations);
  }).observe(ul, {
    attributes: true,
    attributeFilter: ['class'],
    attributeOldValue: true,
    subtree: true,
  });
  document.addEventListener('perso:coche', onSync);
  tasksOrder(list);
  tasksFold(list);
  return (latest) => {
    if (latest) list.latest = latest;
    tasksOrder(list);
    tasksFold(list);
  };
}
function updateTabCounts() {
  const brief = briefs[dayIndex];
  brief.themes.forEach((theme, index) => {
    const badge = document.querySelector('#onglets .onglet[data-i="' + index + '"] .compte');
    let count = countThemeItems(theme, brief);
    if (theme.accueil)
      brief.themes.forEach((other) => {
        if (RK_NO_LINK_TABS.indexOf(other.id) >= 0)
          count = (count || 0) + (countThemeItems(other, brief) || 0);
      });
    if (badge) badge.textContent = count || '';
  });
}
function goToTheme(target, noAnim) {
  const brief = briefs[dayIndex];
  const count = brief.themes.length;
  target = (target + count) % count;
  const receding = target < themeIndex;
  themeIndex = target;
  writeStorage('perso:theme', brief.themes[target].id);
  try {
    sessionStorage.setItem('perso:onglet', brief.themes[target].id);
  } catch (error) {}
  document.querySelectorAll('.diapo').forEach((slide, position) => {
    slide.classList.toggle('active', position === target);
    slide.classList.toggle('recule', position === target && receding);
  });
  navHydrateSlide(brief, target);
  rkRememberPage();
  document.querySelectorAll('#onglets .onglet').forEach((tab, position) => {
    tab.setAttribute('aria-selected', position === target ? 'true' : 'false');
  });
  const isHome = !!brief.themes[target].accueil;
  document.getElementById('tuiles').classList.toggle('masque', !isHome);
  const journal = document.getElementById('journal');
  if (journal) journal.classList.toggle('masque', !isHome);
  const tabs = document.getElementById('onglets');
  tabs.classList.remove('ouvert');
  const more = tabs.querySelector('.onglet.plus');
  if (more) {
    const hidden = tabs.querySelector('.onglet[aria-selected="true"]:nth-child(n+6)');
    more.classList.toggle('actif', !!hidden);
    more.querySelector('.lib').textContent = hidden
      ? hidden.querySelector('.lib').textContent
      : 'Plus';
  }
  if (typeof rkUpdateActiveTab === 'function' && document.body.classList.contains('rk')) {
    try {
      if (RK_VIEW_STATE !== 'tableau') rkIsBoardView();
      rkUpdateActiveTab(target);
    } catch (error) {}
  }
  const shown = document.querySelector('#scene .diapo.active');
  if (shown && shown.rkRevealPart) shown.rkRevealPart();
  try {
    rkSyncAdminButtons(brief.themes[target].id);
  } catch (error) {}
  if (!noAnim) {
    rkShowScreenTop();
    requestAnimationFrame(rkShowScreenTop);
  }
}
