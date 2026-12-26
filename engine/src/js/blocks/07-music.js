/*
 * Music blocks: a Spotify Connect remote, playlist and suggestion lists, and the review of tracks
 * to sort. The server (spotify-sorter, musique.py) owns the state and the token; the page only
 * reads GET /music and sends commands to POST /music/command. No in-page player: the Web
 * Playback SDK needs HTTPS, the page is HTTP.
 * Exports: the render* functions listed in 00-registry.js. Depends on: 00-dom-utils.js,
 * 02-components.js, 07c-music-likes.js (the latest likes in the remote), 07d-music-devices.js
 * (where it plays, the Apple TV).
 */

/* Delays of the remote, in milliseconds. */
const MUSIC_REFRESH_MS = 15000; // polling of the player while the page is visible
const MUSIC_TICK_MS = 1000; // progress bar redraw while a track plays
// wait for Spotify to apply a button command before reading again
const MUSIC_AFTER_COMMAND_MS = 600;
// Spotify often still gives the state before the command at the first reading: read once more
const MUSIC_SETTLED_MS = 2500;
/* Rows shown in the card, before the line that opens the whole list. */
const MUSIC_SUGGESTIONS_VISIBLE = 4;
const MUSIC_REVIEW_VISIBLE = 6;
/* A playlist bar is never thinner than this, in percent, so that a small playlist stays visible. */
const MUSIC_MIN_BAR_PERCENT = 2;
const MUSIC_FULL_PERCENT = 100;
const MUSIC_MS_PER_SECOND = 1000;
/* Slices of the ISO texts the server and the browser give: "YYYY-MM-DD", "HH:MM" inside
   "YYYY-MM-DDTHH:MM:SS", "HH:MM" at the start of Date.toTimeString(), and "YYYY". */
const MUSIC_ISO_DATE_LENGTH = 10;
const MUSIC_CLOCK_LENGTH = 5;
const MUSIC_YEAR_LENGTH = 4;

/* Page-wide state shared by the music blocks: the last server answer, the pending request, the
   subscribers that redraw on each answer, the Spotify device chosen by the user, and the opening of
   the Apple TV under way (its promise, what it will play, the line of the remote that follows it). */
const MUSIC_STATE = {
  data: null,
  pending: null,
  subscribers: [],
  device: null,
  chosenAt: 0,
  opening: null,
  openingContent: null,
  say: null,
  activeGenre: null,
};

const MUSIC_NO_ANSWER_TEXT = 'Spotify ne répond pas';
const MUSIC_UNAVAILABLE_TEXT =
  'La musique ne répond pas pour l’instant : nouvel essai au retour sur la page.';

/* Pictogram and colour of each genre: the same wherever the genre is named. */
const MUSIC_GENRE_LOOKS = {
  'Rap FR': { icon: 'casque', tint: 'rk-c-bleu' },
  Rap: { icon: 'enceinte', tint: 'rk-c-violet' },
  'Electro/Dance': { icon: 'rk-eclair', tint: 'rk-c-cyan' },
  'Metal/Rock': { icon: 'rk-flamme', tint: 'rk-c-rouge' },
  'Pop/Variété': { icon: 'sparkles', tint: 'rk-c-rose' },
  'Afro/Dancehall': { icon: 'sun', tint: 'rk-c-orange' },
  Phonk: { icon: 'rk-aura', tint: 'rk-c-pourpre' },
  Autre: { icon: 'manette', tint: 'rk-c-ardoise' },
  'R&B/Soul': { icon: 'rk-coeur', tint: 'rk-c-indigo' },
};
const MUSIC_DEFAULT_LOOK = { icon: 'musique', tint: 'rk-bleu' };

/**
 * @param {string | undefined} genre
 * @returns {{icon: string, tint: string}}
 */
function musicGenreLook(genre) {
  return MUSIC_GENRE_LOOKS[genre] || MUSIC_DEFAULT_LOOK;
}

/* Genres offered when a track is moved by hand. */
const MUSIC_GENRES = [
  'Rap FR',
  'Rap',
  'Electro/Dance',
  'Metal/Rock',
  'Pop/Variété',
  'Afro/Dancehall',
  'R&B/Soul',
  'Phonk',
  'Autre',
];

/**
 * Loads GET /music once and hands the answer to every subscriber. A failed load is not cached, so
 * that the next subscriber retries.
 * @returns {Promise<object | null>} the server state, or null when the server did not answer
 */
function musicLoadState() {
  if (MUSIC_STATE.pending) return MUSIC_STATE.pending;
  MUSIC_STATE.pending = fetch('/music', { cache: 'no-store' })
    .then((response) => (response.ok ? response.json() : null))
    .then((data) => {
      if (!data) throw new Error('GET /music');
      MUSIC_STATE.data = data;
      musicNotify(data);
      return data;
    })
    .catch(() => {
      MUSIC_STATE.pending = null;
      /* no reading yet: the blocks say so instead of staying blank */
      if (!MUSIC_STATE.data) musicNotify(null);
      return null;
    });
  return MUSIC_STATE.pending;
}

/**
 * Hands the server state to every subscribed block; null says the server could not be read.
 * @param {object | null} data
 */
function musicNotify(data) {
  MUSIC_STATE.subscribers.forEach((subscriber) => {
    try {
      subscriber(data);
    } catch {
      // one block failing to draw must not stop the others
    }
  });
}

/**
 * Registers a block to redraw on each server answer; draws at once when the state is already known.
 * @param {(data: object) => void} subscriber
 * @returns {void}
 */
function musicSubscribe(subscriber) {
  MUSIC_STATE.subscribers.push(subscriber);
  if (MUSIC_STATE.data) subscriber(MUSIC_STATE.data);
  else musicLoadState();
  if (MUSIC_STATE.subscribers.length === 1)
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden && !MUSIC_STATE.data) musicLoadState();
    });
}

