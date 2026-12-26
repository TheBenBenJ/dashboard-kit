const RK_VIEWPORT_SLACK_PX = 1;
const RK_VIEWPORT_ZOOM_TOLERANCE = 0.01;
const RK_KEYBOARD_CLOSE_MS = 400;
const RK_PINNED = 'body, header.tete, .rk-barre, .rk-onglets, .rk-tabbar';
const RK_TYPED_FIELDS = 'input, textarea, select, [contenteditable]';
const RK_LEADS_TO_FIELD = 'form, label, ' + RK_TYPED_FIELDS;
let rkScreenFollowed = false;
function rkScreenShift({ offsetTop, scale }) {
  if (Math.abs(scale - 1) > RK_VIEWPORT_ZOOM_TOLERANCE) return 0;
  return offsetTop > RK_VIEWPORT_SLACK_PX ? offsetTop : 0;
}
function rkFollowScreen() {
  const shift = rkScreenShift(window.visualViewport);
  if (!shift && !document.body.classList.contains('rk-shifted')) return;
  document.body.classList.toggle('rk-shifted', shift > 0);
  document.querySelectorAll(RK_PINNED).forEach((pinned) => {
    pinned.style.setProperty('--rk-screen-shift', shift + 'px');
  });
}
function rkKeyboardCounts(counts) {
  const meta = document.querySelector('meta[name="viewport"]');
  const others = meta.content.split(', ').filter((part) => !part.startsWith('interactive-widget'));
  const mode = 'interactive-widget=' + (counts ? 'resizes-visual' : 'overlays-content');
  const content = [...others, mode].join(', ');
  if (meta.content !== content) meta.content = content;
}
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
