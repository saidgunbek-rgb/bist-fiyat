# Eski kriz diplerinde hisselerin F/K ve PD/DD degeri: kriz-deger.json (bilanco-gecmis.yml calistirir, uzun.html okur)
# Piyasa degeri o gunun gercek degeridir (Is Yatirim HisseTekil: PD ve SERMAYE); bedelli artirimlarda fiyattan geriye hesap yanlis olur.
# Kar ve ozkaynak: bilanco-gecmis.json, dibe en yakin donem. Uydurma yok: eksik ya da tutmayan deger yazilmaz.
import concurrent.futures, datetime, json, sys, time

import karlilik_veri as kv

SURUM = 2
SURE = 25 * 60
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
AYLIK = {2023: "6.65 3.15 2.29 2.39 .04 3.92 9.49 9.09 4.75 3.43 3.28 2.93", 2024: "6.70 4.53 3.16 3.18 3.37 1.64 3.23 2.47 2.97 2.88 2.24 1.03", 2025: "5.03 2.27 2.46 3.00 1.53 1.37 2.06 2.04 3.23 2.55 .87 .89", 2026: "4.84 2.96 1.94 4.18 1.71 .99 1.78 1.84 1.84 2.58 1.11"}     # TUIK aylik TUFE %; yenileri TCMB sayfasindan
# 14.11.2024 kapanisinda yayimlanan F/K tablosundan (borsagundem.com.tr, 15.11.2024) 12 aylik kar, milyon TL; None: zararda.
# Sonradan degistirilmis bilancolari yakalamak icin: bizim hesap %6'dan cok saparsa o gun yayimlanan kullanilir.
YAYIN = {"ODAS": None, "DOHOL": 3294, "SAHOL": 7121, "TCELL": 43440, "TTKOM": 19843, "THYAO": 181937, "ENJSA": None, "AEFES": 19693, "ULKER": 6003, "TUPRS": 62823, "VESTL": None, "DOAS": 10465, "EKGYO": 3770, "PGSUS": 23128, "TAVHL": 8765, "OYAKC": 8245, "TTRAK": 9692, "MGROS": 6364, "KCHOL": 43531, "CCOLA": 20220, "EREGL": 18639, "ENKAI": 24276, "KRDMD": None, "TOASO": 12042, "ARCLK": 891, "ZOREN": 14245, "BRSAN": 1322, "FROTO": 51089, "BIMAS": 21542, "SISE": 18503, "PETKM": 19430, "ASELS": 11760}


def endeks(gerek=None):
    """{(yil, ay): TUFE seviyesi}, Aralik 2022 = 1. Tabloda olmayan ay gerekirse TCMB sayfasindan eklenir."""
    R = {(y, m): float(v) for y, t in AYLIK.items() for m, v in enumerate(t.split(), 1)}
    if gerek and gerek not in R:
        try:
            import re, urllib.request
            u = "https://www.tcmb.gov.tr/wps/wcm/connect/TR/TCMB+TR/Main+Menu/Istatistikler/Enflasyon+Verileri/Tuketici+Fiyatlari"
            h = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=40).read().decode("utf-8", "replace")
            for q in re.findall(r"(\d\d)-(\d{4})\s+(-?[\d.]+)\s+(-?[\d.]+)", re.sub(r"<[^>]+>", " ", h)):
                R.setdefault((int(q[1]), int(q[0])), float(q[3]))
        except Exception as e:
            print("tufe okunamadi", repr(e)[:80])
    C, c, y, m = {(2022, 12): 1.0}, 1.0, 2023, 1
    while (y, m) in R:
        c *= 1 + R[(y, m)] / 100
        C[(y, m)] = c
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    return C


