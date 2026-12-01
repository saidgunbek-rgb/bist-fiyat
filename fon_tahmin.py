# Fon tahmini gunluk fiyat: fonun SON ACIKLANAN portfoyundeki yerli hisseler x gunun hisse degisimi.
# TEFAS fiyati degildir; TEFAS gercek fiyati aciklaninca sayfa tahmini otomatik gizler.
# Gecmis testi (backtest): son gunlerde ayni yontemin gercek fon getirisinden sapmasi olculur; tutmayan fon icin tahmin YAZILMAZ.
# Yapay zeka kullanilmaz.
import json, time, datetime, math, urllib.request
from concurrent.futures import ThreadPoolExecutor

MAE_ESIK = 0.45     # yuzde puan: gecmis testte ortalama mutlak sapma
KOR_ESIK = 0.80     # gunluk tahmin ile gercek getiri korelasyonu
MIN_GUN = 15
SIMDI = datetime.datetime.utcnow() + datetime.timedelta(hours=3)
KONTROL = {"zaman": SIMDI.strftime("%Y-%m-%d %H:%M"), "fonlar": {}, "hisse": {}}

def oku(ad, v):
    try:
        return json.load(open(ad, encoding="utf-8"))
    except Exception:
        return v

def yahoo(k):
    u = "https://query1.finance.yahoo.com/v8/finance/chart/%s.IS?range=4mo&interval=1d" % k
    for _ in range(3):
        try:
            rq = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            r = json.load(urllib.request.urlopen(rq, timeout=25))["chart"]["result"][0]
            ts = r["timestamp"]; cl = r["indicators"]["quote"][0]["close"]
            out = {}
            for t, c in zip(ts, cl):
                if c:
                    out[(datetime.datetime.utcfromtimestamp(t) + datetime.timedelta(hours=3)).strftime("%Y-%m-%d")] = float(c)
            return k, out
        except Exception as e:
            err = repr(e)[:80]
            time.sleep(2)
    KONTROL["hisse"][k] = err
    return k, {}

def getiriler(seri):
    ks = sorted(seri)
    return {ks[i]: seri[ks[i]] / seri[ks[i - 1]] - 1 for i in range(1, len(ks))}

def ana():
    F = {f["k"]: f for f in oku("fonlar.json", {}).get("fonlar", [])}
    IC = oku("fon-icerik.json", {}).get("fonlar", {})
    GUN = oku("fon-seri.json", {}).get("gun", {})
    ESKI = oku("fon-tahmin.json", {})
    adaylar = {}
    for k, x in IC.items():
        if k not in F:
            continue
        poz = [(p["k"], p["w"]) for p in x.get("poz", []) if p.get("t") == "hisse" and not p.get("yab") and p.get("k") and p.get("w")]
        if poz:
            adaylar[k] = poz
    kodlar = sorted({h for p in adaylar.values() for h, _ in p})
    with ThreadPoolExecutor(6) as ex:
        S = dict(ex.map(yahoo, kodlar))
    R = {h: getiriler(s) for h, s in S.items() if len(s) > 5}
    sonuc = {}
    for k, poz in adaylar.items():
        kt = KONTROL["fonlar"].setdefault(k, {})
        kapsam = sum(w for h, w in poz if h in R)
        kt["hisse_agirlik"] = round(sum(w for _, w in poz), 1); kt["fiyati_olan_agirlik"] = round(kapsam, 1)
        if kapsam < 0.9 * sum(w for _, w in poz):
            kt["durum"] = "hisse fiyatlari eksik"; continue
        gunler = sorted(set.intersection(*[set(R[h]) for h, _ in poz if h in R]))
        def tah(d):
            return sum(w / 100.0 * R[h][d] for h, w in poz if h in R and d in R[h])
        # gecmis testi
        fs = {d: v for d, v in (GUN.get(k) or [])}
        fr = getiriler(fs) if fs else {}
        ort = [d for d in gunler if d in fr][-40:]
        if len(ort) < MIN_GUN:
            kt["durum"] = "gecmis testi icin yeterli gun yok (%d)" % len(ort); continue
        e = [tah(d) * 100 for d in ort]; a = [fr[d] * 100 for d in ort]
        mae = sum(abs(x - y) for x, y in zip(e, a)) / len(ort)
        me, ma = sum(e) / len(e), sum(a) / len(a)
        cv = sum((x - me) * (y - ma) for x, y in zip(e, a))
        sd = math.sqrt(sum((x - me) ** 2 for x in e) * sum((y - ma) ** 2 for y in a)) or 1e-9
        kor = cv / sd
        kt.update({"gun": len(ort), "mae": round(mae, 3), "kor": round(kor, 3)})
        if mae > MAE_ESIK or kor < KOR_ESIK:
            kt["durum"] = "gecmis testi tutmadi, tahmin yazilmadi"; continue
        # tahmin: fonun son fiyat tarihinden sonraki islem gunleri
        t0 = F[k].get("d1_tarih") or ""
        yeni = [d for d in max(R.values(), key=len) if d > t0 and all(d in R[h] for h, _ in poz if h in R)]
        yeni = [d for d in sorted(set(yeni)) if d <= SIMDI.strftime("%Y-%m-%d")]
        if not yeni or not F[k].get("fiyat"):
            kt["durum"] = "fon fiyati guncel (tahmine gerek yok)"; continue
        carp = 1.0
        for d in yeni:
            carp *= 1 + tah(d)
        sonuc[k] = {"t": yeni[-1], "f0": F[k]["fiyat"], "t0": t0, "p": round(F[k]["fiyat"] * carp, 6), "g": round((carp - 1) * 100, 2), "mae": round(mae, 2)}
        kt["durum"] = "tahmin yazildi"
    # onceki tahminlerin gerceklesenle karsilastirmasi
    gecmis = ESKI.get("gecmis", {})
    for k, v in ESKI.get("fonlar", {}).items():
        gerc = (F.get(k) or {}).get("d1_tarih")
        if gerc and gerc >= v["t"] and k in F:
            fs = {d: x for d, x in (GUN.get(k) or [])}
            if v["t"] in fs and v["t0"] in fs:
                gg = (fs[v["t"]] / fs[v["t0"]] - 1) * 100
                gecmis.setdefault(v["t"], {})[k] = {"tahmin": v["g"], "gercek": round(gg, 2)}
    for d in sorted(gecmis)[:-30]:
        gecmis.pop(d)
    json.dump({"guncel": KONTROL["zaman"], "fonlar": sonuc, "gecmis": gecmis}, open("fon-tahmin.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(KONTROL, open("fon-tahmin-kontrol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(len(adaylar), "aday,", len(sonuc), "tahmin")

if __name__ == "__main__":
    ana()
