# Temettu + deger artisi taramasi (BIST). Yapay zeka KULLANILMAZ.
# Kaynaklar: borsapy (Is Yatirim temettu/bolunme/fiyat) ve Yahoo (temettu/fiyat). Iki kaynak uyusmayan temettu/yil "teyitsiz" sayilir,
# sartlar sadece teyitli yillarla hesaplanir. Cikti: temettu.json (panel) + temettu-kontrol.json (nedenleri).
import json, time, datetime, urllib.request, traceback, collections, sys
UA = {"User-Agent": "Mozilla/5.0"}
BUGUN = (datetime.datetime.utcnow() + datetime.timedelta(hours=3)).date()
BASLA = time.time(); SURE = 40 * 60
ILK_YIL = 2015
SON_YIL = BUGUN.year - 1            # son tamamlanan yil
YEDEK = ("AKBNK ARCLK ASELS BIMAS EKGYO ENKAI EREGL FROTO GARAN HALKB ISCTR KCHOL KRDMD MGROS PETKM PGSUS SAHOL SASA SISE "
         "TCELL THYAO TOASO TUPRS TTKOM VAKBN YKBNK AEFES AGHOL AKSEN ALARK ANHYT ASUZU AYGAZ BRYAT CCOLA CIMSA DOAS DOHOL "
         "ENJSA GUBRF ISMEN KONTR KOZAL LOGO MAVI OTKAR OYAKC SOKM TAVHL TKFEN TSKB TTRAK ULKER VESTL AKCNS AKSA ALBRK BRISA "
         "CLEBI ECILC EGEEN ISGYO NUHCM SELEC SKBNK TURSG ZOREN ADEL AKFGY ANSGR AYDEM BERA BTCIM BUCIM CWENE DEVA ENERY FENER "
         "GENIL GESAN GOLTS GWIND HEKTS IPEKE IZMDC JANTS KARSN KORDS KTLEV LMKDC MAGEN MPARK ODAS ORGE QUAGR REEDR SMRTG SNGYO "
         "TABGD TMSN TUKAS TURSG VAKKO YEOTK ZEDUR").split()

def get(url):
    for i in range(3):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40))
        except Exception:
            if i == 2: raise
            time.sleep(3 * (i + 1))

def tarih(x):
    return str(x)[:10]

def evren():
    try:
        import borsapy as bp
        for ad in ("XU100", "XUTUM"):
            try:
                idx = bp.Index(ad)
                for a in ("component_symbols", "symbols", "components"):
                    v = getattr(idx, a, None)
                    if v is None: continue
                    v = v() if callable(v) else v
                    L = [str(s).replace(".IS", "").strip().upper() for s in (list(v) if not hasattr(v, "to_dict") else list(v.get("symbol", v.iloc[:, 0])))]
                    L = [s for s in L if s.isalnum() and 3 <= len(s) <= 6]
                    if len(L) >= 50: return sorted(set(L)), "borsapy " + ad
            except Exception:
                continue
    except Exception:
        pass
    return sorted(set(YEDEK)), "yedek liste"

def yahoo(k):
    j = get("https://query1.finance.yahoo.com/v8/finance/chart/%s.IS?range=10y&interval=1d&events=div%%7Csplit" % k)["chart"]["result"][0]
    off = j["meta"].get("gmtoffset", 0); q = j["indicators"]["quote"][0]; cl = {}
    for i, t in enumerate(j.get("timestamp") or []):
        c = q["close"][i]
        if c: cl[datetime.datetime.utcfromtimestamp(t + off).strftime("%Y-%m-%d")] = float(c)
    dv = sorted((datetime.datetime.utcfromtimestamp(v["date"]).strftime("%Y-%m-%d"), float(v["amount"])) for v in ((j.get("events") or {}).get("dividends") or {}).values())
    return cl, dv

