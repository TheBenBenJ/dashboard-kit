const RK_WEEK_MEALS = [
  { id: 'midi', name: 'Midi' },
  { id: 'soir', name: 'Soir' },
];
const RK_WEEK_FROM_MONDAY = RK_DAYS.map((_, day) => (day + 1) % RK_DAYS.length);
function rkFillWeekHead(node) {
  RK_WEEK_FROM_MONDAY.forEach((day) => {
    node.appendChild(el('span', null, RK_DAYS_SHORT[day]));
  });
}
function rkWeekBox(label, isTicked) {
  const box = el('input');
  box.type = 'checkbox';
  box.checked = isTicked;
  box.setAttribute('aria-label', label);
  return box;
}
function rkBuildDaysField(field, value) {
  const node = el('div', 'rk-semaine rk-jours');
  rkFillWeekHead(node);
  const boxes = RK_WEEK_FROM_MONDAY.map((named, day) =>
    rkWeekBox(`${field.libelle}, ${RK_DAYS[named]}`, (value || []).includes(day))
  );
  node.append(...boxes);
  return { node, read: () => boxes.flatMap((box, day) => (box.checked ? [day] : [])) };
}
function rkBuildWeekField(field, value) {
  const node = el('div', 'rk-semaine');
  const ticked = new Set((value || []).map(([day, meal]) => day + meal));
  const boxes = [];
  node.appendChild(el('span'));
  rkFillWeekHead(node);
  RK_WEEK_MEALS.forEach(({ id, name }) => {
    node.appendChild(el('span', null, name));
    RK_WEEK_FROM_MONDAY.forEach((named, day) => {
      const box = rkWeekBox(`${field.libelle}, ${RK_DAYS[named]} ${id}`, ticked.has(day + id));
      boxes.push({ box, pair: [day, id] });
      node.appendChild(box);
    });
  });
  return { node, read: () => boxes.filter(({ box }) => box.checked).map(({ pair }) => pair) };
}
