const CACHE_PREFIX = 'dashboard-shell-';
const CACHE_NAME = CACHE_PREFIX + '__TEMPLATE_HASH__';
const PRECACHE_URLS = __PRECACHE_URLS__;
const STATIC_PATHS = new Set(["/manifest.webmanifest", "/apple-touch-icon.png", "/logo.svg", "/favicon-64.png", "/favicon-32.png"]);
// On a slow network the kept shell, which holds no personal data, opens at once; the page checks its version by itself.
const SLOW_NETWORK_MS = 700;
const shellOrFresh = (fresh) => {
  const kept = () => caches.open(CACHE_NAME).then((cache) => cache.match('/'));
  const slow = new Promise((resolve) => setTimeout(resolve, SLOW_NETWORK_MS)).then(kept);
  const first = Promise.race([fresh, slow]).then((response) => response || fresh);
  return first.catch(() => kept().then((response) => response || fresh));
};
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(PRECACHE_URLS)).catch(() => {})
  );
  self.skipWaiting();
});
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((key) => key.startsWith(CACHE_PREFIX) && key !== CACHE_NAME)
          .map((key) => caches.delete(key))
      )
    )
  );
  self.clients.claim();
});
self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith('/assets/app.') || STATIC_PATHS.has(url.pathname)) {
    event.respondWith(
      caches.open(CACHE_NAME).then((cache) =>
        cache.match(request).then((cached) => {
          if (cached) return cached;
          return fetch(request).then((response) => {
            if (response.ok) cache.put(request, response.clone());
            return response;
          });
        })
      )
    );
    return;
  }
  if (request.mode === 'navigate' && (url.pathname === '/' || url.pathname === '/index.html')) {
    const fresh = fetch(request).then((response) => {
      if (response.ok) {
        const copy = response.clone();
        caches.open(CACHE_NAME).then((cache) => cache.put('/', copy)).catch(() => {});
      }
      return response;
    });
    event.waitUntil(fresh.catch(() => {}));
    event.respondWith(shellOrFresh(fresh));
  }
});
