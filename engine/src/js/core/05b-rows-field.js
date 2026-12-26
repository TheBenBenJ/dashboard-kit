/* A setting that is a list of things with the same columns (placements, loans, goods in use). */

/** Where the thing stands in the stored list: what the page does not show of it is kept there. */
const RK_ROW_KEY = '_ligne';

/**
 * One thing of the list: a control per column, and what removes it.
 *
 * @param {{colonnes: Array<Object>}} field - the field's wire description
 * @param {Object} value - its columns, and its position (`_ligne`) unless it is new
 * @param {function(): void} onRemove
 * @returns {{node: HTMLElement, read: function(): Object}}
 */
function rkBuildRow(field, value, onRemove) {
  const node = el('div', 'rk-ligne');
  const controls = field.colonnes.map((column) => {
    const { row, key, read } = rkBuildContextField(column, value[column.cle]);
    node.appendChild(row);
    return { key, read };
  });
  node.appendChild(rkButton('Retirer', { onClick: onRemove }));
  return {
    node,
    read: () => ({
      [RK_ROW_KEY]: value[RK_ROW_KEY] ?? null,
      ...Object.fromEntries(controls.map(({ key, read }) => [key, read()])),
    }),
  };
}

/**
 * The list, and what adds a thing to it.
 *
 * @param {{libelle: string, ajout: string, colonnes: Array<Object>}} field - the field's wire
 *   description
 * @param {Array<Object>} value - the stored things
 * @returns {{node: HTMLElement, read: function(): Array<Object>}}
 */
function rkBuildRowsField(field, value) {
  const node = el('div', 'rk-lignes');
  const rows = [];
  const add = (stored) => {
    const row = rkBuildRow(field, stored, () => {
      rows.splice(rows.indexOf(row), 1);
      row.node.remove();
    });
    rows.push(row);
    node.insertBefore(row.node, more);
    return row;
  };
  const more = rkButton(field.ajout, {
    onClick: () => {
      add({}).node.querySelector('input, select').focus();
    },
  });
  node.appendChild(more);
  (value || []).forEach(add);
  return { node, read: () => rows.map((row) => row.read()) };
}