/**
 * Subscribes a block card: held by its loading shapes until the first answer. When the server does
 * not answer, one block explains and the others step aside, like the car's blocks.
 * @param {HTMLElement} card the block's card
 * @param {(data: object) => void} draw draws the card from the server state
 * @param {{ loading: { key: string, guess: Array<LoadingSection> }, explains?: boolean }} options
 *   `loading` see rkHoldLoading, `explains` whether this block carries the failure line
 * @returns {void}
 */
function musicSubscribeCard(card, draw, { loading, explains = false }) {
  const settle = rkHoldLoading(card, loading);
  musicSubscribe((data) => {
    settle(!!data);
    if (data) {
      hideEnclosingBlock(card, false);
      draw(data);
      return;
    }
    card.textContent = '';
    if (explains) card.appendChild(rkEmptyState(MUSIC_UNAVAILABLE_TEXT));
    else hideEnclosingBlock(card, true);
  });
}

/**
 * Sends a command to the server. Network and parsing errors are returned as { ok: false } instead
 * of thrown, so that the caller always shows a message.
 * @param {string} path sub-path under /music/ (for example "command")
 * @param {object} [body] JSON body
 * @returns {Promise<{ ok: boolean, erreur?: string }>}
 */
function musicPostAction(path, body) {
  return fetch('/music/' + path, {
    method: 'POST',
    headers: { 'X-Dashboard': '1', 'Content-Type': 'application/json' },
    body: JSON.stringify(body || {}),
  })
    .then((response) => response.json().catch(() => ({ ok: false, erreur: 'Réponse illisible' })))
    .catch(() => ({ ok: false, erreur: 'Serveur injoignable' }));
}

/**
 * Reads what is playing, and optionally the devices Spotify can use.
 * @param {boolean} withDevices
 * @returns {Promise<object | null>} null when Spotify did not answer
 */
function musicNowPlaying(withDevices) {
  return fetch('/music/now-playing' + (withDevices ? '?appareils=1' : ''), { cache: 'no-store' })
    .then((response) => (response.ok ? response.json() : null))
    .catch(() => null);
}

/**
 * Cover of a track or playlist, or its pictogram when there is no image.
 * @param {string | null | undefined} url
 * @param {boolean} [small] smaller cover, for lists
 * @returns {HTMLElement}
 */
function musicCoverArt(url, small) {
  const wrapper = el('span', 'mq-pochette' + (small ? ' petite' : ''));
  if (url) {
    const image = el('img');
    image.src = url;
    image.alt = '';
    image.decoding = 'async';
    image.referrerPolicy = 'no-referrer';
    wrapper.appendChild(image);
  } else wrapper.appendChild(createIcon('musique'));
  return wrapper;
}

/**
 * Starts a playlist or a track on the chosen device (the remote's device, otherwise whichever is
 * playing). The player block is refreshed right after, through a document event; not after a
 * refusal, which changed nothing: the refresh would wipe its message.
 * @param {object} body the command fields: { contexte } for a playlist, { uri } for a track
 *   or { uris } for several in a row
 * @param {(answer: object) => void} [onStatus] receives the server answer, to show an error
 * @returns {Promise<object>}
 */
function musicStartPlayback(body, onStatus) {
  const request = musicTargetsAppleTv()
    ? musicPlayOnAppleTv(body)
    : musicPostAction('command', { action: 'lire', ...body, appareil: musicTargetDevice() });
  return request.then((answer) => {
    if (onStatus) onStatus(answer);
    if (answer.ok) document.dispatchEvent(new Event('mq-lecture'));
    return answer;
  });
}

/**
 * Builds the elements of the remote and assembles them: cover, title, transport buttons, device
 * choice and progress bar.
 * @param {HTMLElement} card - the block's card
 * @returns {object} the player: its elements, and `current` (last answer) and `stampedAt` (when
 *   that answer was read)
 */
function musicBuildPlayer(card) {
  const player = {
    card,
    coverWrap: el('div', 'mq-pochette-w'),
    captionEl: el('small', 'mq-legende', 'Dernier titre liké'),
    titleEl: el('b', null, 'Rien en lecture'),
    subtitleEl: el('small', null, ''),
    progressBar: el('div', 'mq-barre'),
    progressFill: el('i'),
    elapsedEl: el('small', 'mq-temps'),
    durationEl: el('small', 'mq-temps'),
    deviceButton: rkButton(''),
    devices: [],
    statusEl: el('small', 'mq-etat'),
    previousButton: el('button', 'mq-key'),
    playButton: el('button', 'mq-key grand'),
    nextButton: el('button', 'mq-key'),
    likesEl: musicBuildLikes(),
    likes: [],
    likesKey: '',
    current: null,
    coverUrl: null,
    ended: false,
    stampedAt: 0,
  };
  const scene = el('div', 'mq-scene');
  const controls = el('div', 'mq-cmd');
  [
    { button: player.previousButton, icon: 'precedent', label: 'Précédent' },
    { button: player.playButton, icon: 'lecture', label: 'Lecture' },
    { button: player.nextButton, icon: 'suivant', label: 'Suivant' },
  ].forEach(({ button, icon, label }) => {
    button.type = 'button';
    button.title = label;
    button.setAttribute('aria-label', label);
    button.appendChild(createIcon(icon));
  });
  player.progressBar.appendChild(player.progressFill);
  controls.appendChild(player.previousButton);
  controls.appendChild(player.playButton);
  controls.appendChild(player.nextButton);
  const titleRow = el('div', 'mq-titre');
  titleRow.appendChild(player.captionEl);
  titleRow.appendChild(player.titleEl);
  titleRow.appendChild(player.subtitleEl);
  const controlRow = el('div', 'mq-rang');
  controlRow.appendChild(controls);
  player.deviceButton.classList.add('mq-appareil');
  controlRow.appendChild(player.deviceButton);
  const progressRow = el('div', 'mq-prog');
  progressRow.appendChild(player.elapsedEl);
  progressRow.appendChild(player.progressBar);
  progressRow.appendChild(player.durationEl);
  controlRow.appendChild(player.statusEl);
  scene.appendChild(player.coverWrap);
  scene.appendChild(titleRow);
  scene.appendChild(progressRow);
  scene.appendChild(controlRow);
  card.appendChild(scene);
  card.appendChild(player.likesEl);
  return player;
}

