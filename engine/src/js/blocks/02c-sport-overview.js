/*
 * Layout of Sport: every tab opens on a wall of photos (`02b3-sport-wall.js`), Général with the
 * articles of every sport, the next match and television, the others with their own articles and
 * their own event; then the cards of the sport. Football gathers what is read before the match in
 * one card, and the matchday and the standings in another. Each sport keeps one halo.
 */

/** Halo of each card, a key of `RK_HALOS`, by block type. */
const SPORT_HALOS = {
  analyse: 'match',
  match: 'match',
  ligue1: 'ligue1',
  bleus: 'bleus',
  tv: 'tele',
};
/** The tab a result opens, by the colour of its tile. */
const SPORT_TONE_PARTS = { foot: 'foot', bleus: 'foot', f1: 'f1', mma: 'omnisports' };
const SPORT_BETS_HALO = 'paris';
const SPORT_NEWS_HALO = 'articles';
const SPORT_HEADLINE = 'À la une';
/** Blocks without a frame, drawn here from their data (`02b2-sport-cards.js`): their tile, their cards. */
const SPORT_DRAWN = {
  f1: { tile: sportRaceTile, cards: sportRaceCards },
  mma: { tile: sportFightTile, cards: sportFightCards },
};
/** An event farther than this is not on Général; the match takes the large photo the day before. */
const SPORT_EVENT_DAYS = 14;
const SPORT_POSTER_DAYS = 1;
/** Articles on the wall of Général, and tiles at most on the wall of one sport. */
const SPORT_HOME_ARTICLES = 8;
const SPORT_TAB_TILES = 7;
/** Articles beside Ligue 1, under the Bleus: two rows of two photos. */
const SPORT_BESIDE_ARTICLES = 4;

/**
 * The tab of a block, the first of its parts.
 * @param {object} block
 * @param {Theme} theme
 * @returns {string}
 */
function sportPartOf(block, theme) {
  return String(block.partie || theme.parties[0].id).split(/\s+/)[0];
}

/**
 * The framed blocks of the tab, each with its data; two blocks side by side count as two.
 * @param {Theme} theme
 * @param {Array<HTMLElement>} wrappers the blocks' wrappers, in the order of `theme.blocs`
 * @returns {Array<{ block: object, frame: HTMLElement, part: string }>}
 */
function sportCollectCards(theme, wrappers) {
  return (theme.blocs || []).flatMap((block, index) => {
    const frames = wrappers[index] ? [...wrappers[index].querySelectorAll('.rk-cadre')] : [];
    const children = block.type === 'deux' ? block.blocs || [] : [block];
    return frames.map((frame, position) => ({
      block: children[position] || block,
      frame,
      part: sportPartOf(block, theme),
    }));
  });
}

/**
 * Gives a card the halo of its sport, and takes its blurred logo or photo away.
 * @param {{ block: object, frame: HTMLElement }} card
 */
function sportTint({ block, frame }) {
  const isNews = block.type === 'liens';
  const newsHalo = isBetsBlock(block) ? SPORT_BETS_HALO : SPORT_NEWS_HALO;
  sportPaintHalo(frame, isNews ? newsHalo : SPORT_HALOS[block.type]);
}

/**
 * Lays a halo on a frame, alone: `rkCardFrame` finds a logo from the title (« Ligue 1 »).
 * @param {HTMLElement} frame
 * @param {string} halo a key of `RK_HALOS`
 * @returns {HTMLElement} the frame
 */
function sportPaintHalo(frame, halo) {
  [frame, ...frame.querySelectorAll('.rk-fond-img')].forEach((node) => rkPaintBackdrop(node, null));
  rkPaintHalo(frame, halo);
  return frame;
}

/**
 * Several views in one card, one at a time, with the segmented control above them.
 * @param {Array<{ label: string, node: HTMLElement }>} views
 * @param {{ name: string, className?: string }} options `name`: what the control switches
 * @returns {HTMLElement}
 */
function sportViews(views, { name, className }) {
  const root = el('div', 'so-views' + (className ? ' ' + className : ''));
  const show = (label) => {
    views.forEach((view) => view.node.classList.toggle('so-off', view.label !== label));
  };
  if (views.length > 1)
    root.appendChild(
      rkMiniSegments(
        views.map(({ label }) => ({ value: label, label })),
        views[0].label,
        show,
        { label: name }
      )
    );
  const stage = el('div', 'so-stage');
  views.forEach((view) => view.node.classList.remove('rk-panneau')); // no card inside the card
  stage.append(...views.map((view) => view.node));
  root.appendChild(stage);
  show(views[0].label);
  return root;
}

