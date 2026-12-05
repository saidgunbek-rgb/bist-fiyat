# Hisse analizi listesi icin F/K ve PD/DD verisi (temel.yml calistirir). Ciktilari: temel.json, temel-kontrol.json
# Yontem (test sonucuna gore):
#  1) Resmi mali tablodan (Is Yatirim MaliTablo; KAP'a verilen tablolar) kendimiz hesaplariz:
#       son 12 ay ana ortaklik net kari = bu yilin son donemi (kumulatif) + gecen yil tamami - gecen yilin ayni donemi
#       ozkaynak = ana ortakliga ait ozkaynak (son donem), hisse sayisi = odenmis sermaye (pay basi 1 TL nominal)
#       piyasa degeri = dogrulanmis son kapanis (bist100.json) x hisse sayisi
#  2) Ikinci kaynak: Is Yatirim sirket kartindaki "Cari Degerler" F/K, PD/DD ve piyasa degeri.
#  3) Tutmazsa nedeni aranir (birim, donem, konsolide/solo tablo, banka/sigorta formati) ve tekrar hesaplanir.
#     Her hissenin sonucu ve nasil bulundugu temel-kontrol.json'a yazilir. Uydurma deger yazilmaz.
# Tarayici F/K'yi her gun guncel fiyatla yeniden hesaplar (fiyat x hisse sayisi / kar); burada saklanan kar,
# ozkaynak ve hisse sayisidir.
import json, re, sys, time, datetime, urllib.request, traceback

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
SIMDI = datetime.datetime.now(datetime.timezone.utc)
BUGUN = (SIMDI + datetime.timedelta(hours=3)).date()
KONTROL = {"hisseler": {}}


def oku(url, n=3):
    for i in range(n):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read().decode("utf-8", "replace")
        except Exception:
            if i == n - 1:
                raise
            time.sleep(3 * (i + 1))


def sayi(x):
    try:
        return float(x)
    except Exception:
        return None


def tr_sayi(s):
    try:
        return float(s.replace(".", "").replace(",", "."))
    except Exception:
        return None


def malitablo(kod, grup, donemler):
    q = "".join("&year%d=%d&period%d=%d" % (i + 1, y, i + 1, p) for i, (y, p) in enumerate(donemler))
    u = ("https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/Common/Data.aspx/MaliTablo"
         "?companyCode=%s&exchange=TRY&financialGroup=%s%s") % (kod, grup, q)
    j = json.loads(oku(u))
    return (j.get("value") if isinstance(j, dict) else j) or []


def donem_listesi():
    """Son aciklanmis olabilecek donemden geriye: (yil, ay)"""
    y, out = BUGUN.year, []
    for yy in (y, y - 1, y - 2):
        for p in (12, 9, 6, 3):
            if (yy, p) < (y, 12) or yy < y:
                out.append((yy, p))
    return [d for d in out if datetime.date(d[0], d[1], 28) <= BUGUN]


def satir(L, kodlar=(), desen=None, bolum=None):
    for c in kodlar:
        for x in L:
            if x.get("itemCode") == c:
                return x
    if desen:
        for x in L:
            ad = (x.get("itemDescTr") or "").strip()
            if (bolum is None or str(x.get("itemCode") or "").startswith(bolum)) and re.search(desen, ad, re.I):
                return x
    return None


def tablo_al(kod):
    """Hissenin tablo grubunu ve son donemleri bulur. Doner: grup, son_donem, {donem: satirlar}"""
    D = donem_listesi()
    for grup in ("XI_29", "UFRS_K", "UFRS", "XI_29K"):
        # en yeni 4 donem
        try:
            L = malitablo(kod, grup, D[:4])
        except Exception:
            continue
        if not L:
            continue
        # hangi kolon dolu? value1..4 = D[0..3]
        dolu = [i for i in range(4) if any(sayi(x.get("value%d" % (i + 1))) not in (None, 0.0) for x in L)]
        if not dolu:
            continue
        son = D[dolu[0]]
        gerekli = [son, (son[0] - 1, 12), (son[0] - 1, son[1])]
        gerekli = list(dict.fromkeys(gerekli))
        try:
            L2 = malitablo(kod, grup, gerekli)
        except Exception:
            continue
        return grup, son, gerekli, L2
    return None, None, None, None