def borsapy_k(k):
    import borsapy as bp
    t = bp.Ticker(k)
    def rows(x):
        if x is None: return []
        if hasattr(x, "reset_index"): x = x.reset_index()
        return x.to_dict("records") if hasattr(x, "to_dict") else []
    def oran(r):
        try:
            g = float(r.get("GrossRate") or 0); n = float(r.get("NetRate") or 0)
            return round(n / g, 4) if g > 0 and 0 < n <= g else None
        except Exception:
            return None
    dv = [(tarih(r.get("Date")), float(r.get("Amount") or 0), oran(r)) for r in rows(t.dividends) if r.get("Date") is not None]
    sp = [(tarih(r.get("Date")), 1 + (float(r.get("BonusFromCapital") or 0) + float(r.get("BonusFromDividend") or 0)) / 100) for r in rows(t.splits) if r.get("Date") is not None]
    h = {}
    try:
        for r in rows(t.history(period="10y")):
            c = r.get("Close"); d = r.get("Date") or r.get("index")
            if d is not None and c and c == c: h[tarih(d)] = float(c)
    except Exception:
        pass
    return sorted(dv), sorted(sp), h

def gun_fark(a, b):
    return abs((datetime.date.fromisoformat(a) - datetime.date.fromisoformat(b)).days)

def onceki_kapanis(cl, gun):
    ks = [d for d in cl if d < gun]
    return (max(ks), cl[max(ks)]) if ks else (None, None)

def hesapla(k):
    cl, ydv = yahoo(k)
    bdv, sp, bh = borsapy_k(k)
    yillar = {y: {"d": 0.0, "n": 0, "v": 0.0, "t": 1, "o": []} for y in range(ILK_YIL, BUGUN.year + 1)}
    yak = []; eslesti = 0; eslesmedi = 0; odenen = []
    kullanilan = set()
    for d, a, r in bdv:
        if d < "%d-01-01" % ILK_YIL or a <= 0: continue
        if d > BUGUN.isoformat():
            sf = cl[max(cl)] if cl else None
            yak.append({"t": d, "d": round(a, 4), "n": round(a * r, 4) if r else None, "v": round(a / sf * 100, 2) if sf else None}); continue
        F = 1.0
        for sd, f in sp:
            if sd > d: F *= f
        y = int(d[:4]); bulunan = None
        for yi, (yd, ya) in enumerate(ydv):
            if yi in kullanilan or gun_fark(d, yd) > 10: continue
            for aday in (a, a / F):
                if ya > 0 and abs(aday - ya) / ya <= 0.03:
                    bulunan = (yi, ya); break
            if bulunan: break
        if bulunan:
            kullanilan.add(bulunan[0]); eslesti += 1
            yillar[y]["d"] += bulunan[1]; yillar[y]["n"] += 1; odenen.append((d, bulunan[1]))
            _, p = onceki_kapanis(cl, d)
            yillar[y]["o"].append([d, round(bulunan[1], 4), round(bulunan[1] * r, 4) if r else None, round(bulunan[1] / p * 100, 2) if p else None])
            if p: yillar[y]["v"] += bulunan[1] / p * 100
        else:
            eslesmedi += 1; yillar[y]["t"] = 0
    for yi, (yd, ya) in enumerate(ydv):                 # sadece Yahoo'da olan temettu = uyusmazlik
        if yi not in kullanilan and "%d-01-01" % ILK_YIL <= yd <= BUGUN.isoformat():
            yillar[int(yd[:4])]["t"] = 0; eslesmedi += 1
    for y in yillar:                                      # yil sonu kapanis (Yahoo) + borsapy ile yon kontrolu
        ks = [d for d in cl if d[:4] == str(y)]; kb = [d for d in bh if d[:4] == str(y)]
        yillar[y]["f"] = round(cl[max(ks)], 4) if ks else None
        yillar[y]["fb"] = round(bh[max(kb)], 4) if kb else None
    return yillar, yak, eslesti, eslesmedi, cl, sorted(odenen)

def seri_artis(degerler, ters=None):
    # SON_YIL'dan geriye: art arda kac yil bir onceki yildan buyuk (None / teyitsiz gorulen yerde durur)
    n = 0
    for y in range(SON_YIL, ILK_YIL, -1):
        a, b = degerler.get(y), degerler.get(y - 1)
        if a is None or b is None or not (a > b): break
        n += 1
    return n

