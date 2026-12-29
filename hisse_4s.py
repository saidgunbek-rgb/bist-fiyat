# -*- coding: utf-8 -*-
"""BIST 100 hisselerinin 4 saatlik mumlari: hisse-4s.json (+ hisse-4s-kontrol.json)

- Gunde 2 mum: sabah (10:00-14:00) ve ogleden sonra (14:00-kapanis), Turkiye saati.
- Saatlik kaynak: 1) TradingView saatlik (borsapy)  2) Yahoo 30 dakikalik (son 60 gun). Gun gun yedeklenir.
- RESMI GUNLUK MUM bist100.json'dan alinir (orada kapanis en az iki kaynakla dogrulanmistir). Iki yarim mumun acilisi,
  en yuksegi, en dusugu ve kapanisi gunluk mumla %1,5'ten fazla ayrisirsa o kaynak o gun icin KULLANILMAZ; hicbir kaynak
  tutmazsa gun yazilmaz ve kontrol dosyasina gecer. Tutan gunde acilis/kapanis/uc degerler gunluk mumla birebir esitlenir.
- Bedelsiz/bolunme: gunluk veri duzeltilmisse saatlik fiyatlar ayni oranla duzeltilir (dort fiyat da ayni oranda ayrisiyorsa).
- "g": bugunun BITMIS ama henuz gunluk mumla dogrulanmamis mumlari (gecici). Gun dogrulaninca "d"ye gecer.
- endeksler(): BIST 100 ve BIST Banka endeksleri icin kucuk ayri dosya (bist100-4s-endeks.json); bist100_4s.py cagirir.
  Resmi gunluk mum analiz.json "endeks" bolumunden gelir. BIST 100 mumlari bist100-4s.json'dan aynen alinir.
- Bir hisse alinamazsa eski verisi korunur. Sure butcesi dolarsa kalanlar bir sonraki calismada ilk siraya alinir.
"""
import json, os, signal, sys, time, datetime, urllib.request

DOSYA, KONTROL_DOSYA, GUNLUK = "hisse-4s.json", "hisse-4s-kontrol.json", "bist100.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; fiyat-bot)"}
TZ = datetime.timedelta(hours=3)
TOL, EN_COK = 0.015, 500                       # en fazla 500 mum (~1 yil)
BUTCE = int(os.environ.get("BUTCE_DK", "24")) * 60
HISSE_SN = 60
BASLA = time.time()
S, O = 14 * 60, 18 * 60
ENDEKSLER = ("XU100", "XBANK")
ENDEKS_DOSYA = "bist100-4s-endeks.json"


class Sure(BaseException):
    pass


def _alarm(*_):
    raise Sure()


def simdi_tr():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + TZ


def tv(kod, donem):
    import borsapy as bp
    try:
        df = bp.Ticker(kod).history(period=donem, interval="1h")
    except Exception:
        if kod not in ENDEKSLER:
            raise
        df = None
    if kod in ENDEKSLER and (df is None or not len(df)):
        df = bp.Index(kod).history(period=donem, interval="1h")
    if df is None or not len(df):
        raise RuntimeError("bos sonuc")
    kol = {str(c).lower(): c for c in df.columns}
    out = []
    for i, r in df.iterrows():
        o, h, l, c = (float(r[kol[k]]) for k in ("open", "high", "low", "close"))
        v = float(r[kol["volume"]]) if "volume" in kol else 0
        if not all(x == x and x > 0 for x in (o, h, l, c)):
            continue
        t = i.to_pydatetime()
        if t.tzinfo is not None:
            t = t.astimezone(datetime.timezone.utc).replace(tzinfo=None) + TZ
        out.append((t, o, h, l, c, v if v == v and v > 0 else 0))
    if out and getattr(df.index, "tz", None) is None and min(x[0].hour for x in out) < 9:
        out = [(x[0] + TZ,) + x[1:] for x in out]
    return sorted(out), 60


def yahoo(kod, _):
    son = None
    for i, host in enumerate(("query1", "query2", "query1")):
        try:
            u = "https://%s.finance.yahoo.com/v8/finance/chart/%s.IS?range=60d&interval=30m&includePrePost=false" % (host, kod)
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=15) as r:
                res = json.loads(r.read().decode("utf-8"))["chart"]["result"][0]
            q, out = res["indicators"]["quote"][0], []
            for j, t in enumerate(res.get("timestamp") or []):
                o, h, l, c, v = (q[k][j] for k in ("open", "high", "low", "close", "volume"))
                if None in (o, h, l, c) or min(o, h, l, c) <= 0:
                    continue
                out.append((datetime.datetime.fromtimestamp(t, datetime.timezone.utc).replace(tzinfo=None) + TZ, o, h, l, c, v or 0))
            if out:
                return sorted(out), 30
            son = "bos sonuc"
        except Exception as e:
            son = str(e)[:100]
        time.sleep(1 + i)
    raise RuntimeError(son)


