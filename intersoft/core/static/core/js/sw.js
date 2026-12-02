/* Service Worker de InterSoft: precarga de recursos estáticos críticos, limpieza de cachés antiguas y estrategia cache-first para `/static/`. */
const CACHE_NAME = "intersoft-static-v1";

/**
 * Evento de instalación del Service Worker: activa inmediatamente la versión nueva y precarga los estáticos base.
 * @param {ExtendableEvent} event - Evento de ciclo de vida `install`.
 */
self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) =>
      cache.addAll([
        "/static/core/css/app.css",
        "/static/core/css/tienda.css",
        "/static/core/js/app.js",
        "/static/core/js/pos.js",
        "/static/core/img/icono-app.png"
      ]).catch(() => {})
    )
  );
});

/**
 * Evento de activación: elimina versiones obsoletas de caché y toma control inmediato de los clientes abiertos.
 * @param {ExtendableEvent} event - Evento de ciclo de vida `activate`.
 */
self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

/**
 * Intercepta peticiones de red: responde con estrategia cache-first únicamente para archivos GET locales bajo `/static/`.
 * @param {FetchEvent} event - Evento `fetch` interceptado por el Service Worker.
 */
self.addEventListener("fetch", (event) => {
  const req = event.request;
  // Ignora peticiones que no sean GET o pertenezcan a otro origen
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  // Solo cache-first para archivos estáticos; las rutas dinámicas siempre van a la red.
  if (!url.pathname.startsWith("/static/")) return;

  event.respondWith(
    caches.match(req).then((cached) => {
      if (cached) return cached;
      // Si no está en caché, descarga desde red y almacena una copia válida para futuras visitas
      return fetch(req).then((resp) => {
        if (resp && resp.ok) {
          const clone = resp.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, clone));
        }
        return resp;
      });
    })
  );
});
