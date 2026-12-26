// Layout of « À traiter »: the reading,
// then one card per urgency instead of a badge on each row, which cut the titles on a phone.

/**
 * The cards, most urgent first: the priorities they hold and their drawn background. Rows without
 * a known priority go to the last one.
 */
const INBOX_COLUMNS = [
  { title: 'Aujourd’hui', priority: 'haute', sky: 'rk-sky-table' },
  { title: 'Cette semaine', priority: 'moyenne', sky: 'rk-sky-stage' },
  { title: 'Pour info', priority: 'basse', sky: 'rk-sky-aurora' },
];

/**
 * Splits the rows of the items block into its cards. An urgency without a row has no card; a block
 * without any row keeps its single card, which says there is nothing to do.
 * @param {HTMLElement} section
 */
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

/**
 * One card: its rows, and in its header how many are still to do.
 * @param {{ title: string, sky: string }} column
 * @param {Array<HTMLElement>} rows
 * @returns {HTMLElement|null}
 */
function inboxColumn(column, rows) {
  if (!rows.length) return null;
  const list = el('ul', 'rk-liste rk-jl it-liste');
  rows.forEach((row) => {
    /* the title of the card says the urgency: the room goes to the text of the row */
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
