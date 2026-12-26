/*
 * What the plugged-in music services tell of what was heard: one card per list, two by two, whatever
 * the service. Read at GET /music/heard each time (build/music_heard.py): some services forbid
 * keeping their content, so nothing of it is in the page's data.
 * Exports renderMusicHeardBlock (00-registry.js). Depends on: 00-dom-utils.js, 02b-card.js,
 * 02c-list.js, 03a1-pacing-overview.js (rows of cards).
 */

/** What was on when the service was last read is old news after that. */
const MUSIC_HEARD_NOW_MS = 15 * 60_000;
const MUSIC_HEARD_ROWS = 8;
const MUSIC_HEARD_HALOS = {
  recent: 'musique',
  top: 'lecture',
  artists: 'artistes',
  playlists: 'playlists',
};
const MUSIC_HEARD_NOTHING = 'Rien d’écouté pour l’instant';

/**
 * The end of a line: what is on, else when it was played — the hour today, else the day.
 * @param {MusicHeardLine} line
 * @returns {string}
 */
function musicHeardMoment({ moment, en_cours: wasOn }) {
  if (!moment) return '';
  if (wasOn && Date.now() - Date.parse(moment) < MUSIC_HEARD_NOW_MS) return 'En ce moment';
  const day = rkShortDate(moment, 'rel');
  return day === 'aujourd’hui' ? rkShortDate(moment, 'heure') : day;
}

/**
 * The cover of a track or the picture of an artist, when the service gives one.
 * @param {string} image
 * @returns {HTMLImageElement|null}
 */
function musicHeardCover(image) {
  const url = safeUrl(image);
  if (!url) return null;
  const photo = el('img');
  photo.src = url;
  photo.alt = '';
  photo.loading = 'lazy';
  return photo;
}

/**
 * @param {MusicHeardLine} line
 * @returns {HTMLLIElement}
 */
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

/**
 * The logo a service imposes next to its data, black by day and white by night; else its name.
 * @param {MusicMention} mention
 * @returns {HTMLAnchorElement}
 */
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

/**
 * @param {MusicHeardList} list
 * @returns {HTMLElement}
 */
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

/**
 * Draws the lists two by two, or the reason why there is none.
 * @param {HTMLElement} page
 * @param {Array<MusicHeardList>|null} lists - null when the server did not answer
 */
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

/**
 * The lists of what was heard, read again when the person comes back to the page.
 * @returns {HTMLElement}
 */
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
