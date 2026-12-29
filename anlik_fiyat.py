# Anlik (gun ici) fiyat botu: anlik.json
# Seans icinde 5 dakikada bir portfoydeki hisseler (fiyat.yml HISSELER), BIST 100'deki tum hisseler ve BIST 100 ile BIST Banka endeksleri
# icin son fiyati alir ve hemen kaydeder. Liste bist100.json ve bist250-ek.json'dan (ek 150 hisse) okunur, BIST 100 degisince kendiliginden guncellenir.
# Kaynak sirasi: 1) Yahoo (query1)  2) Yahoo (query2)  3) TradingView (borsapy) 5 dakikalik mum.
# Hicbiri gelmezse o hissenin bir onceki anlik degeri (kendi saatiyle) korunur; uydurma deger yazilmaz.
# Tek calisma ~32 dakika surer; Tetikleyici her 30 dakikada yenisini siraya koyar, bosluk kalmaz.
# Panel hem bu dosyayi hem analiz botunun gunici.json'unu okur, hangisi daha yeniyse onu gosterir (iki bagimsiz yol).
import json, os, sys, time, datetime, subprocess, urllib.request

TZ = datetime.timedelta(hours=3)
UA = {"User-Agent": "Mozilla/5.0"}
ENDEKSLER = ("XU100", "XBANK")
SURE = int(os.environ.get("ANLIK_SURE_SN", str(33 * 60)))  # 30 dk aralikli tetiklemeden biraz uzun: siradaki calisma hep hazir bekler
ARALIK = 300
BASLA = time.time()


def tr_simdi():
    return datetime.datetime.now(datetime.timezone.utc) + TZ


def kodlar():
    """Once portfoy (fiyat.yml HISSELER), sonra BIST 100 listesi, en sonda endeks."""
    k = []
    try:
        import re
        m = re.search(r'HISSELER:\s*"([^"]*)"', open(".github/workflows/fiyat.yml", encoding="utf-8").read())
        k += [x.strip().upper() for x in (m.group(1) if m else "").split(",") if x.strip()]
    except Exception as e:
        print("fiyat.yml okunamadi:", e)
    try:
        k += list(json.load(open("bist100.json", encoding="utf-8")).get("liste") or [])
    except Exception as e:
        print("bist100.json okunamadi:", e)
    try:
        k += list(json.load(open("bist250-ek.json", encoding="utf-8")).get("liste") or [])  # 17.12.2026: BIST 100 disindaki 150 ek hisse de eklendi
    except Exception as e:
        print("bist250-ek.json okunamadi:", e)
    out = []
    for x in k:
        if x and x not in ENDEKSLER and x not in out:
            out.append(x)
    return out + list(ENDEKSLER)


def sayi(x):
    try:
        x = float(x)
    except Exception:
        return None
    return x if x == x and x > 0 else None


def yahoo(kod, bugun):
    semler = ([kod + ".IS", "%5E" + kod] if kod in ENDEKSLER else [kod + ".IS"])
    son = None
    for host, sem in [(h, s_) for s_ in semler for h in ("query1", "query2")]:
        u = "https://%s.finance.yahoo.com/v8/finance/chart/%s?range=1d&interval=5m&includePrePost=false" % (host, sem)
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=20) as r:
                res = json.loads(r.read().decode("utf-8"))["chart"]["result"][0]
            m = res.get("meta") or {}
            ts = res.get("timestamp") or []
            q = ((res.get("indicators") or {}).get("quote") or [{}])[0]
            bar = []
            for i, t in enumerate(ts):
                o, h, l, c = (q.get(a, [None] * (i + 1))[i] for a in ("open", "high", "low", "close"))
                if None in (o, h, l, c) or min(o, h, l, c) <= 0:
                    continue
                bar.append((t, o, h, l, c, (q.get("volume") or [0] * (i + 1))[i] or 0))
            fiyat, zaman = sayi(m.get("regularMarketPrice")), m.get("regularMarketTime")
            if not fiyat and bar:
                fiyat, zaman = bar[-1][4], bar[-1][0]
            if not fiyat or not zaman:
                son = "%s: fiyat yok" % host
                continue
            t = datetime.datetime.fromtimestamp(zaman, datetime.timezone.utc).replace(tzinfo=None) + TZ
            if t.date().isoformat() != bugun:
                son = "%s: bugunun verisi yok (%s)" % (host, t.date())
                continue
            o = bar[0][1] if bar else fiyat
            h = max([b[2] for b in bar] + [fiyat, sayi(m.get("regularMarketDayHigh")) or 0])
            l = min([b[3] for b in bar] + [fiyat] + ([sayi(m.get("regularMarketDayLow"))] if sayi(m.get("regularMarketDayLow")) else []))
            v = int(sayi(m.get("regularMarketVolume")) or sum(b[5] for b in bar))
            return [bugun, round(o, 4), round(h, 4), round(l, 4), round(fiyat, 2), v], t.strftime("%H:%M"), "yahoo-" + host
        except Exception as e:
            son = "%s: %s" % (host, str(e)[:100])
    raise RuntimeError(son or "yahoo")


