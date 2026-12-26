const LIFT_ECHO_MS = 700;
const LIFT_SLOP_PX = 12;
function rkLiftOpener(row) {
  let openedAt = -Infinity;
  row.addEventListener('pointerdown', () => {
    openedAt = -Infinity;
  });
  row.addEventListener(
    'click',
    (event) => {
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
function rkLiftPressed(event) {
  if (!event.isPrimary || event.pointerType === 'mouse') return null;
  return event.target.closest('button');
}
function rkLiftIsOver(button, { clientX, clientY }) {
  const { left, right, top, bottom } = button.getBoundingClientRect();
  const isBeside = clientX < left - LIFT_SLOP_PX || clientX > right + LIFT_SLOP_PX;
  return !isBeside && clientY >= top - LIFT_SLOP_PX && clientY <= bottom + LIFT_SLOP_PX;
}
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
