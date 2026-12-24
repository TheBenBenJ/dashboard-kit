/** The music tab and its card: what is on, what was played, and the favourites. */

import { store } from './api.js';
import { linesOf, spread } from './arrange.js';
import { columns, el } from './dom.js';
import { plural, when } from './format.js';
import { card, data, empty } from './screens.js';

const PLAYING_MS = 15 * 60_000; // what was on when the service was last read is old news after that

const outside = (href, properties, ...content) =>
  el('a', { ...properties, href, target: '_blank', rel: 'noopener noreferrer' }, content);

/** A title that opens the service, when the service gives its address. */
const titled = (text, link) => el('strong', {}, link ? outside(link, {}, text) : text);

const isOn = (track) => track && Date.now() - Date.parse(track.played) < PLAYING_MS;

function trackRow(track, moment) {
  const detail = [track.artist, track.album].filter(Boolean).join(' · ');
  const texts = el('div', {}, titled(track.title, track.link), detail && el('small', {}, detail));
  return el('li', { class: 'row' }, texts, moment && el('time', {}, moment));
}

/** The logo a service imposes next to its data, black by day and white by night; else its name. */
function mention({ id, credit }) {
  if (!credit.logo) return outside(credit.link, {}, credit.name);
  const drawing = (file, theme) =>
    el('img', { src: `/logos/${id}/${file}`, alt: credit.name, class: `logo ${theme}` });
  return outside(credit.link, {}, drawing('logo.svg', 'day'), drawing('logo-dark.svg', 'night'));
}

/** Where these items come from, for the services that ask to be named. */
function credits(items) {
  const sources = new Set(items.map((item) => item.source));
  const named = store.state.providers.filter((item) => sources.has(item.credit?.name));
  if (!named.length) return null;
  return el('p', { class: 'credits' }, el('span', {}, 'Données de'), named.map(mention));
}

/** Some items, a line each, and the services they come from. */
const listed = (items, row) => [el('ul', { class: 'rows' }, items.map(row)), credits(items)];

const listCard = (title, items, row) => items.length > 0 && card(title, listed(items, row));

/** What is on, then what was played, the latest first. */
const plays = ({ playing, recent }) => (isOn(playing) ? [playing, ...recent] : recent);

const playRow = (track) =>
  trackRow(track, track === data('music').playing ? 'En ce moment' : when(track.played));

const artistRow = (artist) => el('li', { class: 'row' }, titled(artist.name, artist.link));

const playlistRow = (playlist) =>
  el(
    'li',
    { class: 'row' },
    el('div', {}, titled(playlist.name, playlist.link)),
    playlist.tracks !== null && el('small', {}, plural(playlist.tracks, 'titre', 'titres')),
  );

export function musicScreen() {
  const music = data('music');
  if (!music) return empty('music');
  const cards = [
    listCard('Écouté récemment', plays(music), playRow),
    listCard('Les plus écoutés', music.top, (track) => trackRow(track)),
    listCard('Artistes préférés', music.artists, artistRow),
    listCard('Playlists', music.playlists, playlistRow),
  ].filter(Boolean);
  return cards.length ? columns(...spread(cards, true, linesOf)) : empty('music');
}

/** What the home page shows: the last plays, or the favourites of a service without a history. */
export function playsShown(count) {
  const music = data('music');
  const played = music ? plays(music) : [];
  if (played.length) return listed(played.slice(0, count), playRow);
  return music?.top.length ? listed(music.top.slice(0, count), (track) => trackRow(track)) : null;
}
