/*
 * Layout of Santé: the reading, then the night, the day and the weeks. The measures used to come
 * back two or three times (tile, reading, chart): each one now has one place, and a duplicate only
 * shows when the card that replaces it is missing.
 */

/** Cards of a row and strips of figures, by their French title: titles are the wire contract. */
const HEALTH_PARTS = [
  {
    title: 'Ta nuit',
    rows: [
      { cards: [['Sommeil par phase', 'Durée de sommeil'], ['Récupération']] },
      {
        figures: ['Score de sommeil', 'Variabilité cardiaque', 'Oxygène sanguin', 'Respiration'],
      },
    ],
  },
  {
    title: 'Ta journée',
    rows: [
      { cards: [['Ton cœur sur la journée']] },
      {
        cards: [["Body Battery aujourd'hui", 'Body Battery et stress'], ['Stress heure par heure']],
      },
      { figures: ["Aujourd'hui, en cours", "Calories aujourd'hui"], plain: true },
      { cards: [['Pas par jour'], ['Calories brûlées par jour']] },
    ],
  },
  {
    title: 'Au fil des semaines',
    rows: [
      { cards: [['Variabilité cardiaque, 30 nuits'], ['Fréquence cardiaque au repos']] },
      { figures: ['Sommeil moyen', 'Pas, moyenne 7 jours', 'Minutes intensives', 'Poids'] },
    ],
  },
];
/** Charts already told by another card of the page: never drawn a second time. */
const HEALTH_DUPLICATE_CHARTS = [
  'Durée de sommeil',
  'Score de sommeil',
  'Body Battery et stress',
  'Body Battery rechargé et dépensé',
  'Minutes intensives par semaine',
];
/** Figures told by a card: the tile only comes back when that card is missing. */
const HEALTH_FIGURE_CARDS = {
  'Body Battery': "Body Battery aujourd'hui",
  'Calories actives, 7 jours': 'Calories brûlées par jour',
  'FC au repos': 'Fréquence cardiaque au repos',
  'Besoin de sommeil': 'Sommeil par phase',
};
/** Backgrounds: a night sky, the start of the day, the heart of Apple Health. */
const HEALTH_SKIES = {
  'Sommeil par phase': 'rk-sky-night',
  'Durée de sommeil': 'rk-sky-night',
  Récupération: 'rk-sky-night',
  "Body Battery aujourd'hui": 'rk-sky-dawn',
};
const HEALTH_HEART_TITLE = 'Ton cœur sur la journée';
const HEALTH_READING_TITLE = 'Lecture de la santé';
/** Tiles of one strip on a computer; a phone shows two by row. */
const HEALTH_STRIP_COLUMNS = 4;

/**
 * Removes and returns the first card whose title starts with one of the wanted titles, in order.
 * @param {Array<{title: string, frame: HTMLElement}>} cards the cards not placed yet
 * @param {Array<string>} titles the wanted title, then its fallbacks
 * @returns {HTMLElement|null}
 */
function healthTakeCard(cards, titles) {
  for (const title of titles) {
    const index = cards.findIndex((card) => card.title === title || card.title.startsWith(title));
    if (index < 0) continue;
    const { frame } = cards.splice(index, 1)[0];
    if (HEALTH_SKIES[title]) frame.classList.add(HEALTH_SKIES[title]);
    if (title === HEALTH_HEART_TITLE) rkPaintGlow(frame, 'apple-health');
    return frame;
  }
  return null;
}

/**
 * Splits items in groups of a given size, to lay out what the layout does not know yet.
 * @param {Array<*>} items
 * @param {number} size
 * @returns {Array<Array<*>>}
 */
function healthChunks(items, size) {
  const chunks = [];
  for (let start = 0; start < items.length; start += size)
    chunks.push(items.slice(start, start + size));
  return chunks;
}

/**
 * A strip of figures.
 * @param {Array<KpiItem>} items
 * @param {boolean} [plain] without mini-chart: the chart is the card just below
 * @returns {HTMLElement|null}
 */
function healthStrip(items, plain) {
  if (!items.length) return null;
  const figures = plain ? items.map((item) => ({ ...item, sans_visuel: true })) : items;
  const strip = el('div', 'hl-strip');
  strip.appendChild(rkKpiBanner(figures, 'sante', figures.length));
  return strip;
}

/**
 * Figures left after the layout: those whose card is missing, and any new one, so that a figure
 * added in Python never disappears from the page.
 * @param {Array<KpiItem>} items the figures not placed
 * @param {Set<string>} shown titles of the cards of the page
 * @returns {Array<KpiItem>}
 */
function healthOrphanFigures(items, shown) {
  return items.filter((item) => !shown.has(HEALTH_FIGURE_CARDS[item.libelle]));
}

/**
 * Lays out Santé: reading, night, day, weeks.
 * @param {HTMLElement} section
 * @param {Theme} theme
 */
function healthOverview(section, theme) {
  const first = section.querySelector(':scope > .bloc');
  if (!first) return;
  const wrappers = [...section.querySelectorAll(':scope > .bloc:not([data-type="note"])')];
  const cards = wrappers
    .flatMap((wrapper) => [...wrapper.querySelectorAll('.rk-cadre')])
    .map((frame) => ({ frame, title: frame.querySelector('.rk-cadre-t b')?.textContent || '' }));
  const shown = new Set(cards.map((card) => card.title));
  const items = rkKpiBandItems(
    theme.blocs.filter((block) => block.type === 'kpis').flatMap((block) => block.items || [])
  );
  const takeFigures = (labels) =>
    labels.flatMap((label) => {
      const index = items.findIndex((item) => item.libelle === label);
      return index < 0 ? [] : items.splice(index, 1);
    });
  const page = el('div', 'pc-overview hl-overview');
  const reading = pacingRow([healthTakeCard(cards, [HEALTH_READING_TITLE])]);
  const parts = HEALTH_PARTS.map((part) => ({
    title: part.title,
    rows: part.rows.map((row) =>
      row.figures
        ? healthStrip(takeFigures(row.figures), row.plain)
        : pacingRow(row.cards.map((titles) => healthTakeCard(cards, titles)))
    ),
  }));
  const extra = cards.filter((card) => !HEALTH_DUPLICATE_CHARTS.includes(card.title));
  parts[parts.length - 1].rows.push(
    ...healthChunks(extra, 2).map((pair) => pacingRow(pair.map((card) => card.frame))),
    ...healthChunks(healthOrphanFigures(items, shown), HEALTH_STRIP_COLUMNS).map((group) =>
      healthStrip(group)
    )
  );
  page.append(
    ...[reading].filter(Boolean),
    ...parts.flatMap((part) => overviewPart(part.title, part.rows))
  );
  section.insertBefore(page, first);
  for (const wrapper of wrappers) wrapper.remove();
}
