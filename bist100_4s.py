# -*- coding: utf-8 -*-
"""BIST 100 endeksi (XU100) icin 4 saatlik mumlar: bist100-4s.json (+ bist100-4s-kontrol.json)

Surum 2. Kurallar (yanlis ya da eksik veri yazilmaz):
- Gunde 2 mum: sabah (10:00-14:00) ve ogleden sonra (14:00-kapanis). Turkiye saati.
- Kaynak sirasi (her gun icin ayri ayri):
    1) TradingView (borsapy) saatlik mumlar   2) TradingView 5 dakikalik mumlar
    3) Yahoo saatlik mumlar (acilis = resmi acilis seansi, kapanis = resmi kapanis seansi fiyati)
- RESMI GUNLUK MUM: Yahoo gunluk (BIST 100 acilis/en yuksek/en dusuk/kapanis).
- Bir gunun iki mumu ancak resmi gunluk mumla BIREBIR uyusursa yazilir:
  acilis, kapanis, gunun en yuksegi ve en dusugu en fazla %0,05 farkli olabilir.
  Hicbir kaynak bu testi gecemezse o gun YAZILMAZ ve kontrol dosyasina nedeni yazilir.
- Kaynak calismazsa ESKI dosya korunur; bos/yanlis veri yazilmaz. Son 200 is gunu tutulur.

GUN ICI (--gunici) calisma: "d" listesine DOKUNMAZ. Sadece bugunun biten mumlari icin "gecici" listesi yazar:
- sabah mumu 14:03'ten sonra, ogleden sonra mumu 18:12'den sonra (acik/bitmemis mum asla yazilmaz).
- TradingView saatlik ve 5 dakikalik mumlar BIREBIR uyusmali (%0,05); mum ici tutarli (en yuksek/en dusuk) ve
  son dogrulanan kapanisa gore %10 icinde olmali. Resmi gunluk mum henuz yoktur; bu yuzden "gecici" denir.
- Bugunun mumlari "d" icinde dogrulanmis olarak varsa "gecici" bosaltilir.
- Kapanis sonrasi normal (dogrulayan) calisma "d"yi yazar ve gecici mumlari siler.
"""
import json, os, sys, time, datetime, urllib.request

SURUM = 2
SEMBOL = "XU100.IS"
DOSYA = "bist100-4s.json"
KONTROL_DOSYA = "bist100-4s-kontrol.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; fiyat-bot)"}
KONTROL = {"calisma": None, "surum": SURUM, "kaynak": {}, "kaynak_secimi": {}, "reddedilen": {}, "sonuc": None}
TZ = 3 * 3600
TOL = 0.0005  # %0,05


# ---------------- Yahoo ----------------
def yahoo(aralik, rng):
    son = None
    for host in ("query1", "query2"):
        u = "https://%s.finance.yahoo.com/v8/finance/chart/%s?range=%s&interval=%s&includePrePost=false" % (host, SEMBOL, rng, aralik)
        for i in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r:
                    res = (json.loads(r.read().decode("utf-8")).get("chart") or {}).get("result")
                if res:
                    return yahoo_mum(res[0]), host
                son = "bos sonuc"
            except Exception as e:
                son = str(e)[:120]
                time.sleep(3 * (i + 1))
    raise RuntimeError(son)


def yahoo_mum(res):
    ts = res.get("timestamp") or []
    q = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    out = []
    for i, t in enumerate(ts):
        try:
            o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        except Exception:
            continue
        if None in (o, h, l, c) or min(o, h, l, c) <= 0:
            continue
        out.append((datetime.datetime.utcfromtimestamp(t + TZ), float(o), float(h), float(l), float(c)))
    return out


