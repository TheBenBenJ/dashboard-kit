/** Arranging things: the order the person chose, and which ones are shown. */

import { button, el } from './dom.js';
import { checkRow } from './form.js';

/** The known ids in the order wanted; those it does not name follow, in their usual order. */
export const ordered = (known, wanted) => [
  ...wanted.filter((id) => known.includes(id)),
  ...known.filter((id) => !wanted.includes(id)),
];

/** The cards in two columns read from left to right, or in a single one. */
export const spread = (cards, isWide) =>
  isWide
    ? [cards.filter((_, index) => index % 2 === 0), cards.filter((_, index) => index % 2 === 1)]
    : [cards];

function moved(list, index, offset) {
  const copy = [...list];
  [copy[index], copy[index + offset]] = [copy[index + offset], copy[index]];
  return copy;
}

/** Lines to tick and to move. `save` receives the ids shown, in order, then the hidden ones. */
export function arrangeList(items, save) {
  const shown = items.filter((item) => item.shown).map((item) => item.id);
  const hidden = items.filter((item) => !item.shown).map((item) => item.id);
  const labels = Object.fromEntries(items.map((item) => [item.id, item.label]));
  const without = (list, id) => list.filter((item) => item !== id);
  const rows = [...shown, ...hidden].map((id) => {
    const index = shown.indexOf(id);
    const toggle = (event) =>
      event.target.checked
        ? save([...shown, id], without(hidden, id))
        : save(without(shown, id), [id, ...hidden]);
    const moves = el(
      'span',
      { class: 'actions' },
      button('Monter', () => save(moved(shown, index, -1), hidden), { disabled: index === 0 }),
      button('Descendre', () => save(moved(shown, index, 1), hidden), {
        disabled: index === shown.length - 1,
      }),
    );
    return el(
      'li',
      { class: 'row' },
      checkRow(labels[id], index >= 0, toggle),
      index >= 0 && moves,
    );
  });
  return el('ul', { class: 'rows' }, rows);
}
