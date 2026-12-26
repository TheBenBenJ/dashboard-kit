/*
 * The bubble of the phone tab bar: it glides to the group on screen, and a finger can carry it
 * along the bar, like the tab bars of iOS 26: clear glass that enlarges the button it passes over.
 *
 * Declares: rkBuildTabBubble, rkPlaceTabBubble. Depends on el, and on 04i-lift-tap.js: a tap opens
 * when the finger lifts too.
 */
/** Sideways movement from which a touch carries the bubble rather than taps a button, in px. */
const TAB_BUBBLE_DRAG_PX = 8;

/**
 * Puts the bubble behind a button; with none (an admin screen), the bubble goes away.
 *
 * @param {HTMLElement} capsule
 * @param {HTMLElement|null} button
 */
function tabBubbleGoTo(capsule, button) {
  const bubble = capsule.querySelector('.rk-tb-bubble');
  if (!bubble) return;
  bubble.hidden = !button;
  if (!button) return;
  const buttons = [...capsule.querySelectorAll('.rk-tb-btn')];
  bubble.style.setProperty('--tb-count', String(buttons.length));
  bubble.style.setProperty('--tb-rank', String(buttons.indexOf(button)));
}

/**
 * Puts the bubble behind the button of the group on screen.
 *
 * @param {HTMLElement} bar
 */
function rkPlaceTabBubble(bar) {
  tabBubbleGoTo(bar, bar.querySelector('.rk-tb-btn[aria-current="page"]'));
}

/**
 * The button of the bar under a finger, or the nearest one along the bar.
 *
 * @param {HTMLElement} capsule
 * @param {number} x - horizontal position on the screen
 * @returns {HTMLElement}
 */
function tabBubbleButtonAt(capsule, x) {
  const buttons = [...capsule.querySelectorAll('.rk-tb-btn')];
  return buttons.find((button) => x < button.getBoundingClientRect().right) || buttons.at(-1);
}

/**
 * Where the bubble is when it follows a finger: a rank among the buttons, with its decimals.
 *
 * @param {{ x: number, left: number, width: number, count: number }} spec - the finger, the row of
 *   buttons, in px, and how many there are
 * @returns {number}
 */
function tabBubbleRankAt({ x, left, width, count }) {
  const rank = ((x - left) / width) * count - 0.5;
  return Math.max(0, Math.min(count - 1, rank));
}

/**
 * Carries the bubble under the finger, and marks the button it lies on.
 *
 * @param {HTMLElement} capsule
 * @param {number} x - horizontal position on the screen
 * @returns {HTMLElement} that button
 */
function tabBubbleCarry(capsule, x) {
  const buttons = [...capsule.querySelectorAll('.rk-tb-btn')];
  const { left } = buttons[0].getBoundingClientRect();
  const width = buttons.at(-1).getBoundingClientRect().right - left;
  const over = tabBubbleButtonAt(capsule, x);
  const rank = tabBubbleRankAt({ x, left, width, count: buttons.length });
  tabBubbleGoTo(capsule, over);
  capsule.querySelector('.rk-tb-bubble').style.setProperty('--tb-rank', rank.toFixed(3));
  buttons.forEach((button) => button.classList.toggle('rk-tb-over', button === over));
  return over;
}

/**
 * Adds the bubble to the bar. The section opens when the finger lifts, never on the way: drawing
 * each section passed over would make the bubble stutter.
 *
 * @param {HTMLElement} capsule
 */
function rkBuildTabBubble(capsule) {
  capsule.appendChild(el('span', 'rk-tb-bubble')).hidden = true;
  const open = rkLiftOpener(capsule);
  let startX = null;
  let pressed = null;
  let target = null;
  const release = () => {
    startX = null;
    pressed = null;
    target = null;
    capsule.classList.remove('rk-tb-held', 'rk-tb-carried');
    capsule.querySelector('.rk-tb-over')?.classList.remove('rk-tb-over');
  };
  capsule.addEventListener('pointerdown', (event) => {
    startX = event.clientX;
    pressed = rkLiftPressed(event);
    capsule.classList.add('rk-tb-held');
  });
  capsule.addEventListener('pointermove', (event) => {
    if (startX === null) return;
    if (!target && Math.abs(event.clientX - startX) < TAB_BUBBLE_DRAG_PX) return;
    // from here the finger belongs to the bar: the button under it gets no click of its own
    if (!target) {
      capsule.setPointerCapture(event.pointerId);
      capsule.classList.add('rk-tb-carried');
    }
    target = tabBubbleCarry(capsule, event.clientX);
  });
  capsule.addEventListener('pointerup', (event) => {
    const [carried, tapped] = [target, pressed];
    release();
    if (!carried) {
      if (tapped && rkLiftIsOver(tapped, event)) open(tapped);
      return;
    }
    tabBubbleGoTo(capsule, carried);
    // a second tap on the group on screen goes back to its first section: not what a drag means
    const isOnScreen = carried.getAttribute('aria-current') === 'page';
    if (isOnScreen) rkPlaceTabBubble(capsule);
    open(isOnScreen ? null : carried);
  });
  capsule.addEventListener('pointercancel', () => {
    release();
    rkPlaceTabBubble(capsule);
  });
}
