/*
 * Actu › En direct: the dispatches of several newsrooms (GET /live/news). The latest one with a
 * photo is the poster, the others are listed beside it, the newest on top.
 */
const LIVE_NEWS_POLL_MS = 20000;
const LIVE_NEWS_MAX = 8;

/**
 * Where a dispatch comes from, and its age.
 * @param {LiveStory} story
 * @param {string} tag
 * @returns {HTMLElement}
 */
function liveNewsOrigin(story, tag) {
  const origin = el(tag, null, story.source + ' · ');
  origin.appendChild(liveAge(story.publie));
  return origin;
}

/**
 * @param {LiveStory} story
 * @returns {HTMLElement}
 */
function liveNewsRow(story) {
  const row = magazineHeroSideItem({ ...story, source: '', date: '' });
  row.querySelector('.rk-li-tx').appendChild(liveNewsOrigin(story, 'small'));
  return row;
}

/**
 * How many dispatches came in since the view opened.
 * @param {number} count
 * @returns {string}
 */
function liveNewsCountText(count) {
  if (!count) return 'Les nouvelles dépêches s’ajoutent ici';
  return count > 1 ? count + ' nouvelles depuis ton arrivée' : 'Une nouvelle depuis ton arrivée';
}

/**
 * A list of dispatches in its card, that follows a thread by itself.
 * @param {{ title: string, thread: string, guess: Array<LoadingSection>,
 *   onStories?: function(Array<LiveStory>, boolean): Array<LiveStory> }} options `onStories` takes
 *   the whole thread and gives back what goes in the list; its second argument is true for the
 *   first reading
 * @returns {HTMLElement}
 */
function liveNewsCard({ title, thread, guess, onStories = (stories) => stories }) {
  const list = el('ul', 'rk-liste lv-list');
  const body = el('div', 'rk-contenu');
  const badge = rkStatusBadge('En direct');
  const card = rkCard({
    halo: NEWS_READING_HALO,
    className: 'lv-thread',
    title,
    description: ' ',
    side: badge,
    content: body,
  });
  const count = card.querySelector('.rk-cadre-sub');
  liveSetText(count, liveNewsCountText(0));
  const settle = rkHoldLoading(body, { key: 'direct:' + thread, guess });
  const seen = new Set();
  let arrived = 0;
  const draw = ({ depeches: stories }) => {
    const isFirst = !seen.size;
    if (isFirst) {
      settle(true);
      body.appendChild(list);
    }
    if (!isFirst) arrived += stories.filter((story) => !seen.has(story.id)).length;
    const shown = onStories(stories, isFirst).slice(0, LIVE_NEWS_MAX);
    const entries = shown.map((story) => ({ ...story, isKnown: seen.has(story.id) }));
    liveSyncList(list, entries, { build: liveNewsRow, isFirst });
    stories.forEach((story) => seen.add(story.id));
    liveSetText(count, liveNewsCountText(arrived));
  };
  rkWatchLive({
    host: card,
    url: '/live/news?fil=' + thread,
    everyMs: LIVE_NEWS_POLL_MS,
    badge,
    draw,
  });
  return card;
}

/**
 * Actu › En direct.
 * @param {HTMLElement} page
 */
function buildLiveNews(page) {
  page.className = 'pc-overview so-overview nw-overview lv';
  const place = el('div', 'lv-lead');
  const showLead = (stories, isFirst) => {
    const lead = stories.find((story) => safeUrl(story.image));
    place.hidden = !lead && !place.firstChild; // no photo at all: the list takes the whole width
    if (!lead) return stories;
    if (place.dataset.id !== lead.id) {
      const poster = newsPoster(lead, { eyebrow: liveNewsOrigin(lead, 'span') });
      if (!isFirst) poster.classList.add('lv-in');
      place.dataset.id = lead.id;
      place.replaceChildren(poster);
    }
    return stories.filter((story) => story !== lead);
  };
  const thread = liveNewsCard({
    title: 'Dépêches',
    thread: 'actu',
    guess: [{ rows: 8 }],
    onStories: showLead,
  });
  page.appendChild(pacingRow([place, thread], 'nw-first'));
}
