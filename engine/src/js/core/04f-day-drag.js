/*
 * Moving something to another day by dragging it: one way for the workouts, the tasks and the
 * reminders. A mouse drags at once, a finger after a long press, like the order of the task lists.
 * The days are those the card already shows, else a tray of days that opens while something is
 * dragged. Each move shows « Annuler » for a few seconds. Exports rkDayDragStart, rkBindDayDrag,
 * rkDayChoices and rkUndoBar; depends on the TASKS_* press settings (05-home-control.js), rkButton
 * and rkMiniSegments.
 */

const DAY_DRAG_CLASS = 'rk-tri-en-cours'; // the page neither selects text nor shows another cursor
const DAY_DRAG_GHOST_GAP_PX = 14; // the label stays visible above a finger
const UNDO_BAR_MS = 8000;

/**
 * The tray of days, for what is dragged out of a list.
 * @param {Array<DayTarget>} days
 * @returns {{ tray: HTMLElement, targets: Array<DayTarget> }}
 */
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

/**
 * Starts a drag towards a day. The caller follows the pointer and calls `move`, then `end`.
 * @param {{ label: string, days: Array<DayTarget> }} options `days` without a `node` open the tray
 * @returns {DayDrag}
 */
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
      const above = inTray ? opened.tray.getBoundingClientRect().top : y; // never over the days
      ghost.style.transform =
        'translate(' + x + 'px, ' + (above - DAY_DRAG_GHOST_GAP_PX) + 'px) translate(-50%, -100%)';
      ghost.hidden = Boolean(opened) && !inTray; // a list already moves its own row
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

/**
 * Whether a pointer went further than a tolerance from where it was pressed.
 * @param {{ clientX: number, clientY: number }} from
 * @param {{ clientX: number, clientY: number }} to
 * @param {number} tolerancePx
 * @returns {boolean}
 */
function dayDragMovedBeyond(from, to, tolerancePx) {
  return (
    Math.abs(to.clientX - from.clientX) > tolerancePx ||
    Math.abs(to.clientY - from.clientY) > tolerancePx
  );
}

/**
 * Lets the nodes of a card be dragged to a day: a mouse press that moves, or a long press.
 * @param {HTMLElement} host - the node that holds what can be dragged
 * @param {{ pick: function(Element): ({ label: string, days: Array<DayTarget>,
 *   onDrop: function(string): void }|null) }} options `pick` says what a pressed node drags
 * @returns {void}
 */
function rkBindDayDrag(host, { pick }) {
  const press = { item: null, from: null, drag: null, timer: 0, endedAt: 0 };
  const start = () => {
    press.drag = rkDayDragStart(press.item);
    press.drag.move(press.from.clientX, press.from.clientY);
  };
  const finish = (dropped) => {
    clearTimeout(press.timer);
    const { item, drag } = press;
    press.item = null;
    press.drag = null;
    if (!drag) return;
    press.endedAt = Date.now();
    if (!dropped) return drag.cancel();
    const date = drag.end();
    if (date) item.onDrop(date);
  };
  dayDragBindMouse(host, { press, pick, start, finish });
  dayDragBindTouch(host, { press, pick, start, finish });
  host.addEventListener('dragstart', (event) => event.preventDefault());
  /* releasing a drag is not a click */
  host.addEventListener(
    'click',
    (event) => {
      if (Date.now() - press.endedAt > TASKS_CLICK_SUPPRESS_MS) return;
      event.stopPropagation();
      event.preventDefault();
    },
    true
  );
}

/**
 * The mouse side of rkBindDayDrag; Escape gives up.
 * @param {HTMLElement} host
 * @param {Object} binding - `press` state, `pick`, `start` and `finish` of rkBindDayDrag
 * @returns {void}
 */
function dayDragBindMouse(host, { press, pick, start, finish }) {
  host.addEventListener('mousedown', (event) => {
    if (event.button) return;
    press.item = pick(event.target);
    if (!press.item) return;
    press.from = event;
    const moved = (move) => {
      if (!press.drag && dayDragMovedBeyond(press.from, move, TASKS_MOUSE_DRAG_THRESHOLD_PX))
        start();
      if (press.drag) press.drag.move(move.clientX, move.clientY);
    };
    const stop = (dropped) => {
      document.removeEventListener('mousemove', moved);
      document.removeEventListener('mouseup', release);
      document.removeEventListener('keydown', giveUp);
      finish(dropped);
    };
    const release = () => stop(true);
    const giveUp = (key) => key.key === 'Escape' && stop(false);
    document.addEventListener('mousemove', moved);
    document.addEventListener('mouseup', release);
    document.addEventListener('keydown', giveUp);
  });
}

/**
 * The finger side of rkBindDayDrag: a finger that moves before the long press scrolls the page.
 * @param {HTMLElement} host
 * @param {Object} binding - `press` state, `pick`, `start` and `finish` of rkBindDayDrag
 * @returns {void}
 */
function dayDragBindTouch(host, { press, pick, start, finish }) {
  const follow = (event) => {
    const touch = event.touches[0];
    if (press.drag) {
      event.preventDefault();
      press.drag.move(touch.clientX, touch.clientY);
    } else if (
      press.item &&
      dayDragMovedBeyond(press.from, touch, TASKS_TOUCH_CANCEL_THRESHOLD_PX)
    ) {
      finish(false);
    }
  };
  host.addEventListener(
    'touchstart',
    (event) => {
      if (event.touches.length !== 1) return finish(false);
      press.item = pick(event.target);
      if (!press.item) return;
      press.from = { clientX: event.touches[0].clientX, clientY: event.touches[0].clientY };
      press.timer = setTimeout(start, TASKS_LONG_PRESS_MS);
    },
    { passive: true }
  );
  host.addEventListener('touchmove', follow, { passive: false });
  host.addEventListener('touchend', (event) => {
    if (press.drag && event.cancelable) event.preventDefault();
    finish(true);
  });
  host.addEventListener('touchcancel', () => finish(false));
  host.addEventListener('contextmenu', (event) => {
    if (press.drag) event.preventDefault();
  });
}

/**
 * The same days as buttons, for the keyboard and the sheets.
 * @param {Array<DayTarget>} days
 * @param {string|null} value - the date already chosen
 * @param {function(string): void} onChange
 * @returns {HTMLElement}
 */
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

/**
 * Says what was just done, with « Annuler » for a few seconds. One bar at a time.
 * @param {string} text
 * @param {(function(): void)|null} [onUndo] - no button without it (a refusal)
 * @returns {void}
 */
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
