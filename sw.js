/* Cevrimdisi destek: internet varken sayfalari ve verileri telefona kaydeder.
   Her zaman once internetten en guncel hali alinir; internet yoksa (ya da 8 sn icinde cevap gelmezse)
   en son kaydedilen hali gosterilir ve sayfaya "x-onbellek" basligiyla kayit zamani bildirilir. */
var KAP = "bist-panel-v1";
var SAYFALAR = ["./", "index.html", "karne.html", "fon.html", "yabanci.html"];
self.addEventListener("install", function (e) {
  e.waitUntil(caches.open(KAP).then(function (c) { return Promise.all(SAYFALAR.map(function (u) { return c.add(u).catch(function () {}); })); }));
  self.skipWaiting();
});
self.addEventListener("activate", function (e) { e.waitUntil(self.clients.claim()); });
function bizim(u) {
  return (u.origin === self.location.origin && u.pathname.indexOf(new URL("./", self.location).pathname) === 0) ||
         (u.host === "raw.githubusercontent.com" && u.pathname.indexOf("/saidgunbek-rgb/bist-fiyat/") === 0);
}
/* Tarayicinin kendi onbellegi (GitHub Pages ~10 dk tutar) yeni yuklenen dosyayi gizlemesin: her seferinde sunucuya "degisti mi?" diye sorar (degismediyse kucuk 304 cevabi) */
function taze(r) { try { return new Request(r, { cache: "no-cache" }); } catch (e) { return r; } }
function anahtar(u) { return u.origin + u.pathname; }   // ?t=... gibi ekler atilir
self.addEventListener("fetch", function (e) {
  var r = e.request; if (r.method !== "GET") return;
  var u = new URL(r.url); if (!bizim(u)) return;
  var key = anahtar(u);
  e.respondWith(new Promise(function (coz) {
    var bitti = false;
    function kayittan() {
      if (bitti) return; 
      caches.open(KAP).then(function (c) { return c.match(key); }).then(function (m) {
        if (bitti) return;
        if (!m) return;                       // kayit yoksa internet cevabini beklemeye devam
        bitti = true;
        var h = new Headers(m.headers); h.set("x-onbellek", m.headers.get("x-kayit") || "1");
        m.blob().then(function (b) { coz(new Response(b, { status: 200, headers: h })); });
      });
    }
    var sure = setTimeout(kayittan, 8000);
    fetch(taze(r)).then(function (res) {
      if (res && res.ok && (res.type === "basic" || res.type === "cors")) {
        var kopya = res.clone();
        kopya.blob().then(function (b) {
          var h = new Headers(); var ct = kopya.headers.get("content-type"); if (ct) h.set("content-type", ct);
          h.set("x-kayit", new Date().toISOString());
          return caches.open(KAP).then(function (c) { return c.put(key, new Response(b, { status: 200, headers: h })); });
        }).catch(function () {});
      }
      if (!bitti) { bitti = true; clearTimeout(sure); coz(res); }
    }).catch(function () {
      clearTimeout(sure);
      caches.open(KAP).then(function (c) { return c.match(key); }).then(function (m) {
        if (bitti) return; bitti = true;
        if (!m) return coz(Response.error());
        var h = new Headers(m.headers); h.set("x-onbellek", m.headers.get("x-kayit") || "1");
        m.blob().then(function (b) { coz(new Response(b, { status: 200, headers: h })); });
      });
    });
  }));
});

/* ---- Uzmandan bildirim (Web Push): uzman_push.py gonderir. Her mesaj ayri durur, simgedeki isaret okunmamis sayisina gore cikar ---- */
/* son bildirimin izi: Ayarlar'daki kart gosterir (telefona ulasti mi, ekrana kondu mu) */
function iz(d) { return caches.open("gnbk-iz").then(function (c) { return c.put("son", new Response(JSON.stringify({ z: Date.now(), d: d }))); }).catch(function () {}); }
self.addEventListener("push", function (e) {
  var v = {}; try { v = e.data.json(); } catch (x) {}
  e.waitUntil(iz("ulasti").then(function () { return self.registration.showNotification(v.t || "Uzmandan yeni mesaj", { body: v.g || "", icon: "icon-192.png", tag: v.k || String(Date.now()), data: { q: v.q || "" }, lang: "tr", timestamp: Date.now() }); }).then(function () { return iz("gosterildi"); }, function (x) { return iz("gosterilemedi: " + String(x).slice(0, 80)); }).then(function () {
    return self.registration.getNotifications();
  }).then(function (L) { if (self.navigator.setAppBadge) return self.navigator.setAppBadge(L.length); }).catch(function () {}));
});
self.addEventListener("notificationclick", function (e) {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(function (L) {
    var ana = new URL("./", self.location).href, c = L.filter(function (x) { return x.frameType === "top-level" && (x.url.split("?")[0].split("#")[0] === ana || /index\.html/.test(x.url)); })[0];
    if (c) { c.postMessage({ uzAc: 1 }); return c.focus(); }
    return self.clients.openWindow("./?uzman=1");
  }));
});