# ---------------- TradingView (borsapy) ----------------
def tv(aralik, donem):
    import borsapy as bp
    df, hata = None, []
    for yap in (lambda: bp.Ticker("XU100").history(period=donem, interval=aralik),
                lambda: bp.Index("XU100").history(period=donem, interval=aralik)):
        try:
            df = yap()
            if df is not None and len(df):
                break
        except Exception as e:
            hata.append(str(e)[:120])
    if df is None or not len(df):
        raise RuntimeError("; ".join(hata) or "bos sonuc")
    kol = {c.lower(): c for c in df.columns}
    out = []
    for idx, row in df.iterrows():
        try:
            o, h, l, c = (float(row[kol[k]]) for k in ("open", "high", "low", "close"))
        except Exception:
            continue
        if not all(x == x and x > 0 for x in (o, h, l, c)):
            continue
        t = idx.to_pydatetime() if hasattr(idx, "to_pydatetime") else idx
        if getattr(t, "tzinfo", None) is not None:
            t = (t.astimezone(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(seconds=TZ))
        out.append((t, o, h, l, c))
    # saat dilimi belirsizse: BIST islemleri TR 10-18 = UTC 07-15; 9'dan kucuk saat varsa UTC kabul et
    if out and getattr(df.index, "tz", None) is None and min(x[0].hour for x in out) < 9:
        out = [(x[0] + datetime.timedelta(seconds=TZ),) + tuple(x[1:]) for x in out]
        KONTROL["kaynak"]["tv_%s_saat_dilimi" % aralik] = "UTC kabul edildi, +3 saat"
    return out


# ---------------- 4 saatlik birlestirme ----------------
def acilis_seansi(mumlar):
    """Acilis seansi (10:00'dan once baslayan mumlar) tek bir fiyat noktasidir: mumun acilisi bir onceki gunun
    kapanisidir, gercek acilis o mumun KAPANISIDIR. Bu mumlar tek noktaya (kapanis) indirilir; boylece gunun acilisi
    ve en dusuk/en yuksek degerleri bir onceki kapanisla bozulmaz."""
    out = []
    for t, o, h, l, c in mumlar:
        if t.hour < 10:
            out.append((t, c, c, c, c))
        else:
            out.append((t, o, h, l, c))
    return out


def dort_saat(mumlar, adim_dk):
    """Mumlari gun ve yariya ayirir. Bir mum 14:00 sinirini asiyorsa (ornegin 13:55-14:55) kullanilmaz."""
    gun = {}
    mumlar = acilis_seansi(sorted(mumlar))
    for t, o, h, l, c in mumlar:
        bas = t.hour * 60 + t.minute
        if bas + adim_dk <= 14 * 60:
            yari = 0
        elif bas >= 14 * 60:
            yari = 1
        else:
            gun.setdefault(t.strftime("%Y-%m-%d"), {})["sinir"] = True
            continue
        gun.setdefault(t.strftime("%Y-%m-%d"), {}).setdefault(yari, []).append((t, o, h, l, c))
    out = {}
    for g, Y in gun.items():
        if Y.get("sinir") or 0 not in Y or 1 not in Y:
            continue
        b = []
        for yari in (0, 1):
            K = Y[yari]
            b.append([K[0][1], max(x[2] for x in K), min(x[3] for x in K), K[-1][4], K[0][0], K[-1][0]])
        out[g] = b
    return out


def uyusma(b, d):
    """b: [[o,h,l,c,..],[o,h,l,c,..]], d: resmi gunluk (o,h,l,c). En buyuk sapma (oran)."""
    o, h, l, c = d
    return max(abs(b[0][0] - o), abs(max(b[0][1], b[1][1]) - h), abs(min(b[0][2], b[1][2]) - l), abs(b[1][3] - c)) / c


def yahoo_sabitle(b, d):
    """Yahoo saatlik mumlar acilis/kapanis seansini icermez: acilis ve kapanis resmi gunluk degerle yazilir."""
    o, h, l, c = d
    x, y = [v[:] for v in b]
    x[0] = o; x[1] = max(x[1], o); x[2] = min(x[2], o)
    y[3] = c; y[1] = max(y[1], c); y[2] = min(y[2], c)
    return [x, y]


def main():
    simdi = datetime.datetime.utcnow() + datetime.timedelta(seconds=TZ)
    bugun = simdi.strftime("%Y-%m-%d")
    KONTROL["calisma"] = simdi.strftime("%Y-%m-%d %H:%M")
    eski = {}
    if os.path.exists(DOSYA):
        try:
            j = json.load(open(DOSYA, encoding="utf-8"))
            if j.get("surum") == SURUM:          # eski surumun (dogrulanmamis) verisi kullanilmaz
                eski = {b[0]: b for b in j.get("d", [])}
        except Exception:
            eski = {}
    ilk = len({k[:10] for k in eski}) < 150   # gecmis kisaysa ya da bosluklu ise ~1 yil geri doldurulur

    # resmi gunluk mum
    try:
        gm, host = yahoo("1d", "1y" if ilk else "3mo")
        resmi = {t.strftime("%Y-%m-%d"): (o, h, l, c) for t, o, h, l, c in gm}
        KONTROL["kaynak"]["yahoo_gunluk"] = "ok (%s, %d gun)" % (host, len(resmi))
    except Exception as e:
        KONTROL["kaynak"]["yahoo_gunluk"] = "hata: %s" % e
        KONTROL["sonuc"] = "resmi gunluk mum alinamadi; eski dosya korundu"
        return
    resmi.pop(bugun, None) if (simdi.hour, simdi.minute) < (18, 20) else None  # seans bitmeden bugun yazilmaz

    ham = {}
    adaylar = []  # (ad, {gun: barlar}, sabitle)
    for ad, f, adim, donem in (("tradingview_1s", tv, 60, "1y" if ilk else "3ay"),
                               ("tradingview_5dk", tv, 5, "3ay" if ilk else "1ay")):
        try:
            m = f("1h" if adim == 60 else "5m", donem)
            KONTROL["kaynak"][ad] = "ok (%d mum, %s .. %s, dakikalar %s)" % (
                len(m), m[0][0].strftime("%Y-%m-%d %H:%M"), m[-1][0].strftime("%Y-%m-%d %H:%M"),
                sorted({x[0].minute for x in m})[:12])
            ham[ad] = m
            adaylar.append((ad, dort_saat(m, adim), False))
        except Exception as e:
            KONTROL["kaynak"][ad] = "hata: %s" % str(e)[:200]
    try:
        m, host = yahoo("60m", "1y" if ilk else "3mo")
        KONTROL["kaynak"]["yahoo_1s"] = "ok (%s, %d mum)" % (host, len(m))
        ham["yahoo_1s"] = m
        adaylar.append(("yahoo_1s", dort_saat(m, 60), True))
    except Exception as e:
        KONTROL["kaynak"]["yahoo_1s"] = "hata: %s" % e

    ilk_gun = min((min(G) for _, G, _ in adaylar if G), default="9999")
    yeni, secim, red = {}, {}, {}
    for g, d in sorted(resmi.items()):
        notlar = []
        for ad, G, sabit in adaylar:
            b = G.get(g)
            if not b:
                continue
            if sabit:
                b = yahoo_sabitle(b, d)
            s = uyusma(b, d)
            if s <= TOL:
                for yari, saat in ((0, "10:00"), (1, "14:00")):
                    o, h, l, c = b[yari][:4]
                    yeni[g + " " + saat] = [g + " " + saat, round(o, 2), round(h, 2), round(l, 2), round(c, 2)]
                secim[ad] = secim.get(ad, 0) + 1
                break
            notlar.append("%s %%%.2f" % (ad, s * 100))
        else:
            if g >= ilk_gun:
                red[g] = "resmi gunluk mumla uyusmadi: " + (", ".join(notlar) or "saatlik veri yok/eksik")
    # TANI: son 5 gunun ham mumlari (kaynaklar neden tutmuyor, saat kaymasi var mi gormek icin)
    tani = {}
    for g in sorted(resmi)[-5:]:
        t = {"resmi_gunluk": [round(x, 2) for x in resmi[g]]}
        for ad, m in ham.items():
            if ad == "tradingview_5dk":
                continue
            t[ad] = [[x[0].strftime("%H:%M")] + [round(v, 2) for v in x[1:]] for x in m if x[0].strftime("%Y-%m-%d") == g]
        tani[g] = t
    KONTROL["tani"] = tani
    KONTROL["kaynak_secimi"] = secim
    KONTROL["reddedilen"] = red
    if not yeni:
        KONTROL["sonuc"] = "dogrulanan mum yok; eski dosya korundu"
        return
    eski.update(yeni)
    gunler = sorted({k[:10] for k in eski})[-200:]
    d = [eski[k] for k in sorted(eski) if k[:10] in gunler]
    cikti = {"surum": SURUM, "updated": simdi.strftime("%d.%m.%Y %H:%M"),
             "updatedAt": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
             "sembol": "XU100", "ad": "BIST 100", "aralik": "4 saat", "son": d[-1][0], "d": d}
    tmp = DOSYA + ".tmp"
    json.dump(cikti, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, DOSYA)
    KONTROL["sonuc"] = "ok: %d mum (%d gun), son %s, reddedilen gun %d" % (len(d), len(gunler), d[-1][0], len(red))


# ---------------- GUN ICI (gecici mum) ----------------
GUNICI_KONTROL_DOSYA = "bist100-4s-gunici-kontrol.json"
SINIR_DK = 14 * 60
KAPANIS_DK = 18 * 60


def yari_mum(mumlar, adim, gun, yari):
    """Bir gunun sabah (0) ya da ogleden sonra (1) mumu; veri o yarinin sonuna kadar gelmediyse None."""
    K = [x for x in acilis_seansi(sorted(mumlar)) if x[0].strftime("%Y-%m-%d") == gun]
    S = []
    for t, o, h, l, c in K:
        bas = t.hour * 60 + t.minute
        if bas < SINIR_DK < bas + adim:
            return None                      # 14:00 sinirini asan mum: kullanilmaz
        if (yari == 0 and bas + adim <= SINIR_DK) or (yari == 1 and bas >= SINIR_DK):
            S.append((t, o, h, l, c))
    if not S:
        return None
    son = S[-1][0].hour * 60 + S[-1][0].minute + adim
    if son < (SINIR_DK if yari == 0 else KAPANIS_DK):
        return None                          # yarinin sonuna kadar veri yok (mum bitmemis)
    return [S[0][1], max(x[2] for x in S), min(x[3] for x in S), S[-1][4]]


def gunici():
    simdi = datetime.datetime.utcnow() + datetime.timedelta(seconds=TZ)
    bugun = simdi.strftime("%Y-%m-%d")
    dk = simdi.hour * 60 + simdi.minute
    K = {"calisma": simdi.strftime("%Y-%m-%d %H:%M"), "surum": SURUM, "kaynak": {}, "sonuc": None}
    try:
        if not os.path.exists(DOSYA):
            K["sonuc"] = "ana dosya yok; bir sey yazilmadi"
            return K
        j = json.load(open(DOSYA, encoding="utf-8"))
        if j.get("surum") != SURUM or not j.get("d"):
            K["sonuc"] = "ana dosya gecerli degil; bir sey yazilmadi"
            return K
        if any(b[0][:10] == bugun for b in j["d"]):
            j["gecici"] = []
            K["sonuc"] = "bugun zaten dogrulanmis; gecici mum yok"
            yaz(j)
            return K
        ref = j["d"][-1][4]
        kaynak = {}
        for ad, aralik, adim, donem in (("tv_1s", "1h", 60, "3ay"), ("tv_5dk", "5m", 5, "1ay")):
            try:
                kaynak[ad] = (tv(aralik, donem), adim)
                m = kaynak[ad][0]
                K["kaynak"][ad] = "ok (%d mum, son %s)" % (len(m), m[-1][0].strftime("%Y-%m-%d %H:%M"))
            except Exception as e:
                K["kaynak"][ad] = "hata: %s" % str(e)[:160]
        if len(kaynak) < 2:
            K["sonuc"] = "iki kaynak da gerekli, biri calismadi; eski dosya korundu"
            return K
        gecici, notlar = [], []
        for yari, saat, esik in ((0, "10:00", 14 * 60 + 3), (1, "14:00", 18 * 60 + 12)):
            if dk < esik:
                notlar.append("%s mumu: saat henuz erken" % saat)
                continue
            a = yari_mum(kaynak["tv_1s"][0], 60, bugun, yari)
            b = yari_mum(kaynak["tv_5dk"][0], 5, bugun, yari)
            if not a or not b:
                notlar.append("%s mumu: veri eksik/bitmemis (1s %s, 5dk %s)" % (saat, bool(a), bool(b)))
                break
            c = a[3]
            fark = max(abs(x - y) for x, y in zip(a, b)) / c
            o, h, l, cc = a
            if fark > TOL:
                notlar.append("%s mumu: kaynaklar uyusmadi (%%%.3f)" % (saat, fark * 100))
                break
            if not (h >= max(o, cc) and l <= min(o, cc) and h > l and abs(cc / ref - 1) <= 0.10 and abs(o / ref - 1) <= 0.10):
                notlar.append("%s mumu: tutarlilik testi gecmedi" % saat)
                break
            gecici.append([bugun + " " + saat] + [round(v, 2) for v in a])
        j["gecici"] = gecici
        j["gecici_updated"] = simdi.strftime("%d.%m.%Y %H:%M")
        yaz(j)
        K["sonuc"] = "ok: %d gecici mum; %s" % (len(gecici), "; ".join(notlar) or "tam")
    except Exception as e:
        K["sonuc"] = "beklenmeyen hata: %s; eski dosya korundu" % str(e)[:200]
    return K


def yaz(j):
    tmp = DOSYA + ".tmp"
    json.dump(j, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, DOSYA)


def endeks_dosyasi():
    """BIST 100 + BIST Banka mumlari (ana ekrandaki endeks kutusu). Hata olursa ana dosyayi etkilemez."""
    try:
        import hisse_4s
        hisse_4s.endeksler()
    except BaseException as e:
        print("endeks dosyasi yazilamadi:", str(e)[:200])


if __name__ == "__main__":
    if "--gunici" in sys.argv:
        K = gunici()
        json.dump(K, open(GUNICI_KONTROL_DOSYA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(K["sonuc"])
        endeks_dosyasi()
        sys.exit(0)
    try:
        main()
    except Exception as e:
        KONTROL["sonuc"] = "beklenmeyen hata: %s; eski dosya korundu" % str(e)[:200]
    json.dump(KONTROL, open(KONTROL_DOSYA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(KONTROL["sonuc"])
    endeks_dosyasi()
    sys.exit(0)