/**
 * The CSS value that draws a cover as a background: a quoted url(), or none without a cover.
 * @param {string | null | undefined} url - the cover address
 * @returns {string}
 */
function musicBackdropValue(url) {
  return url ? 'url(' + JSON.stringify(String(url)) + ')' : 'none';
}

/**
 * Lays the cover, blurred, over the whole frame of the remote: the frame carries it in
 * `--mq-pochette`, drawn by its ::before. Looked up at every paint: the first paint comes before
 * the card is put in its frame.
 * @param {HTMLElement} card - the remote card, inside its frame once on the page
 * @param {string | null | undefined} url - the cover address
 * @returns {void}
 */
function musicPaintBackdrop(card, url) {
  const frame = card.closest('.rk-cadre');
  const value = musicBackdropValue(url);
  if (!frame || frame.style.getPropertyValue('--mq-pochette') === value) return;
  frame.classList.toggle('mq-fond', !!url);
  frame.style.setProperty('--mq-pochette', value);
}

/**
 * Paints the remote: what plays, else the newest liked track, ready to play. The position is
 * extrapolated from the last answer while a track plays, so the bar moves between two reads.
 * @param {object} player - see musicBuildPlayer
 * @returns {void}
 */
function musicPaintPlayer(player) {
  const state = player.current || {};
  const position = state.joue
    ? Math.min(state.duree, state.progres + (Date.now() - player.stampedAt))
    : state.progres || 0;
  const shown = musicShownTrack(state, player.likes) || {};
  const image = shown.image || null;
  if (image !== player.coverUrl || !player.coverWrap.firstChild) {
    player.coverUrl = image;
    player.coverWrap.textContent = '';
    player.coverWrap.appendChild(musicCoverArt(image));
  }
  musicPaintBackdrop(player.card, image);
  player.captionEl.hidden = !!state.actif || !shown.titre;
  player.titleEl.textContent = shown.titre || 'Rien en lecture';
  player.subtitleEl.textContent = shown.titre
    ? shown.artistes
    : 'Choisis un appareil, puis une playlist';
  musicPaintLikes(player, shown.uri);
  player.playButton.textContent = '';
  player.playButton.appendChild(createIcon(state.joue ? 'pause' : 'lecture'));
  player.playButton.title = state.joue ? 'Pause' : 'Lecture';
  player.progressFill.style.width =
    (state.duree
      ? Math.min(MUSIC_FULL_PERCENT, (position / state.duree) * MUSIC_FULL_PERCENT)
      : 0) + '%';
  player.elapsedEl.textContent = shown.duree ? rkMmss(position / MUSIC_MS_PER_SECOND) : '';
  player.durationEl.textContent = shown.duree ? rkMmss(shown.duree / MUSIC_MS_PER_SECOND) : '';
  player.progressBar.classList.toggle('actif', !!state.actif);
  player.previousButton.disabled = !state.actif;
  player.nextButton.disabled = !state.actif;
  musicPaintDevice(player);
}

/**
 * Applies an answer of GET /music/now-playing to the remote.
 * @param {object} player - see musicBuildPlayer
 * @param {object|null} state - the answer, null when Spotify did not answer
 * @param {boolean} withDevices - whether the answer carries the list of devices
 * @returns {void}
 */
function musicApplyPlayerState(player, state, withDevices) {
  if (!state) {
    player.statusEl.textContent = player.likes.length ? '' : MUSIC_NO_ANSWER_TEXT;
    return;
  }
  if (player.statusEl.textContent === MUSIC_NO_ANSWER_TEXT) player.statusEl.textContent = '';
  player.current = state;
  player.stampedAt = Date.now();
  player.ended = false;
  if (withDevices && state.appareils) player.devices = state.appareils;
  musicFollowDevice(player);
  musicPaintPlayer(player);
}

/**
 * Reads what is playing and repaints the remote.
 * @param {object} player - see musicBuildPlayer
 * @param {boolean} withDevices
 * @param {(ok: boolean) => void} [onLoaded] - called once the request completes
 * @returns {void}
 */
function musicRefreshPlayer(player, withDevices, onLoaded) {
  musicNowPlaying(withDevices).then((state) => {
    musicApplyPlayerState(player, state, withDevices);
    if (onLoaded) onLoaded(!!state);
  });
}

/**
 * Reads the remote again after a command, twice: Spotify applies it late.
 * @param {object} player - see musicBuildPlayer
 * @param {boolean} [withDevices]
 * @returns {void}
 */
function musicReadAfterCommand(player, withDevices) {
  [MUSIC_AFTER_COMMAND_MS, MUSIC_SETTLED_MS].forEach((delay) => {
    setTimeout(() => {
      musicRefreshPlayer(player, !!withDevices);
    }, delay);
  });
}

/**
 * Shows pause or play at once, before Spotify confirms: the button answers the finger.
 * @param {object} player - see musicBuildPlayer
 * @param {string} action
 * @returns {void}
 */