def kalemler(grup, L):
    """Kar (kumulatif, ana ortaklik), ozkaynak (ana ortaklik), odenmis sermaye satirlari"""
    if grup.startswith("XI_29"):
        kar = satir(L, ("3Z",), r"^ana ortakl[ıi]k paylar[ıi]$")
        oz = satir(L, ("2O",), r"ana ortakl[ıi][ğg]a ait [öo]zkaynak")
        sm = satir(L, ("2OA",), r"^[öo]denmi[şs] sermaye$")
        az = None
    else:
        # banka formati (test: AKBNK, GARAN); sigorta formati aciklamadan aranir
        kar = satir(L, ("2OV",), r"d[öo]nem net k[âa]r", bolum="2")
        oz = satir(L, ("2O",), r"^(xvi\.|v\.)?\s*([öo]zkaynaklar|[öo]z ?sermaye)( toplam[ıi])?$")
        sm = satir(L, ("2OA",), r"[öo]denmi[şs] sermaye|nominal\)? sermaye", bolum="2")
        az = satir(L, ("2OVA",), r"az[ıi]nl[ıi]k paylar[ıi]", bolum="2")
    return kar, oz, sm, az


def kart(kod):
    m = oku("https://www.isyatirim.com.tr/tr-tr/analiz/hisse/Sayfalar/sirket-karti.aspx?hisse=%s" % kod)
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>|<style.*?</style>", " ", m, flags=re.S | re.I)))
    a = re.search(r"Cari De[ğg]erler\*?\s*F/K\s*([\d.,]+|A/D|-)\s.*?PD/DD\s*([\d.,]+|A/D|-)", t)
    b = re.search(r"Piyasa De[ğg]eri\s*([\d.,]+)\s*mn\s*TL", t)
    s = re.search(r"Sekt[öo]r[üu]?\s*:?\s*([A-ZÇĞİÖŞÜa-zçğıöşü ,/&-]{3,40}?)\s{1,3}(?:Endeks|Halka|Piyasa|Kurulu|Adres|Telefon|Web)", t)
    return {"fk": (a.group(1) if a else None), "pddd": (a.group(2) if a else None),
            "pd_mn": (tr_sayi(b.group(1)) if b else None), "sektor": (s.group(1).strip() if s else None)}


def yakin(a, b, tol):
    return a is not None and b is not None and abs(a - b) <= tol


def isle(kod, fiyat):
    k = {"fiyat": fiyat}
    grup, son, donemler, L = tablo_al(kod)
    try:
        kr = kart(kod)
    except Exception as e:
        kr = {"hata": str(e)[:150]}
    k["kart"] = kr
    if not grup:
        k["durum"] = "tablo_yok"
        return k
    kar, oz, sm, az = kalemler(grup, L)
    k.update({"grup": grup, "donem": "%d/%d" % son, "satirlar": {"kar": kar and kar.get("itemDescTr"), "oz": oz and oz.get("itemDescTr"),
                                                                  "sermaye": sm and sm.get("itemDescTr")}})
    def v(x, i):
        return sayi(x.get("value%d" % (i + 1))) if x else None
    # donemler: [son, gecen yil 12, gecen yil ayni donem]  (son ay 12 ise ikisi ayni olabilir)
    i_son, i_y12 = 0, donemler.index((son[0] - 1, 12))
    i_yay = donemler.index((son[0] - 1, son[1])) if (son[0] - 1, son[1]) in donemler else i_y12
    k1, k12, k0 = v(kar, i_son), v(kar, i_y12), v(kar, i_yay)
    if son[1] == 12:
        ttm = k1
    else:
        ttm = (k1 + k12 - k0) if None not in (k1, k12, k0) else None
    ozk = v(oz, i_son)
    if az and ozk is not None and not grup.startswith("XI_29"):
        a = v(az, i_son) or 0
        ozk = ozk - a if a > 0 else ozk  # azinlik pozitifse ana ortakliga ait = toplam - azinlik
    hs = v(sm, i_son)
    k.update({"kar_ttm": ttm, "ozkaynak": ozk, "hisse_sayisi": hs})
    if not hs or not fiyat:
        k["durum"] = "sermaye_yok"
        return k
    pd = fiyat * hs
    k["pd"] = pd
    fk = pd / ttm if ttm and ttm > 0 else None
    pddd = pd / ozk if ozk and ozk > 0 else None
    k["fk"], k["pddd"] = (round(fk, 2) if fk else None), (round(pddd, 2) if pddd else None)
    # ikinci kaynakla karsilastirma (kart 1 ondalik yuvarlar)
    kfk = tr_sayi(kr.get("fk") or "") if kr.get("fk") not in (None, "A/D", "-") else None
    kpd = tr_sayi(kr.get("pddd") or "") if kr.get("pddd") not in (None, "A/D", "-") else None
    kpdm = kr.get("pd_mn")
    k["kontrol"] = {
        "piyasa_degeri": yakin(pd / 1e6, kpdm, max(1.0, 0.015 * (kpdm or 0))) if kpdm else None,
        "fk": (yakin(fk, kfk, 0.051 + 0.03 * (kfk or 0)) if fk and kfk else (fk is None and kr.get("fk") in ("A/D", "-") if ttm is not None else None)),
        "pddd": (yakin(pddd, kpd, 0.051 + 0.03 * (kpd or 0)) if pddd and kpd else (pddd is None and kr.get("pddd") in ("A/D", "-") if ozk is not None else None)),
    }
    kc = k["kontrol"]
    if kc["fk"] and kc["pddd"]:
        k["durum"] = "kesin"
    elif kc["fk"] is None and kc["pddd"] is None:
        k["durum"] = "ikinci_kaynak_yok"
    else:
        k["durum"] = "tutmadi"
    return k


