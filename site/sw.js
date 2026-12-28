// Bump the number when a file of the app itself changes.
const SHELL = 'kopgroep-shell-4', DATA = 'kopgroep-data';
const FILES = ['./', 'index.html', 'style.css', 'app.js', 'manifest.webmanifest', 'icon-192.png'];
self.addEventListener('install', e => e.waitUntil(caches.open(SHELL).then(c => c.addAll(FILES)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(n => n.startsWith('kopgroep-') && n !== SHELL && n !== DATA).map(n => caches.delete(n)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return;
  if (u.pathname.includes('/data/')) {
    // Newest data first, the last copy when offline.
    e.respondWith(fetch(e.request).then(r => { if (r.ok) { const c = r.clone(); e.waitUntil(caches.open(DATA).then(x => x.put(u.pathname, c))); } return r; }).catch(async () => (await caches.match(u.pathname)) || Response.error()));
  } else e.respondWith(caches.match(e.request).then(r => r || fetch(e.request)));
});
