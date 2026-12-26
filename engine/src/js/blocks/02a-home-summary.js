/*
 * Bottom of Home: three pictures (news, sport news, next match), then one small card per section,
 * with its key figure and a few lines; a click opens the section. It replaced one carousel per
 * section, all of the same height and half of them empty. Every text comes from the section's own
 * reading, so a card never says something else than its section. The halo of each card is the
 * colour of its subject, shared with the cards at the top. Exports: renderHomeView,
 * homePaintTopHalos.
 */
/** The small cards, by group, in the order of the page; `icon` marks the group in « Lecture ». */
const HOME_GROUPS = [
  {
    title: 'Ton argent',
    icon: 'rk-tirelire',
    ids: ['budget', 'finances', 'patrimoine', 'freelance'],
  },
  {
    title: 'Ta forme et ta semaine',
    icon: 'rk-eclair',
    ids: ['sante', 'pacing', 'forme', 'courses'],
  },
];
const HOME_CARD_ROWS = 3;
const HOME_CARD_ROWS_WITH_VISUAL = 2;
const HOME_MATCH_DAYS = 7;
const HOME_PICTURES = 3;
const HOME_GAUGE_FULL_PERCENT = 100;
const HOME_DAY_INITIALS = ['D', 'L', 'M', 'M', 'J', 'V', 'S'];

/**
 * Gives the cards at the top of Home the halos of the ones below: the day, the battery alert, the
 * reminders, the tasks, and each key figure in the colour of its section.
 * @returns {void}
 */
function homePaintTopHalos() {
  const journal = document.getElementById('journal');
  if (!journal) return;
  rkPaintHalo(journal.querySelector('.jour-agenda'), 'agenda');
  rkPaintHalo(journal.querySelector('.afaire:not(.taches):not(#rk-batt-carte)'), 'rappels');
  rkPaintHalo(journal.querySelector('.afaire.taches'), 'taches');
  journal.querySelectorAll('.rk-kpis.accueil .rk-kpi').forEach((cell, index) => {
    const figure = (briefs[dayIndex].chiffres || [])[index];
    if (figure) rkPaintHalo(cell, figure.theme);
  });
}

/**
 * Splits the title of a reading into what is read first and the rest: « +6,4 % » / « sur le
 * panier en 3 mois », « Feu vert » / « pas d'effort chargé hier », « Drive commandé » / « retrait
 * mar. 22 déc. ».
 * @param {string} title
 * @returns {{ big: string, rest: string }}
 */
function homeSplitTitle(title) {
  const match = SUMMARY_LINE_PATTERN.exec(title) || /^([^:,]+?)\s*[:,]\s+(.+)$/.exec(title);
  return match ? { big: match[1], rest: match[2] } : { big: title, rest: '' };
}

/**
 * What the card of a section says: its reading, else its first key figures.
 * @param {object} theme
 * @returns {{ big: string, rest: string, rows: Array<{ label: string, value: string }> }|null} null
 *   when the section has neither
 */
function homeCardContent(theme) {
  const blocks = theme.blocs || [];
  const reading = blocks.find((block) => block.type === 'analyse' && block.titre);
  if (reading) {
    const { big, rest } = homeSplitTitle(reading.titre);
    const rows = (reading.points || [])
      .filter((point) => point.valeur && point.valeur !== big)
      .map((point) => ({ label: point.titre.replace(/\.$/, ''), value: String(point.valeur) }));
    return { big, rest, rows };
  }
  const figures = blocks.find((block) => block.type === 'kpis' && (block.items || []).length);
  if (!figures) return null;
  const [first, ...others] = figures.items;
  return {
    big: String(first.valeur),
    rest: first.libelle.toLowerCase(),
    rows: others.map((item) => ({ label: item.libelle, value: String(item.valeur) })),
  };
}

/**
 * A thin bar filled to a share, in the card's colour.
 * @param {number} percent
 * @returns {HTMLElement}
 */
function homeGauge(percent) {
  const gauge = el('div', 'hs-gauge');
  const fill = el('i');
  fill.style.width = Math.max(0, Math.min(HOME_GAUGE_FULL_PERCENT, percent)) + '%';
  gauge.appendChild(fill);
  return gauge;
}

/**
 * The seven days of the training programme as dots: filled when a session is planned or done,
 * ringed today.
 * @param {Array<{ date: string, seance: string|null, fait: boolean, auj: boolean }>} days
 * @returns {HTMLElement}
 */