function musicAnticipate(player, action) {
  const { current } = player;
  if (!current || (action !== 'pause' && action !== 'reprendre')) return;
  if (current.joue)
    current.progres = Math.min(current.duree, current.progres + (Date.now() - player.stampedAt));
  current.joue = action === 'reprendre';
  player.stampedAt = Date.now();
  musicPaintPlayer(player);
}

/**
 * Builds the click handler of a transport button: sends the action, then reads again.
 * @param {object} player - see musicBuildPlayer
 * @param {string} action - `precedent`, `suivant`, `pause` or `reprendre`
 * @returns {() => void}
 */
function musicPlayerCommand(player, action) {
  return () => {
    player.statusEl.textContent = '';
    if (action === 'reprendre' && musicTargetsAppleTv()) {
      musicStartPlayback({});
      return;
    }
    musicAnticipate(player, action);
    musicPostAction('command', { action, appareil: musicTargetDevice() }).then((answer) => {
      if (!answer.ok) player.statusEl.textContent = answer.erreur || 'Refusé';
      musicReadAfterCommand(player);
    });
  };
}

/**
 * Jumps to the position clicked on the progress bar.
 * @param {object} player - see musicBuildPlayer
 * @param {MouseEvent} event
 * @returns {void}
 */
function musicSeek(player, event) {
  const { current, progressBar } = player;
  if (!current || !current.actif || !current.duree) return;
  const rect = progressBar.getBoundingClientRect();
  const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
  const ms = Math.round(ratio * current.duree);
  current.progres = ms;
  player.stampedAt = Date.now();
  musicPaintPlayer(player);
  musicPostAction('command', {
    action: 'position',
    ms: ms,
    appareil: musicTargetDevice(),
  });
}

/**
 * Starts the polling and the progress ticks; both stop by themselves once the block has left the
 * page.
 * @param {object} player - see musicBuildPlayer
 * @returns {void}
 */
function musicStartPlayerTimers(player) {
  const refreshTimer = setInterval(() => {
    if (!player.card.isConnected) {
      clearInterval(refreshTimer);
      return;
    }
    if (document.hidden) return;
    musicRefreshPlayer(player, false);
  }, MUSIC_REFRESH_MS);
  const tickTimer = setInterval(() => {
    if (!player.card.isConnected) {
      clearInterval(tickTimer);
      return;
    }
    const { current } = player;
    if (!current || !current.joue) return;
    musicPaintPlayer(player);
    /* the track is over: read the next one now rather than at the next poll */
    if (!player.ended && current.progres + Date.now() - player.stampedAt >= current.duree) {
      player.ended = true;
      musicReadAfterCommand(player);
    }
  }, MUSIC_TICK_MS);
  const onVisible = () => {
    if (!player.card.isConnected) document.removeEventListener('visibilitychange', onVisible);
    else if (!document.hidden) musicRefreshPlayer(player, true);
  };
  document.addEventListener('visibilitychange', onVisible);
}

/**
 * Makes the elements of a remote answer: its buttons, its bar, its readings.
 * @param {HTMLElement} card
 * @returns {object} the player, see musicBuildPlayer
 */
function musicStartPlayer(card) {
  const player = musicBuildPlayer(card);
  MUSIC_STATE.device = musicStoredDevice();
  MUSIC_STATE.say = (text) => {
    player.statusEl.textContent = text;
    card.classList.toggle('mq-attente', !!MUSIC_STATE.opening);
  };
  player.progressBar.title = 'Aller à…';
  player.progressBar.onclick = (event) => {
    musicSeek(player, event);
  };
  player.previousButton.onclick = musicPlayerCommand(player, 'precedent');
  player.nextButton.onclick = musicPlayerCommand(player, 'suivant');
  player.playButton.onclick = () => {
    const action = musicPlayAction(player.current || {}, player.likes);
    if (action === 'like') musicPlayLikesFrom(player, player.likes[0].uri);
    else musicPlayerCommand(player, action)();
  };
  player.deviceButton.onclick = () => {
    musicOpenDevices(player);
  };
  const onPlayback = () => {
    if (card.isConnected) musicReadAfterCommand(player, true);
    else document.removeEventListener('mq-lecture', onPlayback);
  };
  document.addEventListener('mq-lecture', onPlayback);
  const settle = rkHoldLoading(card, { key: 'mq-lecteur', guess: [{ rows: 6 }] });
  musicPaintPlayer(player);
  musicStartPlayerTimers(player);
  /* the track and the covers arrive apart: both are shown at once, when the last one is there */
  Promise.all([
    new Promise((resolve) => musicRefreshPlayer(player, true, resolve)),
    new Promise((resolve) => musicWatchLikes(player, resolve)),
  ]).then((reads) => settle(reads.every(Boolean)));
  return player;
}

/**
 * The Spotify remote: cover, title, transport buttons, device choice and progress bar.
 * @param {object} block - the block from the page data (unused: the state comes from GET
 *   /music/now-playing)
 * @returns {HTMLElement}
 */
function renderMusicPlayerBlock(block) {
  const card = el('div', 'carte mq-lecteur');
  if (SYNC_ENABLED) musicStartPlayer(card);
  else hideEnclosingBlock(card, true);
  return card;
}

/**
 * Builds the four counters of the stats block.
 * @param {object} data - GET /music
 * @returns {Array<object>} KPI items for rkKpiBanner (wire keys `libelle`, `valeur`, `note`...)
 */
