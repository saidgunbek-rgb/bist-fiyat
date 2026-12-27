# Yatirimci Plani "Uzun vade planim": endeksteki buyuk dususler + her dususun dibinden sonra hisselerin kac kat ciktigi. Cikti: plan.json
# plan.yml calistirir. Panelin dogrulanmis dosyalarini okur (bist100.json, analiz.json, dip-gecmis.json).
# 2022 oncesi icin hisselerin tam gecmisi BIR KEZ alinir: borsapy (2012+) ve Yahoo (2005+). Panel fiyatiyla ya da birbiriyle
# tutmayan bolum kullanilmaz, uydurulmaz. Hangi hissenin hangi tarihten beri dogrulandigi plan-kontrol.json'a yazilir.
import datetime, json, statistics, sys, time, urllib.request

SURUM = 2
ENAZ, ENAZ_ESKI = 60, 25     # bir donemde en az bu kadar hissenin verisi yoksa kac kat tablosu gosterilmez (eski yillarda hisse azdi)
# 2016 oncesi dususler: ad, zirve, endeks dibi, bir sonraki buyuk dususun zirvesi
ESKID = [["2006", "2006-02-27", "2006-06-26", "2007-07-23"], ["2007 yaz", "2007-07-23", "2007-08-16", "2007-10-15"],
         ["2008 krizi", "2007-10-15", "2008-11-20", "2010-11-08"], ["2011", "2010-11-08", "2011-11-23", "2013-05-22"],
         ["2013–14", "2013-05-22", "2014-03-03", "2018-01-29"]]
AD = {"2018": "2018 kur", "2020": "2020 pandemi", "2021": "2021 kur", "2026": "2026 fon krizi"}
# 2016 oncesi: gunluk veri panelde yok; tablo degerleri (dusus %, zirveden yeni zirveye ay, zirve tarihi)
ESKI = [["2006", 33.1, 14, "2006-02-26"], ["2007 yaz", 20.0, 2.5, "2007-07-23"], ["2008 krizi", 63.5, 30, "2007-10-15"],
        ["2011", 30.6, 24, "2010-11-08"], ["2013–14", 34.3, 46.8, "2013-05-22"]]


def oku(f, y=None):
    try:
        return json.load(open(f, encoding="utf-8"))
    except Exception as e:
        print(f, "okunamadi:", e)
        return y


def gun(s):
    return datetime.date.fromisoformat(s)


def haftalik(S):
    """Cizim icin: 5 gunde bir + dip + son. S: [[ay, yuzde],...]"""
    m = min(range(len(S)), key=lambda i: S[i][1])
    ix = sorted(set(range(0, len(S), 5)) | {m, len(S) - 1})
    return [S[i] for i in ix], S[m]


def donem(X, T, i, j):
    z = X[T[i]]
    S = [[round((gun(T[q]) - gun(T[i])).days / 30.4, 2), round(min(100 * (X[T[q]] / z - 1), 0), 2)] for q in range(i, j + 1)]
    p, d = haftalik(S)
    dt = min(range(i, j + 1), key=lambda q: X[T[q]])
    return {"z": T[i], "d": T[dt], "r": T[j], "dus": d[1], "dipay": d[0], "ay": S[-1][0], "p": p}


def dususler(X, esik=-20):
    """Zirveden %20 ve uzeri dususler + son zirveden bugune."""
    T = sorted(X)
    out, pk = [], 0
    for q in range(1, len(T)):
        if X[T[q]] >= X[T[pk]]:
            if min(X[T[i]] for i in range(pk, q + 1)) / X[T[pk]] - 1 <= esik / 100:
                out.append(donem(X, T, pk, q))
            pk = q
    return out, donem(X, T, pk, len(T) - 1)


def yahoo(sembol):
    u = "https://query%d.finance.yahoo.com/v8/finance/chart/%s?period1=1104537600&period2=%d&interval=1d"
    for i in range(3):
        try:
            q = urllib.request.Request(u % (1 + i % 2, sembol, int(time.time())), headers={"User-Agent": "Mozilla/5.0"})
            r = json.load(urllib.request.urlopen(q, timeout=40))["chart"]["result"][0]
            return {datetime.datetime.fromtimestamp(t + 10800, datetime.timezone.utc).date().isoformat(): float(c)
                    for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c and c > 0}
        except Exception as e:
            hata = repr(e)[:90]
            time.sleep(4 * (i + 1))
    raise RuntimeError(hata)


