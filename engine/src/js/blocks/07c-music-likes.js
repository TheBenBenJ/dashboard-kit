/*
 * The latest liked tracks in the Spotify remote: the newest one is the track shown, ready to play,
 * when nothing plays; the next ones are covers under the remote, one press plays one of them.
 * Exports: musicShownTrack, musicPlayAction, musicBuildLikes, musicPaintLikes, musicPlayLikesFrom,
 * musicWatchLikes. Depends on: 00-dom-utils.js, 07-music.js (covers, playback).
 */

const MUSIC_LIKES_VISIBLE = 8; // covers under the remote
const MUSIC_LIKES_REFRESH_MS = 120000; // as long as the server keeps Spotify's answer

/**
 * The track the remote shows: what plays or is paused, else the newest like, else nothing.
 * @param {MusicNowPlaying} state
 * @param {Array<MusicLikedTrack>} likes - newest first
 * @returns {MusicNowPlaying | MusicLikedTrack | null}
 */
function musicShownTrack(state, likes) {
  if (state.actif) return state;
  return likes[0] || null;
}

/**
 * What the main button does: pause what plays, resume what is paused, else start the newest like.
 * @param {MusicNowPlaying} state
 * @param {Array<MusicLikedTrack>} likes
 * @returns {'pause' | 'reprendre' | 'like'}
 */
function musicPlayAction(state, likes) {
  if (state.joue) return 'pause';
  return !state.actif && likes.length ? 'like' : 'reprendre';
}

/**
 * Plays a liked track, then the ones liked before it.
 * @param {object} player - see musicBuildPlayer
 * @param {string} uri - the track to start with
 * @returns {void}
 */
function musicPlayLikesFrom(player, uri) {
  const uris = player.likes.map((track) => track.uri);
  musicStartPlayback({ uris: uris.slice(uris.indexOf(uri)) }, (answer) => {
    player.statusEl.textContent = answer.ok ? '' : answer.erreur || 'Refusé';
  });
}

/**
 * The row of covers under the remote, hidden until there are likes.
 * @returns {HTMLElement}
 */
function musicBuildLikes() {
  const likesEl = el('div', 'mq-likes');
  likesEl.setAttribute('role', 'group');
  likesEl.setAttribute('aria-label', 'Derniers titres likés');
  likesEl.hidden = true;
  return likesEl;
}

/**
 * One cover of the row, with its title and artists.
 * @param {object} player - see musicBuildPlayer
 * @param {MusicLikedTrack} track
 * @returns {HTMLElement}
 */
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

/**
 * Draws the covers, without the track the remote already shows. The remote repaints every second
 * while a track plays: the row is only rebuilt when its tracks change.
 * @param {object} player - see musicBuildPlayer
 * @param {string | undefined} shownUri
 * @returns {void}
 */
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

/**
 * Reads the likes now, then regularly while the page is visible, until the remote leaves the page.
 * An unreadable answer keeps the likes already shown.
 * @param {object} player - see musicBuildPlayer
 * @param {(ok: boolean) => void} [onFirstRead] - called once after the initial read finishes
 * @returns {void}
 */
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
