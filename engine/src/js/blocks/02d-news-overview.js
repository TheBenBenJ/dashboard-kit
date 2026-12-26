const NEWS_SUBJECTS = {
  politique: { label: 'Politique', tint: '--rk-bleu' },
  societe: { label: 'Société', tint: '--rk-c-violet' },
  economie: { label: 'Économie', tint: '--rk-vert' },
  planete: { label: 'Planète', tint: '--rk-c-sarcelle' },
  climat: { label: 'Climat', tint: '--rk-c-sarcelle' },
  energie: { label: 'Énergie', tint: '--rk-c-ambre' },
  'police-justice': { label: 'Justice', tint: '--rk-c-ardoise' },
  education: { label: 'Éducation', tint: '--rk-c-orange' },
  campus: { label: 'Campus', tint: '--rk-c-orange' },
  sante: { label: 'Santé', tint: '--rk-c-rose' },
  sciences: { label: 'Sciences', tint: '--rk-c-cyan' },
  emploi: { label: 'Emploi', tint: '--rk-vert' },
  logement: { label: 'Logement', tint: '--rk-c-ambre' },
  transports: { label: 'Transports', tint: '--rk-c-cyan' },
  religions: { label: 'Religions', tint: '--rk-c-pourpre' },
  immigration: { label: 'Immigration', tint: '--rk-c-ardoise' },
  international: { label: 'International', tint: '--rk-c-indigo' },
  europe: { label: 'Europe', tint: '--rk-bleu' },
  afrique: { label: 'Afrique', tint: '--rk-c-orange' },
  ameriques: { label: 'Amériques', tint: '--rk-c-cyan' },
  'asie-pacifique': { label: 'Asie-Pacifique', tint: '--rk-c-violet' },
  'proche-orient': { label: 'Proche-Orient', tint: '--rk-c-rose' },
  ukraine: { label: 'Ukraine', tint: '--rk-c-ambre' },
  'guerre-en-ukraine': { label: 'Ukraine', tint: '--rk-c-ambre' },
};
const NEWS_HALOS = { France: 'france', Monde: 'monde' };
const NEWS_READING_HALO = 'lecture_actu';
const NEWS_LIST_MAX = 5;
function newsSubject(story) {
  const match = /^https?:\/\/[^/]+\/([^/]+)\//.exec(story.lien || '');
  const section = match ? match[1] : '';
  return Object.hasOwn(NEWS_SUBJECTS, section) ? NEWS_SUBJECTS[section] : null;
}
function newsMoment(date, today) {
  const match = /^(\d{1,2}) (\S+) (\d{1,2}\sh(?:\s\d{2})?)$/.exec(date || '');
  if (!match) return date || '';
  const [, day, month, time] = match;
  const now = new Date(today + 'T12:00:00');
  const monthStem = RK_MONTHS_SHORT[now.getMonth()].replace('.', '');
  const isToday = Number(day) === now.getDate() && month.startsWith(monthStem);
  return isToday ? time : date;
}
function newsLead(blocks) {
  return blocks.flatMap((block) => block.items || []).find((story) => safeUrl(story.image)) || null;
}
function newsPoster(story, { eyebrow } = {}) {
  const poster = el('a', 'nw-poster');
  const subject = newsSubject(story);
  magazineApplyLink(poster, story.lien);
  poster.style.setProperty('--nw-photo', 'url(' + JSON.stringify(story.image) + ')');
  if (eyebrow) poster.appendChild(eyebrow);
  else if (subject) poster.appendChild(el('span', null, subject.label));
  poster.appendChild(el('b', null, story.titre));
  if (story.resume) poster.appendChild(el('p', null, story.resume));
  return poster;
}
function newsRow(story, { today, showSource }) {
  const subject = newsSubject(story);
  const details = [
    subject && subject.label,
    showSource && story.source,
    rkFormatNbsp(newsMoment(story.date, today)),
  ].filter(Boolean);
  const row = magazineHeroSideItem({ ...story, source: '', date: '' });
  if (!details.length) return row;
  const caption = el('small', null, details.join(' · '));
  if (subject) {
    caption.className = 'nw-subject';
    caption.style.setProperty('--nw-tint', 'var(' + subject.tint + ')');
  }
  row.querySelector('.rk-li-tx').appendChild(caption);
  return row;
}
function newsListCard({ title, stories }, options) {
  const magazine = el('div', 'magazine hero so-news');
  const rows = el('ul', 'rk-liste hero-liste');
  rows.append(...stories.map((story) => newsRow(story, options)));
  magazine.appendChild(rows);
  return rkCard({ halo: NEWS_HALOS[title] || SPORT_NEWS_HALO, title, content: magazine });
}
function newsLists(lists, options) {
  const cards = lists.map((list) => ({ title: list.title, card: newsListCard(list, options) }));
  const row = pacingRow(
    cards.map(({ card }) => card),
    'nw-lists'
  );
  if (cards.length < 2) return row;
  const show = (title) =>
    cards.forEach((entry) => entry.card.classList.toggle('nw-off', entry.title !== title));
  const items = cards.map(({ title }) => ({ value: title, label: title }));
  row.prepend(rkMiniSegments(items, cards[0].title, show, { label: 'Titres' }));
  show(cards[0].title);
  return row;
}
function newsOverview(section, theme, wrappers) {
  const blocks = theme.blocs.filter((block) => block.type === 'liens');
  const lead = newsLead(blocks);
  const lists = blocks
    .map((block) => ({
      title: block.titre || 'À lire',
      stories: (block.items || []).filter((story) => story !== lead).slice(0, NEWS_LIST_MAX),
    }))
    .filter((list) => list.stories.length);
  if (!lead && !lists.length) return;
  const sources = new Set(blocks.flatMap((block) => block.items || []).map((item) => item.source));
  const readingIndex = theme.blocs.findIndex((block) => block.type === 'analyse');
  const reading =
    readingIndex >= 0 && wrappers[readingIndex]
      ? wrappers[readingIndex].querySelector('.rk-cadre')
      : null;
  if (reading) rkPaintHalo(reading, NEWS_READING_HALO);
  const page = el('div', 'pc-overview so-overview nw-overview');
  const rows = [
    pacingRow([lead && newsPoster(lead), reading], 'nw-first'),
    newsLists(lists, { today: tvNow().today, showSource: sources.size > 1 }),
  ];
  page.append(...rows.filter(Boolean));
  if (theme.parties) page.dataset.partie = theme.parties[0].id;
  section.prepend(page);
  wrappers.forEach((wrapper, index) => {
    const isPlaced = theme.blocs[index].type === 'liens' || (reading && index === readingIndex);
    if (wrapper && isPlaced) wrapper.remove();
  });
}
