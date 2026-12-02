# Fon sabah tahmini: TEFAS'in o gunku fiyati aciklanmadan once, fonun TL fiyatinin tahmini.
# Yontem: fonun gecmis gunluk getirisi, onceki islem gununun piyasa getirileriyle (BIST100, Nasdaq-100, S&P500, USDTRY, tema ETF'leri)
# istatistiksel olarak eslenir (en fazla 3 faktor, en kucuk kareler). Fiyat tarihi D, D'den onceki islem gununu yansitir (hisse fonu: BIST kapanisi; tematik: o gun TR fiyatlama saatindeki ABD fiyati).
# Her fon icin "gecmis testi" yapilir (katsayilar son 20 gune BAKMADAN bulunur, o 20 gunde sapma olculur);
# test tutmazsa tahmin YAZILMAZ. TEFAS gercek fiyati gelince sayfa tahmini kendiliginden gizler. Yapay zeka kullanilmaz.
import json, time, datetime, math, urllib.request
from concurrent.futures import ThreadPoolExecutor

SIMDI = datetime.datetime.utcnow() + datetime.timedelta(hours=3)
BUGUN = SIMDI.strftime("%Y-%m-%d")
KONTROL = {"zaman": SIMDI.strftime("%Y-%m-%d %H:%M"), "faktor": {}, "fonlar": {}}
FAKTOR_H = ["XU100.IS", "^NDX", "^GSPC", "TRY=X", "XLE", "SOXX", "XLV", "CIBR", "GLD", "MOO", "BOTZ", "IGV", "VGK", "BLOK", "ESPO", "XLF"]   # hisse fonlari: gunluk kapanis
ABD = ["^NDX", "^GSPC", "QQQ", "XLK", "SMH", "SOXX", "XLV", "IBB", "CIBR", "GLD", "SLV", "MOO", "BOTZ", "IGV", "VGK", "EEM", "BLOK", "ESPO", "XLF", "XLE", "XLI", "ITA", "ICLN", "URA"]
# Tematik fonlarin TL fiyati, Turkiye'de fiyatlama saatindeki (ABD acilisi civari) yabanci fiyatlari yansitir;
# bu yuzden ABD faktorleri iki bicimde denenir: a = gunluk acilis, s = acilistan ~1 saat sonraki fiyat (saatlik ilk mum kapanisi).
ASYA = ["^TWII", "^KS11", "^N225", "^HSI", "000001.SS", "^BSESN"]          # gunluk kapanis (TR sabahi kesinlesir)
AVRUPA = ["^STOXX50E", "^GDAXI", "^FTSE", "^FCHI", "ASML.AS"]          # gunluk kapanis + TR 18:00 civari fiyat (e)
# Asya/Avrupa faktorleri YALNIZCA ABD faktorleriyle gecmis testini gecemeyen tematik fonlarda ek deneme olarak kullanilir;
# ABD faktorleriyle gecen fonlarin tahmini hic degismez.
TEST_GUN = 20; EGITIM_GUN = 40; MAX_FAKTOR = 3

def oku(ad, v):
    try:
        return json.load(open(ad, encoding="utf-8"))
    except Exception:
        return v


