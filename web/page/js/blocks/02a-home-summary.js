const HOME_CARD_ROWS = 3;
const HOME_CARD_ROWS_WITH_VISUAL = 2;
const HOME_PICTURES = 3;
const HOME_GAUGE_FULL_PERCENT = 100;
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
function homeSplitTitle(title) {
  const match = SUMMARY_LINE_PATTERN.exec(title) || /^([^:,]+?)\s*[:,]\s+(.+)$/.exec(title);
  return match ? { big: match[1], rest: match[2] } : { big: title, rest: '' };
}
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
function homeGauge(percent) {
  const gauge = el('div', 'hs-gauge');
  const fill = el('i');
  fill.style.width = Math.max(0, Math.min(HOME_GAUGE_FULL_PERCENT, percent)) + '%';
  gauge.appendChild(fill);
  return gauge;
}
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
function homePictureCard(label, image) {
  const card = el('section', 'hs-photo');
  const url = safeUrl(image);
  if (url) card.style.setProperty('--hs-photo', 'url(' + JSON.stringify(url) + ')');
  card.appendChild(el('span', null, label));
  return card;
}
function homeStoryCard(label, story) {
  const card = homePictureCard(label, story.image);
  card.appendChild(el('b', null, story.titre));
  card.appendChild(el('small', null, [story.source, story.date].filter(Boolean).join(' · ')));
  const url = PUBLIE ? null : safeUrl(story.lien);
  return url ? rkMakeFocusableAction(card, () => window.open(url, '_blank', 'noopener')) : card;
}
function homeStories(theme) {
  return ((theme && theme.blocs) || [])
    .filter((block) => block.type === 'liens')
    .sort((first, second) => /une/i.test(second.titre) - /une/i.test(first.titre))
    .flatMap((block) => block.items.filter((item) => safeUrl(item.image)));
}
function readingsOfRoutines(brief) {
  return (brief.reponses || []).map((answer) => ({ ...answer, _section: 'livre' }));
}
function homeAnswers(brief) {
  return readingsOfRoutines(brief).map((block) => {
    const card = rkCardFrame(renderAnalysisBlock(block), { block, title: block.sur_titre });
    rkPaintHalo(card, 'lecture');
    return card;
  });
}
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