def main():
    try:
        b = json.load(open("bist100.json", encoding="utf-8"))
    except Exception:
        print("bist100.json okunamadi"); sys.exit(1)
    liste = b.get("liste") or []
    try:
        onceki = json.load(open("temel.json", encoding="utf-8")).get("hisse") or {}
    except Exception:
        onceki = {}
    out = {}
    for i, kod in enumerate(liste):
        s = (b.get("stocks") or {}).get(kod) or {}
        fiyat = s["d"][-1][4] if s.get("d") else None
        try:
            k = isle(kod, fiyat)
        except BaseException:
            k = {"durum": "hata", "iz": traceback.format_exc()[-800:]}
        KONTROL["hisseler"][kod] = k
        if k.get("durum") == "kesin":
            out[kod] = {"donem": k["donem"], "kar": k["kar_ttm"], "oz": k["ozkaynak"], "hs": k["hisse_sayisi"],
                        "grup": "banka" if k["grup"].startswith("UFRS") else "sanayi", "durum": "kesin",
                        "sektor": (k.get("kart") or {}).get("sektor")}
        elif onceki.get(kod) and onceki[kod].get("durum") == "kesin":
            out[kod] = dict(onceki[kod], korundu=True)  # bugun dogrulanamadi: son dogrulanmis deger kalir
        if k.get("durum") != "kesin":
            try:
                _g, _s, _d, _L = tablo_al(kod)
                k["tum_satirlar"] = [[x.get("itemCode"), (x.get("itemDescTr") or "").strip(), x.get("value1")] for x in (_L or [])]
            except Exception:
                pass
        print(i + 1, kod, k.get("durum"), k.get("fk"), k.get("pddd"), (k.get("kart") or {}).get("fk"), (k.get("kart") or {}).get("pddd"), flush=True)
        time.sleep(0.7)
    H = KONTROL["hisseler"]
    say = {}
    for k in H.values():
        say[k.get("durum")] = say.get(k.get("durum"), 0) + 1
    KONTROL.update({"updatedAt": SIMDI.strftime("%Y-%m-%dT%H:%M:%SZ"), "ozet": say,
                    "tutmayan": [c for c, k in H.items() if k.get("durum") != "kesin"]})
    json.dump(KONTROL, open("temel-kontrol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if out:
        json.dump({"updatedAt": SIMDI.strftime("%Y-%m-%dT%H:%M:%SZ"), "hisse": out}, open("temel.json", "w", encoding="utf-8"),
                  ensure_ascii=False, separators=(",", ":"))
    print("Ozet:", say, flush=True)


if __name__ == "__main__":
    main()
