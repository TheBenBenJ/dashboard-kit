const MUSIC_HEARD_NOW_MS = 15 * 60_000;
const MUSIC_HEARD_ROWS = 8;
const MUSIC_HEARD_HALOS = {
  recent: 'musique',
  top: 'lecture',
  artists: 'artistes',
  playlists: 'playlists',
};
const MUSIC_HEARD_NOTHING = 'Rien d’écouté pour l’instant';
function musicHeardMoment({ moment, en_cours: wasOn }) {
  if (!moment) return '';
  if (wasOn && Date.now() - Date.parse(moment) < MUSIC_HEARD_NOW_MS) return 'En ce moment';
  const day = rkShortDate(moment, 'rel');
  return day === 'aujourd’hui' ? rkShortDate(moment, 'heure') : day;
}
function musicHeardCover(image) {
  const url = safeUrl(image);
  if (!url) return null;
  const photo = el('img');
  photo.src = url;
  photo.alt = '';
  photo.loading = 'lazy';
  return photo;
}
function musicHeardRow(line) {
  const note = musicHeardMoment(line);
  return rkListRow({
    className: 'mq-heard',
    photo: musicHeardCover(line.image),
    picture: 'musique',
    title: line.titre,
    subtitle: line.sous,
    href: safeUrl(line.lien),
    trailing: note ? el('small', null, note) : null,
  });
}
function musicMention({ id, nom, lien, logo }) {
  const mention = el('a', null, logo ? '' : nom);
  mention.href = safeUrl(lien);
  mention.target = '_blank';
  mention.rel = 'noopener noreferrer';
  const drawings = logo ? { 'logo.svg': 'mq-day', 'logo-dark.svg': 'mq-night' } : {};
  for (const [file, moment] of Object.entries(drawings)) {
    const drawing = el('img', moment);
    drawing.src = '/logos/' + id + '/' + file;
    drawing.alt = nom;
    mention.appendChild(drawing);
  }
  return mention;
}
function musicHeardCard({ id, titre, lignes, mentions }) {
  const rows = rkShortList({
    items: lignes,
    build: musicHeardRow,
    limit: MUSIC_HEARD_ROWS,
    title: titre,
  });
  const credits = mentions.length ? el('p', 'note mq-credits', 'Données de') : null;
  credits?.append(...mentions.map(musicMention));
  return rkCard({
    title: titre,
    halo: MUSIC_HEARD_HALOS[id],
    noMenu: true,
    content: [rows, credits],
  });
}
function musicDrawHeard(page, lists) {
  page.textContent = '';
  if (!lists?.length) {
    page.appendChild(rkEmptyState(lists ? MUSIC_HEARD_NOTHING : MUSIC_UNAVAILABLE_TEXT));
    return;
  }
  const cards = lists.map(musicHeardCard);
  for (let start = 0; start < cards.length; start += 2)
    page.appendChild(pacingRow(cards.slice(start, start + 2)));
}
function renderMusicHeardBlock() {
  const page = el('div', 'pc-overview');
  const settle = rkHoldLoading(page, { key: 'musique:ecoutes', guess: [{ rows: 8 }] });
  const read = () =>
    fetch('/music/heard', { cache: 'no-store' })
      .then((response) => (response.ok ? response.json() : null))
      .catch(() => null)
      .then((answer) => {
        settle(Boolean(answer));
        musicDrawHeard(page, answer && answer.listes);
      });
  read();
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && page.isConnected) read();
  });
  return page;
}
