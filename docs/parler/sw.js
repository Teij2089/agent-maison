// L'application s'ouvre même sans réseau. Changer VERSION à chaque mise à jour.
const VERSION = 'shadow-v1';
const FICHIERS = ['./', 'index.html', 'style.css', 'app.js', 'appel.js', 'cahier.js', 'code.js', 'demo.js', 'eclipse.js',
  'firebase-config.js', 'texte.js', 'voix.js', 'vendor/firebase.js', 'police/bricolage.woff2', 'manifest.webmanifest',
  'icones/icone-192.png', 'icones/icone-512.png', 'icones/icone-masquable-512.png', 'icones/apple-180.png'];

self.addEventListener('install', e => e.waitUntil(
  caches.open(VERSION).then(c => c.addAll(FICHIERS.map(f => new Request(f, { cache: 'reload' })))).then(() => self.skipWaiting())));

self.addEventListener('activate', e => e.waitUntil((async () => {
  // « shadow-avatar » (l'image reçue par le salon) survit aux mises à jour.
  for (const c of await caches.keys()) if (/^shadow-v/.test(c) && c !== VERSION) await caches.delete(c);
  await self.clients.claim();
})()));

// Le réseau d'abord, pour les mises à jour ; la copie locale s'il ne répond pas en 3 secondes.
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin || !url.pathname.startsWith(new URL('./', location).pathname)) return;
  e.respondWith((async () => {
    const cache = await caches.open(VERSION);
    const reseau = fetch(e.request).then(r => { if (r.ok) cache.put(url.origin + url.pathname, r.clone()); return r; });
    const patience = new Promise((_, non) => setTimeout(non, 3000));
    try { return await Promise.race([reseau, patience]); }
    catch { return (await cache.match(url.origin + url.pathname)) || reseau; }
  })());
});
