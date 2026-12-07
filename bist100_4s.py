# -*- coding: utf-8 -*-
"""BIST 100 endeksi (XU100) icin 4 saatlik mumlar: bist100-4s.json (+ bist100-4s-kontrol.json)

Kurallar (yanlis ya da eksik veri yazilmaz):
- Saatlik mumlar Yahoo'dan alinir (Turkiye saati = UTC+3). Gunde 2 tane 4 saatlik mum olusur:
  1. mum = 10:00-13:59 saatlik mumlari (10, 11, 12, 13 hepsi olmali)
  2. mum = 14:00-18:59 saatlik mumlari (14, 15, 16, 17 hepsi olmali; 18 varsa eklenir)
  Eksik saatli mum (yarim gun, veri deligi) YAZILMAZ.
- Her gun, ayni kaynagin gunluk mumuyla karsilastirilir: gunun son kapanisi %0,6'dan fazla ayrisirsa ya da
  4 saatlik en yuksek/en dusuk gunluk araligin disina %0,3'ten fazla tasarsa o gun ALINMAZ.
- Kaynak calismazsa ya da hicbir mum dogrulanamazsa ESKI dosya korunur; bos/yanlis veri yazilmaz.
- Eski mumlar korunur, yeni dogrulananlar eklenir/guncellenir; son 200 is gunu tutulur.
"""
import json, os, sys, time, datetime, urllib.request, urllib.error

SEMBOL = "XU100.IS"
DOSYA = "bist100-4s.json"
KONTROL_DOSYA = "bist100-4s-kontrol.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; fiyat-bot)"}
KONTROL = {"calisma": None, "kaynak": {}, "gunler": {}, "sonuc": None}
TZ = 3 * 3600


def indir(sembol, aralik, rng):
    son_hata = None
    for host in ("query1", "query2"):
        u = "https://%s.finance.yahoo.com/v8/finance/chart/%s?range=%s&interval=%s&includePrePost=false" % (host, sembol, rng, aralik)
        for i in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r:
                    j = json.loads(r.read().decode("utf-8"))
                res = (j.get("chart") or {}).get("result")
                if res:
                    KONTROL["kaynak"]["%s_%s" % (aralik, host)] = "ok"
                    return res[0]
                son_hata = "bos sonuc"
            except Exception as e:
                son_hata = str(e)[:120]
                time.sleep(3 * (i + 1))
        KONTROL["kaynak"]["%s_%s" % (aralik, host)] = "hata: %s" % son_hata
    return None


def mumlar(res):
    ts = res.get("timestamp") or []
    q = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    out = []
    for i, t in enumerate(ts):
        try:
            o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
            v = (q.get("volume") or [0] * len(ts))[i] or 0
        except Exception:
            continue
        if None in (o, h, l, c) or min(o, h, l, c) <= 0:
            continue
        yer = datetime.datetime.utcfromtimestamp(t + TZ)
        out.append((yer, o, h, l, c, v))
    return out


def gunluk_harita(res):
    h = {}
    for yer, o, hi, lo, c, v in mumlar(res):
        h[yer.strftime("%Y-%m-%d")] = (o, hi, lo, c)
    return h


def dort_saatlik(saatlik, gunluk):
    gun = {}
    for yer, o, h, l, c, v in saatlik:
        gun.setdefault(yer.strftime("%Y-%m-%d"), []).append((yer, o, h, l, c, v))
    sonuc, reddedilen = {}, {}
    for g, L in sorted(gun.items()):
        A = [x for x in L if 10 <= x[0].hour <= 13]
        B = [x for x in L if 14 <= x[0].hour <= 18]
        if {x[0].hour for x in A} != {10, 11, 12, 13} or not {14, 15, 16, 17} <= {x[0].hour for x in B}:
            reddedilen[g] = "eksik saatlik mum (yarim gun ya da veri deligi)"
            continue
        barlar = []
        for ad, K in (("10:00", A), ("14:00", B)):
            K = sorted(K, key=lambda x: x[0])
            barlar.append([g + " " + ad, K[0][1], max(x[2] for x in K), min(x[3] for x in K), K[-1][4], int(sum(x[5] for x in K))])
        # gunluk mumla tutarlilik
        d = gunluk.get(g)
        if d:
            _, dh, dl, dc = d
            kap = barlar[-1][4]
            hi = max(b[2] for b in barlar); lo = min(b[3] for b in barlar)
            if abs(kap / dc - 1) > 0.006:
                reddedilen[g] = "kapanis gunluk mumla uyusmuyor (%.2f / %.2f)" % (kap, dc); continue
            if hi > dh * 1.003 or lo < dl * 0.997:
                reddedilen[g] = "en yuksek/en dusuk gunluk araligin disinda"; continue
        else:
            reddedilen[g] = "gunluk mum bulunamadi, dogrulanamadi"
            continue
        for b in barlar:
            sonuc[b[0]] = [round(x, 2) if isinstance(x, float) else x for x in b]
    return sonuc, reddedilen


def main():
    simdi = datetime.datetime.utcnow() + datetime.timedelta(seconds=TZ)
    KONTROL["calisma"] = simdi.strftime("%Y-%m-%d %H:%M")
    eski = {}
    if os.path.exists(DOSYA):
        try:
            for b in json.load(open(DOSYA, encoding="utf-8")).get("d", []):
                eski[b[0]] = b
        except Exception:
            eski = {}
    rng = "2mo" if eski else "1y"
    sh = indir(SEMBOL, "60m", rng)
    gn = indir(SEMBOL, "1d", rng)
    if not sh or not gn:
        KONTROL["sonuc"] = "kaynak alinamadi; eski dosya korundu"
        yaz_kontrol(); print(KONTROL["sonuc"]); return
    yeni, red = dort_saatlik(mumlar(sh), gunluk_harita(gn))
    KONTROL["gunler"] = red
    if not yeni:
        KONTROL["sonuc"] = "dogrulanan mum yok; eski dosya korundu"
        yaz_kontrol(); print(KONTROL["sonuc"]); return
    eski.update(yeni)
    anahtar = sorted(eski)
    gunler = sorted({k[:10] for k in anahtar})[-200:]
    d = [eski[k] for k in anahtar if k[:10] in gunler]
    cikti = {"updated": simdi.strftime("%d.%m.%Y %H:%M"), "updatedAt": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
             "sembol": "XU100", "ad": "BIST 100", "aralik": "4 saat", "son": d[-1][0], "d": d}
    tmp = DOSYA + ".tmp"
    json.dump(cikti, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, DOSYA)
    KONTROL["sonuc"] = "ok: %d mum, son %s, reddedilen gun %d" % (len(d), d[-1][0], len(red))
    yaz_kontrol(); print(KONTROL["sonuc"])


def yaz_kontrol():
    json.dump(KONTROL, open(KONTROL_DOSYA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        KONTROL["sonuc"] = "beklenmeyen hata: %s; eski dosya korundu" % str(e)[:200]
        yaz_kontrol(); print(KONTROL["sonuc"])
    sys.exit(0)
