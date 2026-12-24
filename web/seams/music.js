/* The music screen: one card per list, whatever the service that fills it. */

/** What was on when the service was last read is old news after that. */
const KIT_PLAYING_MS = 15 * 60_000;
const KIT_MUSIC_ROWS = 8;
const KIT_MUSIC_HALOS = {
  recent: 'musique',
  top: 'lecture',
  artists: 'artistes',
  playlists: 'playlists',
};

/** When a track was played: the hour today, else the day. */
function kitPlayedAt(moment) {
  if (rkShortDate(moment, 'rel') === 'aujourd’hui') return rkShortDate(moment, 'heure');
  return rkShortDate(moment, 'rel');
}

/** The cover of a track, or the picture of an artist, when the service gives one. */
function kitCover(image) {
  const url = safeUrl(image);
  if (!url) return null;
  const photo = el('img');
  photo.src = url;
  photo.alt = '';
  photo.loading = 'lazy';
  return photo;
}

function kitMusicRow({ titre, sous, lien, image, moment, en_cours: isLast }) {
  const isOn = isLast && Date.now() - Date.parse(moment) < KIT_PLAYING_MS;
  const note = isOn ? 'En ce moment' : moment ? kitPlayedAt(moment) : '';
  return rkListRow({
    className: 'kit-cover',
    photo: kitCover(image),
    picture: 'musique',
    title: titre,
    subtitle: sous,
    href: safeUrl(lien),
    trailing: note ? el('small', null, note) : null,
  });
}

/** The logo a service imposes next to its data, black by day and white by night; else its name. */
function kitMention({ id, nom, lien, logo }) {
  const mention = el('a', null, logo ? '' : nom);
  mention.href = lien;
  mention.target = '_blank';
  mention.rel = 'noopener noreferrer';
  const drawings = logo ? { 'logo.svg': 'jour', 'logo-dark.svg': 'nuit' } : {};
  for (const [file, moment] of Object.entries(drawings)) {
    const drawing = el('img', `kit-logo ${moment}`);
    drawing.src = `/logos/${id}/${file}`;
    drawing.alt = nom;
    mention.appendChild(drawing);
  }
  return mention;
}

/** Where the lines come from, for the services that ask to be named. */
function kitCredits(mentions) {
  if (!mentions.length) return null;
  const line = el('p', 'note kit-credits', 'Données de');
  line.append(...mentions.map(kitMention));
  return line;
}

BLOCK_RENDERERS.musique = (block) => {
  const list = rkShortList({
    items: block.items,
    build: kitMusicRow,
    limit: KIT_MUSIC_ROWS,
    title: block.titre,
  });
  return rkCard({
    title: block.titre,
    halo: KIT_MUSIC_HALOS[block.liste],
    content: [list, kitCredits(block.mentions)],
  });
};

/** The lists side by side, two by two. */
function kitLayoutMusic(section, _theme, wrappers) {
  const cards = wrappers.filter(Boolean).map((wrapper) => wrapper.querySelector('.rk-cadre'));
  const lists = cards.filter(Boolean);
  if (lists.length < 2) return;
  const page = el('div', 'pc-overview');
  for (let start = 0; start < lists.length; start += 2)
    page.append(cardRow(lists.slice(start, start + 2)));
  section.prepend(page);
  for (const wrapper of wrappers) wrapper?.remove();
}
