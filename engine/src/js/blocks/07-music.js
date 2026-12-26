const MUSIC_REFRESH_MS = 15000;
const MUSIC_TICK_MS = 1000;
const MUSIC_AFTER_COMMAND_MS = 600;
const MUSIC_SETTLED_MS = 2500;
const MUSIC_SUGGESTIONS_VISIBLE = 4;
const MUSIC_REVIEW_VISIBLE = 6;
const MUSIC_MIN_BAR_PERCENT = 2;
const MUSIC_FULL_PERCENT = 100;
const MUSIC_MS_PER_SECOND = 1000;
const MUSIC_ISO_DATE_LENGTH = 10;
const MUSIC_CLOCK_LENGTH = 5;
const MUSIC_YEAR_LENGTH = 4;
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
function musicGenreLook(genre) {
  return MUSIC_GENRE_LOOKS[genre] || MUSIC_DEFAULT_LOOK;
}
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
      if (!MUSIC_STATE.data) musicNotify(null);
      return null;
    });
  return MUSIC_STATE.pending;
}
function musicNotify(data) {
  MUSIC_STATE.subscribers.forEach((subscriber) => {
    try {
      subscriber(data);
    } catch {
    }
  });
}
function musicSubscribe(subscriber) {
  MUSIC_STATE.subscribers.push(subscriber);
  if (MUSIC_STATE.data) subscriber(MUSIC_STATE.data);
  else musicLoadState();
  if (MUSIC_STATE.subscribers.length === 1)
    document.addEventListener('visibilitychange', () => {
      if (!document.hidden && !MUSIC_STATE.data) musicLoadState();
    });
}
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
function musicPostAction(path, body) {
  return fetch('/music/' + path, {
    method: 'POST',
    headers: { 'X-Dashboard': '1', 'Content-Type': 'application/json' },
    body: JSON.stringify(body || {}),
  })
    .then((response) => response.json().catch(() => ({ ok: false, erreur: 'Réponse illisible' })))
    .catch(() => ({ ok: false, erreur: 'Serveur injoignable' }));
}
function musicNowPlaying(withDevices) {
  return fetch('/music/now-playing' + (withDevices ? '?appareils=1' : ''), { cache: 'no-store' })
    .then((response) => (response.ok ? response.json() : null))
    .catch(() => null);
}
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
function musicBackdropValue(url) {
  return url ? 'url(' + JSON.stringify(String(url)) + ')' : 'none';
}
function musicPaintBackdrop(card, url) {
  const frame = card.closest('.rk-cadre');
  const value = musicBackdropValue(url);
  if (!frame || frame.style.getPropertyValue('--mq-pochette') === value) return;
  frame.classList.toggle('mq-fond', !!url);
  frame.style.setProperty('--mq-pochette', value);
}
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
function musicRefreshPlayer(player, withDevices, onLoaded) {
  musicNowPlaying(withDevices).then((state) => {
    musicApplyPlayerState(player, state, withDevices);
    if (onLoaded) onLoaded(!!state);
  });
}
function musicReadAfterCommand(player, withDevices) {
  [MUSIC_AFTER_COMMAND_MS, MUSIC_SETTLED_MS].forEach((delay) => {
    setTimeout(() => {
      musicRefreshPlayer(player, !!withDevices);
    }, delay);
  });
}
function musicAnticipate(player, action) {
  const { current } = player;
  if (!current || (action !== 'pause' && action !== 'reprendre')) return;
  if (current.joue)
    current.progres = Math.min(current.duree, current.progres + (Date.now() - player.stampedAt));
  current.joue = action === 'reprendre';
  player.stampedAt = Date.now();
  musicPaintPlayer(player);
}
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
  Promise.all([
    new Promise((resolve) => musicRefreshPlayer(player, true, resolve)),
    new Promise((resolve) => musicWatchLikes(player, resolve)),
  ]).then((reads) => settle(reads.every(Boolean)));
  return player;
}
function renderMusicPlayerBlock(block) {
  const card = el('div', 'carte mq-lecteur');
  if (SYNC_ENABLED) musicStartPlayer(card);
  else hideEnclosingBlock(card, true);
  return card;
}
function musicBuildStatsKpis(data) {
  const sortedPercent = data.likes
    ? Math.round((data.likes_rangés / data.likes) * MUSIC_FULL_PERCENT)
    : 0;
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
function formatTrackCount(count) {
  return formatNumber(Number(count || 0));
}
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
function musicSuggestionAction(status, request, onDone) {
  return () => {
    request().then((answer) => {
      if (answer.ok) {
        if (onDone) onDone();
      } else status.textContent = answer.erreur || 'Refusé';
    });
  };
}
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
      row.remove();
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
function musicLevelLabel({ label, tracks }) {
  return label + (tracks.length ? ' ' + tracks.length : '');
}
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
function musicMainGenre(item, choices) {
  const wanted = item.kind === 'confirmer' || !item.in ? item.looks_like : item.in;
  return choices.indexOf(wanted) < 0 ? choices[0] : wanted;
}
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
        row.remove();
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