def bpy(kod, endeks=False):
    import borsapy as bp
    df = (bp.Index if endeks else bp.Ticker)(kod).history(period="max")
    return {str(t)[:10]: float(r["Close"]) for t, r in df.iterrows() if r.get("Close") and r["Close"] > 0}


def ekle(S, y, sicrama):
    """S: dogrulanmis {tarih: kapanis}. y: aday kaynak. Ortak gunlerde (yil yil) ayni duzeydeyse y'nin daha eski bolumu eklenir. Donen: (S, sebep)"""
    ilk = min(S)
    ort = sorted(t for t in y if t in S)
    if min(y) >= ilk:
        return S, "daha eski veri yok"
    if len(ort) < 60:
        return S, "ortak gun az"
    ilkler = ort[:120]                        # eklenecek yerin hemen ustu esas alinir
    o = statistics.median(y[t] / S[t] for t in ilkler)
    if sum(abs(y[t] / S[t] / o - 1) < 0.03 for t in ilkler) < 0.9 * len(ilkler):
        return S, "duzey tutmuyor"
    T = sorted(t for t in y if t <= ort[0])
    kirik = max((q for p, q in zip(T, T[1:]) if abs(y[q] / y[p] - 1) > sicrama or (gun(q) - gun(p)).days > 25), default="")
    yeni = {t: y[t] / o for t in T if t < ilk and t >= kirik}
    return dict(yeni, **S), "tamam" if not kirik else "sicrama/bosluk " + kirik


def endeks_eski(X):
    """2005-2016 endeks: karsilastirma cizgileri (yalniz bilinen dusus oraniyla tutan donem) ve kac kat satiri."""
    S, notlar = dict(X), []
    for ad, fn in (("borsapy", lambda: bpy("XU100", True)), ("yahoo", lambda: yahoo("XU100.IS"))):
        try:
            y = fn()
            if y and max(y.values()) / min(y.values()) > 0:
                # 2020'de endeksten iki sifir atildi: eski gunler 100 kat buyuk gelmisse duzeltilir
                T = sorted(y)
                for p, q in zip(T, T[1:]):
                    if 0.008 < y[q] / y[p] < 0.0125:
                        y = {t: v / 100 if t <= p else v for t, v in y.items()}
                S, n = ekle(S, y, 0.25)
                notlar.append("%s: %s, ilk gun %s" % (ad, n, min(S)))
        except Exception as e:
            notlar.append("%s: %s" % (ad, repr(e)[:90]))
    print("eski endeks", notlar)
    E = {}
    if min(S) < X0(X):
        s = {t: v for t, v in S.items() if t < "2018-01-20"}
        D, son = dususler(s, -19.5)
        for isim, dus, ay, z in ESKI:
            e = [x for x in D + [son] if abs((gun(x["z"]) - gun(z)).days) <= 12 and abs(-x["dus"] - dus) <= 1.5 and abs(x["ay"] - ay) <= 1.5]
            if e:
                c = S[e[0]["d"]]
                bit = next(q[3] for q in ESKID if q[0] == isim)
                E[isim] = dict(e[0], ad=isim, taban=c, tepe=round(max(v for t, v in S.items() if e[0]["d"] < t <= ileri(bit, 3)) / c, 2))
    print("dogrulanan eski donem:", list(E))
    return [E[q[0]] for q in ESKID if q[0] in E], notlar


def X0(X):
    return min(X)


def ileri(t, n):
    return (gun(t) + datetime.timedelta(days=n)).isoformat()


BOZUK = {}


def tam_gecmis(kod, panel):
    """Panel fiyat duzeyinde olabildigince eski gunluk seri. Donen: ([(tarih, kapanis)], not, kaynaklarin hepsi cevap verdi mi)"""
    S, notlar, cevap = {r[0]: r[4] for r in panel if r[4]}, [], True
    for ad, fn in (("borsapy", lambda: bpy(kod)), ("yahoo", lambda: yahoo(kod + ".IS"))):
        if BOZUK.get(ad, 0) >= 4:        # kaynak ust uste cevap vermiyorsa bugun birakilir, yarin yeniden denenir
            notlar.append(ad + ": bugun cevap vermiyor")
            cevap = False
            continue
        try:
            y = fn()
            BOZUK[ad] = 0
            S, n = ekle(S, y, 0.30) if y else (S, "bos")
        except Exception as e:
            BOZUK[ad] = BOZUK.get(ad, 0) + 1
            n, cevap = repr(e)[:90], False
        notlar.append(ad + ": " + n)
    return sorted(S.items()), "; ".join(notlar), cevap