function musicBuildStatsKpis(data) {
  const sortedPercent = data.likes
    ? Math.round((data.likes_rangés / data.likes) * MUSIC_FULL_PERCENT)
    : 0;
  /* time only in large print: the full date wrapped across three lines at 390 px */
  const timeLabel = data.passage ? rkShortDate(data.passage, 'heure') : 'pas encore';
  const dayLabel = data.passage
    ? String(data.passage).slice(0, MUSIC_ISO_DATE_LENGTH) ===
      new Date().toISOString().slice(0, MUSIC_ISO_DATE_LENGTH)
      ? 'aujourd’hui'
      : rkShortDate(String(data.passage).slice(0, MUSIC_ISO_DATE_LENGTH), '')
    : '';
  return [
    {
      libelle: 'Titres likés',
      valeur: String(data.likes || 0),
      note: data.likes_rangés + ' rangés par genre',
      ico: 'aimer',
      teinte: 'rk-c-rose',
      sans_visuel: true,
    },
    {
      libelle: 'Rangés',
      valeur: sortedPercent + ' %',
      note: 'dans leur playlist de genre',
      ico: 'checks',
      teinte: 'rk-c-vert',
      sans_visuel: true,
    },
    {
      libelle: 'Dernier tri',
      valeur: timeLabel,
      note: data.pause_jusqu_a
        ? 'Spotify en pause jusqu’au ' +
          rkShortDate(
            new Date(data.pause_jusqu_a * MUSIC_MS_PER_SECOND)
              .toISOString()
              .slice(0, MUSIC_ISO_DATE_LENGTH),
            ''
          ) +
          ' ' +
          new Date(data.pause_jusqu_a * MUSIC_MS_PER_SECOND)
            .toTimeString()
            .slice(0, MUSIC_CLOCK_LENGTH)
        : (dayLabel ? dayLabel + ', ' : '') + 'toutes les heures',
      ico: 'rk-horloge',
      teinte: 'rk-c-cyan',
      sans_visuel: true,
    },
    {
      libelle: 'À vérifier',
      valeur: String(data.en_attente || 0),
      note: data.en_attente ? 'genre à trancher, plus bas' : 'rien à trancher',
      ico: 'rk-cible',
      teinte: 'rk-c-ambre',
      sans_visuel: true,
    },
  ];
}

/**
 * The four counters: liked tracks, share sorted, last sort, tracks to review.
 * @param {object} block - the block from the page data (unused: the state comes from GET /music)
 * @returns {HTMLElement}
 */
function renderMusicStatsBlock(block) {
  const container = el('div', 'mq-chiffres');
  if (!SYNC_ENABLED) {
    hideEnclosingBlock(container, true);
    return container;
  }
  musicSubscribeCard(
    container,
    (data) => {
      container.textContent = '';
      container.appendChild(rkKpiBanner(musicBuildStatsKpis(data), 'musique'));
    },
    { loading: { key: 'mq-chiffres', guess: [{ tiles: 4 }] }, explains: true }
  );
  return container;
}

/**
 * Formats a track count with French thousands separators.
 * @param {number | null | undefined} count
 * @returns {string}
 */
function formatTrackCount(count) {
  return formatNumber(Number(count || 0));
}

/**
 * One button = one playlist to play: its pictogram and level inside, details in the tooltip.
 * @param {HTMLElement} status - the line that receives a refusal
 * @param {{ label: string, icon: string, target: object, title: string, blue?: boolean }} options -
 *   the button's label and pictogram, the playlist it plays, its tooltip and whether it is the blue primary button
 * @returns {HTMLElement}
 */
function musicBuildPlayButton(status, options) {
  const { label, icon, target, title, blue } = options;
  const button = rkButton(label, {
    primary: blue,
    icon,
    onClick: () => {
      musicStartPlayback({ contexte: 'spotify:playlist:' + target.id }, (answer) => {
        status.textContent = answer.ok ? '' : answer.erreur || 'Refusé';
      });
    },
  });
  button.title = title;
  button.setAttribute('aria-label', title);
  button.classList.add('mq-jouer', 'mq-compact');
  return button;
}

/**
 * Builds the Tout / Best / Fresh buttons of a genre playlist.
 * @param {object} playlist - a genre playlist from GET /music
 * @param {HTMLElement} status - the line that receives a refusal
 * @returns {HTMLElement[]}
 */
function musicBuildPlaylistButtons(playlist, status) {
  const buttons = [
    musicBuildPlayButton(status, {
      label: 'Tout',
      icon: 'lecture',
      target: playlist,
      title:
        'Lire toute la playlist ' +
        playlist.nom +
        ' (' +
        formatTrackCount(playlist.total) +
        ' titres)',
      blue: true,
    }),
  ];
  if (playlist.best)
    buttons.push(
      musicBuildPlayButton(status, {
        label: 'Best',
        icon: 'rk-etoile',
        target: playlist.best,
        title:
          'Lire ' +
          playlist.best.nom +
          ' : les ' +
          formatTrackCount(playlist.best.total) +
          ' titres du genre que tu écoutes le plus',
      })
    );
  if (playlist.fresh)
    buttons.push(
      musicBuildPlayButton(status, {
        label: 'Fresh',
        icon: 'sparkles',
        target: playlist.fresh,
        title:
          'Lire ' +
          playlist.fresh.nom +
          ' : ' +
          formatTrackCount(playlist.fresh.total) +
          ' titres sortis depuis moins de 24 mois',
      })
    );
  return buttons;
}

/**
 * Builds the row of a genre playlist: cover, counts, the play buttons and its share bar.
 * @param {object} playlist - a genre playlist from GET /music
 * @param {number} maxTotal - size of the biggest playlist, the bar scale
 * @param {number} likes - number of liked tracks
 * @returns {HTMLElement}
 */
