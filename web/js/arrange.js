/** Arranging things: the order the person chose, and which ones are shown. */

import { button, list, row } from './dom.js';
import { ui } from './ui.js';

/** The known ids in the order wanted; those it does not name follow, in their usual order. */
export const ordered = (known, wanted) => [
  ...wanted.filter((id) => known.includes(id)),
  ...known.filter((id) => !wanted.includes(id)),
];

/** The list once the item at `index` has gone up one place. */
function raised(items, index) {
  const copy = [...items];
  [copy[index], copy[index - 1]] = [copy[index - 1], copy[index]];
  return copy;
}

/** Lines with a switch, and a place when `isSorted`. `save` receives the ids shown, in order, then the hidden ones. */
export function arrangeList(items, save, { isSorted = true } = {}) {
  const shown = items.filter((item) => item.shown).map((item) => item.id);
  const hidden = items.filter((item) => !item.shown).map((item) => item.id);
  const labels = Object.fromEntries(items.map((item) => [item.id, item.label]));
  const without = (ids, id) => ids.filter((item) => item !== id);
  const rows = [...shown, ...hidden].map((id) => {
    const index = shown.indexOf(id);
    const toggle = ui().rkMiniSwitch({ on: index >= 0, label: labels[id] });
    toggle.onclick = () =>
      index < 0
        ? save([...shown, id], without(hidden, id))
        : save(without(shown, id), [id, ...hidden]);
    const up = isSorted && index > 0 && button('Monter', () => save(raised(shown, index), hidden));
    return row({ title: labels[id], trailing: [up, toggle] });
  });
  return list(rows);
}