def pencere(z, d):
    """Dibin arandigi ilk gun: endeks dibinden 30 gun once, ama dusus baslamadan (zirveden) once degil."""
    return max(z, ileri(d, -30))


def kat_hesap(S, z, d, bit):
    """S: [(tarih, kapanis)]. Hissenin endeks dibine en cok 30 gun uzaktaki kendi dibi -> bir sonraki buyuk dususe kadarki en yuksek kapanisi."""
    bas = pencere(z, d)
    if not S or S[0][0] > bas:
        return None
    w = [x for x in S if bas <= x[0] <= ileri(d, 30)]
    if not w:
        return None
    lo = min(w, key=lambda x: x[1])
    h = [x[1] for x in S if lo[0] < x[0] <= ileri(bit, 15)]
    return (lo[1], max(h)) if h else None


def katlar(H, dip, X, D, simdi, onc, eski):
    """Donen: (kac kat tablolari, saklanan kayit {kod: {donem zirvesi: [dip fiyati, tepe kati]}}, kontrol)"""
    A = {k: dict(v) for k, v in (onc or {}).items() if k in H}
    bugun = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    DN = [(q[0], q[1], q[2], q[3]) for q in ESKID if q[1] < D[0]["z"]] if D else []
    DN += [(x["ad"], x["z"], x["d"], D[i + 1]["z"] if i + 1 < len(D) else simdi["z"]) for i, x in enumerate(D)]
    kon, cek = {}, 0
    for k, d in H.items():
        P = [(r[0], r[4]) for r in d if r[4]]
        a = A.setdefault(k, {})
        if a.get("v") != SURUM:          # hesap kurali degisti: bastan hesaplanir
            a.clear()
            a["v"] = SURUM
        rf = dict(P)
        # bolunme olursa saklanan dip fiyatlari panelin yeni duzeyine tasinir
        if a.get("rt") in rf and a.get("rf"):
            c = rf[a["rt"]] / a["rf"]
            if abs(c - 1) > 0.02:
                for q in DN:
                    if q[1] in a:
                        a[q[1]][0] *= c
        onceki = []
        for ad, z, dp, bit in DN:
            if pencere(z, dp) >= P[0][0]:
                r = kat_hesap(P, z, dp, bit)
                if r:
                    a[z] = [r[0], round(r[1] / r[0], 3)]
            else:
                onceki.append((z, dp, bit))
        if onceki and not a.get("tam") and a.get("den") != bugun:
            S, n, cevap = tam_gecmis(k, d)
            a["den"], a["not"], a["bas"] = bugun, n, S[0][0]
            cek += 1
            if S[0][0] < P[0][0] or cevap:
                for z, dp, bit in onceki:
                    r = kat_hesap(S, z, dp, bit)
                    if r:
                        a[z] = [r[0], round(r[1] / r[0], 3)]
                if cevap:
                    a["tam"] = 1
            time.sleep(0.5)
        g = dip.get(k)
        # dip-gecmis.json bu hissenin eski fiyatini kaynaklar tutmadigi icin kesmisse o tarihten onceki donemler kullanilmaz
        if g and g.get("bas", "") > "2016-12-30" and a.get("bas") and g["bas"] > ileri(a["bas"], 200):
            for z, dp, bit in onceki:
                if pencere(z, dp) < g["bas"] and a.pop(z, None):
                    print(k, z, "kaynaklar tutmuyor, kullanilmadi")
        if g and g.get("p") and not a.get("tam"):        # gecmis alinamadiysa panelin donus noktalari
            j = next((r for r in P if r[0] >= g["f0"]), None)
            if j:
                S = [(p[0], p[2] * j[1] / g["c0"]) for p in g["p"] if p[0] < j[0]] + [r for r in P if r[0] >= j[0]]
                for z, dp, bit in onceki:
                    r = kat_hesap(S, z, dp, bit)
                    if z not in a and r and r[1] > r[0]:
                        a[z] = [r[0], round(r[1] / r[0], 3)]
        a["rt"], a["rf"] = P[-1]
        kon[k] = {"bas": a.get("bas"), "not": a.get("not"), "tam": bool(a.get("tam"))}
    if cek:
        print("tam gecmis istenen hisse:", cek, "| tamam:", sum(1 for v in A.values() if v.get("tam")))
    out, son = [], X[max(X)]
    EX = {e["ad"]: e for e in eski}
    for ad, z, dp, bit in DN:
        L = [[k, round(a[z][1], 2), round(H[k][-1][4] / a[z][0], 2)] for k, a in A.items() if z in a]
        if len(L) < (ENAZ if z >= D[0]["z"] else ENAZ_ESKI):
            print(ad, "kac kat: yalniz", len(L), "hisse, gosterilmiyor")
            continue
        L.sort(key=lambda r: -r[1])
        x = None
        if dp in X:
            x = [round(max(v for t, v in X.items() if dp < t <= bit) / X[dp], 2), round(son / X[dp], 2)]
        elif ad in EX:
            x = [EX[ad]["tepe"], round(son / EX[ad]["taban"], 2)]
        out.append({"ad": ad, "z": z, "d": dp, "x": x, "tek": dp < "2012-07-01", "l": L})
    return out, A, kon