function homeWeekDots(days) {
  const week = el('div', 'hs-week');
  days.forEach((day) => {
    const initial = HOME_DAY_INITIALS[new Date(day.date + 'T12:00:00').getDay()];
    const box = el('span', day.auj ? 'auj' : null, initial);
    box.appendChild(el('i', day.seance || day.fait ? 'on' : null));
    box.title = day.seance || 'Repos';
    week.appendChild(box);
  });
  return week;
}

/**
 * The drawing of a card, when its figure is a share or a week: the week's spending against its
 * budget, the sessions of the week, or the percentage the card opens with.
 * @param {object} theme
 * @param {string} big - the figure the card opens with
 * @returns {HTMLElement|null}
 */
function homeCardVisual(theme, big) {
  const blocks = theme.blocs || [];
  const programme = blocks.find((block) => block.type === 'programme');
  if (programme && (programme.semaine || []).length) return homeWeekDots(programme.semaine);
  const month = blocks.find((block) => block.type === 'budget_mois');
  if (month?.semaine?.budget)
    return homeGauge((month.semaine.depense / month.semaine.budget) * HOME_GAUGE_FULL_PERCENT);
  const share = /^(\d+)\s*%$/.exec(big);
  return share ? homeGauge(Number(share[1])) : null;
}

/**
 * The small card of a section.
 * @param {object} theme
 * @param {number} themePosition - its index in the day's themes
 * @returns {HTMLElement|null} null when the section has nothing to say
 */
function homeSectionCard(theme, themePosition) {
  const content = homeCardContent(theme);
  if (!content) return null;
  const card = el('section', 'carte hs-card');
  const header = el('header');
  header.appendChild(createIcon(theme.id));
  header.appendChild(el('h3', null, theme.titre));
  header.appendChild(createIcon('chevron', 'hs-chev'));
  card.appendChild(header);
  card.appendChild(el('b', 'hs-big', rkFormatNbsp(content.big)));
  if (content.rest) card.appendChild(el('p', null, rkFormatNbsp(content.rest)));
  const visual = homeCardVisual(theme, content.big);
  if (visual) card.appendChild(visual);
  const rows = el('dl');
  content.rows
    .slice(0, visual ? HOME_CARD_ROWS_WITH_VISUAL : HOME_CARD_ROWS)
    .forEach(({ label, value }) => {
      const row = el('div');
      row.appendChild(el('dt', null, label));
      row.appendChild(el('dd', null, rkFormatNbsp(value)));
      rows.appendChild(row);
    });
  if (rows.children.length) card.appendChild(rows);
  rkPaintHalo(card, theme.id);
  return rkMakeFocusableAction(card, () => {
    goToTheme(themePosition);
    rkShowScreenTop();
  });
}

/**
 * A picture card: its photo as background, under a dark fade that keeps the white text readable.
 * @param {string} label - what the picture is about, above the title
 * @param {string|null} image
 * @returns {HTMLElement}
 */
function homePictureCard(label, image) {
  const card = el('section', 'hs-photo');
  const url = safeUrl(image);
  if (url) card.style.setProperty('--hs-photo', 'url(' + JSON.stringify(url) + ')');
  card.appendChild(el('span', null, label));
  return card;
}

/**
 * A news story as a picture card; a click opens the article.
 * @param {string} label
 * @param {object} story - an item of a `liens` block
 * @returns {HTMLElement}
 */
function homeStoryCard(label, story) {
  const card = homePictureCard(label, story.image);
  card.appendChild(el('b', null, story.titre));
  card.appendChild(el('small', null, [story.source, story.date].filter(Boolean).join(' · ')));
  const url = PUBLIE ? null : safeUrl(story.lien);
  return url ? rkMakeFocusableAction(card, () => window.open(url, '_blank', 'noopener')) : card;
}

/**
 * The next match as a picture card, on the photo of its stadium; a click opens Sport.
 * @param {object} match - the `match` block
 * @param {number} themePosition
 * @returns {HTMLElement}
 */
