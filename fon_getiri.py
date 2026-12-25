# Fonlarin 3 ve 5 yil onceki fiyatlari (getiri.yml calistirir). Cikti: fon-getiri.json
# fon-analiz.json yalniz ~1000 gunluk gecmis tutar; burada TEFAS'tan sadece referans gunleri cekilir.
# Kural: TEFAS fiyati panelin dogrulanmis fiyatiyla ayni degilse ya da arada 2 kati asan kopukluk (pay bolunmesi)
# varsa o fon icin eski donem yazilmaz. Cekilemeyen donemde onceki kayit korunur.
import calendar, datetime, json, time

ARA = 25  # TEFAS sik sorguda 429 veriyor: sorgular arasi bekleme (sn)


def oku(ad, v):
    try:
        return json.load(open(ad, encoding="utf-8"))
    except Exception:
        return v


def geri(gun, ay):
    y, a, g = int(gun[:4]), int(gun[5:7]) - ay, int(gun[8:])
    while a < 1:
        y, a = y - 1, a + 12
    while a > 12:
        y, a = y + 1, a - 12
    return "%04d-%02d-%02d" % (y, a, min(g, calendar.monthrange(y, a)[1]))


def pencere(hedef):
    """hedef gununde ya da hemen oncesinde her fonun fiyati {kod: (tarih, fiyat)}; alinamazsa None."""
    import tefas_yeni
    bit = datetime.datetime.strptime(hedef, "%Y-%m-%d")
    for deneme in range(3):
        rows = tefas_yeni.sorgula("YAT", "", bit - datetime.timedelta(days=9), bit)
        out = {}
        for x in rows or []:
            k, t, f = str(x.get("fonKodu") or "").upper().strip(), tefas_yeni._tarih(x.get("tarih")), float(x.get("fiyat") or 0)
            if k and f > 0 and t and t <= hedef and (k not in out or t > out[k][0]):
                out[k] = (t, f)
        time.sleep(ARA)
        if len(out) >= 100:
            return out
        time.sleep(60 * (deneme + 1))
        tefas_yeni._OLU.clear()
    return None


def panel_serileri():
    s = {k: v["s"] for k, v in oku("fon-analiz.json", {}).get("stocks", {}).items() if v.get("s")}
    for k, v in oku("nakit-fon-seri.json", {}).get("seri", {}).items():
        if v and k not in s:
            s[k] = v
    return s


def hesapla(seriler, al, eski):
    """al(hedef) -> pencere. Donen: (fonlar, notlar)"""
    son = max(v[-1][0] for v in seriler.values())
    y3, y5 = geri(son, 36), geri(son, 60)
    basi = min(v[0][0] for v in seriler.values())
    hedefler = {y3, y5, son}
    t = geri(y5, -6)
    while t < basi:
        hedefler.add(t)
        t = geri(t, -6)
    hedefler.add(max(v[0][0] for v in seriler.values() if v[0][0] <= geri(basi, -1)))
    W = {h: al(h) for h in sorted(hedefler, reverse=True)}
    if W[son] is None:
        raise SystemExit("TEFAS'tan guncel pencere alinamadi, dosya degistirilmedi")
    fonlar, notlar = {}, {}
    for kod, s in seriler.items():
        p = dict((a, b) for a, b in s)
        ortak = W[son].get(kod)
        if not ortak or ortak[0] not in p or abs(ortak[1] / p[ortak[0]] - 1) > 0.005:
            notlar[kod] = "guncel fiyat panelle uyusmuyor"
            if kod in eski:
                fonlar[kod] = eski[kod]
            continue
        kayit = {"son": [ortak[0], round(ortak[1], 6)]}
        for ad, hedef in (("y3", y3), ("y5", y5)):
            ara = [h for h in sorted(hedefler, reverse=True) if hedef <= h < son]
            if any(W[h] is None for h in ara):
                if eski.get(kod, {}).get(ad):
                    kayit[ad] = eski[kod][ad]
                continue
            r = W[hedef].get(kod)
            if not r:
                kayit[ad] = None  # o tarihte fon yoktu
                continue
            onceki, temiz = s[0][1], True
            for h in ara:
                if h < s[0][0] and kod in W[h]:
                    f = W[h][kod][1]
                    if not 0.5 < f / onceki < 2:
                        temiz = False
                        break
                    onceki = f
            if temiz:
                kayit[ad] = [r[0], round(r[1], 6)]
            else:
                kayit[ad] = None
                notlar[kod] = "fiyatta kopukluk"
        fonlar[kod] = kayit
    alinamayan = [h for h in W if W[h] is None]
    if alinamayan:
        notlar["_alinamayan"] = ",".join(sorted(alinamayan))
    return fonlar, notlar


def main():
    seriler = panel_serileri()
    fonlar, notlar = hesapla(seriler, pencere, oku("fon-getiri.json", {}).get("fonlar", {}))
    y3 = sum(1 for v in fonlar.values() if v.get("y3"))
    y5 = sum(1 for v in fonlar.values() if v.get("y5"))
    print("fon:", len(fonlar), "3Y:", y3, "5Y:", y5, "notlar:", notlar)
    simdi = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    json.dump({"updatedAt": simdi, "fonlar": fonlar, "notlar": notlar},
              open("fon-getiri.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