def ema(P, n):
    k, e = 2 / (n + 1), P[0]
    for x in P[1:]:
        e = x * k + e * (1 - k)
    return e


def ozet(b, K):
    """uzun.html icin hisse basina kucuk ozet: [ad, trend (50 ve 200 gunluk ustel ortalamanin ustunde), 3 aylik getiri %, son 750 gunde %9+ hareket sayisi, endeks]"""
    out = {}
    for k, v in b["stocks"].items():
        c = [r[4] for r in v.get("d") or [] if r[4]]
        if len(c) < 65:
            continue
        e = (K.get(k) or {}).get("endeks") or []
        out[k] = [v.get("ad") or (b.get("adlar") or {}).get(k) or "", None if len(c) < 200 else int(c[-1] > ema(c, 50) and c[-1] > ema(c, 200)),
                  round((c[-1] / c[-64] - 1) * 100, 2), sum(abs(c[i] / c[i - 1] - 1) >= 0.09 for i in range(max(1, len(c) - 750), len(c))),
                  30 if "BIST30" in e else 50 if "BIST50" in e else 100]
    return out


def main():
    b, a = oku("bist100.json"), oku("analiz.json")
    if not b or not a:
        sys.exit("ana dosya eksik")
    onc = oku("plan.json", {}) or {}
    ham = oku("plan-kat.json", {}) or {}
    dip = (oku("dip-gecmis.json", {}) or {}).get("stocks") or {}
    uy = set(b.get("liste") or b["stocks"])
    H = {k: v["d"] for k, v in b["stocks"].items() if k in uy and v.get("d")}
    X = {r[0]: float(r[4]) for r in a["endeks"]["XU100"]["d"] if r[4]}
    D, simdi = dususler(X)
    for x in D:
        x["ad"] = AD.get(x["z"][:4], x["z"][:4])
    eski, den = onc.get("eski") or [], onc.get("eskiDeneme", "")
    enot = (oku("plan-kontrol.json", {}) or {}).get("endeks")
    bug = datetime.datetime.now(datetime.timezone.utc)
    if not eski and den != bug.date().isoformat():
        eski, enot = endeks_eski(X)
        den = bug.date().isoformat()
    kat, ham2, kon = katlar(H, dip, X, D, simdi, ham, eski)
    T = [t for t in sorted(X) if t >= "2017-06-01"]
    uz = [T[i] for i in range(0, len(T), 5)]
    uz = sorted(set(uz) | {T[-1]} | {x[q] for x in D + [simdi] for q in ("z", "d", "r")})
    j = {"updatedAt": bug.strftime("%Y-%m-%dT%H:%M:%SZ"), "veri": b.get("updated"), "tablo": [[x[0], x[1], x[2]] for x in ESKI], "dus": D,
         "simdi": simdi, "eski": eski, "eskiDeneme": den, "uzun": [[t, round(X[t], 1)] for t in uz], "kat": kat,
         "h": ozet(b, (oku("karlilik.json", {}) or {}).get("stocks") or {})}
    json.dump({"endeks": enot, "hisse": kon}, open("plan-kontrol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    json.dump(ham2, open("plan-kat.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    ayni = {k: v for k, v in onc.items() if k != "updatedAt"} == {k: v for k, v in json.loads(json.dumps(j)).items() if k != "updatedAt"}
    if not ayni:
        json.dump(j, open("plan.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("degisti" if not ayni else "ayni", "| dusus", [(x["ad"], x["dus"], x["ay"]) for x in D], "| simdi", simdi["dus"], simdi["ay"],
          "| kac kat", {x["ad"]: len(x["l"]) for x in kat})


if __name__ == "__main__":
    main()
