/*
 * Toutes les lectures: the drawing of Apprendre (02e-learn.js) for the readings of the sections.
 * The news on its photo beside what waits for the owner, then one card per part of the Dashboard, one row
 * per reading; a click opens it in the same reader, swiped from one reading to the next. Exports:
 * readingsPage.
 */

/** Theme whose reading stands beside the poster, readable in full. */
const READINGS_ASIDE_ID = 'a-traiter';
/** Themes whose reading opens the page on a photo, by preference. */
const READINGS_LEAD_IDS = ['actu', 'foot'];
const READINGS_REST_TITLE = 'Et aussi';
/** Halos of the themes that have none of their own name in `RK_HALOS`. */
const READINGS_HALOS = { 'a-traiter': 'rappels', actu: 'lecture_actu', foot: 'match' };
const READINGS_OTHER_HALO = 'agenda';

/**
 * One reading of the day, in the shape of a card of the reader (`learnOpenReader`).
 * @typedef {Object} ReadingCard
 * @property {string} id theme id
 * @property {string} domaine line above the title: the section, and which reading of it
 * @property {string} titre
 * @property {string} texte its key figures, or its first sentence
 * @property {string|null} image photo of its section, only for news and sport
 * @property {string} halo key of `RK_HALOS`
 * @property {string} icon
 * @property {Object} lecture the `analyse` block
 * @property {string} rubrique title of the section, empty for the answer of a routine
 * @property {function(): void} [ouvrir] opens the section
 */

/**
 * What a reading says in one line: its figures, else the first sentence of its first point.
 * @param {Object} block an `analyse` block
 * @returns {string}
 */
function readingsTeaser(block) {
  const points = block.points || [];
  const label = (point) => String(point.nom || point.titre || '').replace(/[.:]\s*$/, '');
  const figures = points.filter((point) => point.valeur);
  if (figures.length)
    return figures.map((point) => label(point) + '\u00a0' + point.valeur).join(' · ');
  const [first] = points;
  return first ? learnTeaser({ texte: first.sous || first.texte || '' }) : '';
}

/**
 * Photo of the news or of the sport of the day: the stadium of the next match, else a story.
 * @param {Theme} theme
 * @returns {string|null}
 */
function readingsPhoto(theme) {
  if (!READINGS_LEAD_IDS.includes(theme.id)) return null;
  const blocks = theme.blocs || [];
  const match = blocks.find((block) => block.type === 'match' && safeUrl(block.image));
  const story = newsLead(blocks.filter((block) => block.type === 'liens'));
  return match?.image || story?.image || null;
}

/**
 * The answers of the routines as cards of the reader.
 * @param {Brief} brief
 * @returns {ReadingCard[]}
 */
function readingsAnswers(brief) {
  return readingsOfRoutines(brief).map((block) => ({
    id: 'reponse',
    domaine: block.sur_titre,
    titre: block.titre,
    texte: readingsTeaser(block),
    image: null,
    halo: 'lecture',
    icon: 'livre',
    lecture: block,
    rubrique: '',
  }));
}

/**
 * Every reading of the day, in the order of the sections, the answers of the routines last.
 * @param {Brief} brief
 * @param {function(number, string=): void} open opens a section by position, at a part
 * @returns {ReadingCard[]}
 */
function readingsCollect(brief, open) {
  const cards = [];
  brief.themes.forEach((theme, position) => {
    const isFirst = () => !cards.some((card) => card.id === theme.id);
    rkWalkBlocks(theme.blocs, (block) => {
      if (block.type !== 'analyse') return;
      cards.push({
        id: theme.id,
        domaine: [theme.titre, !isFirst() && block.sur_titre].filter(Boolean).join(' · '),
        titre: block.titre || block.sur_titre || theme.titre,
        texte: readingsTeaser(block),
        image: isFirst() ? readingsPhoto(theme) : null,
        halo:
          READINGS_HALOS[theme.id] ||
          (Object.hasOwn(RK_HALOS, theme.id) ? theme.id : READINGS_OTHER_HALO),
        icon: theme.id === 'maison' ? 'telecommande' : theme.id,
        lecture: block,
        rubrique: theme.titre,
        ouvrir: () => open(position, block.partie),
      });
    });
  });
  return [...cards, ...readingsAnswers(brief)];
}

