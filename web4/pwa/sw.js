// Outbound's service worker. vite.config.ts puts VERSION and SHELL above this text.
// It caches the app's own files and an offline page, and never an /api answer or a page.
const CACHE = "outbound-" + VERSION;
const SKIP = /^\/(api\/|p\/|mcp|\.well-known\/|authorize|token|register|revoke)/;

// A new version takes over at once; the page reloads into it while hidden (src/lib/pwa.ts).
self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "clear") event.waitUntil(removeCaches(() => true));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(removeCaches((name) => name !== CACHE).then(() => self.clients.claim()));
});

function removeCaches(which) {
  return caches
    .keys()
    .then((names) => Promise.all(names.filter((n) => n.startsWith("outbound-") && which(n)).map((n) => caches.delete(n))));
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET" || request.headers.has("range")) return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || SKIP.test(url.pathname)) return;

  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request, { cache: "no-store" }).catch(() => caches.match("/offline.html", { cacheName: CACHE })),
    );
    return;
  }
  // The offline page's own style and script: from the cache when there is no connection.
  if (url.pathname === "/offline.css" || url.pathname === "/offline.js") {
    event.respondWith(fetch(request).catch(() => caches.match(url.pathname, { cacheName: CACHE })));
    return;
  }
  if (url.pathname.startsWith("/assets/") || url.pathname.startsWith("/fonts/")) {
    event.respondWith(
      caches.match(request, { cacheName: CACHE }).then(
        (hit) =>
          hit ||
          fetch(request).then((response) => {
            if (response.status === 200 && response.type === "basic" && !response.redirected) {
              const copy = response.clone();
              caches.open(CACHE).then((cache) => cache.put(request, copy));
            }
            return response;
          }),
      ),
    );
  }
});