def tradingview(kod, bugun):
    import borsapy as bp
    df = None
    for yap in ((lambda: bp.Index(kod).history(period="1d", interval="5m")) if kod in ENDEKSLER else (lambda: bp.Ticker(kod).history(period="1d", interval="5m")),
                (lambda: bp.Ticker(kod).history(period="5d", interval="5m"))):
        try:
            df = yap()
            if df is not None and len(df):
                break
        except Exception:
            df = None
    if df is None or not len(df):
        raise RuntimeError("tradingview bos")
    kol = {c.lower(): c for c in df.columns}
    bar = []
    for idx, row in df.iterrows():
        t = idx.to_pydatetime() if hasattr(idx, "to_pydatetime") else idx
        if getattr(t, "tzinfo", None) is not None:
            t = t.astimezone(datetime.timezone.utc).replace(tzinfo=None) + TZ
        elif t.hour < 9:
            t = t + TZ
        if t.date().isoformat() != bugun:
            continue
        try:
            o, h, l, c = (float(row[kol[k]]) for k in ("open", "high", "low", "close"))
        except Exception:
            continue
        if min(o, h, l, c) > 0:
            bar.append((t, o, h, l, c, float(row[kol["volume"]]) if "volume" in kol else 0))
    if not bar:
        raise RuntimeError("tradingview: bugunun verisi yok")
    son = bar[-1][0] + datetime.timedelta(minutes=5)
    return ([bugun, round(bar[0][1], 4), round(max(b[2] for b in bar), 4), round(min(b[3] for b in bar), 4),
             round(bar[-1][4], 2), int(sum(b[5] for b in bar))], min(son, tr_simdi().replace(tzinfo=None)).strftime("%H:%M"), "tradingview")


def tek(k, bugun):
    hata = []
    for ad, fn in (("yahoo", yahoo), ("tradingview", tradingview)):
        try:
            return fn(k, bugun), hata
        except Exception as e:
            hata.append("%s: %s" % (ad, str(e)[:120]))
    return None, hata


def tur(liste, onceki, bugun):
    """Hisseler 8 paralel istekle alinir; tur en fazla 200 sn surer, yetismeyen hissenin onceki degeri korunur."""
    from concurrent.futures import ThreadPoolExecutor, wait
    g, saat, kay, hata = {}, {}, {}, {}
    ex = ThreadPoolExecutor(max_workers=8)
    isler = {ex.submit(tek, k, bugun): k for k in liste}
    bitti, _ = wait(isler, timeout=200)
    for f in bitti:
        k = isler[f]
        try:
            r, h = f.result()
        except Exception as e:
            r, h = None, [str(e)[:120]]
        if r:
            g[k], saat[k], kay[k] = r
        if h and not r:
            hata[k] = h
    ex.shutdown(wait=False, cancel_futures=True)
    for k in liste:
        if k not in g and k in (onceki.get("gunici") or {}) and (onceki["gunici"][k] or [""])[0] == bugun:
            g[k], saat[k], kay[k] = onceki["gunici"][k], (onceki.get("saat") or {}).get(k, ""), "onceki"
        if k not in g and k not in hata:
            hata[k] = ["200 sn icinde yanit gelmedi"]
    return g, saat, kay, hata


def kaydet(veri):
    json.dump(veri, open("anlik.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    if os.environ.get("ANLIK_GIT") != "1":
        return
    sh = lambda *a: subprocess.run(a, capture_output=True, text=True)
    sh("git", "add", "anlik.json")
    if sh("git", "diff", "--cached", "--quiet").returncode == 0:
        return
    sh("git", "commit", "-m", "Anlik fiyat")
    for i in range(4):
        r = sh("git", "pull", "--rebase", "-X", "theirs", "origin", "main")
        if r.returncode != 0:
            sh("git", "rebase", "--abort")
        if sh("git", "push").returncode == 0:
            print("kaydedildi", flush=True)
            return
        time.sleep(4 * (i + 1))
    print("UYARI: push basarisiz", flush=True)


def main():
    sys.stdout.reconfigure(line_buffering=True)
    liste = kodlar()
    print("hisseler:", liste)
    while True:
        tr = tr_simdi()
        bugun = tr.date().isoformat()
        if tr.weekday() >= 5:
            print("hafta sonu"); return
        if (tr.hour, tr.minute) < (9, 55):
            # Seans 10:00'da acilir: erken baslayan calisma acilisi bekler (ilk fiyat acilistan hemen sonra gelsin)
            acilis = tr.replace(hour=10, minute=0, second=30, microsecond=0)
            bek = (acilis - tr).total_seconds()
            if bek > 25 * 60:
                print("seans acilmadi"); return
            print("acilis bekleniyor: %d sn" % bek); time.sleep(bek); continue
        if (tr.hour, tr.minute) > (18, 25):
            print("seans kapandi"); return
        try:
            onceki = json.load(open("anlik.json", encoding="utf-8"))
        except Exception:
            onceki = {}
        t0 = time.time()
        g, saat, kay, hata = tur(liste, onceki, bugun)
        print(tr.strftime("%H:%M"), "alinan %d/%d" % (sum(1 for k in kay if kay[k] != "onceki"), len(liste)), "sure %.0f sn" % (time.time() - t0), "hata:", hata or "-")
        if g:
            kaydet({"updatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "gunici": g, "saat": saat, "kaynak": kay, "hata": hata})
        elif not onceki:
            print("hic veri yok (tatil olabilir)"); return
        bekle = ARALIK - (time.time() - t0)
        if time.time() - BASLA + max(bekle, 0) + 60 > SURE:
            print("calisma suresi doldu; Tetikleyici yenisini baslatir"); return
        time.sleep(max(bekle, 5))


if __name__ == "__main__":
    main()
