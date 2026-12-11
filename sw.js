// Bicho Stats Lab · service worker. Ao mudar o app, suba a versão aqui e em VERSAO no index.html
const CACHE = 'bichostats-v11';
const ARQ = ['./', 'index.html', 'manifest.webmanifest', 'icon-192.png', 'icon-512.png'];
self.addEventListener('install', e => {
  // arquivo por arquivo: se um ícone ainda não estiver no repositório, o app instala e abre sem ele
  e.waitUntil(caches.open(CACHE).then(c => Promise.all(ARQ.map(f => c.add(f).catch(() => {})))));
  self.skipWaiting();
});
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', e => {
  const r = e.request, u = new URL(r.url);
  if (r.method !== 'GET' || u.origin !== location.origin) return; // APIs da Federal: sempre da internet
  if (u.pathname.includes('/dados/')) return; // resultados da Action: nunca do cache
  // página: tenta a internet primeiro (pega atualizações) e cai no cache sem rede; o resto: cache primeiro
  if (r.mode === 'navigate') { e.respondWith(fetch(r).then(res => { const cp = res.clone(); caches.open(CACHE).then(c => c.put('index.html', cp)); return res; }).catch(() => caches.match('index.html'))); return; }
  e.respondWith(caches.match(r).then(x => x || fetch(r)));
});
