const SPORT_WALL_PLANS = {
  1: ['full'],
  2: ['wide', 'wide'],
  3: ['big', 'wide', 'wide'],
  4: ['big', 'one', 'one', 'wide'],
  5: ['big', 'one', 'one', 'one', 'one'],
  6: ['big', 'one', 'tall', 'wide', 'one', 'wide'],
  7: ['big', 'one', 'tall', 'one', 'wide', 'one', 'one'],
  8: ['big', 'one', 'one', 'one', 'wide', 'one', 'one', 'one'],
  9: ['big', 'one', 'tall', 'one', 'wide', 'one', 'wide', 'one', 'wide'],
  10: ['big', 'one', 'one', 'tall', 'one', 'wide', 'one', 'wide', 'one', 'one'],
  11: ['big', 'one', 'one', 'one', 'wide', 'one', 'one', 'wide', 'one', 'one', 'one'],
  12: ['big', 'one', 'tall', 'one', 'tall', 'one', 'wide', 'one', 'wide', 'wide', 'one', 'one'],
};
const SPORT_WALL_TALL_PLANS = {
  4: ['big', 'tall', 'one', 'one'],
  6: ['big', 'tall', 'one', 'one', 'wide', 'wide'],
  7: ['big', 'tall', 'one', 'one', 'wide', 'one', 'one'],
};
const SPORT_WALL_MAX = 12;
const SPORT_ROOMY_SIZES = ['big', 'tall', 'wide', 'full'];
const SPORT_FOLLOWED = ['Football', 'Formule 1', 'MMA'];
const SPORT_TV_ROWS = 3;
const SPORT_FOLLOWING_DAYS = 3;
const SPORT_FIGURE_CHARS = 5;
function sportDaysUntil(when, today) {
  const day = when.slice(0, SPORT_ISO_DATE_LENGTH);
  return Math.round((Date.parse(day) - Date.parse(today)) / AGENDA_DAY_MS);
}
function sportArticleMoment(when, today) {
  if (!when) return '';
  const days = -sportDaysUntil(when, today);
  const day = when.slice(0, SPORT_ISO_DATE_LENGTH);
  if (days <= 0) return rkShortDate(when, 'heure');
  if (days === 1)
    return when.slice(SPORT_ISO_DATE_LENGTH + 1) >= EVENING_START ? 'hier soir' : 'hier';
  if (days < SPORT_NEAR_DAYS) return RK_DAYS[new Date(day + AGENDA_NOON_ISO_SUFFIX).getDay()];
  return rkShortDate(day).replace(/^\S+\s/, '');
}
function sportTileTitle(article) {
  return article.court || article.titre || '';
}
function sportArticleTile(article, { today, isLead }) {
  const tile = el('a', 'so-tile so-article');
  const text = el('div', 'so-text');
  const details = [
    article.sport,
    (isLead || !article.sport) && article.source,
    sportArticleMoment(article.quand, today) || article.date,
  ];
  magazineApplyLink(tile, article.lien);
  tile.dataset.tone = article.partie || 'sport';
  tile.title = article.titre;
  if (safeUrl(article.image)) {
    const photo = document.createElement('img');
    photo.src = article.image;
    photo.alt = '';
    photo.decoding = 'async';
    if (!isLead) photo.loading = 'lazy';
    photo.onerror = () => photo.remove();
    tile.appendChild(photo);
  }
  text.append(
    el('small', null, rkFormatNbsp(details.filter(Boolean).join(' · '))),
    el('b', null, rkFormatNbsp(sportTileTitle(article)))
  );
  tile.appendChild(text);
  return tile;
}
function sportFigureTile(options) {
  const { tone, figure, unit, sides = [], title, subtitle, facts = [], photo, onOpen } = options;
  const tile = el('section', 'so-tile so-figure');
  const text = el('div', 'so-text');
  const large = el('strong', figure.length > SPORT_FIGURE_CHARS ? 'so-word' : null, figure);
  if (unit) large.appendChild(el('small', null, unit));
  tile.dataset.tone = tone;
  if (safeUrl(photo)) tile.style.setProperty('--so-photo', 'url(' + JSON.stringify(photo) + ')');
  if (sides.length) {
    const flags = el('div', 'so-flags');
    sides.forEach((side) => flags.appendChild(sportEventCrest(side)));
    text.appendChild(flags);
  }
  text.appendChild(el('b', null, title));
  if (subtitle) text.appendChild(el('small', null, rkFormatNbsp(subtitle)));
  if (facts.length) {
    const list = el('dl', 'so-facts-list');
    facts.forEach(({ label, value }) => {
      const row = el('div');
      row.append(el('dt', null, label), el('dd', null, value));
      list.appendChild(row);
    });
    text.appendChild(list);
  }
  tile.append(large, text);
  return onOpen ? rkMakeFocusableAction(tile, onOpen) : tile;
}
function sportCountdown(when, today) {
  const days = sportDaysUntil(when, today);
  if (days < 0) return 'En direct';
  if (days > 1) return 'J-' + days;
  if (days === 1) return 'Demain';
  return when.slice(SPORT_ISO_DATE_LENGTH + 1) >= EVENING_START ? 'Ce soir' : 'Aujourd’hui';
}
function sportCountTile(event, { today, facts, onOpen }) {
  const day = rkShortDate(event.when.slice(0, SPORT_ISO_DATE_LENGTH)).replace(/\s\d{4}$/, '');
  const hasTime = event.when.length > SPORT_ISO_DATE_LENGTH + 1;
  return sportFigureTile({
    tone: event.tone,
    figure: sportCountdown(event.when, today),
    sides: event.sides,
    title: event.title,
    subtitle: day + (hasTime ? ', ' + rkShortDate(event.when, 'heure') : ''),
    photo: event.photo,
    facts,
    onOpen,
  });
}
function sportResultTile(result, { today, onOpen }) {
  return sportFigureTile({
    tone: result.tone,
    figure: result.right,
    sides: result.sides,
    title: result.title || result.home + SPORT_VERSUS + result.away,
    subtitle: [result.subtitle, sportArticleMoment(result.when, today)].filter(Boolean).join(' · '),
    onOpen,
  });
}
function sportChampionTile(standings, year) {
  const [champion] = standings.pilotes;
  const wins = champion.victoires || 0;
  return sportFigureTile({
    tone: 'titre',
    figure: sportFormatPoints(champion.points),
    unit: 'pts',
    sides: [{ name: champion.nom, logo: champion.drapeau }],
    title: champion.court || champion.nom,
    subtitle: 'Champion du monde ' + year,
    facts: [
      { label: 'Écurie', value: champion.ecurie },
      { label: 'Victoires', value: String(wins) },
    ].filter((fact) => fact.value && fact.value !== '0'),
  });
}
function sportTelevisionPick(days, clock) {
  const evenings = days
    .map((day) => ({
      day,
      items: (day.items || []).filter((item) => {
        const airing = tvAiring(day, item, clock);
        const isFollowed = item.vedette || SPORT_FOLLOWED.includes(item.sport);
        return item.chaine && isFollowed && (airing.live || airing.coming);
      }),
    }))
    .filter(({ items }) => items.length);
  const isRich = ({ items }) => items.length >= SPORT_TV_ROWS || items.some((item) => item.vedette);
  const evening = evenings.find(isRich) || evenings[0];
  if (!evening) return null;
  const startOf = (item) => tvItemDate(evening.day, item) + item.heure;
  const items = [...evening.items]
    .sort((first, second) => !!second.vedette - !!first.vedette || first.rang - second.rang)
    .slice(0, SPORT_TV_ROWS)
    .sort((first, second) => startOf(first).localeCompare(startOf(second)));
  return { day: evening.day, items };
}
function sportTelevisionTile(guide, { clock, onOpen }) {
  const pick = sportTelevisionPick((guide && guide.jours) || [], clock);
  if (!pick) return null;
  const { day, items } = pick;
  const channels = new Set(items.map((item) => item.chaine.split(',')[0].trim()));
  const days = sportDaysUntil(day.date, clock.today);
  const isEvening = items.every((item) => item.heure >= EVENING_START || item.date);
  const weekday = RK_DAYS[new Date(day.date + AGENDA_NOON_ISO_SUFFIX).getDay()];
  const near = isEvening ? 'Ce soir' : 'Aujourd’hui';
  const name =
    days <= 0 ? near : days === 1 ? 'Demain' : weekday[0].toUpperCase() + weekday.slice(1);
  const place = channels.size === 1 ? ' sur ' + [...channels][0] : ' à la télé';
  const tile = el('section', 'so-tile so-tele');
  const list = el('ul');
  items.forEach((item) => {
    const teams = tvExtractTeams(item.titre);
    const row = el('li');
    const crests = el('span', 'so-flags');
    const text = el('span');
    const sides = teams ? [{ name: teams.home }, { name: teams.away }] : [{ name: item.sport }];
    const logos = item.logos || [];
    sides.forEach((side, index) => {
      crests.appendChild(sportEventCrest({ ...side, logo: logos[index] }));
    });
    text.appendChild(el('b', null, teams ? teams.home + ' – ' + teams.away : item.titre));
    if (channels.size > 1) text.appendChild(el('small', null, item.chaine.split(',')[0].trim()));
    row.append(crests, text, el('time', null, rkShortDate(item.heure, 'heure')));
    list.appendChild(row);
  });
  tile.append(el('h3', null, name + place), list);
  return rkMakeFocusableAction(tile, onOpen);
}
function sportWallPlan(count, { tall, wide }) {
  const plans = { ...SPORT_WALL_PLANS, ...(tall ? SPORT_WALL_TALL_PLANS : {}) };
  const most = Math.min(count, SPORT_WALL_MAX);
  for (let size = most; size > 1; size--) {
    const has = (name) => plans[size].includes(name);
    if ((!wide || has('wide')) && (!tall || has('tall'))) return plans[size];
  }
  return plans[most] || [];
}
function sportShareArticles(sizes, articles) {
  const [lead, ...others] = articles;
  const isLeadFree = sizes[0] === 'big' || sizes[0] === 'full';
  const pool = isLeadFree ? others : articles;
  const slots = isLeadFree ? sizes.slice(1) : sizes;
  const roomy = slots.filter((size) => SPORT_ROOMY_SIZES.includes(size)).length;
  const byLength = [...pool].sort(
    (first, second) => sportTileTitle(second).length - sportTileTitle(first).length
  );
  const long = new Set(byLength.slice(0, roomy));
  const queues = {
    roomy: pool.filter((article) => long.has(article)),
    small: pool.filter((article) => !long.has(article)),
  };
  const shared = slots.map((size) =>
    queues[SPORT_ROOMY_SIZES.includes(size) ? 'roomy' : 'small'].shift()
  );
  return isLeadFree ? [lead, ...shared] : shared;
}
function sportWall({ tiles, articles, max }, today) {
  const queues = {
    big: [tiles.big].filter(Boolean),
    tall: [tiles.tall].filter(Boolean),
    wide: [tiles.wide].filter(Boolean),
    one: (tiles.small || []).filter(Boolean),
  };
  const total = Object.values(queues).flat().length + articles.length;
  const plan = sportWallPlan(Math.min(max, total), { tall: !!tiles.tall, wide: !!tiles.wide });
  if (!plan.length) return { node: null, left: articles };
  const placed = plan.map((size) => (queues[size] || []).shift() || null);
  const homeless = Object.values(queues).flat();
  for (let index = plan.length - 1; index >= 0 && homeless.length; index--)
    if (!placed[index]) placed[index] = homeless.pop();
  const free = plan.filter((_, index) => !placed[index]);
  const shown = sportArticleTiles(free, articles.slice(0, free.length), today);
  const drawn = placed.map((tile) => tile || shown.shift());
  return { node: sportLayWall(plan, drawn), left: articles.slice(free.length) };
}
function sportArticleTiles(sizes, articles, today) {
  return sportShareArticles(sizes, articles).map((article, index) => {
    const isLead = sizes[index] === 'big' || sizes[index] === 'full';
    return sportArticleTile(article, { today, isLead });
  });
}
function sportLayWall(sizes, tiles) {
  const wall = el('div', 'so-wall');
  tiles.forEach((tile, index) => tile.classList.add('so-' + sizes[index]));
  wall.append(...tiles);
  return wall;
}
function sportFollowingSizes(count) {
  if (count === 1) return ['full'];
  const sizes = [];
  for (let left = count, row = 0; left > 0; row++) {
    const taken = left === 2 || left === 4 ? left : 3;
    if (taken === 3) sizes.push(...(row % 2 ? ['one', 'one', 'wide'] : ['wide', 'one', 'one']));
    else sizes.push(...Array(taken).fill(taken === 2 ? 'wide' : 'one'));
    left -= taken;
  }
  return sizes;
}
function sportFollowingWall(articles, today) {
  if (!articles.length) return null;
  const sizes = sportFollowingSizes(articles.length);
  const wall = sportLayWall(sizes, sportArticleTiles(sizes, articles, today));
  wall.classList.add('so-following');
  return wall;
}
function sportFreshArticles(articles, today) {
  return articles.filter(
    ({ quand }) => !quand || sportDaysUntil(quand, today) >= -SPORT_FOLLOWING_DAYS
  );
}