/**
 * The bets of the evening on one match.
 * @param {object[]} blocks
 * @param {object} match
 * @returns {object[]}
 */
function sportMatchBets(blocks, match) {
  const teams = { home: match.domicile, away: match.exterieur };
  return blocks
    .filter(isBetsBlock)
    .flatMap((block) => block.items || [])
    .filter((bet) => betTeams(bet).away && tvIsSameMatch(betTeams(bet), teams));
}

/**
 * What is read before the match: its reading, its line-ups, its bets, in one card.
 * @param {{ match: object, frame: HTMLElement, reading: HTMLElement|null, bets: object[] }} parts
 * @returns {HTMLElement|null} null when there is nothing beside the poster
 */
function sportMatchCard({ frame, reading, bets }) {
  const views = [];
  const lineups = frame.querySelector('.carte.compos');
  if (reading) views.push({ label: 'Lecture', node: reading.querySelector('.carte') || reading });
  if (lineups) views.push({ label: 'Compos', node: lineups });
  if (bets.length) {
    const list = el('ul', 'rk-liste');
    bets.forEach((bet, index) => {
      const row = renderBetRow({ bet, index, oneDay: true });
      row.removeAttribute('id'); // the row of « Paris du soir » keeps the anchor
      list.appendChild(row);
    });
    views.push({ label: 'Paris', node: list });
  }
  if (!views.length) return null;
  return rkCard({
    halo: SPORT_HALOS.match,
    title: 'Avant le match',
    content: sportViews(views, { name: 'Avant le match' }),
  });
}

/**
 * The league in one card (Ligue 1, or the club's): the matchday and the standings, at the same height beside another card so
 * that nothing moves; on a phone each view has its own height.
 * @param {Array<{ block: object, frame: HTMLElement }>} cards
 * @returns {HTMLElement|null}
 */
function sportLeagueCard(cards) {
  if (cards.length < 2) return cards.length ? cards[0].frame : null;
  const views = cards.map(({ block, frame }) => ({
    label: block.vue === 'classement' ? 'Classement' : 'Journée',
    node: frame.querySelector('.carte') || frame,
  }));
  const { titre: name } = cards.find(({ block }) => block.vue !== 'classement').block;
  return rkCard({
    halo: SPORT_HALOS.ligue1,
    title: name,
    content: sportViews(views, { name, className: 'so-even' }),
  });
}

/**
 * The articles of a tab, each once: those of « À la une » first, in the order the build gave them
 * (`core/sport_articles.py`), then the others, the latest first.
 * @param {Theme} theme
 * @param {string} part Général takes the headlines of every sport, a tab only its own
 * @returns {LinkItem[]}
 */
function sportArticles(theme, part) {
  const lists = theme.blocs.filter((block) => block.type === 'liens' && !isBetsBlock(block));
  const itemsOf = (blocks) => blocks.flatMap((block) => block.items || []);
  const headlines = itemsOf(lists.filter((block) => block.titre === SPORT_HEADLINE)).filter(
    (article) => part === theme.parties[0].id || article.partie === part
  );
  const others = itemsOf(
    lists.filter((block) => block.titre !== SPORT_HEADLINE && sportPartOf(block, theme) === part)
  ).sort((first, second) => (second.quand || '').localeCompare(first.quand || ''));
  const seen = new Set();
  return [...headlines, ...others].filter((article) => {
    const link = (article.lien || article.titre).split('#')[0];
    return !seen.has(link) && seen.add(link);
  });
}

/**
 * A column of cards beside a tall one; the last card fills what is left.
 * @param {Array<HTMLElement|null>} cards
 * @returns {HTMLElement|null}
 */
function sportColumn(cards) {
  const present = cards.filter(Boolean);
  if (present.length < 2) return present[0] || null;
  const column = el('div', 'so-col');
  column.append(...present);
  return column;
}

/**
 * The next match as a tile: its poster on the photo of the stadium the day before and the day of the
 * match, a countdown until then.
 * @param {object} context see `sportOverview`
 * @param {{ facts?: object[], maxDays?: number, onOpen?: () => void }} options `facts`: rows of a tall
 *   countdown; `maxDays`: a match farther than this is left out
 * @returns {{ poster?: HTMLElement, countdown?: HTMLElement }} empty without a match to come
 */
