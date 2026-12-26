/* The small controls every screen shares beside rkButton: the two arrows that move one step, the
   cross that closes or removes, the line that says there is nothing, and the choice list of a
   sheet. One drawing each; their look is in css/core/08-controls.css. Exports rkStepButtons,
   rkCrossButton, rkEmptyState, rkChoiceRow and rkChoiceList; depends on rkButton and createIcon. */

/**
 * The two round arrows of a period, a carousel or a reader. The caller places and disables them.
 * @param {{ labels: [string, string], onStep: function(number): void }} options `labels` are read
 *   by a screen reader (« Mois précédent », « Mois suivant »), `onStep` receives -1 or 1
 * @returns {Array<HTMLElement>} the previous one, then the next one
 */
function rkStepButtons({ labels, onStep }) {
  return [-1, 1].map((step, index) => {
    const button = rkButton('', {
      icon: 'chevron',
      round: true,
      ariaLabel: labels[index],
      onClick: (_button, event) => {
        // the card under the arrows may open something
        event.stopPropagation();
        onStep(step);
      },
    });
    button.classList.add('rk-step', step < 0 ? 'previous' : 'next');
    return button;
  });
}

/**
 * The bare grey cross: closes a sheet, a panel or an image, removes a line.
 * @param {string} label what it does, read by a screen reader
 * @param {function(Event): void} onClick
 * @returns {HTMLButtonElement}
 */
function rkCrossButton(label, onClick) {
  const button = el('button', 'rk-f-x');
  button.type = 'button';
  button.title = label;
  button.setAttribute('aria-label', label);
  button.innerHTML = rkSvg(RK_GLYPHS.cross);
  button.onclick = onClick;
  return button;
}

/**
 * The one short line of a card or a list with nothing to show.
 * @param {string} text
 * @param {string} [tag] `li` inside a list
 * @returns {HTMLElement}
 */
function rkEmptyState(text, tag = 'p') {
  return el(tag, 'vide', text);
}

/**
 * One option of a choice list (`rkChoiceList`): a flush button without chevron, marked by a blue
 * checked disc on the right when selected.
 * @param {{ picture?: string|HTMLElement|null, title: string, subtitle?: string|null,
 *   selected?: boolean, onSelect: function(): void, className?: string }} item
 * @returns {HTMLLIElement}
 */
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

/**
 * Choice list inside a sheet: no inner box and no chevron; hairline dividers between choices, a
 * blue checked disc on the active one.
 * @param {Array<{ picture?: string|HTMLElement|null, title: string, subtitle?: string|null,
 *   selected?: boolean, onSelect: function(): void, className?: string }>} items
 * @param {{ label?: string, className?: string }} [options]
 * @returns {HTMLUListElement}
 */
function rkChoiceList(items, { label, className } = {}) {
  const list = el('ul', 'rk-choices' + (className ? ' ' + className : ''));
  list.setAttribute('role', 'radiogroup');
  if (label) list.setAttribute('aria-label', label);
  items.forEach((item) => {
    list.appendChild(rkChoiceRow(item));
  });
  return list;
}
