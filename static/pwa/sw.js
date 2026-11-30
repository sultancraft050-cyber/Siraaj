const CACHE = 'siraaj-public-v1';
const CORE = [
  '/static/pwa/offline.html',
  '/manifest.webmanifest',
  '/zones/map/',
  '/static/js/attraction-map.js',
  '/static/vendor-pmtiles.js',
  '/static/vendor-maplibre-gl.js',
  '/static/vendor-maplibre-gl.css'
];
self.addEventListener('install', event =>
  event.waitUntil(
    caches.open(CACHE)
      .then(cache => Promise.all(CORE.map(url => cache.add(url).catch(() => null))))
      .then(() => self.skipWaiting())
  )
);
self.addEventListener('activate', event =>
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(key => key.startsWith('siraaj-') && key !== CACHE).map(key => caches.delete(key))))
      .then(() => self.clients.claim())
  )
);
self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET' || url.origin !== self.location.origin) return;
  if (CORE.includes(url.pathname)) {
    event.respondWith(
      caches.open(CACHE).then(async cache => {
        try {
          const fresh = await fetch(event.request);
          if (fresh.ok) cache.put(event.request, fresh.clone());
          return fresh;
        } catch (_) {
          return cache.match(event.request);
        }
      })
    );
  } else if (event.request.mode === 'navigate') {
    event.respondWith(fetch(event.request).catch(() => caches.match('/static/pwa/offline.html')));
  }
});
self.addEventListener('push', event => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch (_) {}
  event.waitUntil(
    self.registration.showNotification(data.title || 'Siraaj', {
      body: data.body || 'Open Siraaj for your group safety notification.',
      tag: data.tag || 'siraaj',
      data: { url: '/app/' }
    })
  );
});
self.addEventListener('notificationclick', event => {
  event.notification.close();
  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true })
      .then(list => list[0] ? list[0].focus() : clients.openWindow('/app/'))
  );
});
