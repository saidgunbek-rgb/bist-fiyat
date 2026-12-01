# Fon sabah tahmini: TEFAS'in o gunku fiyati aciklanmadan once, fonun TL fiyatinin tahmini.
# Yontem: fonun gecmis gunluk getirisi, onceki islem gununun piyasa getirileriyle (BIST100, Nasdaq-100, S&P500, USDTRY, tema ETF'leri)
# istatistiksel olarak eslenir (en fazla 3 faktor, en kucuk kareler). Fiyat tarihi D, D'den onceki son islem gununun kapanisini yansitir.
# Her fon icin "gecmis testi" yapilir (katsayilar son 30 gune BAKMADAN bulunur, o 30 gunde sapma olculur);
# test tutmazsa tahmin YAZILMAZ. TEFAS gercek fiyati gelince sayfa tahmini kendiliginden gizler. Yapay zeka kullanilmaz.
import json, time, datetime, math, urllib.request
from concurrent.futures import ThreadPoolExecutor

SIMDI = datetime.datetime.utcnow() + datetime.timedelta(hours=3)
BUGUN = SIMDI.strftime("%Y-%m-%d")
KONTROL = {"zaman": SIMDI.strftime("%Y-%m-%d %H:%M"), "faktor": {}, "fonlar": {}}
FAKTOR = ["XU100.IS", "^NDX", "^GSPC", "TRY=X", "XLE", "SOXX", "XLV", "CIBR", "GLD", "MOO", "BOTZ", "IGV", "VGK", "BLOK", "ESPO", "XLF", "XLK", "SLV", "EEM", "IBB", "XLY", "XLI", "XLU", "XLP", "ICLN", "ITA", "URA", "SMH"]
GECIKME = [0, 1, 2, 3]   # faktor oturumu, fiyat tarihinden kac oturum once alinacak (her fon icin veriden secilir)
TEST_GUN = 20; EGITIM_GUN = 40; MAX_FAKTOR = 3

def oku(ad, v):
    try:
        return json.load(open(ad, encoding="utf-8"))
    except Exception:
        return v

def yahoo(sembol):
    u = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=1y&interval=1d" % sembol.replace("^", "%5E")
    err = ""
    for _ in range(3):
        try:
            rq = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            r = json.load(urllib.request.urlopen(rq, timeout=25))["chart"]["result"][0]
            out = {}
            for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]):
                if c:
                    out[(datetime.datetime.utcfromtimestamp(t) + datetime.timedelta(hours=3)).strftime("%Y-%m-%d")] = float(c)
            return sembol, out
        except Exception as e:
            err = repr(e)[:80]; time.sleep(2)
    KONTROL["faktor"][sembol] = "HATA " + err
    return sembol, {}

def getiri(seri):
    ks = sorted(seri)
    return {ks[i]: seri[ks[i]] / seri[ks[i - 1]] - 1 for i in range(1, len(ks))}

def onceki_oturum(srt, L):   # L tarihinden onceki son oturum gunu
    ok = [d for d in srt if d < L]
    return ok[-1] if ok else None

def geri(srt, L, n):   # L tarihinden n oturum once
    d = L
    for _ in range(n):
        d = onceki_oturum(srt, d)
        if not d:
            return None
    return d

def sonraki_haftaici(t):
    d = datetime.date.fromisoformat(t) + datetime.timedelta(days=1)
    while d.weekday() >= 5:
        d += datetime.timedelta(days=1)
    return d.isoformat()

def ols(X, y):   # sabit terimsiz en kucuk kareler (<=3 degisken)
    n = len(X[0]); A = [[sum(r[i] * r[j] for r in X) for j in range(n)] for i in range(n)]
    b = [sum(r[i] * yy for r, yy in zip(X, y)) for i in range(n)]
    for i in range(n):
        A[i][i] += 1e-9
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(A[r][i]))
        if abs(A[p][i]) < 1e-14:
            return None
        A[i], A[p] = A[p], A[i]; b[i], b[p] = b[p], b[i]
        for r in range(i + 1, n):
            f = A[r][i] / A[i][i]
            for c in range(i, n):
                A[r][c] -= f * A[i][c]
            b[r] -= f * b[i]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (b[i] - sum(A[i][j] * x[j] for j in range(i + 1, n))) / A[i][i]
    return x

def sse(X, y, w):
    return sum((yy - sum(a * b for a, b in zip(r, w))) ** 2 for r, yy in zip(X, y))

def sec(rows, y, adaylar):
    secili = []; en = sum(v * v for v in y)
    while len(secili) < MAX_FAKTOR:
        iyi = None
        for f in adaylar:
            if f in secili or f.split("@")[0] in [g.split("@")[0] for g in secili]:
                continue
            X = [[r[g] for g in secili + [f]] for r in rows]
            w = ols(X, y)
            if w is None:
                continue
            s = sse(X, y, w)
            if iyi is None or s < iyi[0]:
                iyi = (s, f)
        if iyi is None or iyi[0] > 0.95 * en:
            break
        secili.append(iyi[1]); en = iyi[0]
    return secili

def korelasyon(a, b):
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    s = math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) or 1e-12
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / s