def yarimlar(mumlar, adim):
    """{gun: {0:[o,h,l,c,v,sonDk], 1:[...]}}; 14:00 sinirini asan mum varsa o gun alinmaz."""
    G = {}
    for t, o, h, l, c, v in mumlar:
        dk, g = t.hour * 60 + t.minute, t.strftime("%Y-%m-%d")
        if dk < 9 * 60 or dk >= 19 * 60:
            continue
        Y = G.setdefault(g, {})
        if dk < S < dk + adim:
            Y["x"] = 1
            continue
        if dk < 10 * 60 and dk + adim <= 10 * 60:      # acilis seansi tek fiyattir: mumun acilisi onceki kapanistir
            o = h = l = c
        y = 0 if dk < S else 1
        if y not in Y:
            Y[y] = [o, h, l, c, v, dk + adim]
        else:
            m = Y[y]
            m[1], m[2], m[3], m[4], m[5] = max(m[1], h), min(m[2], l), c, m[4] + v, dk + adim
    return {g: Y for g, Y in G.items() if "x" not in Y}


def y2(x):
    return round(x, 2 if x >= 5 else 4)


def esitle(Y, d):
    """Iki yarim mumu resmi gunluk mumla karsilastirir. Tutarsa esitlenmis mumlar, tutmazsa (None, sapma)."""
    if 0 not in Y or 1 not in Y:
        return None, None
    a, b = Y[0][:5], Y[1][:5]
    o, h, l, c = d[1:5]
    R = [o / a[0], h / max(a[1], b[1]), l / min(a[2], b[2]), c / b[3]]
    k = sorted(R)[1] / 2 + sorted(R)[2] / 2
    if abs(k - 1) > TOL:                              # bolunme/bedelsiz: dort oran da birbirine yakin olmali
        if max(R) / min(R) - 1 > 0.01:
            return None, max(abs(x - 1) for x in R)
        a, b = [x * k for x in a[:4]] + [a[4]], [x * k for x in b[:4]] + [b[4]]
    sap = max(abs(a[0] / o - 1), abs(max(a[1], b[1]) / h - 1), abs(min(a[2], b[2]) / l - 1), abs(b[3] / c - 1))
    if sap > TOL:
        return None, sap
    a[0], b[3] = o, c
    (a if a[1] >= b[1] else b)[1] = h                 # gunun ucu, saatlik verinin gosterdigi yarida
    (a if a[2] <= b[2] else b)[2] = l
    for m in (a, b):
        m[1], m[2] = min(h, max(m[:4])), max(l, min(m[:4]))
    g = d[0]
    return [[g + " 10:00"] + [y2(x) for x in a[:4]] + [int(a[4])], [g + " 14:00"] + [y2(x) for x in b[:4]] + [int(b[4])]], sap


def hisse(kod, gunluk, eski, simdi, K):
    bugun, dk = simdi.strftime("%Y-%m-%d"), simdi.hour * 60 + simdi.minute
    D = {r[0]: r for r in (eski or {}).get("d", [])}
    resmi = {r[0]: r for r in gunluk if len(r) >= 5 and min(r[1:5]) > 0}
    # gecmis yeniden duzeltildiyse (bedelsiz) eski mumlar gunluk veriyle artik tutmaz: o gunler silinip yeniden alinir
    for g in {t[:10] for t in D}:
        r, x = resmi.get(g), D.get(g + " 14:00")
        if not r or not x or abs(x[4] / r[4] - 1) > 0.001:
            D.pop(g + " 10:00", None), D.pop(g + " 14:00", None)
    ilk = len(D) < 380
    son_resmi = max(resmi) if resmi else ""
    adaylar, hata = [], []
    try:
        adaylar.append(("tv", yarimlar(*tv(kod, "1y" if ilk else "1ay"))))
    except Exception as e:
        hata.append("tv: " + str(e)[:100])
    son_gerek = max([g for g in resmi if g <= bugun] or [""])
    ist = {r for r in sorted(resmi)[-55:]}
    def tam():
        G = adaylar[0][1] if adaylar else {}
        return all((g + " 14:00") in D or (g in G and esitle(G[g], resmi[g])[0]) for g in ist) and \
            (bugun in resmi or dk < S + 20 or simdi.weekday() > 4 or bugun in G)
    if not tam():
        try:
            adaylar.append(("yahoo", yarimlar(*yahoo(kod, None))))
        except Exception as e:
            hata.append("yahoo: " + str(e)[:100])
    if not adaylar:
        raise RuntimeError("; ".join(hata))
    bas = min(min(G) for _, G in adaylar if G) if any(G for _, G in adaylar) else "9999"
    red, say = {}, {}
    for g in sorted(resmi):
        if g <= bas or (g + " 14:00") in D:           # ilk gun yarim olabilir
            continue
        nt = []
        for ad, G in adaylar:
            if g not in G:
                continue
            m, s = esitle(G[g], resmi[g])
            if m:
                D[m[0][0]], D[m[1][0]] = m
                say[ad] = say.get(ad, 0) + 1
                break
            nt.append("%s %s" % (ad, "yarim eksik" if s is None else "%%%.1f" % (s * 100)))
        else:
            red[g] = ", ".join(nt) or "saatlik veri yok"
    d = [D[t] for t in sorted(D)][-EN_COK:]
    # gecici: dogrulanmamis son is gunlerinin bitmis mumlari (en fazla son 2 gun)
    g2, ref = {}, (gunluk[-1][4] if gunluk else None)
    for x in (eski or {}).get("g", []):
        if x[0][:10] > son_resmi and x[0][:10] >= (simdi - datetime.timedelta(days=4)).strftime("%Y-%m-%d"):
            g2[x[0]] = x
    for ad, G in reversed(adaylar):
        for g, Y in G.items():
            if g <= son_resmi:
                continue
            for y, saat, bit in ((0, " 10:00", S), (1, " 14:00", O + 1)):   # O+1: kapanis seansi olmayan kaynak (Yahoo) kapanisi bilemez
                m = Y.get(y)
                if not m or m[5] < bit or (g == bugun and dk < bit + 20):
                    continue
                if ref and abs(m[3] / ref - 1) > 0.21:
                    continue
                g2[g + saat] = [g + saat] + [y2(v) for v in m[:4]] + [int(m[4])]
    if red or hata:
        K[kod] = {"alinmayan": dict(sorted(red.items())[-10:]), "alinmayan_sayi": len(red), "hata": hata}
    return {"d": d, "g": [g2[t] for t in sorted(g2)]}, say


