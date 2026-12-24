# Getiri tablosunun uzun gecmisi (getiri.yml calistirir). Cikti: getiri.json
# Her hisse icin yalniz birkac referans kapanis saklanir: 1, 2, 3, 5, 10 yil oncesi ve eldeki en eski fiyat.
# Kural: uzun gecmis (borsapy) panelin dogrulanmis mumlariyla (bist100.json) ayni duzeyde degilse o hisse yazilmaz;
# supheli sicramanin (tek gunde %30+) gerisine gidilmez. Cekilemeyen hissede onceki kayit korunur.
import calendar, datetime, json, statistics, time

TABAN = "2012-06-01"  # kaynagin en eski gunu Mayis 2012: bundan sonra baslayan seri = halka arz


def geri(gun, yil):
    y, a, g = int(gun[:4]) - yil, int(gun[5:7]), int(gun[8:])
    return "%04d-%02d-%02d" % (y, a, min(g, calendar.monthrange(y, a)[1]))


def son_kapanis(tarihler, seri, hedef):
    onceki = [t for t in tarihler if t <= hedef]
    return [onceki[-1], round(seri[onceki[-1]], 6)] if onceki else None


def cek(kod):
    import borsapy as bp
    for i in range(3):
        try:
            df = bp.Ticker(kod).history(period="max")
            s = {str(t)[:10]: float(r["Close"]) for t, r in df.iterrows() if r.get("Close") and r["Close"] > 0}
            if s:
                return s
        except Exception as e:
            print(kod, "hata:", e)
        time.sleep(3 * (i + 1))
    return None


def hesapla(seri, panel):
    """panel: bist100.json mumlari [[tarih,a,y,d,k,h],...]. Donen: (kayit ya da None, sebep)"""
    p = {x[0]: x[4] for x in panel if x[4]}
    ortak = sorted(t for t in seri if t in p)
    if len(ortak) < 60:
        return None, "ortak gun az"
    oran = {t: seri[t] / p[t] for t in ortak}
    genel = statistics.median(oran.values())
    for yil in sorted({t[:4] for t in ortak}):
        yo = [oran[t] for t in ortak if t[:4] == yil]
        if len(yo) >= 20 and abs(statistics.median(yo) / genel - 1) > 0.03:
            return None, "%s yilinda duzey farkli" % yil
    g = sorted(seri)
    son = ortak[-1]
    if abs(oran[son] / genel - 1) > 0.03:
        return None, "son gun farkli"
    kirik = max((b for a, b in zip(g, g[1:]) if abs(seri[b] / seri[a] - 1) > 0.30), default="")
    guvenli = [t for t in g if t >= kirik]
    halka_arz = not kirik and g[0] > TABAN
    if halka_arz and g[0] > (datetime.date.fromisoformat(panel[0][0]) + datetime.timedelta(days=7)).isoformat():
        return None, "kaynak gecmisi eksik"
    kayit = {"son": [son, round(seri[son], 6)]}
    for yil in (1, 2, 3, 5, 10):
        r = son_kapanis(guvenli, seri, geri(son, yil))
        if r:
            kayit["y%d" % yil] = r
        elif halka_arz:
            kayit["y%d" % yil] = None  # o tarihte hisse yoktu
    if not kirik:
        kayit["ilk"] = [g[0], round(seri[g[0]], 6)]
    return kayit, "tamam" if not kirik else "sicrama %s" % kirik


def main():
    panel = json.load(open("bist100.json", encoding="utf-8"))["stocks"]
    try:
        eski = json.load(open("getiri.json", encoding="utf-8"))["stocks"]
    except Exception:
        eski = {}
    cikti, notlar = {}, {}
    for kod, v in panel.items():
        seri = cek(kod)
        kayit, sebep = hesapla(seri, v["d"]) if seri else (None, "cekilemedi")
        if kayit is None and sebep == "cekilemedi" and kod in eski:
            kayit = eski[kod]
        if kayit:
            cikti[kod] = kayit
        if sebep != "tamam":
            notlar[kod] = sebep
        time.sleep(0.5)
    print("yazilan:", len(cikti), "/", len(panel), "notlar:", notlar)
    if not cikti:
        raise SystemExit("hicbir hisse alinamadi, dosya degistirilmedi")
    simdi = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    json.dump({"updatedAt": simdi, "stocks": cikti, "notlar": notlar}, open("getiri.json", "w", encoding="utf-8"),
              ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
