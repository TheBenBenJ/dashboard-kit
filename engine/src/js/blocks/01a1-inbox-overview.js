const INBOX_COLUMNS = [
  { title: 'Aujourd’hui', priority: 'haute', sky: 'rk-sky-table' },
  { title: 'Cette semaine', priority: 'moyenne', sky: 'rk-sky-stage' },
  { title: 'Pour info', priority: 'basse', sky: 'rk-sky-aurora' },
];
function inboxOverview(section) {
  const wrapper = section.querySelector(':scope > .bloc[data-type="items"]');
  const rows = wrapper ? [...wrapper.querySelectorAll('.it-li')] : [];
  if (!rows.length) return;
  const fallback = INBOX_COLUMNS[INBOX_COLUMNS.length - 1];
  const columnOf = (row) =>
    INBOX_COLUMNS.find((column) => column.priority === row.dataset.priority) || fallback;
  const cards = INBOX_COLUMNS.map((column) =>
    inboxColumn(
      column,
      rows.filter((row) => columnOf(row) === column)
    )
  ).filter(Boolean);
  const isTrio = cards.length === INBOX_COLUMNS.length;
  wrapper.replaceChildren(pacingRow(cards, isTrio ? 'trio' : undefined));
}
function inboxColumn(column, rows) {
  if (!rows.length) return null;
  const list = el('ul', 'rk-liste rk-jl it-liste');
  rows.forEach((row) => {
    row.querySelector('.rk-li-dr')?.remove();
    list.appendChild(row);
  });
  const content = el('div', 'carte items-liste');
  content.appendChild(list);
  const left = () => rows.filter((row) => !row.classList.contains('fait') && !row.hidden).length;
  const { title, sky } = column;
  const card = rkCard({ title, sky, className: 'ib-col', count: left(), content });
  document.addEventListener('perso:coche', () => rkSetCardCount(card, left()));
  return card;
}