def oku(a):
    try:
        with open(a, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def yaz(a, j, **k):
    with open(a + ".tmp", "w", encoding="utf-8") as f:
        json.dump(j, f, ensure_ascii=False, **k)
    os.replace(a + ".tmp", a)


def ortak_son(stocks, alan):
    """Hisselerin en az %95'inde bulunan son mum."""
    L = sorted((max([r[0] for a in alan for r in x.get(a, [])] or [""]) for x in stocks.values()), reverse=True)
    return L[int(len(L) * 0.95) - 1] if L else ""


def endeksler():
    simdi, eski, en = simdi_tr(), oku(ENDEKS_DOSYA).get("stocks") or {}, oku("analiz.json").get("endeks") or {}
    stocks, K, b = dict(eski), {}, oku("bist100-4s.json")
    if b.get("d"):
        son = b["d"][-1][0][:10]
        stocks["XU100"] = {"d": [r[:5] + [0] for r in b["d"]], "g": [r[:5] + [0] for r in b.get("gecici") or [] if r[0][:10] > son]}
    for k in ENDEKSLER[1:]:
        gun = (en.get(k) or {}).get("d") or []
        if len(gun) < 120:
            K[k] = "gunluk mum yok"
            continue
        try:
            x, say = hisse(k, gun[-600:], eski.get(k), simdi, K)
            if x["d"]:
                stocks[k] = x
            K.setdefault(k, say)
        except Exception as e:                         # eldeki dogrulanmis mumlar korunur
            K[k] = str(e)[:200]
    if stocks:
        yaz(ENDEKS_DOSYA, {"updated": simdi.strftime("%d.%m.%Y %H:%M"),
                           "updatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                           "kontrol": K, "stocks": stocks}, separators=(",", ":"))
    print("endeksler:", {k: (len(v["d"]), len(v["g"])) for k, v in stocks.items()}, K)


def main():
    B, E, simdi = oku(GUNLUK).get("stocks") or {}, oku(DOSYA), simdi_tr()
    eski = E.get("stocks") or {}
    if len(B) < 50:
        print("bist100.json okunamadi; eski dosya korundu")
        return
    stocks = {k: eski[k] for k in B if k in eski}
    def sira(k):
        x = eski.get(k) or {}
        return max([r[0] for a in ("d", "g") for r in x.get(a, [])] or [""])
    K, kaynak, tamam, hatali = {}, {}, 0, []
    signal.signal(signal.SIGALRM, _alarm)
    for k in sorted(B, key=lambda k: (sira(k), k)):
        if time.time() - BASLA > BUTCE:
            hatali.append(k)
            continue
        try:
            signal.alarm(HISSE_SN)
            x, say = hisse(k, B[k]["d"], eski.get(k), simdi, K)
            signal.alarm(0)
            if x["d"]:
                stocks[k] = x
                tamam += 1
            for a, n in say.items():
                kaynak[a] = kaynak.get(a, 0) + n
        except (Exception, Sure) as e:
            signal.alarm(0)
            hatali.append(k)
            K[k] = {"hata": [str(e)[:200] or "sure doldu"]}
        time.sleep(0.3)
    sonuc = {"calisma": simdi.strftime("%Y-%m-%d %H:%M"), "tamam": tamam, "alinamayan": hatali, "kaynak_gun": kaynak,
             "sure_sn": int(time.time() - BASLA), "hisseler": K}
    if tamam:
        yaz(DOSYA, {"updated": simdi.strftime("%d.%m.%Y %H:%M"),
                    "updatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "son": ortak_son(stocks, ("d", "g")), "dogru": ortak_son(stocks, ("d",)),
                    "alinamayan": hatali, "stocks": stocks}, separators=(",", ":"))
    yaz(KONTROL_DOSYA, sonuc, indent=1)
    print({a: b for a, b in sonuc.items() if a != "hisseler"})


if __name__ == "__main__":
    main()
