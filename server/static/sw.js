// Keeps the app shell available offline. API calls are never cached.
const CACHE = 'geo-shell-v24';
const SHELL = ['/', '/shell.js','/expressive.css','/studio.js','/material.js','/district.svg','/merchant.ttf','/campaigns.html','/quality.html','/actions.html', '/live.html', '/about.html', '/hub.js', '/flow.html', '/flow.js', '/flow.css', '/metrics.html', '/metrics.js', '/agentmap.js', '/agents.css', '/light.css', '/activity.html', '/operations.css', '/operations.js', '/technologies.json', '/home.js', '/home.css', '/chat.html', '/twin.html', '/catalog.js', '/lab.js', '/lab.css', '/session.js', '/styles.css', '/js/console/app.js', '/js/core/protocol.js', '/js/core/map.js', '/js/core/wav.js'];
self.addEventListener('install', e => e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL))));
self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(keys => Promise.all(keys.filter(k => k.startsWith('geo-shell-') && k !== CACHE).map(k => caches.delete(k))))));
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin || !SHELL.includes(url.pathname)) return;
  e.respondWith(fetch(e.request).then(r => {
    if (r.ok) { const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); }
    return r;
  }).catch(() => caches.match(e.request)));
});
