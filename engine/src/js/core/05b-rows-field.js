const RK_ROW_KEY = '_ligne';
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
