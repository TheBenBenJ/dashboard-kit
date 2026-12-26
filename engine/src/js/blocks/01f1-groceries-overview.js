const GROCERY_FIGURE_CARDS = {
  'Dernier Drive': 'drive_carrefour',
  'Repas le moins cher': 'barres',
};
const GROCERY_SKIES = { liste: 'rk-sky-garden', repas: 'rk-sky-table' };
function groceryOverview(section, theme) {
  const cards = new Map();
  for (const wrapper of section.querySelectorAll(':scope > .bloc')) {
    const frame = wrapper.querySelector('.rk-cadre');
    if (frame) cards.set(wrapper.dataset.type, { wrapper, frame });
  }
  if (!cards.size) return;
  const take = (type) => {
    const card = cards.get(type);
    if (!card) return null;
    card.wrapper.remove();
    if (GROCERY_SKIES[type]) card.frame.classList.add(GROCERY_SKIES[type]);
    return card.frame;
  };
  const page = el('div', 'pc-overview gr-overview');
  page.append(
    ...[pacingRow([take('analyse')])].filter(Boolean),
    ...overviewPart('Tes commandes', [
      pacingRow([take('drive_carrefour')]),
      pacingRow([take('liste'), take('jalons')]),
    ]),
    ...overviewPart('Tes repas', [
      pacingRow([take('repas'), take('barres')], 'heart'),
      groceryFigures(theme, cards),
    ])
  );
  section.querySelector(':scope > .bloc[data-type="kpis"]')?.remove();
  section.prepend(page);
}
function groceryFigures(theme, cards) {
  const items = theme.blocs
    .filter((block) => block.type === 'kpis')
    .flatMap((block) => rkKpiBandItems(block.items))
    .filter((item) => !cards.has(GROCERY_FIGURE_CARDS[item.libelle]));
  if (!items.length) return null;
  const strip = el('div', 'hl-strip');
  strip.appendChild(rkKpiBanner(items, theme.id));
  return strip;
}