def donem12(D, banka, y, p, son, C):
    """Son 12 ay kar ve ozkaynak, (y, p) gununun parasiyla. Is Yatirim'in sakladigi haller:
    enflasyon muhasebesinde ceyrek kari bir yil sonrasinin, yil sonu kari ve ozkaynagi bir sonraki yil sonunun (son yil: son bilanconun) parasiyladir;
    dovizle defter tutan sirketlerde (THYAO, EREGL...) yalniz 2024'ten beri yil sonlari boyledir, ceyrekler ilk aciklandigi gibidir."""
    t = enflasyonlu(D) and not banka
    g = lambda a, b: D.get("%d/%d" % (a, b)) or [None] * 3
    sonraki = lambda a: min((a + 1, 12), son)

    def ys(a):                       # yil sonu (a, 12): kendi gununun parasi
        n, o = g(a, 12)[:2]
        k = 1.0
        if not banka and (a >= 2022 if t else a >= 2024) and (a, 12) != son:
            k = C[sonraki(a)] / C[(a, 12)]
        return n and n / k, o and o / k
    if p == 12:
        return ys(y)
    a, b, e = ys(y - 1)[0], g(y, p)[0], g(y - 1, p)[0]
    o = g(y, p)[1]
    if None in (a, b, e):
        return None, o
    if t and y >= 2024:
        a *= C[(y, p)] / C[(y - 1, 12)]
        if (y + 1, p) <= son:
            b /= C[(y + 1, p)] / C[(y, p)]
    elif t and y == 2023:
        return None, o               # enflasyonlu ve enflasyonsuz bilanco karisir: hesaplanmaz
    return a + b - e, o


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


def bilanco_gunu(t):
    """t gununden onceki son ceyrek sonu"""
    y, m = int(t[:4]), int(t[5:7])
    p = (m - 1) // 3 * 3
    return (y, p) if p else (y - 1, 12)


def tepe_deger(D, banka, t, m, son, C):
    """Tepe gunundeki piyasa degeri m icin [donem, F/K, PD/DD]"""
    q = min(bilanco_gunu(t), son)
    if q[0] == 2023 and q[1] < 12 and enflasyonlu(D) and not banka:      # o yilin ara bilancolari enflasyonsuz: yil sonu bilancosu o gunun parasina cevrilir
        l, o = donem12(D, banka, 2023, 12, son, C)
        k = C[q] / C[(2023, 12)]
        l, o, ad = l and l * k, o and o * k, "2023/12"
    else:
        (l, o), ad = donem12(D, banka, q[0], q[1], son, C), "%d/%d" % q
    return [ad, None if not m or l is None else "z" if l <= 0 else round(m / l, 2) if m / l < 200 else None, round(m / o, 3) if m and o and o > 0 else None]


