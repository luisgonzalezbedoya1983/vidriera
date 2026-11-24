// Service worker sencillo: guarda SOLO los archivos estáticos para abrir la app sin señal.
// Nunca toca /api ni /healthz: los datos, el logo y la firma de cada empresa siempre vienen del servidor.
// Estrategia: primero la red (así nunca queda una versión vieja); si no hay red, la copia guardada.
const CACHE = 'cotizaciones-estaticos-v5';
const ESTATICOS = [
  '/', '/index.html', '/css/app.css', '/manifest.webmanifest', '/fonts/archivo-latin.woff2',
  '/img/logo.png', '/img/icono-192.png',
  '/js/app.js', '/js/api.js', '/js/ui.js', '/js/estado.js', '/js/formato.js', '/js/editor.js', '/js/lista.js',
  '/js/catalogo.js', '/js/ajustes.js', '/js/login.js', '/js/compartir.js', '/js/sugerencias.js', '/js/lecturas.js', '/js/borrador.js', '/js/items.js', '/js/medidas.js',
  '/js/pdf/index.js', '/js/pdf/comun.js', '/js/pdf/clasica.js', '/js/pdf/profesional.js', '/js/pdf/clasica_v2.js', '/js/pdf/profesional_v2.js',
  '/vendor/pdf-lib.min.js',
];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(ESTATICOS)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith('/api/') || url.pathname === '/healthz') return;
  e.respondWith((async () => {
    try {
      const r = await fetch(e.request);
      if (r.ok && r.type === 'basic') {
        const copia = r.clone();
        caches.open(CACHE).then(c => c.put(e.request, copia));
      }
      return r;
    } catch (err) {
      const guardada = await caches.match(e.request);
      if (guardada) return guardada;
      if (e.request.mode === 'navigate') return caches.match('/');
      throw err;
    }
  })());
});