def yahoo(arg):
    sembol, aralik = arg
    rng = "1y" if aralik == "1d" else "6mo"
    u = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=%s&interval=%s&events=split" % (sembol.replace("^", "%5E"), rng, "1h" if aralik == "1hE" else aralik)
    err = ""
    for _ in range(3):
        try:
            rq = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            r = json.load(urllib.request.urlopen(rq, timeout=25))["chart"]["result"][0]
            q = r["indicators"]["quote"][0]; ts = r["timestamp"]; gmt = int(r.get("meta", {}).get("gmtoffset") or 10800)
            bol = [(int(sp["date"]), sp["numerator"] / sp["denominator"]) for sp in (r.get("events", {}).get("splits", {}) or {}).values() if sp.get("denominator")]
            def duz(t, v):   # bolunme oncesi fiyatlari bolunme sonrasina cevir
                for sd, kat in bol:
                    if t < sd and kat:
                        v = v / kat
                return v
            out = {}
            for t, o, c in zip(ts, q["open"], q["close"]):
                if not o or not c:
                    continue
                if aralik == "1d":
                    d = datetime.datetime.utcfromtimestamp(t + gmt).strftime("%Y-%m-%d")
                    out[d] = (duz(t, float(o)), duz(t, float(c)))
                elif aralik == "1hE":   # Avrupa: 14:00 UTC mumu (TR 17:00-18:00) kapanisi
                    u_ = datetime.datetime.utcfromtimestamp(t)
                    if u_.hour == 14:
                        out[u_.strftime("%Y-%m-%d")] = (duz(t, float(o)), duz(t, float(c)))
                else:   # saatlik: her gunun ilk mumunun kapanisi
                    d = datetime.datetime.utcfromtimestamp(t).strftime("%Y-%m-%d")
                    if d not in out:
                        out[d] = (duz(t, float(o)), duz(t, float(c)))
            return arg, out
        except Exception as e:
            err = repr(e)[:80]; time.sleep(2)
    KONTROL["faktor"][sembol + "/" + aralik] = "HATA " + err
    return arg, {}

