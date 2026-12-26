// Layout of Courses: the reading, the Drive with its list, then the meals.
// Same construction as Traitement, Santé and Forme.

/** Figures already said by a card, by label: shown as a tile only when that card is missing. */
const GROCERY_FIGURE_CARDS = {
  'Dernier Drive': 'drive_carrefour',
  'Repas le moins cher': 'barres',
};

/** Drawn background of a card, by block type; the others keep the plain glass. */
const GROCERY_SKIES = { liste: 'rk-sky-garden', repas: 'rk-sky-table' };

/**
 * Lays out Courses. A block the layout does not know stays below, in its own wrapper.
 * @param {HTMLElement} section
 * @param {Theme} theme
 */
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

/**
 * Strip of the figures no card of the page says (Uber Eats, a meal box…).
 * @param {Theme} theme
 * @param {Map<string, Object>} cards the cards of the page, by block type
 * @returns {HTMLElement|null}
 */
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
