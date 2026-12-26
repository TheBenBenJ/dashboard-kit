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
function rkChoiceRow({ picture, title, subtitle, selected, onSelect, className }) {
  const row = el('li', 'rk-choice-li' + (className ? ' ' + className : ''));
  const button = el('button', 'rk-choice' + (selected ? ' is-selected' : ''));
  button.type = 'button';
  button.setAttribute('role', 'radio');
  button.setAttribute('aria-checked', selected ? 'true' : 'false');
  if (picture) {
    if (typeof picture === 'string') {
      const pic = el('i', 'rk-choice-pic');
      pic.appendChild(createIcon(picture));
      button.appendChild(pic);
    } else {
      button.appendChild(picture);
    }
  }
  const text = el('span', 'rk-choice-tx');
  text.appendChild(el('b', null, title));
  if (subtitle) text.appendChild(el('small', null, subtitle));
  button.appendChild(text);
  if (selected) {
    const mark = el('span', 'rk-choice-mark');
    mark.setAttribute('aria-hidden', 'true');
    mark.appendChild(createIcon('nt-coche'));
    button.appendChild(mark);
  }
  button.onclick = () => onSelect();
  row.appendChild(button);
  return row;
}
function rkChoiceList(items, { label, className } = {}) {
  const list = el('ul', 'rk-choices' + (className ? ' ' + className : ''));
  list.setAttribute('role', 'radiogroup');
  if (label) list.setAttribute('aria-label', label);
  items.forEach((item) => {
    list.appendChild(rkChoiceRow(item));
  });
  return list;
}