function homeMatchCard(match, themePosition) {
  const card = homePictureCard(match.competition || 'Prochain match', match.image);
  const teams = el('div', 'hs-teams');
  const [homeLogo, awayLogo] = match.logos || [];
  [
    { name: match.domicile, logo: homeLogo },
    { name: match.exterieur, logo: awayLogo },
  ].forEach((side) => {
    const team = el('b');
    team.appendChild(sportEventCrest(side));
    team.appendChild(document.createTextNode(side.name));
    teams.appendChild(team);
  });
  card.appendChild(teams);
  const kickoff = [rkShortDate(match.date), match.heure && rkShortDate(match.heure, 'heure')];
  const when = kickoff.filter(Boolean).join(', ');
  card.appendChild(el('small', null, [when, match.chaine].filter(Boolean).join(' · ')));
  return rkMakeFocusableAction(card, () => {
    goToTheme(themePosition);
    rkShowScreenTop();
  });
}

/**
 * The stories of a section that have a picture, its front page first.
 * @param {object|undefined} theme
 * @returns {object[]}
 */
function homeStories(theme) {
  return ((theme && theme.blocs) || [])
    .filter((block) => block.type === 'liens' && block.titre !== 'Paris du soir')
    .sort((first, second) => /une/i.test(second.titre) - /une/i.test(first.titre))
    .flatMap((block) => block.items.filter((item) => safeUrl(item.image)));
}

/**
 * Whether the next match is worth a picture of Accueil: within a week. Sport counts the days before.
 * @param {object} match the `match` block
 * @param {string} today ISO date
 * @returns {boolean}
 */
function homeMatchIsNear(match, today) {
  if (!match.date) return true;
  const days = (Date.parse(match.date) - Date.parse(today)) / AGENDA_DAY_MS;
  return days >= 0 && days <= HOME_MATCH_DAYS;
}

/**
 * The row of pictures: the news, the sport news and the next match; more news when there is no
 * match or no sport.
 * @param {object} brief - the day
 * @returns {HTMLElement[]}
 */
function homePictures(brief) {
  const news = homeStories(brief.themes.find((theme) => theme.id === 'actu'));
  const sportPosition = brief.themes.findIndex((theme) => theme.id === 'foot');
  const sport = brief.themes[sportPosition];
  const sportNews = homeStories(sport);
  const match = ((sport && sport.blocs) || []).find(
    (block) => block.type === 'match' && block.domicile && block.exterieur
  );
  const cards = [];
  if (news.length) cards.push(homeStoryCard('Actu', news.shift()));
  if (sportNews.length) cards.push(homeStoryCard('Actu sport', sportNews.shift()));
  if (match && homeMatchIsNear(match, brief.date)) cards.push(homeMatchCard(match, sportPosition));
  while (cards.length < HOME_PICTURES && news.length)
    cards.push(homeStoryCard('Actu', news.shift()));
  return cards;
}

/**
 * What the routines of the person wrote (`reponses`, dashboard-kit): they belong to no section, the
 * book stands for one.
 * @param {Brief} brief
 * @returns {Object[]} `analyse` blocks
 */
function readingsOfRoutines(brief) {
  return (brief.reponses || []).map((answer) => ({ ...answer, _section: 'livre' }));
}

/**
 * What the routines of the person wrote, each in its card.
 * @param {object} brief - the day
 * @returns {HTMLElement[]}
 */
function homeAnswers(brief) {
  return readingsOfRoutines(brief).map((block) => {
    const card = rkCardFrame(renderAnalysisBlock(block), { block, title: block.sur_titre });
    rkPaintHalo(card, 'lecture');
    return card;
  });
}

/**
 * Builds the Home screen under the top cards: the Agenda panel when the week card is absent, the
 * answers of the routines, the pictures, then the small cards of the sections, by group.
 * @param {object} brief - the day
 * @returns {HTMLElement}
 */
function renderHomeView(brief) {
  const view = el('div', 'hs');
  if (!brief.sans_agenda && !(brief.semaine && brief.semaine.jours && brief.semaine.jours.length))
    view.appendChild(renderAgendaPanel(brief));
  const appendRow = (cards, className, title) => {
    if (!cards.length) return;
    if (title) view.appendChild(el('h2', null, title));
    const row = el('div', 'hs-row ' + className);
    cards.forEach((card) => row.appendChild(card));
    view.appendChild(row);
  };
  appendRow(homeAnswers(brief), 'photos');
  appendRow(homePictures(brief), 'photos');
  HOME_GROUPS.forEach(({ title, ids }) => {
    const cards = ids.map((id) => {
      const position = brief.themes.findIndex((theme) => theme.id === id);
      return position < 0 ? null : homeSectionCard(brief.themes[position], position);
    });
    appendRow(cards.filter(Boolean), 'cartes', title);
  });
  return view;
}