def ana():
    H = oku("fonlar.json", {}).get("fonlar", [])
    T = oku("yabanci.json", {}).get("fonlar", [])
    FON = {f["k"]: ("hisse", f) for f in H}
    FON.update({f["k"]: ("tema", f) for f in T})
    GUN = dict(oku("fon-seri.json", {}).get("gun", {}))
    GUN.update(oku("yabanci-seri.json", {}).get("gun", {}))
    ESKI = oku("fon-tahmin.json", {})
    with ThreadPoolExecutor(6) as ex:
        Y = dict(ex.map(yahoo, FAKTOR))
    def kapandi(f, d):   # oturum tamamlandi mi? (TR saati; kis saatinde ABD kapanisi 00:00)
        dt = datetime.datetime.fromisoformat(d)
        if f == "XU100.IS":
            kap = dt + datetime.timedelta(hours=18, minutes=30)
        else:
            kap = dt + datetime.timedelta(days=1, minutes=30)
        return SIMDI >= kap
    Y = {f: {d: v for d, v in s.items() if kapandi(f, d)} for f, s in Y.items()}
    FR = {f: getiri(s) for f, s in Y.items() if len(s) > 60}
    for f in FAKTOR:
        KONTROL["faktor"].setdefault(f, "ok" if f in FR else "veri yok")
    srt = {f: sorted(FR[f]) for f in FR}
    sonuc = {}
    for k, (tur, F) in FON.items():
        kt = KONTROL["fonlar"].setdefault(k, {"tur": tur})
        fs = {d: v for d, v in (GUN.get(k) or [])}
        fk = sorted(fs)
        t0 = F.get("d1_tarih") or ""
        if len(fk) < 60 or not F.get("fiyat") or not t0:
            kt["durum"] = "fiyat gecmisi yetersiz"; continue
        satir = []   # (etiket, fon getirisi, {faktor: getiri})
        for i in range(1, len(fk)):
            L = fk[i]; r = fs[L] / fs[fk[i - 1]] - 1
            if abs(r) > 0.25:
                continue
            fx = {}
            for f in FR:
                for g_ in GECIKME:
                    d = geri(srt[f], L, g_ + 1)
                    if d:
                        fx[f + "@" + str(g_)] = FR[f][d]
            if len(fx) == len(FR) * len(GECIKME):
                satir.append((L, r, fx))
        satir = satir[-(EGITIM_GUN + TEST_GUN):]
        if len(satir) < EGITIM_GUN + TEST_GUN - 5:  # seri ~70 gun
            kt["durum"] = "ortak gun yetersiz (%d)" % len(satir); continue
        egit, test = satir[:-TEST_GUN], satir[-TEST_GUN:]
        ad = list(satir[0][2])
        sec_f = sec([r[2] for r in egit], [r[1] for r in egit], ad)
        if not sec_f:
            kt["durum"] = "anlamli faktor bulunamadi"; continue
        w = ols([[r[2][f] for f in sec_f] for r in egit], [r[1] for r in egit])
        e = [sum(a * r[2][f] for a, f in zip(w, sec_f)) * 100 for r in test]; a_ = [r[1] * 100 for r in test]
        mae = sum(abs(x - y) for x, y in zip(e, a_)) / len(e)
        sd = math.sqrt(sum((y - sum(a_) / len(a_)) ** 2 for y in a_) / len(a_)) or 1e-9
        kor = korelasyon(e, a_)
        kt.update({"faktor": sec_f, "mae": round(mae, 3), "kor": round(kor, 3), "sd": round(sd, 3)})
        if kor < 0.85 or mae > 0.5 * sd:
            kt["durum"] = "gecmis testi tutmadi, tahmin yazilmadi"; continue
        # uretim katsayilari: tum satirlarla
        w = ols([[r[2][f] for f in sec_f] for r in satir], [r[1] for r in satir])
        N = sonraki_haftaici(t0)
        sinir = sonraki_haftaici(BUGUN) if SIMDI.hour >= 18 else BUGUN   # aksam turunda ertesi sabahki etiket de hesaplanir
        if N > sinir:
            kt["durum"] = "yeni etiket henuz beklenmiyor (%s)" % N; continue
        g = 0.0
        for a, f in zip(w, sec_f):
            fa, ga = f.split("@"); n_ = int(ga) + 1
            v0 = geri(srt[fa], t0, n_); vN = geri(srt[fa], N, n_)
            bek = datetime.date.fromisoformat(N)
            for _ in range(n_):
                bek -= datetime.timedelta(days=1)
                while bek.weekday() >= 5:
                    bek -= datetime.timedelta(days=1)
            if not v0 or not vN or vN < bek.isoformat():
                g = None; break
            g += a * sum(FR[fa][d] for d in srt[fa] if v0 < d <= vN)
        if g is None:
            kt["durum"] = "faktor oturumu henuz kapanmadi/yok"; continue
        sonuc[k] = {"t": N, "t0": t0, "f0": F["fiyat"], "p": round(F["fiyat"] * (1 + g), 6), "g": round(g * 100, 2), "mae": round(mae, 2), "fk": sec_f, "tur": tur}
        kt["durum"] = "tahmin yazildi"
    gecmis = ESKI.get("gecmis", {})
    for k, v in ESKI.get("fonlar", {}).items():
        fs = {d: x for d, x in (GUN.get(k) or [])}
        if v["t"] in fs and v["t0"] in fs:
            gecmis.setdefault(v["t"], {})[k] = {"tahmin": v["g"], "gercek": round((fs[v["t"]] / fs[v["t0"]] - 1) * 100, 2)}
    for d in sorted(gecmis)[:-30]:
        gecmis.pop(d)
    json.dump({"guncel": KONTROL["zaman"], "fonlar": sonuc, "gecmis": gecmis}, open("fon-tahmin.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(KONTROL, open("fon-tahmin-kontrol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    import collections
    print(len(FON), "fon,", len(sonuc), "tahmin;", dict(collections.Counter(v.get("durum") for v in KONTROL["fonlar"].values())))

if __name__ == "__main__":
    ana()