function musicBuildPlaylistRow(playlist, maxTotal, likes) {
  const status = el('small', 'mq-statut');
  const buttons = musicBuildPlaylistButtons(playlist, status);
  const subtitle =
    formatTrackCount(playlist.total) +
    (playlist.best || playlist.fresh ? '' : ' titres') +
    (playlist.best ? ' · Best ' + formatTrackCount(playlist.best.total) : '') +
    (playlist.fresh ? ' · Fresh ' + formatTrackCount(playlist.fresh.total) : '');
  const row = rkListRow({
    picture: playlist.image
      ? musicCoverArt(playlist.image, true)
      : musicGenreLook(playlist.nom).icon,
    title: playlist.nom,
    subtitle,
    trailing: buttons,
    subject: true,
    tint: musicGenreLook(playlist.nom).tint,
  });
  const share = el('div', 'mq-part');
  const shareFill = el('i');
  shareFill.style.width =
    Math.max(MUSIC_MIN_BAR_PERCENT, Math.round((playlist.total / maxTotal) * MUSIC_FULL_PERCENT)) +
    '%';
  share.appendChild(shareFill);
  share.title =
    Math.round((playlist.total / (likes || 1)) * MUSIC_FULL_PERCENT) + ' % de tes titres likés';
  row.querySelector('.rk-li-tx').appendChild(share);
  return row;
}

/**
 * Draws the playlists list and its help.
 * @param {HTMLElement} card
 * @param {object} data - GET /music
 * @returns {void}
 */
function musicDrawPlaylists(card, data) {
  card.textContent = '';
  const list = el('ul', 'rk-liste');
  const maxTotal = Math.max.apply(
    null,
    (data.playlists || []).map((playlist) => playlist.total).concat([1])
  );
  hideEnclosingBlock(card, !(data.playlists || []).length);
  (data.playlists || []).forEach((playlist) => {
    list.appendChild(musicBuildPlaylistRow(playlist, maxTotal, data.likes));
  });
  card.appendChild(list);
}
/**
 * The genre playlists, each with its Tout / Best / Fresh buttons and a bar showing its share of
 * the liked tracks.
 * @param {object} block - the block from the page data (unused: the state comes from GET /music)
 * @returns {HTMLElement}
 */
function renderMusicPlaylistsBlock(block) {
  const card = el('div', 'carte mq-playlists');
  if (!SYNC_ENABLED) {
    hideEnclosingBlock(card, true);
    return card;
  }
  musicSubscribeCard(card, (data) => musicDrawPlaylists(card, data), {
    loading: { key: 'mq-playlists', guess: [{ rows: 4 }] },
  });
  return card;
}

/**
 * The « Écouter » button of a track in a list.
 * @param {string} uri
 * @param {HTMLElement} status - the line that receives a refusal
 * @returns {HTMLElement}
 */
function musicListenButton(uri, status) {
  const button = rkRowAction('Écouter', {
    icon: 'lecture',
    onClick: () => {
      musicStartPlayback({ uri }, (answer) => {
        status.textContent = answer.ok ? '' : answer.erreur || 'Refusé';
      });
    },
  });
  button.classList.add('mq-ecouter');
  return button;
}

/**
 * Builds the click handler of a suggestion action: it sends the request, then runs `onDone` on
 * success or shows the refusal.
 * @param {HTMLElement} status - the line that receives a refusal
 * @param {() => Promise<{ ok: boolean, erreur?: string }>} request
 * @param {() => void} [onDone]
 * @returns {() => void}
 */
function musicSuggestionAction(status, request, onDone) {
  return () => {
    request().then((answer) => {
      if (answer.ok) {
        if (onDone) onDone();
      } else status.textContent = answer.erreur || 'Refusé';
    });
  };
}

/**
 * One suggested track: cover, title, artist, the playlist it is close to, and the actions (listen,
 * like, dismiss, add to the genre playlist). Once added, liked or dismissed, `onRemove` takes it
 * out of the list.
 * @param {object} suggestion - a suggestion from GET /music
 * @param {string} playlistName - the genre playlist the suggestion belongs to
 * @param {() => void} onRemove
 * @returns {HTMLElement}
 */
function musicSuggestionRow(suggestion, playlistName, onRemove) {
  const status = el('small', 'mq-statut');
  const likeButton = rkRowAction('Liker', {
    icon: 'aimer',
    onClick: musicSuggestionAction(
      status,
      () => musicPostAction('like', { id: suggestion.id }),
      () => {
        likeButton.disabled = true;
        likeButton.classList.add('fait');
      }
    ),
  });
  const addButton = rkButton('Ajouter', {
    ariaLabel: 'Ajouter à ' + playlistName,
    onClick: musicSuggestionAction(
      status,
      () => musicPostAction('add', { playlist: playlistName, uri: suggestion.uri }),
      onRemove
    ),
  });
  addButton.classList.add('mq-ajout');
  return rkListRow({
    picture: musicCoverArt(suggestion.image, true),
    title: suggestion.title,
    subtitle:
      suggestion.artist +
      ' · proche de ' +
      suggestion.via +
      (suggestion.released ? ' · ' + String(suggestion.released).slice(0, MUSIC_YEAR_LENGTH) : ''),
    trailing: [
      status,
      musicListenButton(suggestion.uri, status),
      likeButton,
      rkRowAction('Écarter', {
        icon: 'ecarter',
        onClick: musicSuggestionAction(
          status,
          () => musicPostAction('dismiss', { playlist: playlistName, uri: suggestion.uri }),
          onRemove
        ),
      }),
      addButton,
    ],
  });
}

/**
 * Lists the levels a genre playlist offers: the genre itself, then Best and Fresh when they exist.
 * @param {object} playlist - a genre playlist from GET /music, with its suggestions
 * @returns {Array<{ key: string, label: string, name: string, tracks: object[] }>}
 */
