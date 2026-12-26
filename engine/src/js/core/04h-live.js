/*
 * The « En direct » views: what they share. A view is built once, then updated in place; it reads
 * the server only while it is on screen, one reading at a time.
 */
const LIVE_BLOCK_TYPE = 'en_direct';
const LIVE_TICK_MS = 1000;
/** Failed readings in a row before the view says that it no longer follows. */
const LIVE_LOST_AFTER = 3;
/**
 * A reading without an answer by then is dropped: a request sent while the phone wakes up may never
 * end, neither well nor badly.
 */
const LIVE_GIVE_UP_MS = 10000;
/** After a failed reading, the next one does not wait for the usual pace. */
const LIVE_RETRY_MS = 4000;
/** The lock that keeps the phone lit on its stand, while a live view is shown. */
const LIVE_SCREEN = { lock: null, isAsking: false, isBound: false };

/**
 * A moment that stays right while the view is open: « il y a 3 min ».
 * @param {number} timestamp in seconds
 * @returns {HTMLElement}
 */
function liveAge(timestamp) {
  const age = el('time', 'lv-age', rkAgo(timestamp));
  age.dataset.t = timestamp;
  return age;
}

/** Writes a text only when it changes, so that nothing flickers. */
function liveSetText(node, text) {
  if (node.textContent !== text) node.textContent = text;
}

/**
 * Keeps the phone lit while it lies on its stand with a live view; elsewhere the screen sleeps as
 * usual. A browser without this feature, or a refusal (battery saver), changes nothing.
 * @param {boolean} isWanted
 */
function liveHoldScreen(isWanted) {
  const state = LIVE_SCREEN;
  if (state.lock && !isWanted) {
    state.lock.release();
    state.lock = null;
  }
  if (!isWanted || state.lock || state.isAsking || !navigator.wakeLock) return;
  state.isAsking = true;
  navigator.wakeLock
    .request('screen')
    .then((lock) => {
      state.lock = lock;
      lock.addEventListener('release', () => {
        if (state.lock === lock) state.lock = null;
      });
    })
    .catch(() => {}) // refused: the phone sleeps as usual
    .then(() => {
      state.isAsking = false;
    });
}

/**
 * Follows a route while its view is on screen.
 * @param {LiveWatch} watch
 */
function rkWatchLive({ host, url, everyMs, badge, draw }) {
  const state = { failures: 0, request: null, readAt: 0, hasData: false, wasOnPage: false };
  const showState = () => {
    const isLost = state.failures >= (state.hasData ? LIVE_LOST_AFTER : 1);
    liveSetText(badge, isLost ? 'Lecture interrompue' : 'En direct');
  };
  const read = () => {
    state.request = new AbortController();
    state.readAt = Date.now();
    fetch(url, { cache: 'no-store', signal: state.request.signal })
      .then((response) => {
        if (!response.ok) throw new Error(url + ' ' + response.status);
        return response.json();
      })
      .then((data) => {
        draw(data);
        state.hasData = true;
        state.failures = 0;
      })
      .catch((error) => {
        state.failures++;
        if (state.failures === 1) console.error(error);
      })
      .then(() => {
        state.request = null;
        showState();
      });
  };
  const tick = () => {
    if (host.isConnected) state.wasOnPage = true;
    else if (state.wasOnPage) clearInterval(timer); // the page was drawn again: another view follows
    const isShown = !document.hidden && host.getClientRects().length > 0;
    if (!isShown) return;
    host.querySelectorAll('.lv-age').forEach((age) => {
      liveSetText(age, rkAgo(Number(age.dataset.t)));
    });
    /* the time of the wall, not a timer: a phone that slept drops its old request at once */
    const elapsed = Date.now() - state.readAt;
    const pace = state.failures ? Math.min(LIVE_RETRY_MS, everyMs) : everyMs;
    if (state.request && elapsed >= LIVE_GIVE_UP_MS) state.request.abort();
    else if (!state.request && elapsed >= pace) read();
  };
  const timer = setInterval(tick, LIVE_TICK_MS);
}

/**
 * Brings a list to its new entries without drawing the others again: what was there slides down,
 * what arrives is marked for a few seconds.
 * @param {HTMLElement} list
 * @param {Array<{ id: string }>} entries the whole list, in order
 * @param {{ build: function(object): HTMLElement, isFirst: boolean }} options `isFirst`: the first
 *   drawing marks nothing
 */
function liveSyncList(list, entries, { build, isFirst }) {
  const rows = new Map([...list.children].map((row) => [row.dataset.id, row]));
  const wanted = new Set(entries.map((entry) => entry.id));
  rows.forEach((row, id) => {
    if (!wanted.has(id)) row.remove();
  });
  entries.forEach((entry, index) => {
    let row = rows.get(entry.id);
    if (!row) {
      row = build(entry);
      row.dataset.id = entry.id;
      if (!isFirst && !entry.isKnown) row.classList.add('lv-new');
    }
    if (list.children[index] !== row) list.insertBefore(row, list.children[index] || null);
  });
}

/** Each live view by its wire name (`vue` of the block): it fills its page and follows its route. */
const LIVE_VIEWS = {
  actu: (page) => buildLiveNews(page),
  bourse: (page) => buildLiveMarkets(page),
};

/**
 * Puts the live view of a section in its own part.
 * @param {HTMLElement} section
 * @param {Theme} theme
 * @param {Array<HTMLElement>} wrappers the blocks' wrappers, in the order of `theme.blocs`
 */
function layoutLive(section, theme, wrappers) {
  const index = theme.blocs.findIndex((block) => block.type === LIVE_BLOCK_TYPE);
  if (index < 0) return;
  const { vue: view, partie: part } = theme.blocs[index];
  const page = el('div');
  page.dataset.partie = part;
  if (wrappers[index]) wrappers[index].remove();
  section.appendChild(page);
  LIVE_VIEWS[view](page);
}

/** @returns {boolean} whether a live view is on the screen */
function liveIsWatched() {
  return [...document.querySelectorAll('.page .lv')].some((page) => page.getClientRects().length);
}

/**
 * Keeps the phone lit on its stand while something is followed there: a live view, or the « Socle »
 * (14-stand.js). Called at each drawing of the page, bound once.
 */
function rkBindLiveScreen() {
  if (LIVE_SCREEN.isBound) return;
  LIVE_SCREEN.isBound = true;
  const stand = matchMedia(STAGE_SCREEN);
  setInterval(() => {
    const isFollowed = (stand.matches && liveIsWatched()) || standKeepsScreenLit();
    liveHoldScreen(!document.hidden && isFollowed);
  }, LIVE_TICK_MS);
}
