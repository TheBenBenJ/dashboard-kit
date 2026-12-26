/* The settings ticked on a week: the meals something covers (a row per meal), or some of its days. */

/** A meal as the settings write it, and as the sheet does. */
const RK_WEEK_MEALS = [
  { id: 'midi', name: 'Midi' },
  { id: 'soir', name: 'Soir' },
];

/** The days as the settings count them, from Monday: their places in `RK_DAYS`. */
const RK_WEEK_FROM_MONDAY = RK_DAYS.map((_, day) => (day + 1) % RK_DAYS.length);

/**
 * The head of a week to tick: the short name of each day.
 *
 * @param {HTMLElement} node - the grid, with a column per day
 */
function rkFillWeekHead(node) {
  RK_WEEK_FROM_MONDAY.forEach((day) => {
    node.appendChild(el('span', null, RK_DAYS_SHORT[day]));
  });
}

/**
 * A box to tick on a week.
 *
 * @param {string} label - what it says, for who does not see the grid
 * @param {boolean} isTicked
 * @returns {HTMLInputElement}
 */
function rkWeekBox(label, isTicked) {
  const box = el('input');
  box.type = 'checkbox';
  box.checked = isTicked;
  box.setAttribute('aria-label', label);
  return box;
}

/**
 * The days of a week, each with its box to tick.
 *
 * @param {{libelle: string}} field - the field's wire description
 * @param {Array<number>} value - the stored days (0 for Monday)
 * @returns {{node: HTMLElement, read: function(): Array<number>}}
 */
function rkBuildDaysField(field, value) {
  const node = el('div', 'rk-semaine rk-jours');
  rkFillWeekHead(node);
  const boxes = RK_WEEK_FROM_MONDAY.map((named, day) =>
    rkWeekBox(`${field.libelle}, ${RK_DAYS[named]}`, (value || []).includes(day))
  );
  node.append(...boxes);
  return { node, read: () => boxes.flatMap((box, day) => (box.checked ? [day] : [])) };
}

/**
 * The fourteen meals of a week, each with its box to tick.
 *
 * @param {{libelle: string}} field - the field's wire description
 * @param {Array<Array<number|string>>} value - the stored pairs: day (0 for Monday), meal
 * @returns {{node: HTMLElement, read: function(): Array<Array<number|string>>}}
 */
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