/**
 * The readings by place in the page; none is lost, what has no place of its own goes to the last
 * card.
 * @param {ReadingCard[]} cards
 * @returns {{ lead: ReadingCard|null, aside: ReadingCard|null, second: ReadingCard|null,
 *   lists: Array<{ title: string, icon: string, items: ReadingCard[] }>, rest: ReadingCard[],
 *   order: ReadingCard[] }} `second`: the other reading with a photo; `order`: reading order
 */
function readingsLayout(cards) {
  const [lead = null, second = null] = READINGS_LEAD_IDS.map((id) =>
    cards.find((card) => card.id === id && card.image)
  ).filter(Boolean);
  const aside = cards.find((card) => card.id === READINGS_ASIDE_ID) || null;
  const free = cards.filter((card) => ![lead, second, aside].includes(card));
  const lists = HOME_GROUPS.map(({ title, icon, ids }) => ({
    title,
    icon,
    items: ids.flatMap((id) => free.filter((card) => card.id === id)),
  })).filter((list) => list.items.length);
  const rest = free.filter((card) => !lists.some((list) => list.items.includes(card)));
  const listed = lists.flatMap((list) => list.items);
  const order = [lead, aside, ...listed, second, ...rest].filter(Boolean);
  return { lead, aside, second, lists, rest, order };
}

/**
 * One reading in a list: the picto of its section, its section, its title, its figures.
 * @param {ReadingCard} card
 * @param {function(): void} onOpen
 * @returns {HTMLElement}
 */
function readingsRow(card, onOpen) {
  const row = rkListRow({
    picture: card.icon,
    kicker: card.domaine,
    title: rkFormatNbsp(card.titre),
    subtitle: card.texte ? rkFormatNbsp(card.texte) : '',
    onOpen,
  });
  row.style.setProperty('--rk-sujet', RK_HALOS[card.halo].main);
  return row;
}

/**
 * A group of readings in its card, in the colour of its first one.
 * @param {{ title: string, icon: string, items: ReadingCard[] }} list
 * @param {function(ReadingCard): void} open
 * @returns {HTMLElement}
 */
function readingsListCard({ title, icon, items }, open) {
  const rows = el('ul', 'rk-liste lr-rows');
  rows.append(...items.map((card) => readingsRow(card, () => open(card))));
  return rkCard({ halo: items[0].halo, mark: icon, title, content: rows });
}

/**
 * The reading of « À traiter », its points in full.
 * @param {ReadingCard} card
 * @param {function(): void} onOpen
 * @returns {HTMLElement}
 */
function readingsAsideCard(card, onOpen) {
  const points = (card.lecture.points || []).map((point) => {
    const line = el('p');
    line.appendChild(el('b', null, String(point.titre || '').replace(/[.:]\s*$/, '')));
    line.appendChild(
      el('span', null, point.valeur || learnTeaser({ texte: point.sous || point.texte || '' }))
    );
    return line;
  });
  const frame = rkCard({
    halo: card.halo,
    className: 'lr-word-card lr-aside',
    bare: true,
    content: [learnHero(card), ...points],
  });
  return rkMakeFocusableAction(frame, onOpen);
}

/**
 * The page of all the readings.
 * @param {Brief} brief
 * @returns {HTMLElement}
 */
function readingsPage(brief) {
  const page = el('div', 'rk-lectures');
  const cards = readingsCollect(brief, (position, part) => {
    rkSetViewMode('tableau');
    rkScrollToSection(position, part);
    rkShowScreenTop();
  });
  if (!cards.length) {
    page.appendChild(el('p', 'note', 'Aucune lecture ce jour-là.'));
    return page;
  }
  const { lead, aside, second, lists, rest, order } = readingsLayout(cards);
  const open = (card) => learnOpenReader(order, order.indexOf(card));
  const poster = (card) => card && learnPoster(card, () => open(card));
  const others = rest.length
    ? { title: READINGS_REST_TITLE, icon: RK_READING_ICON, items: rest }
    : null;
  const overview = el('div', 'pc-overview');
  const rows = [
    pacingRow([poster(lead), aside && readingsAsideCard(aside, () => open(aside))], 'lr-first'),
    pacingRow(lists.map((list) => readingsListCard(list, open))),
    pacingRow([poster(second), others && readingsListCard(others, open)]),
  ];
  overview.append(...rows.filter(Boolean));
  page.appendChild(overview);
  return page;
}
