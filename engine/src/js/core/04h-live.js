const LIVE_BLOCK_TYPE = 'en_direct';
const LIVE_TICK_MS = 1000;
const LIVE_LOST_AFTER = 3;
const LIVE_GIVE_UP_MS = 10000;
const LIVE_RETRY_MS = 4000;
const LIVE_SCREEN = { lock: null, isAsking: false, isBound: false };
function liveAge(timestamp) {
  const age = el('time', 'lv-age', rkAgo(timestamp));
  age.dataset.t = timestamp;
  return age;
}
function liveSetText(node, text) {
  if (node.textContent !== text) node.textContent = text;
}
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
    .catch(() => {})
    .then(() => {
      state.isAsking = false;
    });
}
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
    else if (state.wasOnPage) clearInterval(timer);
    const isShown = !document.hidden && host.getClientRects().length > 0;
    if (!isShown) return;
    host.querySelectorAll('.lv-age').forEach((age) => {
      liveSetText(age, rkAgo(Number(age.dataset.t)));
    });
    const elapsed = Date.now() - state.readAt;
    const pace = state.failures ? Math.min(LIVE_RETRY_MS, everyMs) : everyMs;
    if (state.request && elapsed >= LIVE_GIVE_UP_MS) state.request.abort();
    else if (!state.request && elapsed >= pace) read();
  };
  const timer = setInterval(tick, LIVE_TICK_MS);
}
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
const LIVE_VIEWS = {
  actu: (page) => buildLiveNews(page),
  bourse: (page) => buildLiveMarkets(page),
};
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
function liveIsWatched() {
  return [...document.querySelectorAll('.page .lv')].some((page) => page.getClientRects().length);
}
function rkBindLiveScreen() {
  if (LIVE_SCREEN.isBound) return;
  LIVE_SCREEN.isBound = true;
  const stand = matchMedia(STAGE_SCREEN);
  setInterval(() => {
    const isFollowed = (stand.matches && liveIsWatched()) || standKeepsScreenLit();
    liveHoldScreen(!document.hidden && isFollowed);
  }, LIVE_TICK_MS);
}
