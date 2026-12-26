/*
 * Tabs that open when the finger lifts, without waiting for the click of the browser. iOS does not
 * send that click when a link or a button appears on the screen while the finger is down (it takes
 * the tap for a hover: ContentChangeObserver, in WebKit), nor when the finger slides a little: «
 * des fois je suis obligé de cliquer deux fois sur un onglet ».
 *
 * A mouse, a keyboard and VoiceOver keep the click of the browser.
 *
 * Declares: rkLiftOpener, rkLiftPressed, rkLiftIsOver, rkOpenOnLift.
 */
/** Time during which the click that the browser sends for a tap already handled is dropped, in ms. */
const LIFT_ECHO_MS = 700;
/** How far from its button a finger may lift, in px. */
const LIFT_SLOP_PX = 12;

/**
 * The way to open the buttons of a row from a touch: the click that may follow is dropped.
 *
 * @param {HTMLElement} row
 * @returns {function(HTMLElement|null): void} opens a button; null when the touch, already
 *   handled, opens nothing
 */
function rkLiftOpener(row) {
  let openedAt = -Infinity;
  row.addEventListener('pointerdown', () => {
    openedAt = -Infinity;
  });
  row.addEventListener(
    'click',
    (event) => {
      // the clicks of the page and those of a keyboard are never echoes
      if (!event.isTrusted || !event.detail || event.timeStamp - openedAt > LIFT_ECHO_MS) return;
      event.preventDefault();
      event.stopImmediatePropagation();
    },
    true
  );
  return (button) => {
    button?.click();
    openedAt = performance.now();
  };
}

/**
 * The button that a finger has just touched.
 *
 * @param {PointerEvent} event - a pointerdown
 * @returns {HTMLElement|null} null for a mouse or a second finger
 */
function rkLiftPressed(event) {
  if (!event.isPrimary || event.pointerType === 'mouse') return null;
  return event.target.closest('button');
}

/**
 * Whether a finger lifts over the button it touched: elsewhere, the tap is given up.
 *
 * @param {HTMLElement} button
 * @param {{ clientX: number, clientY: number }} event - the pointerup
 * @returns {boolean}
 */
function rkLiftIsOver(button, { clientX, clientY }) {
  const { left, right, top, bottom } = button.getBoundingClientRect();
  const isBeside = clientX < left - LIFT_SLOP_PX || clientX > right + LIFT_SLOP_PX;
  return !isBeside && clientY >= top - LIFT_SLOP_PX && clientY <= bottom + LIFT_SLOP_PX;
}

/**
 * Makes the buttons of a row open when the finger lifts. A finger that scrolls the row opens
 * nothing: the browser then cancels its touch.
 *
 * @param {HTMLElement} row - kept by the page when its buttons are built again
 */
function rkOpenOnLift(row) {
  const open = rkLiftOpener(row);
  let pressed = null;
  row.addEventListener('pointerdown', (event) => {
    pressed = rkLiftPressed(event);
  });
  row.addEventListener('pointercancel', () => {
    pressed = null;
  });
  row.addEventListener('pointerup', (event) => {
    const button = pressed;
    pressed = null;
    if (button && rkLiftIsOver(button, event)) open(button);
  });
}
