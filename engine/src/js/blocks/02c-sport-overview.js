const SPORT_HALOS = {
  analyse: 'match',
  match: 'match',
  ligue1: 'ligue1',
  bleus: 'bleus',
  tv: 'tele',
};
const SPORT_TONE_PARTS = { foot: 'foot', bleus: 'foot', f1: 'f1', mma: 'omnisports' };
const SPORT_BETS_HALO = 'paris';
const SPORT_NEWS_HALO = 'articles';
const SPORT_HEADLINE = 'À la une';
const SPORT_DRAWN = {
  f1: { tile: sportRaceTile, cards: sportRaceCards },
  mma: { tile: sportFightTile, cards: sportFightCards },
};
const SPORT_EVENT_DAYS = 14;
const SPORT_POSTER_DAYS = 1;
const SPORT_HOME_ARTICLES = 8;
const SPORT_TAB_TILES = 7;
const SPORT_BESIDE_ARTICLES = 4;
function sportPartOf(block, theme) {
  return String(block.partie || theme.parties[0].id).split(/\s+/)[0];
}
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
function sportTint({ block, frame }) {
  const isNews = block.type === 'liens';
  const newsHalo = isBetsBlock(block) ? SPORT_BETS_HALO : SPORT_NEWS_HALO;
  sportPaintHalo(frame, isNews ? newsHalo : SPORT_HALOS[block.type]);
}
function sportPaintHalo(frame, halo) {
  [frame, ...frame.querySelectorAll('.rk-fond-img')].forEach((node) => rkPaintBackdrop(node, null));
  rkPaintHalo(frame, halo);
  return frame;
}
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
  views.forEach((view) => view.node.classList.remove('rk-panneau'));
  stage.append(...views.map((view) => view.node));
  root.appendChild(stage);
  show(views[0].label);
  return root;
}
function sportMatchBets(blocks, match) {
  const teams = { home: match.domicile, away: match.exterieur };
  return blocks
    .filter(isBetsBlock)
    .flatMap((block) => block.items || [])
    .filter((bet) => betTeams(bet).away && tvIsSameMatch(betTeams(bet), teams));
}
function sportMatchCard({ frame, reading, bets }) {
  const views = [];
  const lineups = frame.querySelector('.carte.compos');
  if (reading) views.push({ label: 'Lecture', node: reading.querySelector('.carte') || reading });
  if (lineups) views.push({ label: 'Compos', node: lineups });
  if (bets.length) {
    const list = el('ul', 'rk-liste');
    bets.forEach((bet, index) => {
      const row = renderBetRow({ bet, index, oneDay: true });
      row.removeAttribute('id');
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
function sportColumn(cards) {
  const present = cards.filter(Boolean);
  if (present.length < 2) return present[0] || null;
  const column = el('div', 'so-col');
  column.append(...present);
  return column;
}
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
function sportEventTiles({ theme, today, open }, part) {
  return sportNextEvents(theme.blocs)
    .filter((event) => sportDaysUntil(event.when, today) <= SPORT_EVENT_DAYS)
    .filter((event) => !part || event.part === part)
    .map((event) =>
      sportCountTile(event, { today, onOpen: part ? undefined : () => open(event.part) })
    );
}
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
function sportMatchFacts(match) {
  return [
    { label: 'Compétition', value: match.competition },
    { label: 'Chaîne', value: match.chaine },
    { label: 'Stade', value: match.stade },
    { label: 'Forme', value: sportPosterForm(match.forme || []) },
  ].filter((fact) => fact.value);
}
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
