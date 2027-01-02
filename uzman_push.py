#!/usr/bin/env python3
"""Panelin kendi bildirimi (Web Push). Yalniz panelin sahibinin telefonuna gider.
UZMAN_BILDIRIM gizli kutusunda (GitHub Secrets) panelin urettigi sifre durur: {"d": ozel anahtar, "p": acik anahtar, "s": telefonun adresi}.
Sifre hicbir dosyaya ya da kayda yazilmaz. Yoksa bildirim gonderilmez, bot calismaya devam eder."""
import base64, hashlib, hmac, json, os, socket, ssl, struct, sys, time, urllib.error, urllib.parse, urllib.request


def b64d(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def b64e(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _hkdf(tuz, ikm, bilgi, n):
    prk = hmac.new(tuz, ikm, hashlib.sha256).digest()
    return hmac.new(prk, bilgi + b"\x01", hashlib.sha256).digest()[:n]


def sifrele(veri, p256dh, auth, tuz=None, ozel=None):
    """RFC 8291 (aes128gcm)"""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    ua, kimlik, tuz = b64d(p256dh), b64d(auth), tuz or os.urandom(16)
    k = ozel or ec.generate_private_key(ec.SECP256R1())
    benim = k.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    ortak = k.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua))
    ikm = _hkdf(kimlik, ortak, b"WebPush: info\x00" + ua + benim, 32)
    cek, nonce = _hkdf(tuz, ikm, b"Content-Encoding: aes128gcm\x00", 16), _hkdf(tuz, ikm, b"Content-Encoding: nonce\x00", 12)
    return tuz + struct.pack(">IB", 4096, len(benim)) + benim + AESGCM(cek).encrypt(nonce, veri + b"\x02", None)


def imza(d, p, adres):
    """VAPID (RFC 8292): bildirimi yalniz bu anahtarin sahibi gonderebilir"""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    u = urllib.parse.urlsplit(adres)
    g = ".".join(b64e(json.dumps(x, separators=(",", ":")).encode()) for x in ({"typ": "JWT", "alg": "ES256"}, {"aud": "%s://%s" % (u.scheme, u.netloc), "exp": int(time.time()) + 43200, "sub": "https://saidgunbek-rgb.github.io/bist-fiyat/"}))
    k = ec.derive_private_key(int.from_bytes(b64d(d), "big"), ec.SECP256R1())
    r, s = decode_dss_signature(k.sign(g.encode(), ec.ECDSA(hashes.SHA256())))
    return "vapid t=%s.%s, k=%s" % (g, b64e(r.to_bytes(32, "big") + s.to_bytes(32, "big")), p)


def kurulu():
    return bool(os.environ.get("UZMAN_BILDIRIM", "").strip())


# ---- Kendini onaran baglanti: telefonun bildirim adresi degisirse panel yeni adresi SIFRELI olarak ucretsiz iki haberlesme
# sunucusuna birakir, bot oradan alir. Anahtar yalniz telefonda ve gizli kutuda vardir; aradaki hic kimse icerigi okuyamaz ya da sahtesini yapamaz.
ABONE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uzman_abone.json")
ARACI = [("test.mosquitto.org", 8886, 1883), ("broker.emqx.io", 8883, 1883)]
olu = set()      # telefonun artik kabul etmedigi adreslerin ozeti


def ozet(adres):
    return hashlib.sha256(adres.encode()).hexdigest()[:16]


def _sir():
    return json.loads(b64d("".join(os.environ["UZMAN_BILDIRIM"].split())))


def _tur(auth, ne):
    return hmac.new(b64d(auth), ne, hashlib.sha256).digest()


def _coz(c, auth):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    h = b64d(c)
    v = json.loads(AESGCM(_tur(auth, b"gnbk-anahtar")).decrypt(h[:12], h[12:], None))
    if not v["s"]["endpoint"].startswith("https://") or not v["s"]["keys"]["p256dh"]:
        raise ValueError
    return v


def abone():
    """Gecerli telefon adresi: kayitli yenisi varsa o, yoksa gizli kutudaki ilk adres. (sir, adres, zaman)"""
    a = _sir()
    try:
        v = _coz(json.load(open(ABONE, encoding="utf-8"))["c"], a["s"]["keys"]["auth"])
        return a, v["s"], v["t"]
    except Exception:
        return a, a["s"], 0


