/* ==========================================================================
   AUTONOMOUS SEO AI AGENT - SERVICE WORKER (OFFLINE SHELL + VAPID PUSH)
   ========================================================================== */

const CACHE_NAME = "autonomous-seo-agent-v1";
const STATIC_ASSETS = [
  "/",
  "/manifest.json",
  "/offline.html",
  "/assets/css/variables.css",
  "/assets/css/dashboard.css",
  "/assets/css/responsive.css",
  "/assets/js/api_client.js",
  "/assets/js/ws_live_logs.js",
  "/assets/js/charts_renderer.js",
  "/assets/js/approval_center.js",
  "/assets/js/pwa_push.js",
  "/assets/js/app.js",
  "/assets/icons/icon-192.png",
  "/assets/icons/icon-512.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(STATIC_ASSETS)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  const url = new URL(req.url);

  // Never cache live API or WebSocket requests
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/ws/")) {
    return;
  }

  event.respondWith(
    fetch(req)
      .then((res) => {
        if (req.method === "GET" && res.status === 200) {
          const clone = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, clone));
        }
        return res;
      })
      .catch(() => caches.match(req).then((cached) => cached || caches.match("/offline.html")))
  );
});

// Handle Daily 09:00 AM Summary & Critical Ranking Drop Push Notifications
self.addEventListener("push", (event) => {
  let payload = {
    title: "Autonomous SEO AI Agent",
    body: "Daily 09:00 AM SEO Action Plan & Audit Summary ready.",
    data: { url: "/" }
  };

  if (event.data) {
    try {
      payload = { ...payload, ...event.data.json() };
    } catch (_e) {
      payload.body = event.data.text();
    }
  }

  event.waitUntil(
    self.registration.showNotification(payload.title, {
      body: payload.body,
      icon: "/assets/icons/icon-192.png",
      badge: "/assets/icons/icon-192.png",
      vibrate: [180, 90, 180],
      data: payload.data || { url: "/" },
      actions: [
        { action: "open_dashboard", title: "Open Dashboard" }
      ]
    })
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const targetUrl = (event.notification.data && event.notification.data.url) || "/";
  event.waitUntil(
    clients.matchAll({ type: "window", includeUncontrolled: true }).then((windowClients) => {
      for (const client of windowClients) {
        if (client.url.includes(targetUrl) && "focus" in client) {
          return client.focus();
        }
      }
      if (clients.openWindow) {
        return clients.openWindow(targetUrl);
      }
    })
  );
});