function sportMatchTile({ theme, match, today }, { facts, maxDays = Infinity, onOpen }) {
  if (!match || !match.date || !match.domicile) return {};
  const days = sportDaysUntil(match.date, today);
  if (days < 0 || days > maxDays) return {};
  if (days <= SPORT_POSTER_DAYS) {
    const [bet] = sportMatchBets(theme.blocs, match);
    return { poster: sportPoster(match, { today, odds: bet && bet.cote, onOpen }) };
  }
  const [homeLogo, awayLogo] = match.logos || [];
  const event = {
    tone: 'foot',
    when: match.date + 'T' + (match.heure || ''),
    title: match.domicile + SPORT_VERSUS + match.exterieur,
    photo: match.stade_repli ? '' : match.image,
    sides: [
      { name: match.domicile, logo: homeLogo },
      { name: match.exterieur, logo: awayLogo },
    ],
  };
  return { countdown: sportCountTile(event, { today, facts, onOpen }) };
}

/**
 * The countdowns to the events of the other sports, two weeks ahead at most.
 * @param {object} context see `sportOverview`
 * @param {string} [part] only the events of a tab
 * @returns {HTMLElement[]}
 */
function sportEventTiles({ theme, today, open }, part) {
  return sportNextEvents(theme.blocs)
    .filter((event) => sportDaysUntil(event.when, today) <= SPORT_EVENT_DAYS)
    .filter((event) => !part || event.part === part)
    .map((event) =>
      sportCountTile(event, { today, onOpen: part ? undefined : () => open(event.part) })
    );
}

/**
 * Général: the wall, where every sport meets, the bets of the evening when there are some, then the
 * other articles.
 * @param {object} context see `sportOverview`
 * @returns {Array<HTMLElement|null>}
 */
function sportHomeRows(context) {
  const { theme, cards, today, open } = context;
  const articles = sportArticles(theme, theme.parties[0].id);
  const guide = theme.blocs.find((block) => isFullTvGuide(block));
  const { poster, countdown } = sportMatchTile(context, {
    maxDays: SPORT_EVENT_DAYS,
    onOpen: () => open('foot'),
  });
  const result = sportRecentResult(theme.blocs, today);
  const small = [
    countdown,
    result && sportResultTile(result, { today, onOpen: () => open(SPORT_TONE_PARTS[result.tone]) }),
    ...sportEventTiles(context),
  ].filter(Boolean);
  const tiles = {
    big: poster,
    small,
    wide: sportTelevisionTile(guide, { clock: tvNow(), onOpen: () => open('tv') }),
  };
  const special = small.length + (tiles.big ? 1 : 0) + (tiles.wide ? 1 : 0);
  const max = SPORT_HOME_ARTICLES + special;
  const wall = sportWall({ tiles, articles, max }, today);
  const bets = cards.filter(
    ({ block, part }) => part === theme.parties[0].id && isBetsBlock(block) && block.items.length
  );
  const others = cards.filter(
    ({ block, part }) => part === theme.parties[0].id && block.type !== 'liens'
  );
  return [
    wall.node,
    ...[...bets, ...others].map(({ frame }) => pacingRow([frame])),
    sportFollowingWall(sportFreshArticles(wall.left, today), today),
  ];
}

/**
 * What a tall countdown says about the match, besides its day.
 * @param {object} match the `match` block
 * @returns {Array<{ label: string, value: string }>}
 */
function sportMatchFacts(match) {
  return [
    { label: 'Compétition', value: match.competition },
    { label: 'Chaîne', value: match.chaine },
    { label: 'Stade', value: match.stade },
    { label: 'Forme', value: sportPosterForm(match.forme || []) },
  ].filter((fact) => fact.value);
}

/**
 * Football: its wall, what is read before the match, television, Ligue 1 beside the Bleus and four
 * photos, then the other articles.
 * @param {object} context see `sportOverview`
 * @returns {Array<HTMLElement|null>}
 */