function musicBuildLevels(playlist) {
  return [
    { key: 'genre', label: 'Genre', name: playlist.nom, tracks: playlist.suggestions || [] },
    {
      key: 'best',
      label: 'Best',
      name: playlist.best && playlist.best.nom,
      tracks: (playlist.best && playlist.best.suggestions) || [],
    },
    {
      key: 'fresh',
      label: 'Fresh',
      name: playlist.fresh && playlist.fresh.nom,
      tracks: (playlist.fresh && playlist.fresh.suggestions) || [],
    },
  ]
    .filter((level) => level.name)
    .map((level) => ({ ...level, tracks: level.tracks.slice() }));
}

/**
 * Redraws a suggestion section for its current level: count, switch and rows.
 * @param {{ levels: object[], view: { levelKey: string },
 *   switcher: HTMLElement|null, body: HTMLElement, countEl: HTMLElement }} section - the section's
 *   state and elements
 * @returns {void}
 */
function musicDrawSection(section) {
  const { levels, view, switcher, body, countEl } = section;
  const currentLevel = levels.filter((level) => level.key === view.levelKey)[0];
  body.textContent = '';
  countEl.textContent = currentLevel.tracks.length ? currentLevel.tracks.length + ' à écouter' : '';
  if (switcher)
    levels.forEach((level, index) => {
      switcher.children[index].textContent = musicLevelLabel(level);
    });
  if (!currentLevel.tracks.length) {
    body.appendChild(
      el(
        'p',
        'note',
        'Pas encore de suggestion pour ' + currentLevel.name + ' : la recherche passe chaque jour.'
      )
    );
    return;
  }
  const build = (suggestion) => {
    const row = musicSuggestionRow(suggestion, currentLevel.name, () => {
      currentLevel.tracks = currentLevel.tracks.filter((other) => other.uri !== suggestion.uri);
      musicDrawSection(section);
      row.remove(); // the one of the sheet, which is not drawn again
    });
    return row;
  };
  body.appendChild(
    rkShortList({
      items: currentLevel.tracks,
      build,
      limit: MUSIC_SUGGESTIONS_VISIBLE,
      title: 'À découvrir',
      subtitle: currentLevel.name,
      areaClass: 'mq-sugg',
    })
  );
}

/**
 * A level and how many tracks it still has.
 * @param {{ label: string, tracks: object[] }} level
 * @returns {string}
 */
function musicLevelLabel({ label, tracks }) {
  return label + (tracks.length ? ' ' + tracks.length : '');
}

/**
 * Builds the Genre / Best / Fresh switch of a suggestion section.
 * @param {object} section - see musicDrawSection
 * @param {string} playlistName
 * @returns {HTMLElement}
 */
function musicBuildLevelSwitch(section, playlistName) {
  const { levels, view } = section;
  return rkMiniSegments(
    levels.map((level) => ({ value: level.key, label: musicLevelLabel(level) })),
    view.levelKey,
    (levelKey) => {
      view.levelKey = levelKey;
      musicDrawSection(section);
    },
    { label: 'Niveau de ' + playlistName }
  );
}

/**
 * One section of « À découvrir » per genre playlist. Genre, Best and Fresh are switched with a
 * segmented control when those playlists exist.
 * @param {object} playlist - a genre playlist from GET /music, with its suggestions
 * @returns {HTMLElement}
 */
function musicRenderSection(playlist) {
  const levels = musicBuildLevels(playlist);
  const view = {
    levelKey: (levels.filter((level) => level.tracks.length)[0] || levels[0]).key,
  };
  const root = el('div', 'mq-sec');
  const head = el('div', 'mq-sec-t');
  const iconEl = el('i');
  const nameEl = el('b', null, playlist.nom);
  const section = { levels, view, switcher: null, body: el('div'), countEl: el('small') };
  iconEl.style.setProperty('--rk-sujet', 'var(--' + musicGenreLook(playlist.nom).tint + ')');
  iconEl.appendChild(createIcon(musicGenreLook(playlist.nom).icon));
  head.appendChild(iconEl);
  head.appendChild(nameEl);
  head.appendChild(section.countEl);
  if (levels.length > 1) {
    section.switcher = musicBuildLevelSwitch(section, playlist.nom);
    head.appendChild(section.switcher);
  }
  root.appendChild(head);
  root.appendChild(section.body);
  musicDrawSection(section);
  return root;
}

/**
 * Renders the genre switcher and the single selected playlist section inside « À découvrir ».
 * @param {HTMLElement} card - the suggestions card
 * @param {object[]} playlists - genre playlists from GET /music
 * @returns {void}
 */
function musicDrawSuggestions(card, playlists) {
  card.textContent = '';
  hideEnclosingBlock(card, !playlists.length);
  if (!playlists.length) return;
  const active =
    playlists.find((playlist) => playlist.nom === MUSIC_STATE.activeGenre) || playlists[0];
  MUSIC_STATE.activeGenre = active.nom;
  const genreBar = el('div', 'mq-genres');
  const items = playlists.map((playlist) => {
    const count = (playlist.suggestions || []).length;
    return { value: playlist.nom, label: playlist.nom + (count ? ' · ' + count : '') };
  });
  genreBar.appendChild(
    rkMiniSegments(
      items,
      active.nom,
      (value) => {
        MUSIC_STATE.activeGenre = value;
        musicDrawSuggestions(card, playlists);
      },
      { label: 'Genre musical' }
    )
  );
  card.appendChild(genreBar);
  card.appendChild(musicRenderSection(active));
}

/**
 * The « À découvrir » block: a genre switcher showing one genre playlist at a time.
 * @param {object} block - the block from the page data (unused: the state comes from GET /music)
 * @returns {HTMLElement}
 */