def sartlar(yillar):
    dps = {y: (v["d"] if v["t"] == 1 else None) for y, v in yillar.items() if y <= SON_YIL}
    fy = {}
    for y, v in yillar.items():
        if y > SON_YIL: continue
        fy[y] = v["f"]
    # fiyat artisi: Yahoo artti VE borsapy da ayni yonde (ya da borsapy yoksa teyitsiz)
    fok = {}
    for y in range(ILK_YIL + 1, SON_YIL + 1):
        a, b = yillar[y]["f"], yillar[y - 1]["f"]; ab, bb = yillar[y]["fb"], yillar[y - 1]["fb"]
        if a and b and ab and bb and a > b and ab > bb: fok[y] = 1
        else: fok[y] = 0
    fn = 0
    for y in range(SON_YIL, ILK_YIL, -1):
        if fok.get(y): fn += 1
        else: break
    tn = seri_artis(dps)
    kes = all(dps.get(y) and dps[y] > 0 for y in range(SON_YIL - 5, SON_YIL + 1))   # son 6 yil her yil teyitli temettu
    return tn, fn, bool(kes)

def getiri(yillar, cl):
    try:
        a = yillar[SON_YIL]["f"]; b = yillar[SON_YIL - 5]["f"]
        fiy = (a / b - 1) * 100 if a and b else None
        da = yillar[SON_YIL]["d"]; db = yillar[SON_YIL - 5]["d"]
        tem = ((da / db) ** (1 / 5) - 1) * 100 if da and db and da > 0 and db > 0 else None
        return (round(fiy, 1) if fiy is not None else None), (round(tem, 1) if tem is not None else None)
    except Exception:
        return None, None

def islem(k):
    yillar, yak, es, em, cl, od = hesapla(k)
    if es == 0 and not yak:
        return None, "temettu yok / veri yok"
    tn, fn, kes = sartlar(yillar)
    f5, t5 = getiri(yillar, cl)
    son = None
    if od:
        sy = max(y for y in yillar if yillar[y]["o"]); so = sorted(yillar[sy]["o"])[-1]
        son = {"t": so[0], "d": so[1], "n": so[2], "v": so[3]}
    kayit = {"y": {str(y): {"d": round(v["d"], 4), "n": v["n"], "v": round(v["v"], 2), "f": v["f"], "t": v["t"], "o": sorted(v["o"])} for y, v in yillar.items() if v["n"] or v["f"]},
             "yak": yak, "son": son, "tn": tn, "fn": fn, "kes": kes, "gec": bool(tn >= 5 and fn >= 5 and kes), "f5": f5, "t5": t5,
             "uyum": [es, em], "z": BUGUN.isoformat()}
    return kayit, "ok (temettu %d yil, fiyat %d yil, kesintisiz %s, kaynak uyumu %d/%d)" % (tn, fn, kes, es, es + em)

def ana():
    from concurrent.futures import ThreadPoolExecutor, as_completed
    kodlar, kaynak = evren()
    try:
        ESKI = json.load(open("temettu.json", encoding="utf-8")).get("hisseler", {})
    except Exception:
        ESKI = {}
    SON = {}; KON = {"zaman": (datetime.datetime.utcnow() + datetime.timedelta(hours=3)).strftime("%Y-%m-%d %H:%M"), "evren": kaynak, "hisse": len(kodlar), "durum": {}}
    sira = sorted(kodlar, key=lambda k: (k in ESKI, ESKI.get(k, {}).get("z", "")))     # once hic okunmamis, sonra en eski
    def is_(k):
        if time.time() - BASLA > SURE:
            return k, None, "sure doldu"
        try:
            kayit, d = islem(k)
            time.sleep(0.3)
            return k, kayit, d
        except Exception as e:
            return k, None, "hata: " + (type(e).__name__ + ": " + str(e))[:120]
    with ThreadPoolExecutor(4) as ex:
        for f in as_completed([ex.submit(is_, k) for k in sira]):
            k, kayit, d = f.result()
            if kayit: SON[k] = kayit
            elif k in ESKI and (d == "sure doldu" or d.startswith("hata")):
                SON[k] = ESKI[k]; d += " (onceki sonuc korundu: %s)" % ESKI[k].get("z", "?")
            KON["durum"][k] = d
    KON["ozet"] = {"okunan": len(SON), "bu_kosuda": sum(1 for v in SON.values() if v.get("z") == BUGUN.isoformat()), "gecen": sum(1 for v in SON.values() if v["gec"]), "yakin_4yil": sum(1 for v in SON.values() if v["tn"] >= 4 and v["fn"] >= 4 and v["kes"])}
    json.dump({"guncel": KON["zaman"], "son_yil": SON_YIL, "hisseler": SON}, open("temettu.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(KON, open("temettu-kontrol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(KON["ozet"])

if __name__ == "__main__":
    ana()