function sportFootballRows(context) {
  const { theme, cards, match, today } = context;
  const mine = cards.filter(({ part }) => part === 'foot');
  const ofType = (type) => mine.filter(({ block }) => block.type === type);
  const matchCard = mine.find(({ block }) => block === match);
  const reading = ofType('analyse')[0];
  const { poster, countdown } = sportMatchTile(context, { facts: match && sportMatchFacts(match) });
  const tiles = { big: poster, tall: countdown, small: sportEventTiles(context, 'foot') };
  const articles = sportArticles(theme, 'foot');
  const wall = sportWall({ tiles, articles, max: SPORT_TAB_TILES }, today);
  const placed = ['match', 'analyse', 'ligue1', 'bleus', 'liens'];
  const extra = mine.filter(
    ({ block }) =>
      !placed.includes(block.type) ||
      (block.type === 'match' && block !== match) ||
      (block.type === 'analyse' && block !== reading.block)
  );
  const before =
    matchCard &&
    sportMatchCard({
      frame: matchCard.frame,
      reading: reading ? reading.frame : null,
      bets: sportMatchBets(theme.blocs, match),
    });
  const league = sportLeagueCard(ofType('ligue1'));
  const bleus = ofType('bleus').map(({ frame }) => frame);
  const others = sportFreshArticles(wall.left, today);
  const beside = sportFollowingWall(others.slice(0, SPORT_BESIDE_ARTICLES), today);
  return [
    wall.node,
    matchCard ? before : pacingRow([reading && reading.frame]),
    ...extra.map(({ frame }) => pacingRow([frame])),
    pacingRow([league, sportColumn([...bleus, beside])], 'so-league'),
    sportFollowingWall(others.slice(SPORT_BESIDE_ARTICLES), today),
  ];
}

/**
 * Any other tab: the wall of its sport with the tile of its event, its cards, its other blocks, then
 * the other articles.
 * @param {object} context see `sportOverview`
 * @param {string} part
 * @returns {Array<HTMLElement|null>}
 */
function sportPlainRows({ theme, cards, today }, part) {
  const block = theme.blocs.find(
    (candidate) => SPORT_DRAWN[candidate.type] && sportPartOf(candidate, theme) === part
  );
  const drawn = block && SPORT_DRAWN[block.type];
  const articles = sportArticles(theme, part);
  const tiles = { tall: drawn && drawn.tile(block, today) };
  const wall = sportWall({ tiles, articles, max: SPORT_TAB_TILES }, today);
  return [
    wall.node,
    drawn && drawn.cards(block, today),
    ...cards
      .filter((card) => card.part === part && card.block.type !== 'liens')
      .map(({ frame }) => pacingRow([frame])),
    sportFollowingWall(sportFreshArticles(wall.left, today), today),
  ];
}

/**
 * Lays out Sport, tab by tab. A block without a frame (a note) keeps its place under the layout.
 * @param {HTMLElement} section
 * @param {Theme} theme
 * @param {Array<HTMLElement>} wrappers the blocks' wrappers, in the order of `theme.blocs`
 */
function sportOverview(section, theme, wrappers) {
  if (!theme.parties || !theme.parties.length) return;
  const cards = sportCollectCards(theme, wrappers);
  const context = {
    theme,
    cards,
    match: theme.blocs.find((block) => block.type === 'match') || null,
    today: tvNow().today,
    open: (part) => {
      section.rkPartie(part);
      rkShowScreenTop();
    },
  };
  cards.forEach(sportTint);
  const builders = { accueil: sportHomeRows, foot: sportFootballRows };
  const pages = theme.parties.map(({ id }) => {
    const page = el('div', 'pc-overview so-overview');
    const rows = builders[id] ? builders[id](context) : sportPlainRows(context, id);
    page.dataset.partie = id;
    page.append(...rows.filter(Boolean));
    return page;
  });
  const figures = section.querySelector(':scope > .bloc[data-type="kpis"]');
  section.prepend(...pages);
  if (figures) sportKeepResults(figures, theme, pages[0]);
  wrappers.forEach((wrapper, index) => {
    const block = theme.blocs[index];
    const isPlaced = cards.some((card) => card.block === block) || block.type === 'deux';
    if (isPlaced || SPORT_DRAWN[block.type]) wrapper.remove();
  });
}

/**
 * The strip of figures repeated the posters and the last results: only what they do not say stays.
 * @param {HTMLElement} wrapper the block of the figures
 * @param {Theme} theme
 * @param {HTMLElement} home the page of Général
 */
function sportKeepResults(wrapper, theme, home) {
  const told = /^(prochain|les bleus|dernier match)/i;
  const items = theme.blocs
    .filter((block) => block.type === 'kpis')
    .flatMap((block) => block.items || [])
    .filter((item) => !told.test(item.libelle || ''));
  wrapper.remove();
  if (!items.length) return;
  const strip = rkKpiBanner(rkKpiBandItems(items), 'foot', items.length);
  home.insertBefore(strip, home.children[1] || null);
}
