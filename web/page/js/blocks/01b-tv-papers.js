function tvNow() {
  const now = new Date();
  return {
    nowHm: ('0' + now.getHours()).slice(-2) + ':' + ('0' + now.getMinutes()).slice(-2),
    today: [
      now.getFullYear(),
      ('0' + (now.getMonth() + 1)).slice(-2),
      ('0' + now.getDate()).slice(-2),
    ].join('-'),
  };
}
function renderKpisBlock(block) {
  const kpiGrid = el('div', 'kpis');
  block.items.forEach((kpi) => {
    const card = el('div', 'carte kpi');
    card.appendChild(el('small', null, kpi.libelle));
    card.appendChild(el('b', null, kpi.valeur));
    if (kpi.note) card.appendChild(el('span', null, kpi.note));
    kpiGrid.appendChild(card);
  });
  return packFullRows(kpiGrid);
}
