# Eski kriz diplerinde hisselerin F/K ve PD/DD degeri: kriz-deger.json (bilanco-gecmis.yml calistirir, uzun.html okur)
# Piyasa degeri o gunun gercek degeridir (Is Yatirim HisseTekil: PD ve SERMAYE); bedelli artirimlarda fiyattan geriye hesap yanlis olur.
# Kar ve ozkaynak: bilanco-gecmis.json, dibe en yakin donem. Uydurma yok: eksik ya da tutmayan deger yazilmaz.
import concurrent.futures, datetime, json, sys, time

import karlilik_veri as kv

SURUM = 2
SURE = 12 * 60
T0 = time.time()
ORNEK = {}
gun = datetime.date.fromisoformat


def oku(f, y=None):
    try:
        return json.load(open(f, encoding="utf-8"))
    except Exception:
        return y


def ileri(t, n):
    return (gun(t) + datetime.timedelta(days=n)).isoformat()


def sayi(x):
    try:
        return float(x)
    except Exception:
        return None


def tekil(kod, a, b):
    f = lambda t: gun(t).strftime("%d-%m-%Y")
    j = kv.get_json("https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/Common/Data.aspx/HisseTekil?hisse=%s&startdate=%s&enddate=%s" % (kod, f(a), f(b)))
    out = []
    for x in j.get("value") or []:
        ORNEK.setdefault("kayit", x)
        t = datetime.datetime.strptime(x["HGDG_TARIH"], "%d-%m-%Y").date().isoformat()
        out.append([t] + [sayi(x.get(q)) for q in ("HGDG_KAPANIS", "HG_KAPANIS", "PD", "SERMAYE")])
    return sorted(r for r in out if r[1])


# Kriz (zirve) -> dibe en yakin bilanco donemi
DONEM = {"2007-10-15": (2008, 9), "2010-11-08": (2011, 9), "2013-05-22": (2013, 12), "2018-01-29": (2019, 3), "2020-01-21": (2019, 12),
         "2021-12-16": (2021, 9), "2023-01-02": (2023, 3), "2024-07-22": (2024, 9)}
# Is Yatirim gecmis karlari bir yil sonraki raporda enflasyona gore buyutulmus haliyle tutar. TUIK TUFE carpanlari ile o gunun parasina cevrilir.
A2322, A2423, E2524, E2409 = 1.64773, 1.44379, 1.3329, 1.35861
TUFE = {"2026/9": 1.2432}          # yil sonundan doneme kadar artis; yenileri TCMB sayfasindan okunur
# 14.11.2024 kapanisinda yayimlanan F/K tablosundan (borsagundem.com.tr, 15.11.2024) 12 aylik kar, milyon TL; None: zararda.
# Sonradan degistirilmis bilancolari yakalamak icin: bizim hesap %6'dan cok saparsa o gun yayimlanan kullanilir.
YAYIN = {"ODAS": None, "DOHOL": 3294, "SAHOL": 7121, "TCELL": 43440, "TTKOM": 19843, "THYAO": 181937, "ENJSA": None, "AEFES": 19693, "ULKER": 6003, "TUPRS": 62823, "VESTL": None, "DOAS": 10465, "EKGYO": 3770, "PGSUS": 23128, "TAVHL": 8765, "OYAKC": 8245, "TTRAK": 9692, "MGROS": 6364, "KCHOL": 43531, "CCOLA": 20220, "EREGL": 18639, "ENKAI": 24276, "KRDMD": None, "TOASO": 12042, "ARCLK": 891, "ZOREN": 14245, "BRSAN": 1322, "FROTO": 51089, "BIMAS": 21542, "SISE": 18503, "PETKM": 19430, "ASELS": 11760}


def tufe(y, p):
    a = "%d/%d" % (y, p)
    if a in TUFE:
        return TUFE[a]
    try:
        import re, urllib.request
        u = "https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Istatistikler/Enflasyon+Verileri/Tuketici+Fiyatlari"
        h = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=40).read().decode("utf-8", "replace")
        R = {(int(q[1]), int(q[0])): float(q[3]) for q in re.findall(r"(\d\d)-(\d{4})\s+(-?[\d.]+)\s+(-?[\d.]+)", re.sub(r"<[^>]+>", " ", h))}
        c = 1.0
        for m in range(1, p + 1):
            c *= 1 + R[(y, m)] / 100
        return c
    except Exception as e:
        print("tufe okunamadi", a, repr(e)[:80])


def enflasyonlu(D):
    """Sirket enflasyon muhasebesi uyguluyor mu (2022 sonu ozkaynagi sonradan buyutulmus mu)."""
    a, b = D.get("2022/12"), D.get("2023/3") or D.get("2023/6")
    return a[1] / b[1] > 1.25 if a and b and b[1] > 0 else True


def kriz_kar(k, D, z):
    """Donen: (12 aylik kar ya da None, ozkaynak, donem)"""
    y, p = DONEM[z]
    g = lambda a, b: D.get("%d/%d" % (a, b)) or [None] * 3
    t = enflasyonlu(D)
    if y == 2023 and t:
        n, o = g(2022, 12)[:2]
        return n and n / A2322, o and o / A2322, "2022/12"
    a, b, e = g(y - 1, 12)[0], g(y, p)[0], g(y - 1, p)[0]
    if p == 12:
        l = b
    elif None in (a, b, e):
        l = None
    elif y == 2024 and t:
        l = a / A2423 * E2409 + b / E2524 - e
    else:
        l = a + b - e
    return l, g(y, p)[1], "%d/%d" % (y, p)


