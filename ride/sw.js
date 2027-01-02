// Keeps the ride on the device. Packed data carries a version in its address and never changes, so it comes from the
// store first. Everything else comes from the network first and from the store without a connection.
const STORE = "ride";
addEventListener("install", () => skipWaiting());
addEventListener("activate", (e) => e.waitUntil(clients.claim()));
addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  e.respondWith((async () => {
    const store = await caches.open(STORE), fixed = url.searchParams.has("v");
    const key = fixed ? e.request : url.origin + url.pathname;
    if (fixed) { const had = await store.match(key); if (had) return had; }
    try {
      const reply = await fetch(e.request);
      if (reply.ok && reply.status === 200) e.waitUntil(store.put(key, reply.clone()).catch(() => {}));
      return reply;
    } catch (error) {
      const had = await store.match(key) ?? (url.pathname.endsWith("/") ? await store.match(url.origin + url.pathname + "index.html") : null);
      if (had) return had;
      throw error;
    }
  })());
});
/** Forget packed data of other versions. */
addEventListener("message", (e) => {
  if (!e.data?.data) return;
  e.waitUntil(caches.open(STORE).then(async (store) => { for (const r of await store.keys()) { const v = new URL(r.url).searchParams.get("v"); if (v && v !== String(e.data.data)) await store.delete(r); } }));
});