def bugunku(s, D, son, C):
    """[fiyat, F/K ("z": zararda), PD/DD]. Karlilik sayfasiyla ayni rakam (F/K orada resmi bilancodaki son 12 aydan hesaplanir);
    PD/DD = fiyat / hisse basina ozkaynak."""
    d, h = s["deger"], s["ham"]
    fk, df = d.get("fk") or {}, (d.get("defter") or {}).get("v")
    dd = h["fiyat"] / df if df and h.get("fiyat") else (d.get("pddd") or {}).get("v")
    v = "z" if fk.get("durum") == "zarar" else fk.get("v") if fk.get("durum") != "celisiyor" else None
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
    # ---- dipten sonraki tepe: bir sonraki buyuk dususe kadarki en yuksek kapanisin gunu ve piyasa degeri (bir kez alinir, "t" altinda saklanir)
    G, X = (oku("bist100.json", {}) or {}).get("stocks") or {}, (oku("dip-gecmis.json", {}) or {}).get("stocks") or {}
    HZ = [k["z"] for k in P["kat"]] + [P["simdi"]["z"]]
    TP = ham.setdefault("t", {})

    def dip_gunu(k, z, dip):
        r = (ham["h"].get(k) or {}).get(z)
        return r[0] if r else dip

    def tepe_al(i):
        k, z, dip = i
        f, a = KT[k][z], dip_gunu(k, z, dip)
        b, hedef = min(ileri(HZ[HZ.index(z) + 1], 15), ileri(P["simdi"]["z"], 15)), f[0] * f[1]
        if time.time() - T0 > SURE:
            return i, None, "sure"
        try:
            t, r = None, None
            w = [x for x in (G.get(k) or {}).get("d") or [] if a < x[0] <= b and x[4]]
            if w and G[k]["d"][0][0] <= ileri(a, 30):
                t = max(w, key=lambda x: x[4])[0]
            else:
                w = [x for x in (X.get(k) or {}).get("p") or [] if a < x[0] <= b]
                w = max(w, key=lambda x: x[1]) if w else None
                if w and X[k].get("bas", "9") <= a and G.get(k) and G[k]["d"]:
                    o = next((g[4] for g in G[k]["d"] if g[0] >= X[k]["f0"]), None)       # donus noktalari panelin fiyat duzeyine
                    if o and abs(w[1] * o / X[k]["c0"] / hedef - 1) < 0.02:
                        t = w[0]
            if not t:
                S = tekil(k, a, b)
                if len(S) < 0.5 * (gun(b) - gun(a)).days * 0.68:         # uzun aralik eksik gelirse parca parca
                    S, c = [], a
                    while c < b:
                        S += tekil(k, c, min(ileri(c, 89), b))
                        c = ileri(c, 90)
                        time.sleep(0.1)
                S = [x for x in S if x[3]]
                if not S:
                    return i, None, "bos cevap"
                r = max(S, key=lambda x: x[3])
                t = r[0]
            if not r and not ayni(k, z):
                r = next((x for x in reversed(tekil(k, ileri(t, -6), t)) if x[3]), None)
                if not r:
                    return i, None, "bos cevap"
            time.sleep(0.05)
            return i, [t, r and r[3]], None
        except Exception as e:
            return i, None, repr(e)[:90]

    oynak = lambda k: P["h"][k][3] >= 12 and k not in ("BRSAN", "HALKB", "VESTL")
    tis = [(k, z, dp) for k in P["h"] if not oynak(k) for ad, z, dp in KR if z in (KT.get(k) or {}) and (z not in TP.get(k, {}) or z == KR[-1][1])]
    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        for (k, z, dp), r, h in ex.map(tepe_al, tis):
            if r:
                TP.setdefault(k, {})[z] = r
            else:
                hata["tepe " + h] = hata.get("tepe " + h, 0) + 1
    print("tepe istenen", len(tis), "| bulunan", sum(len(v) for v in TP.values()))
    out, kon = {}, {}
    for k in P["h"]:
        D, S = (B["hisse"].get(k) or {}).get("d") or {}, K.get(k)
        if not D or not S:
            continue
        sn = ser(k)
        son = tuple(map(int, S["donem"].split("/")))
        C = endeks(son if son[0] >= 2023 else None)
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
            tp = TP.get(k, {}).get(z)
            if tp:                       # [gun, fiyat, donem, F/K, PD/DD]
                mt = f[0] * f[1] * sn if ayni(k, z) else tp[1]
                o[z].append([tp[0], round(f[0] * f[1], 2)] + tepe_deger(D, S.get("grup") == "UFRS", tp[0], mt, son, C))
            if n:
                kon.setdefault(k, {})[z] = [r, o[z], n]
        if o:
            out[k] = {"b": bugunku(S, D, son, C), "k": o}
            # suren krizde: endeks zirvesinden sonraki en dusuk kapanis ve hissenin kriz oncesi (endeks zirvesinden once 120 gun) tepesi [gun, dip, tepe gunu, tepe]
            z = P["simdi"]["z"]
            w = [(x[0], x[4]) for x in (G.get(k) or {}).get("d") or [] if x[4] and x[0] >= ileri(z, -120)]
            alt = min((x for x in w if x[0] > z), key=lambda x: x[1], default=None)
            ust = max((x for x in w if alt and x[0] <= min(ileri(z, 15), alt[0])), key=lambda x: x[1], default=None)
            if alt and ust and w[0][0] <= ileri(z, -60) and P["simdi"]["dus"] <= -20 and alt[1] < ust[1]:
                out[k]["d"] = [alt[0], round(alt[1], 2), ust[0], round(ust[1], 2)]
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
