# Hisse analizi listesi icin BIST 100 verisi (bist100.yml calistirir). Ciktilari: bist100.json, bist100-kontrol.json
# 1) BIST 100 hisse listesi birden fazla siteden okunur; bir hisse en az IKI kaynakta gorunuyorsa listeye alinir.
#    Kaynaklar tutmazsa ya da yeterli kaynak calismazsa onceki dogrulanmis liste korunur (tahmin yazilmaz).
# 2) Her hissenin son 5 yillik gunluk mumu alinir. Kural analiz_veri.py ile aynidir: bir gunun KAPANISI en az iki
#    kaynakta (Yahoo, borsapy) ayni degilse Is Yatirim ile cozulur; cozulemezse o gun alinmaz (uydurulmaz).
# Diger dosyalara dokunmaz.
import json, os, re, signal, sys, time, datetime, html as H, urllib.request
import analiz_veri as av

YIL = 5
av.BAS = av.BUGUN - datetime.timedelta(days=366 * YIL)
av.BAS_S = av.BAS.isoformat()
UA = av.UA
KOD_RE = re.compile(r"^[A-Z][A-Z0-9]{2,5}$")
YASAK = {"BIST", "XU100", "XU030", "XU050", "HISSE", "KOD", "TL", "USD", "EUR", "SON", "FIYAT", "ADI", "SEMBOL"}
LISTE_MIN, LISTE_MAX = 90, 105
KONTROL = {"liste_kaynaklari": {}, "hisseler": {}}
# Zaman guvenligi (11.12.2026): is 60 dk sinirina takilip iptal olunca hicbir sey kaydedilmiyordu.
# Artik toplam sure butcesi var; bitince kalan hisseler icin onceki dogrulanmis veri korunur ve dosya yine yazilir.
BASLA = time.time()
BUTCE_SN = int(os.environ.get("BUTCE_DK", "38")) * 60   # tum hisseler icin en fazla bu kadar
HISSE_SN = int(os.environ.get("HISSE_SN", "150"))        # tek hisse en fazla bu kadar surebilir
YAKIN_GUN = 200                                          # eski verisi olan hissede Is Yatirim'a sadece son bu kadar gun sorulur


class Sure(BaseException):  # "except Exception" ile yutulmasin
    pass


def _alarm(*_):
    raise Sure("tek hisse suresi (%d sn) doldu" % HISSE_SN)


def kalan():
    return BUTCE_SN - (time.time() - BASLA)


def html_al(url):
    r = urllib.request.urlopen(urllib.request.Request(url, headers=dict(UA, **{"Accept-Language": "tr-TR,tr;q=0.9"})), timeout=40)
    return r.read().decode("utf-8", "replace")


def tablo_kodlari(sayfa):
    """Tablo satirlarinin ilk hucresindeki hisse kodlarini (ve yanindaki adi) cikarir."""
    out = {}
    for satir in re.findall(r"<tr[^>]*>(.*?)</tr>", sayfa, re.S | re.I):
        hucre = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", satir, re.S | re.I)
        if not hucre:
            continue
        metin = H.unescape(re.sub(r"<[^>]+>", " ", hucre[0])).split()
        if not metin:
            continue
        k = metin[0].strip().upper()
        if KOD_RE.match(k) and k not in YASAK:
            out[k] = " ".join(metin[1:])[:60]
    return out


def kaynak_bloomberght():
    base = "https://www.bloomberght.com/borsa/hisseler/bist-100-endeksi"
    s1 = html_al(base)
    out = tablo_kodlari(s1)
    linkler = set()
    for h in re.findall(r'href="([^"]*bist-100-endeksi[^"]*)"', s1):
        h = H.unescape(h)
        if h != base and h.rstrip("/") != base and re.search(r"\d", h.split("bist-100-endeksi")[-1]):
            linkler.add(h if h.startswith("http") else "https://www.bloomberght.com" + h)
    for n in range(2, 8):
        linkler.update([base + "?page=%d" % n, base + "/%d" % n])
    for u in sorted(linkler):
        try:
            once = len(out)
            out.update(tablo_kodlari(html_al(u)))
            KONTROL["liste_kaynaklari"].setdefault("bloomberght_sayfalar", {})[u] = len(out) - once
        except Exception as e:
            KONTROL["liste_kaynaklari"].setdefault("bloomberght_sayfalar", {})[u] = "hata: %s" % e
        time.sleep(0.5)
    return out


