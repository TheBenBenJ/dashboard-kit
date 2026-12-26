/* The lists of the page: their last line, which opens what a card does not show in a sheet, and a
   list cut after its first rows. Nothing unfolds under a card; a new list goes through here, never
   through a button or a fold of its own. Exports rkMoreRow, rkMoreList and rkShortList; depends on
   rkListRow and rkOpenSheetModal. */

/**
 * The line that opens a sheet. A line that is itself in a sheet gets a way back to it.
 * @param {MoreRowOptions} options
 * @returns {HTMLLIElement}
 */
function rkMoreRow({ label, value, title, subtitle, className, fill, onClose }) {
  return rkListRow({
    title: label,
    trailing: value ? el('span', null, value) : null,
    className: 'rk-li-more',
    onOpen: () => rkOpenSheetModal({ title, subtitle, className, fill, onClose, nested: true }),
  });
}

/**
 * The same line under something else than a list. `content` is the same node at each opening, so a
 * changed row or switch keeps its state.
 * @param {MoreRowOptions & { content?: HTMLElement }} options
 * @returns {HTMLUListElement}
 */
function rkMoreList({ content, ...options }) {
  const list = el('ul', 'rk-liste rk-more');
  const fill = options.fill || ((area) => area.appendChild(content));
  list.appendChild(rkMoreRow({ ...options, fill }));
  return list;
}

/**
 * The first rows of a list, then a line with the total, which opens the whole list in a sheet.
 * One row too many is shown rather than hidden behind a line of the same height.
 * @param {ShortListOptions} options
 * @returns {HTMLUListElement}
 */
function rkShortList({
  items,
  build,
  limit,
  more,
  title,
  subtitle,
  className,
  areaClass,
  makeList,
}) {
  const listOf = (shown) => {
    const list = makeList ? makeList() : el('ul', 'rk-liste');
    shown.forEach((item) => {
      list.appendChild(build(item));
    });
    return list;
  };
  if (items.length <= limit + 1) return listOf(items);
  const list = listOf(items.slice(0, limit));
  list.appendChild(
    rkMoreRow({
      label: more || 'Tout voir',
      value: String(items.length),
      title,
      subtitle,
      className,
      fill: (area) => {
        if (areaClass) area.classList.add(areaClass);
        area.appendChild(listOf(items));
      },
    })
  );
  return list;
}
