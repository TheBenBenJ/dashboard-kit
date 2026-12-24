const TAB_BUBBLE_DRAG_PX = 8;
function tabBubbleGoTo(capsule, button) {
  const bubble = capsule.querySelector('.rk-tb-bubble');
  if (!bubble) return;
  bubble.hidden = !button;
  if (!button) return;
  const buttons = [...capsule.querySelectorAll('.rk-tb-btn')];
  bubble.style.setProperty('--tb-count', String(buttons.length));
  bubble.style.setProperty('--tb-rank', String(buttons.indexOf(button)));
}
function rkPlaceTabBubble(bar) {
  tabBubbleGoTo(bar, bar.querySelector('.rk-tb-btn[aria-current="page"]'));
}
function tabBubbleButtonAt(capsule, x) {
  const buttons = [...capsule.querySelectorAll('.rk-tb-btn')];
  return buttons.find((button) => x < button.getBoundingClientRect().right) || buttons.at(-1);
}
function tabBubbleRankAt({ x, left, width, count }) {
  const rank = ((x - left) / width) * count - 0.5;
  return Math.max(0, Math.min(count - 1, rank));
}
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
    const isOnScreen = carried.getAttribute('aria-current') === 'page';
    if (isOnScreen) rkPlaceTabBubble(capsule);
    open(isOnScreen ? null : carried);
  });
  capsule.addEventListener('pointercancel', () => {
    release();
    rkPlaceTabBubble(capsule);
  });
}
