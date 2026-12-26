function rkMoreRow({ label, value, title, subtitle, className, fill, onClose }) {
  return rkListRow({
    title: label,
    trailing: value ? el('span', null, value) : null,
    className: 'rk-li-more',
    onOpen: () => rkOpenSheetModal({ title, subtitle, className, fill, onClose, nested: true }),
  });
}
function rkMoreList({ content, ...options }) {
  const list = el('ul', 'rk-liste rk-more');
  const fill = options.fill || ((area) => area.appendChild(content));
  list.appendChild(rkMoreRow({ ...options, fill }));
  return list;
}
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
