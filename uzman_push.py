#!/usr/bin/env python3
"""Panelin kendi bildirimi (Web Push). Yalniz panelin sahibinin telefonuna gider.
UZMAN_BILDIRIM gizli kutusunda (GitHub Secrets) panelin urettigi sifre durur: {"d": ozel anahtar, "p": acik anahtar, "s": telefonun adresi}.
Sifre hicbir dosyaya ya da kayda yazilmaz. Yoksa bildirim gonderilmez, bot calismaya devam eder."""
import base64, hashlib, hmac, json, os, struct, sys, time, urllib.error, urllib.parse, urllib.request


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


def gonder(baslik, metin, kimlik, soru=""):
    """True: gonderildi. Hata ayrintisinda adres ya da anahtar yazilmaz."""
    try:
        a = json.loads(b64d("".join(os.environ["UZMAN_BILDIRIM"].split())))
        s = a["s"]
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