def kaynak_mynet():
    return tablo_kodlari(html_al("https://finans.mynet.com/borsa/endeks/xu100-bist-100/endekshisseleri/"))


def kaynak_borsapy():
    import borsapy as bp
    ix = bp.Index("XU100")
    KONTROL["liste_kaynaklari"]["borsapy_ozellikler"] = [a for a in dir(ix) if not a.startswith("_")]
    sonuc = None
    for ad in ("components", "constituents", "component_list", "symbols", "stocks"):
        try:
            v = getattr(ix, ad)
            v = v() if callable(v) else v
            if v is not None and len(v):
                sonuc = v
                break
        except Exception:
            continue
    if sonuc is None:
        for ad in ("index_components", "components"):
            fn = getattr(bp, ad, None)
            if callable(fn):
                try:
                    sonuc = fn("XU100")
                    break
                except Exception:
                    pass
    out = {}
    if sonuc is None:
        return out
    try:  # DataFrame
        sonuc = sonuc.to_dict("records")
    except Exception:
        pass
    for x in sonuc:
        if isinstance(x, str):
            k, a = x, ""
        elif isinstance(x, dict):
            k = next((x[c] for c in ("symbol", "Symbol", "code", "kod", "ticker", "Kod", "SEMBOL") if c in x), "")
            a = next((x[c] for c in ("name", "Name", "ad", "unvan", "title") if c in x), "")
        else:
            continue
        k = str(k).upper().replace(".IS", "").strip()
        if KOD_RE.match(k) and k not in YASAK:
            out[k] = str(a or "")[:60]
    return out


def bist100_listesi(onceki):
    sonuclar = {}
    for ad, fn in (("borsapy", kaynak_borsapy), ("bloomberght", kaynak_bloomberght), ("mynet", kaynak_mynet)):
        try:
            sonuclar[ad] = fn()
        except Exception as e:
            sonuclar[ad] = {}
            KONTROL["liste_kaynaklari"][ad + "_hata"] = str(e)[:300]
        KONTROL["liste_kaynaklari"][ad] = sorted(sonuclar[ad])
        print("Liste kaynagi", ad, len(sonuclar[ad]))
    calisan = [s for s, v in sonuclar.items() if len(v) >= LISTE_MIN]
    say = {}
    for s in calisan:
        for k in sonuclar[s]:
            say[k] = say.get(k, 0) + 1
    dogru = sorted(k for k, n in say.items() if n >= 2)
    tek = sorted(k for k, n in say.items() if n == 1)
    KONTROL["liste_kaynaklari"].update({"calisan": calisan, "dogrulanan_sayi": len(dogru), "tek_kaynakta": tek})
    adlar = {}
    for s in ("mynet", "bloomberght", "borsapy"):
        for k, a in sonuclar.get(s, {}).items():
            if a and k not in adlar:
                adlar[k] = a
    if len(calisan) >= 2 and LISTE_MIN <= len(dogru) <= LISTE_MAX:
        return dogru, adlar, "dogrulandi (%s)" % ", ".join(calisan)
    eski = onceki.get("liste") or []
    if eski:
        print("Liste dogrulanamadi; onceki liste korunuyor")
        return eski, dict(onceki.get("adlar") or {}, **adlar), "onceki liste korundu (bugun dogrulanamadi)"
    return [], adlar, "dogrulanamadi"