def getiri(seri):
    ks = sorted(seri); out = {}
    for i in range(1, len(ks)):
        r = seri[ks[i]] / seri[ks[i - 1]] - 1
        out[ks[i]] = 0.0 if abs(r) > 0.3 else r   # bolunme/veri hatasi korumasi
    return out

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
            if f in secili or f.split(":")[0] in [g.split(":")[0] for g in secili]:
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
    istek = [(f, "1d") for f in sorted(set(FAKTOR_H + ABD + ASYA + AVRUPA))] + [(f, "1h") for f in ABD] + [(f, "1hE") for f in AVRUPA]
    with ThreadPoolExecutor(6) as ex:
        Y = dict(ex.map(yahoo, istek))
    def tamam(f, tip, d):   # o gunun degeri kesinlesti mi? (TR saati)
        dt = datetime.datetime.fromisoformat(d)
        if tip == "k" and f in ASYA:
            kap = dt + datetime.timedelta(hours=10)
        elif tip == "k" and f in AVRUPA:
            kap = dt + datetime.timedelta(hours=20)
        elif tip == "e":
            kap = dt + datetime.timedelta(hours=18, minutes=15)
        elif tip == "k":
            kap = dt + (datetime.timedelta(hours=18, minutes=30) if f == "XU100.IS" else datetime.timedelta(days=1, minutes=30))
        elif tip == "a":
            kap = dt + datetime.timedelta(hours=18)
        else:
            kap = dt + datetime.timedelta(hours=19, minutes=15)
        return SIMDI >= kap
    SER = {}
    for (f, ar), s in Y.items():
        if ar == "1d":
            SER[f + ":k"] = {d: v[1] for d, v in s.items() if tamam(f, "k", d)}
            if f in ABD:
                SER[f + ":a"] = {d: v[0] for d, v in s.items() if tamam(f, "a", d)}
        elif ar == "1hE":
            SER[f + ":e"] = {d: v[1] for d, v in s.items() if tamam(f, "e", d)}
        else:
            SER[f + ":s"] = {d: v[1] for d, v in s.items() if tamam(f, "s", d)}
    FR = {c: getiri(s) for c, s in SER.items() if len(s) > 60}
    for c in SER:
        KONTROL["faktor"].setdefault(c, "ok" if c in FR else "veri yok/az")
    srt = {c: sorted(FR[c]) for c in FR}
    KONTROL["son_tarih"] = {c: srt[c][-1] for c in srt}
    KONTROL["bar_son"] = {"%s/%s" % k: (sorted(v)[-1] if v else None) for k, v in Y.items()}
    ADAY = {"hisse": [f + ":k" for f in FAKTOR_H if f + ":k" in FR],
            "tema": [c for c in FR if c.endswith(":a") or c.endswith(":s")] + [c for c in ("TRY=X:k", "XU100.IS:k") if c in FR]}
    EK = [c for c in FR if (c.endswith(":k") and c.split(":")[0] in ASYA + AVRUPA) or c.endswith(":e")]
    sonuc = {}
    for k, (tur, F) in FON.items():
        kt = KONTROL["fonlar"].setdefault(k, {"tur": tur})
        fs = {d: v for d, v in (GUN.get(k) or [])}
        fk = sorted(fs)
        t0 = F.get("d1_tarih") or ""
        if len(fk) < 50 or not F.get("fiyat") or not t0:
            kt["durum"] = "fiyat gecmisi yetersiz"; continue
        def dene(AD):
            satir = []
            for i in range(1, len(fk)):
                L = fk[i]; r = fs[L] / fs[fk[i - 1]] - 1
                if abs(r) > 0.25:
                    continue
                fx = {}
                for c in AD:
                    d = onceki_oturum(srt[c], L)
                    if d:
                        fx[c] = FR[c][d]
                if len(fx) == len(AD):
                    satir.append((L, r, fx))
            satir = satir[-(EGITIM_GUN + TEST_GUN):]
            if len(satir) < 45:
                return None, "ortak gun yetersiz (%d)" % len(satir)
            test_n = min(TEST_GUN, len(satir) // 3)
            egit, test = satir[:-test_n], satir[-test_n:]
            sec_f = sec([r[2] for r in egit], [r[1] for r in egit], AD)
            if not sec_f:
                return None, "anlamli faktor bulunamadi"
            w = ols([[r[2][f] for f in sec_f] for r in egit], [r[1] for r in egit])
            e = [sum(a * r[2][f] for a, f in zip(w, sec_f)) * 100 for r in test]; a_ = [r[1] * 100 for r in test]
            mae = sum(abs(x - y) for x, y in zip(e, a_)) / len(e)
            sd = math.sqrt(sum((y - sum(a_) / len(a_)) ** 2 for y in a_) / len(a_)) or 1e-9
            kor = korelasyon(e, a_)
            bilgi = {"faktor": sec_f, "mae": round(mae, 3), "kor": round(kor, 3), "sd": round(sd, 3)}
            gecti = kor >= 0.85 and mae <= 0.5 * sd
            return (satir, sec_f, mae, bilgi, gecti), None
        R, neden = dene(ADAY[tur])
        if R and not R[4] and tur == "tema" and EK:   # ABD ile gecmeyen tematik: Asya/Avrupa ekleyerek bir kez daha dene
            R2, _ = dene(ADAY[tur] + EK)
            if R2 and R2[4]:
                R = R2; R[3]["ek"] = "Asya/Avrupa"
        if not R:
            kt["durum"] = neden; continue
        satir, sec_f, mae, bilgi, gecti = R
        kt.update(bilgi)
        if not gecti:
            kt["durum"] = "gecmis testi tutmadi, tahmin yazilmadi"; continue
        w = ols([[r[2][f] for f in sec_f] for r in satir], [r[1] for r in satir])
        N = sonraki_haftaici(t0)
        sinir = sonraki_haftaici(BUGUN) if SIMDI.hour >= 18 else BUGUN
        if N > sinir:
            kt["durum"] = "yeni etiket henuz beklenmiyor (%s)" % N; continue
        bek = datetime.date.fromisoformat(N) - datetime.timedelta(days=1)
        while bek.weekday() >= 5:
            bek -= datetime.timedelta(days=1)
        g = 0.0
        for a, c in zip(w, sec_f):
            v0 = onceki_oturum(srt[c], t0); vN = onceki_oturum(srt[c], N)
            if not v0 or not vN or vN < bek.isoformat():
                g = None; break
            g += a * sum(FR[c][d] for d in srt[c] if v0 < d <= vN)
        if g is None:
            kt["durum"] = "faktor degeri henuz kesinlesmedi"; kt["bek"] = bek.isoformat(); kt["N"] = N; kt["vN"] = {c: onceki_oturum(srt[c], N) for c in sec_f}; continue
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
