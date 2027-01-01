# Ucuncu fiyat kaynagi: BIST 100 hisselerinin son kapanislari Is Yatirim'dan alinir. Cikti: ucuncu-fiyat.json
# Sanal asistan (stratejist.html) bunu Yahoo ve TradingView kaynakli fiyatlarla karsilastirir; uc kaynaktan ikisi tutunca o deger kullanilir.
# Cekilemeyen hissede onceki kayit (kendi tarihiyle) korunur, uydurma deger yazilmaz.
import concurrent.futures, datetime, json, time, urllib.request

DOSYA = "ucuncu-fiyat.json"
BASLA, BUTCE = time.time(), 8 * 60      # en fazla 8 dakika; sure dolunca eldekiler kaydedilir
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
TR = datetime.timezone(datetime.timedelta(hours=3))


def ayikla(j):
    """Is Yatirim cevabindan [[tarih, kapanis], ...] (eskiden yeniye, en fazla son 3 gun)."""
    o = {}
    for r in (j or {}).get("value") or []:
        t, c = r.get("HGDG_TARIH"), r.get("HGDG_KAPANIS")
        try:
            g, a, y = t.split("-")
            c = float(c)
        except Exception:
            continue
        if c > 0 and len(y) == 4:
            o["%s-%s-%s" % (y, a, g)] = round(c, 4)
    return [[t, o[t]] for t in sorted(o)][-3:]


HATA = {}


def cek(kod):
    b = datetime.datetime.now(TR).date()
    a = b - datetime.timedelta(days=14)
    u = ("https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/Common/Data.aspx/HisseTekil"
         "?hisse=%s&startdate=%s&enddate=%s") % (kod, a.strftime("%d-%m-%Y"), b.strftime("%d-%m-%Y"))
    son = "bos cevap"
    for i in range(3):
        if time.time() - BASLA > BUTCE:
            son = "sure doldu (%s)" % son
            break
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r:
                v = ayikla(json.loads(r.read().decode("utf-8")))
            if v:
                return v
        except Exception as e:
            son = "%s: %s" % (type(e).__name__, str(e)[:120])
        u = u if u.endswith(".json") else u + ".json"   # sitenin iki adres bicimi de denenir
        time.sleep(2 * (i + 1))
    HATA[kod] = son
    print(kod, "alinamadi:", son)
    return []


def main():
    liste = json.load(open("bist100-son.json", encoding="utf-8"))["stocks"]
    try:
        eski = json.load(open(DOSYA, encoding="utf-8")).get("hisse") or {}
    except Exception:
        eski = {}
    simdi = datetime.datetime.now(TR)
    acik = simdi.weekday() < 5 and simdi.strftime("%H:%M") < "18:20"   # seans bitmeden bugunun satiri kapanis degildir
    yeni, tamam = {}, 0
    with concurrent.futures.ThreadPoolExecutor(6) as h:      # ayni anda 6 hisse: site yavas olsa da biter
        sonuc = dict(zip(liste, h.map(cek, liste)))
    for k in liste:
        s = sonuc.get(k) or []
        if acik:
            s = [x for x in s if x[0] != simdi.strftime("%Y-%m-%d")]
        if s:
            yeni[k], tamam = s, tamam + 1
        elif k in eski:
            yeni[k] = eski[k]
    print("alinan:", tamam, "toplam:", len(yeni), "hisse:", len(liste), "sure:", round(time.time() - BASLA))
    json.dump({"updatedAt": simdi.isoformat(timespec="seconds"), "kaynak": "Is Yatirim", "alinan": tamam, "sure_sn": round(time.time() - BASLA),
               "hata": dict(list(HATA.items())[:5]), "hisse": yeni},
              open(DOSYA, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