def isy_parca(kod, bas, bit):
    out = {}
    u = ("https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/Common/Data.aspx/HisseTekil"
         "?hisse=%s&startdate=%s&enddate=%s") % (kod, bas.strftime("%d-%m-%Y"), bit.strftime("%d-%m-%Y"))
    for x in av.get(u).get("value") or []:
        try:
            t = datetime.datetime.strptime(x["HGDG_TARIH"], "%d-%m-%Y").strftime("%Y-%m-%d")
        except Exception:
            continue
        c = av.sayi(x.get("HGDG_KAPANIS"))
        if c:
            out[t] = {"c": round(c, 2), "h": av.sayi(x.get("HGDG_MAX")), "l": av.sayi(x.get("HGDG_MIN"))}
    return out


def isy_gerekli(kod, gunler):
    """Sadece kaynaklarin tutmadigi gunleri iceren 90 gunluk parcalar Is Yatirim'dan istenir."""
    parcalar, out, hata = set(), {}, []
    for g in gunler:
        d = datetime.date.fromisoformat(g)
        b = av.BAS + datetime.timedelta(days=((d - av.BAS).days // 90) * 90)
        parcalar.add(b)
    for b in sorted(parcalar):
        e = min(b + datetime.timedelta(days=89), av.BUGUN)
        try:
            out.update(isy_parca(kod, b, e))
        except Exception as x:
            hata.append("%s: %s" % (b, x))
        time.sleep(0.7)
    return out, hata


def hisse_verisi(kod, eski, bp_var):
    K, hatalar = {}, []
    kaynaklar = [("yahoo", av.yahoo)] + ([("borsapy", av.borsapy_gecmis)] if bp_var else [])
    for ad, fn in kaynaklar:
        try:
            K[ad] = fn(kod)
        except Exception as e:
            K[ad] = {}
            hatalar.append("%s: %s" % (ad, str(e)[:200]))
    seri, say, kayit = av.birlestir(K)
    # Tutmayan gunler (ya da bir kaynak hic gelmediyse tum donem) icin Is Yatirim ucuncu kaynak olarak sorulur
    if not K.get("yahoo") or not K.get("borsapy"):
        gunler = [(av.BAS + datetime.timedelta(days=i)).isoformat() for i in range(0, (av.BUGUN - av.BAS).days + 1, 90)]
    else:
        gunler = [x["tarih"] for x in kayit if "alinmadi" in x.get("neden", "")]
    if gunler and (eski or {}).get("d"):
        sinir = (av.BUGUN - datetime.timedelta(days=YAKIN_GUN)).isoformat()
        gunler = [g for g in gunler if g >= sinir]   # eski gunler onceki dogrulanmis veriden korunur
    if gunler:
        K["isyatirim"], h2 = isy_gerekli(kod, gunler)
        hatalar += ["isyatirim " + h for h in h2]
        seri, say, kayit = av.birlestir(K)
    eskiler = {r[0]: r for r in (eski or {}).get("d", [])}
    av.hacim_koru(seri, eskiler)
    mevcut = {r[0] for r in seri}
    # Daha once iki kaynakla dogrulanmis hicbir gun silinmez: bir kaynak o an eksik/gec verirse (tek kaynakta kalan gun "islem yok" sayilir)
    # onceki dogrulanmis mum korunur. (15 Aralik kapanisinin sabah calismasinda silinmesi bu yuzden oldu.)
    korunan_gun = [t for t in eskiler if t not in mevcut]
    if korunan_gun:
        seri = sorted(seri + [eskiler[t] for t in korunan_gun])
        say["onceki_dogrulanmis"] = len(korunan_gun)
        say["atlanan"] -= len(korunan_gun)
    KONTROL["hisseler"][kod] = {"ozet": say, "kaynak_gun": {s: len(v) for s, v in K.items()}, "hatalar": hatalar,
                                "alinmayan": [x for x in kayit if "alinmadi" in x.get("neden", "")][:30]}
    return seri


def main():
    try:
        onceki = json.load(open("bist100.json", encoding="utf-8"))
    except Exception:
        onceki = {}
    liste, adlar, durum = bist100_listesi(onceki)
    print("BIST 100 listesi:", durum, len(liste))
    KONTROL["liste_durumu"] = durum
    if not liste:
        json.dump(dict(KONTROL, updatedAt=av.SIMDI.strftime("%Y-%m-%dT%H:%M:%SZ")),
                  open("bist100-kontrol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("Liste dogrulanamadi; bist100.json degistirilmedi")
        return
    try:
        import borsapy  # noqa: F401
        bp_var = True
    except Exception:
        bp_var = False
    eski = onceki.get("stocks") or {}
    stocks, korunan, eksik, yapilmayan = {}, [], [], []
    # En eski verisi olan hisse once: sure yetmezse bir sonraki calisma kalanlardan devam etmis olur
    sira = sorted(liste, key=lambda k: ((eski.get(k) or {}).get("son") or "0000", k))
    signal.signal(signal.SIGALRM, _alarm)

    def yaz(son_mu):
        tum, kor = dict(stocks), list(korunan)
        for k in liste:
            if k not in tum and (eski.get(k) or {}).get("d"):
                tum[k] = eski[k]
                if k not in kor:
                    kor.append(k)
        if not tum:
            return None
        son = max(s["son"] for s in tum.values())
        # Durust tazelik: listenin en az %80'i bu calismada gercekten yenilenmediyse "updatedAt" eski kalir,
        # panel "guncellenmedi" gosterir (yari yenilenmis veri tam guncel gibi gorunmez).
        taze = [k for k in stocks if k not in korunan]
        tam = len(taze) >= 0.8 * len(liste)
        ua = av.SIMDI.strftime("%Y-%m-%dT%H:%M:%SZ") if tam else (onceki.get("updatedAt") or "")
        veri = {"updated": son, "updatedAt": ua, "denendiAt": av.SIMDI.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "yenilenen": len(taze), "kismi": not tam, "liste": liste, "liste_durumu": durum,
                "adlar": {k: adlar.get(k, "") for k in liste}, "korunan": kor,
                "eksik": [k for k in liste if k not in tum], "yapilmayan": yapilmayan, "stocks": tum}
        if son_mu or len(stocks) % 15 == 0:
            json.dump(veri, open("bist100.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
            KONTROL.update({"updatedAt": veri["denendiAt"], "yenilenen": veri["yenilenen"], "kismi": veri["kismi"], "hisse_sayisi": len(tum), "korunan": kor, "eksik": veri["eksik"],
                            "yapilmayan": yapilmayan, "sure_sn": int(time.time() - BASLA)})
            json.dump(KONTROL, open("bist100-kontrol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return veri

    for i, kod in enumerate(sira):
        if kalan() < 60:
            yapilmayan.append(kod)
            continue
        signal.alarm(int(max(5, min(HISSE_SN, kalan() - 30))))
        try:
            seri = hisse_verisi(kod, eski.get(kod), bp_var)
        except Sure as e:
            seri = []
            KONTROL["hisseler"].setdefault(kod, {})["hatalar"] = [str(e)]
            KONTROL["hisseler"][kod].setdefault("ozet", {})
        finally:
            signal.alarm(0)
        if len(seri) >= av.EN_AZ_GUN:
            stocks[kod] = {"ad": adlar.get(kod, ""), "d": seri, "son": seri[-1][0]}
        elif (eski.get(kod) or {}).get("d"):
            stocks[kod] = eski[kod]
            korunan.append(kod)
        else:
            eksik.append(kod)
        print(i + 1, kod, len(seri), KONTROL["hisseler"].get(kod, {}).get("ozet"), "kalan sure %d sn" % kalan(), flush=True)
        yaz(False)
        time.sleep(0.3)
    if yapilmayan:
        print("Sure butcesi doldu; bu hisseler icin onceki dogrulanmis veri korundu:", yapilmayan)
    veri = yaz(True)
    if not veri:
        print("Hic hisse verisi alinamadi; dosya degistirilmedi")
        sys.exit(1)
    korunan = veri["korunan"]
    eksik = veri["eksik"]
    print("Tamam.", len(veri["stocks"]), "hisse (bu calismada yenilenen %d). Korunan:" % veri["yenilenen"], korunan, "Eksik:", eksik)


if __name__ == "__main__":
    main()