function renderMusicSuggestionsBlock(block) {
  const card = el('div', 'carte mq-sugg');
  if (!SYNC_ENABLED) {
    hideEnclosingBlock(card, true);
    return card;
  }
  musicSubscribeCard(
    card,
    (data) => {
      musicDrawSuggestions(card, data.playlists || []);
    },
    { loading: { key: 'mq-sugg', guess: [{ rows: 6 }] } }
  );
  return card;
}

/**
 * The genre a single tick settles: the proposed one when it only waits for a confirmation or when
 * the track has no genre yet, else the one it already has.
 * @param {object} item - a track of `a_verifier`
 * @param {string[]} choices - the genres offered on the row
 * @returns {string}
 */
function musicMainGenre(item, choices) {
  const wanted = item.kind === 'confirmer' || !item.in ? item.looks_like : item.in;
  return choices.indexOf(wanted) < 0 ? choices[0] : wanted;
}

/**
 * One choice of genre for a track to review. On a phone only the main one stays on the row, as a
 * tick; the others are in the « Autre genre » list.
 * @param {object} item - a track of `a_verifier`
 * @param {string} genre
 * @param {boolean} isMain - whether it is the choice kept on a phone
 * @param {() => void} onClick
 * @returns {HTMLElement}
 */
function musicGenreButton(item, genre, isMain, onClick) {
  const name = genre === item.in ? 'Garder en ' + genre : genre;
  const button = rkButton(name, {
    primary: item.kind === 'confirmer' && genre === item.looks_like,
    icon: isMain ? 'nt-coche' : undefined,
    ariaLabel: genre === item.in ? name : 'Ranger en ' + genre,
    onClick,
  });
  button.title = button.getAttribute('aria-label');
  button.classList.add(isMain ? 'mq-compact' : 'mq-large');
  return button;
}

/**
 * Builds the row of a track to review: its cover, the choices of genre and an « Autre genre… »
 * list. One click settles the genre on Spotify at once.
 * @param {{ items: object[], card: HTMLElement }} review - the block's state
 * @param {object} item - a track of `a_verifier`
 * @returns {HTMLElement}
 */
function musicBuildReviewRow(review, item) {
  const statusEl = el('small', 'mq-statut');
  function pickGenre(genre) {
    return () => {
      musicPostAction('genre', { id: item.id, uri: item.uri, genre: genre }).then((answer) => {
        if (!answer.ok) {
          statusEl.textContent = answer.erreur || 'Refusé';
          return;
        }
        review.items = review.items.filter((other) => other.uri !== item.uri);
        musicRenderReview(review);
        row.remove(); // the one of the sheet, which is not drawn again
      });
    };
  }
  const listenButton = musicListenButton(item.uri, statusEl);
  const choices = (
    item.choices && item.choices.length ? item.choices : [item.in, item.looks_like]
  ).filter((genre, index, all) => genre && all.indexOf(genre) === index);
  const main = musicMainGenre(item, choices);
  const actions = [statusEl, listenButton].concat(
    choices.map((genre) => musicGenreButton(item, genre, genre === main, pickGenre(genre)))
  );
  const otherSelect = el('select', 'rk-btn mq-autre');
  otherSelect.title = 'Autre genre';
  otherSelect.setAttribute('aria-label', 'Autre genre');
  const placeholder = el('option', null, 'Autre genre…');
  placeholder.value = '';
  otherSelect.appendChild(placeholder);
  MUSIC_GENRES.filter((genre) => genre !== main).forEach((genre) => {
    const option = el('option', null, genre);
    option.value = genre;
    otherSelect.appendChild(option);
  });
  otherSelect.onchange = () => {
    if (otherSelect.value) pickGenre(otherSelect.value)();
  };
  actions.push(otherSelect);
  const subtitle =
    item.artist +
    ' · ' +
    (item.in ? 'rangé en ' + item.in : 'pas encore rangé') +
    (item.looks_like && item.looks_like !== item.in ? ', ou ' + item.looks_like + ' ?' : '') +
    (item.why ? ' · ' + item.why : '');
  const row = rkListRow({
    picture: musicGenreLook(item.in).icon,
    title: item.title,
    subtitle,
    trailing: actions,
    subject: true,
    tint: musicGenreLook(item.in).tint,
  });
  return row;
}

/**
 * Redraws the review block: the tracks left to settle, six at first.
 * @param {{ items: object[], card: HTMLElement }} review - the block's state
 * @returns {void}
 */
function musicRenderReview(review) {
  const { card, items } = review;
  card.textContent = '';
  hideEnclosingBlock(card, !items.length);
  if (!items.length) return;
  card.appendChild(
    rkShortList({
      items,
      build: (item) => musicBuildReviewRow(review, item),
      limit: MUSIC_REVIEW_VISIBLE,
      title: 'À vérifier',
      areaClass: 'mq-verif',
    })
  );
}

/**
 * The « À vérifier » block: tracks where the model's two passes disagreed, or tracks the user
 * placed that the model would classify elsewhere. One click settles the genre, moves the track on
 * Spotify at once, and keeps the choice as an example for the model.
 * @param {object} block - the block from the page data (unused: the state comes from GET /music)
 * @returns {HTMLElement}
 */
function renderMusicReviewBlock(block) {
  const card = el('div', 'carte mq-verif');
  if (!SYNC_ENABLED) {
    hideEnclosingBlock(card, true);
    return card;
  }
  const review = { card, items: [] };
  musicSubscribeCard(
    card,
    (data) => {
      review.items = (data.a_verifier || []).slice();
      musicRenderReview(review);
    },
    { loading: { key: 'mq-verif', guess: [{ rows: 6 }] } }
  );
  return card;
}