def _al(adres, tls, duz, konu, birak=None):
    """Tek konudaki bekleyen mesaji okur (MQTT 3.1.1). birak verilirse o metni konuya birakir."""
    yaz = lambda x: struct.pack(">H", len(x)) + x
    for port in (tls, duz):
        try:
            k = socket.create_connection((adres, port), timeout=8)
            if port == tls and tls != duz:
                k = ssl.create_default_context().wrap_socket(k, server_hostname=adres)
            break
        except Exception:
            k = None
    if not k:
        return None
    with k:
        k.settimeout(6)
        f = k.makefile("rb")

        def paket():
            b = f.read(1)
            if not b:
                raise EOFError
            n = i = 0
            while True:
                x = f.read(1)[0]; n |= (x & 127) << i; i += 7
                if x < 128:
                    break
            if n > 20000:
                raise ValueError
            return b[0] >> 4, f.read(n)
        g = yaz(b"MQTT") + bytes([4, 2, 0, 30]) + yaz(b"gnbk" + os.urandom(6).hex().encode())
        k.sendall(bytes([0x10, len(g)]) + g)
        t, c = paket()
        if t != 2 or c[1] != 0:
            return None
        if birak is not None:
            g = yaz(konu) + b"\x00\x07" + birak
            k.sendall(bytes([0x33]) + (bytes([len(g)]) if len(g) < 128 else bytes([len(g) % 128 | 128, len(g) // 128])) + g)
            return [paket()[0]]
        g = b"\x00\x01" + yaz(konu) + b"\x00"
        k.sendall(bytes([0x82, len(g)]) + g)
        L, son = [], time.time() + 6
        try:
            while time.time() < son:
                t, c = paket()
                if t == 3:
                    n = struct.unpack(">H", c[:2])[0]
                    L.append(c[2 + n:].decode("ascii", "ignore")); break
                if t == 9:
                    k.settimeout(3); son = time.time() + 3      # bekleyen mesaj varsa hemen gelir
        except Exception:
            pass
        try:
            k.sendall(b"\xe0\x00")
        except Exception:
            pass
        return L


def yenile():
    """Panel yeni adres birakti mi? Biraktiysa kaydeder. Donus: her sunucuya ulasildi mi [1, 1]"""
    durum = []
    try:
        a, _, t = abone()
        auth = a["s"]["keys"]["auth"]
        konu = b"gnbk/" + _tur(auth, b"gnbk-konu").hex()[:32].encode()
    except Exception:
        return durum
    for x in ARACI:
        try:
            L = _al(*x, konu)
        except Exception:
            L = None
        durum.append(int(L is not None))
        for c in L or []:
            try:
                v = _coz(c, auth)
            except Exception:
                continue
            if v["t"] > t:
                t = v["t"]
                json.dump({"c": c}, open(ABONE, "w", encoding="utf-8"))
                print("telefonun yeni bildirim adresi alindi")
    return durum


def sina():
    """Sunucular birakilan mesaji gercekten tutuyor mu: bot kendi deneme konusuna yazar, yeni baglantiyla geri okur"""
    S = []
    for x in ARACI:
        try:
            n = os.urandom(8).hex().encode()
            _al(*x, b"gnbk/sina-" + n, n)
            S.append(int(_al(*x, b"gnbk/sina-" + n) == [n.decode()]))
            _al(*x, b"gnbk/sina-" + n, b"")      # temizle
        except Exception as e:
            S.append(type(e).__name__)
    return S


def durum():
    """Panelin karsilastirmasi icin: kullanilan adresin ozeti, calisiyor mu, ne zaman alindi"""
    try:
        _, s, t = abone()
        i = ozet(s["endpoint"])
        return {"i": i, "ok": int(i not in olu), "t": t}
    except Exception:
        return None


def gonder(baslik, metin, kimlik, soru=""):
    """True: gonderildi. Hata ayrintisinda adres ya da anahtar yazilmaz."""
    try:
        a, s, _ = abone()
        govde = sifrele(json.dumps({"t": baslik[:120], "g": metin[:600], "k": kimlik, "q": soru}, ensure_ascii=False).encode(), s["keys"]["p256dh"], s["keys"]["auth"])
        bas = {"Authorization": imza(a["d"], a["p"], s["endpoint"]), "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", "TTL": "43200", "Urgency": "high"}
    except Exception as e:
        print("bildirim hazirlanamadi: sifre eksik ya da bozuk (%s)" % type(e).__name__)
        return False
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(s["endpoint"], data=govde, headers=bas, method="POST"), timeout=20) as c:
                print("bildirim gonderildi:", c.status)
                return True
        except urllib.error.HTTPError as e:
            print("bildirim hatasi:", e.code, "(telefondaki izin bitmis, panelden yeniden ac)" if e.code in (404, 410) else "(sifre bu telefona ait degil, panelden yeniden ac)" if e.code in (401, 403) else "")
            if e.code in (401, 403, 404, 410):
                olu.add(ozet(s["endpoint"]))      # panel bir sonraki acilista baglantiyi kendisi yeniler
            if e.code < 500 and e.code != 429:
                return False
        except Exception as e:
            print("bildirim hatasi:", type(e).__name__)
        time.sleep(3 + 5 * i)
    return False


if __name__ == "__main__":
    if not kurulu():
        print("Kurulum yapilmamis: UZMAN_BILDIRIM gizli kutusu bos."); sys.exit(1)
    import datetime
    sa = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)).strftime("%H.%M")
    sys.exit(0 if gonder("🔔 Deneme mesajı · " + sa, "Uzman bildirimleri çalışıyor. Bundan sonra önemli gelişmeler buradan gelecek.", "deneme-" + sa) else 1)
