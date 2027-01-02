const CACHE = "beta-mbbs-v6";
const CORE = ["/", "/manifest.json", ...["reader.js","library.js","pdf.js","pdf.worker.js","lectures.json","views.js","structures.js","specimens.js","lab.js", "study.js", "atlas.webp", "models.json",
  "three/three.min.js", "three/GLTFLoader.js", "three/OrbitControls.js"].map(x=>"/static/assets/"+x)];
self.addEventListener("install", event => event.waitUntil(
  caches.open(CACHE).then(cache=>cache.addAll(CORE)).then(()=>self.skipWaiting())
));
self.addEventListener("activate", event => event.waitUntil((async()=>{
  await caches.delete("beta-mbbs-v5");
  await self.clients.claim();
})()));
self.addEventListener("fetch", event => {
  const req = event.request, url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin ||
      !(CORE.includes(url.pathname) || url.pathname.startsWith("/static/assets/"))) return;
  event.respondWith((async()=>{
    const cache = await caches.open(CACHE);
    try {
      const res = await fetch(req);
      if (res.status === 200) {
        cache.put(req,res.clone()).catch(()=>{});
        return res;
      }
      return (await cache.match(req)) || res;
    } catch (error) {return (await cache.match(req)) || Response.error();}
  })());
});
