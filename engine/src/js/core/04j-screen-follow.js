/*
 * What is pinned to the screen (phone tab bar, header, background) stays on it after a keyboard.
 *
 * iOS sometimes keeps the area of its keyboard in mind once the keyboard is gone. It then places
 * everything pinned as if the screen were that much shorter: scrolling down drags the bar to the
 * middle and the header out of sight, scrolling up brings them back. Read in WebKit's source
 * (`_inputViewBoundsInWindow`, `computeLayoutViewportOrigin`) and measured on the iPhone
 * screenshot; no iPhone runs here.
 *
 * 1. While nobody types, the page tells iOS to leave the keyboard out of that computation
 *    (`interactive-widget`, from iOS 27.3; ignored before).
 * 2. In all cases, what is pinned moves down by `visualViewport.offsetTop`: the bottom of the
 *    page's viewport plus that offset is always the bottom of the real screen. No height is read:
 *    those are what iOS gets wrong, and they sent the bar to the wrong place.
 *
 * Declares: rkKeepOnScreen, RK_VIEWPORT_SLACK_PX.
 */
/** Offset, in CSS px, between the visible screen and the page's viewport that is left alone. */
const RK_VIEWPORT_SLACK_PX = 1;
/** Zoom factors this close to 1 count as no pinch zoom. */
const RK_VIEWPORT_ZOOM_TOLERANCE = 0.01;
/** Time the iOS keyboard needs to slide away, and the visible screen to settle. */
const RK_KEYBOARD_CLOSE_MS = 400;
/** What is pinned to the screen (95-verre.css moves it by `--rk-screen-shift`). */
const RK_PINNED = 'body, header.tete, .rk-barre, .rk-onglets, .rk-tabbar';
/** What opens a keyboard or a picker, and what gives it the focus when touched. */
const RK_TYPED_FIELDS = 'input, textarea, select, [contenteditable]';
const RK_LEADS_TO_FIELD = 'form, label, ' + RK_TYPED_FIELDS;
/** Ensures the listeners are attached only once: the bar is built again on each render. */
let rkScreenFollowed = false;

/**
 * How far below its place iOS shows the screen. None under pinch zoom, where the offset is wanted.
 *
 * @param {{ offsetTop: number, scale: number }} viewport - the visualViewport
 * @returns {number} in CSS px
 */
function rkScreenShift({ offsetTop, scale }) {
  if (Math.abs(scale - 1) > RK_VIEWPORT_ZOOM_TOLERANCE) return 0;
  return offsetTop > RK_VIEWPORT_SLACK_PX ? offsetTop : 0;
}

/** Puts what is pinned back on the real screen. */
function rkFollowScreen() {
  const shift = rkScreenShift(window.visualViewport);
  if (!shift && !document.body.classList.contains('rk-shifted')) return;
  document.body.classList.toggle('rk-shifted', shift > 0);
  document.querySelectorAll(RK_PINNED).forEach((pinned) => {
    pinned.style.setProperty('--rk-screen-shift', shift + 'px');
  });
}

/**
 * Tells the browser whether its keyboard counts in the visible screen: it must while typing (the
 * discussion panel fits above it), it must not the rest of the time.
 *
 * @param {boolean} counts
 */
function rkKeyboardCounts(counts) {
  const meta = document.querySelector('meta[name="viewport"]');
  const others = meta.content.split(', ').filter((part) => !part.startsWith('interactive-widget'));
  const mode = 'interactive-widget=' + (counts ? 'resizes-visual' : 'overlays-content');
  const content = [...others, mode].join(', ');
  if (meta.content !== content) meta.content = content;
}

/** Follows the visible screen and the keyboard; called on each render, after the bar is built. */
function rkKeepOnScreen() {
  const viewport = window.visualViewport;
  if (!viewport) return;
  rkFollowScreen();
  if (rkScreenFollowed) return;
  rkScreenFollowed = true;
  let timer = 0;
  const settle = () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      rkKeyboardCounts(Boolean(document.activeElement?.matches(RK_TYPED_FIELDS)));
    }, RK_KEYBOARD_CLOSE_MS);
  };
  // as early as the touch: iOS makes room for the keyboard according to what the page says by then
  const expectKeyboard = (event) => {
    if (!event.target.closest?.(RK_LEADS_TO_FIELD)) return;
    clearTimeout(timer);
    rkKeyboardCounts(true);
  };
  const follow = () => {
    rkFollowScreen();
    settle();
  };
  document.addEventListener('pointerdown', expectKeyboard, { capture: true, passive: true });
  document.addEventListener('focusin', expectKeyboard);
  ['pointerup', 'pointercancel', 'focusout', 'visibilitychange'].forEach((name) => {
    document.addEventListener(name, settle);
  });
  viewport.addEventListener('resize', follow);
  viewport.addEventListener('scroll', follow);
  settle();
}
