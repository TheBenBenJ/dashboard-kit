const MUSIC_LIKES_VISIBLE = 8;
const MUSIC_LIKES_REFRESH_MS = 120000;
function musicShownTrack(state, likes) {
  if (state.actif) return state;
  return likes[0] || null;
}
function musicPlayAction(state, likes) {
  if (state.joue) return 'pause';
  return !state.actif && likes.length ? 'like' : 'reprendre';
}
function musicPlayLikesFrom(player, uri) {
  const uris = player.likes.map((track) => track.uri);
  musicStartPlayback({ uris: uris.slice(uris.indexOf(uri)) }, (answer) => {
    player.statusEl.textContent = answer.ok ? '' : answer.erreur || 'Refusé';
  });
}
function musicBuildLikes() {
  const likesEl = el('div', 'mq-likes');
  likesEl.setAttribute('role', 'group');
  likesEl.setAttribute('aria-label', 'Derniers titres likés');
  likesEl.hidden = true;
  return likesEl;
}
function musicBuildLike(player, track) {
  const button = el('button', 'mq-like');
  button.type = 'button';
  button.title = 'Lire ' + track.titre + ', ' + track.artistes;
  button.setAttribute('aria-label', button.title);
  button.appendChild(musicCoverArt(track.image));
  button.appendChild(el('b', null, track.titre));
  button.appendChild(el('small', null, track.artistes));
  button.onclick = () => {
    musicPlayLikesFrom(player, track.uri);
  };
  return button;
}
function musicPaintLikes(player, shownUri) {
  const others = player.likes
    .filter((track) => track.uri !== shownUri)
    .slice(0, MUSIC_LIKES_VISIBLE);
  const key = others.map((track) => track.uri + (track.image || '')).join(' ');
  if (key === player.likesKey) return;
  player.likesKey = key;
  player.likesEl.hidden = !others.length;
  player.likesEl.textContent = '';
  others.forEach((track) => {
    player.likesEl.appendChild(musicBuildLike(player, track));
  });
}
function musicWatchLikes(player, onFirstRead) {
  let firstRead = true;
  const read = () => {
    fetch('/music/likes', { cache: 'no-store' })
      .then((response) => (response.ok ? response.json() : null))
      .catch(() => null)
      .then((answer) => {
        const ok = !!(answer && answer.titres);
        if (ok) {
          player.likes = answer.titres;
          musicPaintPlayer(player);
        }
        if (firstRead) {
          firstRead = false;
          if (onFirstRead) onFirstRead(ok);
        }
      });
  };
  read();
  const timer = setInterval(() => {
    if (!player.card.isConnected) clearInterval(timer);
    else if (!document.hidden) read();
  }, MUSIC_LIKES_REFRESH_MS);
}