def bugunku(s, D):
    """[fiyat, F/K ("z": zararda), PD/DD]. Enflasyon muhasebesinde donemler ayni paraya cevrilir."""
    d, h = s["deger"], s["ham"]
    dd, fk = (d.get("pddd") or {}).get("v"), d.get("fk") or {}
    y, p = map(int, s["donem"].split("/"))
    v = fk.get("v") or ("z" if fk.get("durum") == "zarar" else None)
    if v != "z" and p != 12 and dd and enflasyonlu(D):
        a, b, e = [(D.get("%d/%d" % q) or [None])[0] for q in ((y - 1, 12), (y, p), (y - 1, p))]
        c = tufe(y, p)
        if c and None not in (a, b, e):
            l = a * c + b - e
            v = dd * h["ozk"] / l if l > 0 else "z"
    return [h["fiyat"], v if v in (None, "z") else round(v, 2) if v < 200 else None, dd and round(dd, 3)]


def main():
    P, B, KT = oku("plan.json"), oku("bilanco-gecmis.json"), oku("plan-kat.json")
    if not P or not B or not KT:
        sys.exit("ana dosya eksik")
    KR = [[k["ad"], k["z"], k["d"]] for k in P["kat"] if k["z"] in DONEM]
    ham = oku("kriz-deger-ham.json", {}) or {}
    if ham.get("surum") != SURUM:
        ham = {"surum": SURUM, "h": {}}
    K = oku("karlilik.json", {}).get("stocks") or {}

    def ser(k, z=None):
        D = (B["hisse"].get(k) or {}).get("d") or {}
        q = "%d/%d" % DONEM[z] if z else (K.get(k) or {}).get("donem")
        return (D.get(q) or [None] * 3)[2]

    def ayni(k, z):
        a, b = ser(k), ser(k, z)
        return bool(a and b and abs(b / a - 1) < 0.002)

    # sermayesi hic degismeyende piyasa degeri = duzeltilmis fiyat x sermaye, sorgu gerekmez; birkaci yine de sorulup iki yol karsilastirilir
    is_ = [(k, z, d) for k in P["h"] for ad, z, d in KR if z in (KT.get(k) or {}) and not ham["h"].get(k, {}).get(z)
           and (not ayni(k, z) or k in ("THYAO", "GARAN", "AKBNK", "TCELL", "TTKOM", "PETKM"))]

    def al(i):
        k, z, d = i
        if time.time() - T0 > SURE:
            return i, None, "sure"
        for n in range(3):
            try:
                r = tekil(k, max(z, ileri(d, -30)), ileri(d, 30))
                time.sleep(0.1)
                return i, min(r, key=lambda x: x[1]) if r else None, "bos cevap"
            except Exception as e:
                h = repr(e)[:90]
                time.sleep(2 * (n + 1))
        return i, None, h

    hata = {}
    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        for (k, z, d), r, h in ex.map(al, is_):
            if not r:                 # bos cevap kaydedilmez, sonraki calismada yeniden sorulur
                hata[h] = hata.get(h, 0) + 1
            else:
                ham["h"].setdefault(k, {})[z] = r
    out, kon = {}, {}
    for k in P["h"]:
        D, S = (B["hisse"].get(k) or {}).get("d") or {}, K.get(k)
        if not D or not S:
            continue
        sn = ser(k)
        o = {}
        for ad, z, dip in KR:
            f = (KT.get(k) or {}).get(z)
            if not f:
                continue
            r = (ham["h"].get(k) or {}).get(z) or [dip, None, None, None, None]
            t, c, hg, pd, sr = r
            l, ozk, q = kriz_kar(k, D, z)
            bs = ser(k, z)
            n = []
            # iki bagimsiz yol: o gunku PD; sermaye hic degismediyse duzeltilmis fiyat x sermaye
            pd2 = f[0] * sn if ayni(k, z) else hg * bs if hg and bs else None
            m = pd2 if ayni(k, z) else pd or pd2
            if pd and pd2 and abs(pd / pd2 - 1) > 0.05:
                n.append("iki yol tutmuyor %.3f" % (pd / pd2))
                # donem arasinda bedelsiz: duzeltilmis fiyat x bugunku sermaye de ayni sonucu veriyorsa PD dogrudur; aciklanamayan fark yazilmaz
                m = pd if sn and abs(pd / (f[0] * sn) - 1) < 0.05 else pd2 if abs(pd / pd2 - 1) < 0.1 else None
            elif not pd and not pd2:
                n.append("piyasa degeri yok")
            if z == "2024-07-22" and k in YAYIN:
                w = YAYIN[k]
                if w is None:
                    l = -1
                elif not l or abs(l / (w * 1e6) - 1) > 0.06:
                    n.append("yayin %s, bizim %s" % (w, l and round(l / 1e6)))
                    l = w * 1e6
            fk = None if not m or l is None else "z" if l <= 0 else round(m / l, 2) if m / l < 200 else None
            o[z] = [t, round(f[0], 2), q, fk, round(m / ozk, 3) if m and ozk and ozk > 0 else None]
            if n:
                kon.setdefault(k, {})[z] = [r, o[z], n]
        if o:
            out[k] = {"b": bugunku(S, D), "k": o}
    j = {"kriz": KR, "hisse": out}
    print("istek", len(is_), "| hata", hata, "| hisse", len(out), "| uyari", sum(len(v) for v in kon.values()), "| sure %d" % (time.time() - T0))
    json.dump(ham, open("kriz-deger-ham.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    kon["_ornek"], kon["_hata"] = ORNEK, hata
    json.dump(kon, open("kriz-deger-kontrol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    es = oku("kriz-deger.json", {}) or {}
    if {k: es.get(k) for k in j} != json.loads(json.dumps(j)):
        j["updatedAt"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        json.dump(j, open("kriz-deger.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
