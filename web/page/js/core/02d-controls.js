function rkStepButtons({ labels, onStep }) {
  return [-1, 1].map((step, index) => {
    const button = rkButton('', {
      icon: 'chevron',
      round: true,
      ariaLabel: labels[index],
      onClick: (_button, event) => {
        event.stopPropagation();
        onStep(step);
      },
    });
    button.classList.add('rk-step', step < 0 ? 'previous' : 'next');
    return button;
  });
}
function rkCrossButton(label, onClick) {
  const button = el('button', 'rk-f-x');
  button.type = 'button';
  button.title = label;
  button.setAttribute('aria-label', label);
  button.innerHTML = rkSvg(RK_GLYPHS.cross);
  button.onclick = onClick;
  return button;
}
function rkEmptyState(text, tag = 'p') {
  return el(tag, 'vide', text);
}
