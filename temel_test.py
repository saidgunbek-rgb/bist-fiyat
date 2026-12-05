# F/K ve PD/DD icin KAYNAK TESTI (panele veri yazmaz). Ciktisi: temel-test.json
# Amac: BIST 100 hisseleri icin iki bagimsiz kaynaktan (Is Yatirim mali tablolari, borsapy) net kar / ozkaynak / piyasa degeri
# alinabiliyor mu, ve iki kaynak birbirini tutuyor mu? Sonuca gore gercek F/K ve PD/DD botu yazilir.
import json, re, sys, time, datetime, urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
BUGUN = datetime.date.today()
OZEL = ["THYAO", "AKBNK", "KCHOL", "EREGL"]  # ham tablo ornekleri (kendi gozumle bakmak icin)
BASLA = time.time()
SURE = 25 * 60  # en fazla 25 dakika; dolarsa o ana kadarki sonuc kaydedilir
SONUC = {"updatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "ham": {}, "hisseler": {}, "ozet": {}}


def get(url):
    for i in range(2):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20))
        except Exception:
            if i == 1:
                raise
            time.sleep(2)


def sayi(x):
    try:
        x = float(str(x).replace(",", "."))
    except Exception:
        return None
    return x if x == x else None


# ---------- Kaynak 1: Is Yatirim mali tablo ----------
def isy_tablo(kod, grup, y, p, y2, p2, y3, p3):
    u = ("https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/Common/Data.aspx/MaliTablo"
         "?companyCode=%s&exchange=TRY&financialGroup=%s&year1=%d&period1=%d&year2=%d&period2=%d&year3=%d&period3=%d") % (
        kod, grup, y, p, y2, p2, y3, p3)
    return (get(u).get("value") or [])


def satir_bul(satirlar, desenler):
    """Aciklamasi desenlerden birine uyan ilk satir (desen sirasi onemli: once en ozel)."""
    for d in desenler:
        for s in satirlar:
            ad = (s.get("itemDescTr") or "").strip()
            if re.search(d, ad, re.I):
                return s
    return None


def isy_temel(kod):
    """Son aciklanan donemi bulur; net kar (ana ortaklik, son 12 ay) ve ozkaynak (ana ortaklik) dondurur."""
    hata = []
    for grup in ("XI_29", "UFRS"):  # sanayi/hizmet; banka ve finans
        for y, p in ((BUGUN.year, 9), (BUGUN.year, 6), (BUGUN.year, 3), (BUGUN.year - 1, 12), (BUGUN.year - 1, 9)):
            try:
                t = isy_tablo(kod, grup, y, p, y - 1, 12, y - 1, p)
            except Exception as e:
                hata.append("%s %s/%s: %s" % (grup, y, p, str(e)[:80]))
                break
            if not t:
                continue
            kar = satir_bul(t, [r"ana ortakl.*d[öo]nem k[âa]r", r"ana ortakl.*pay", r"^net d[öo]nem k[âa]r[ıi]"])
            oz = satir_bul(t, [r"^ana ortakl.*[öo]zkaynak", r"^[öo]zkaynaklar$", r"[öo]zkaynaklar"])
            if not kar or not oz:
                continue
            v1, v2, v3 = (sayi(kar.get("value%d" % i)) for i in (1, 2, 3))
            if v1 is None:
                continue
            # kumulatif: son 12 ay = bu yilin donemi + gecen yil tamami - gecen yilin ayni donemi
            ttm = v1 if p == 12 else (v1 + v2 - v3 if v2 is not None and v3 is not None else None)
            return {"grup": grup, "donem": "%d/%d" % (y, p), "kar_ttm": ttm, "ozkaynak": sayi(oz.get("value1")),
                    "kar_satiri": kar.get("itemDescTr"), "oz_satiri": oz.get("itemDescTr")}, hata
    return None, hata


# ---------- Kaynak 2: borsapy ----------
def bp_temel(kod, bp):
    out, hata = {}, []
    try:
        t = bp.Ticker(kod)
    except Exception as e:
        return None, ["Ticker: %s" % str(e)[:100]]
    try:
        info = dict(t.info)
        out["piyasa_degeri"] = sayi(info.get("marketCap"))
        out["fk_hazir"] = sayi(info.get("trailingPE"))
        out["fiyat"] = sayi(info.get("last"))
        out["sektor"] = info.get("sector")
        out["sanayi"] = info.get("industry")
        out["info_anahtarlari"] = sorted(info.keys())[:60]
    except Exception as e:
        hata.append("info: %s" % str(e)[:100])
    for ad in ("ttm_income_stmt", "quarterly_balance_sheet"):
        try:
            df = getattr(t, ad)
            out[ad + "_satirlar"] = [str(i) for i in list(df.index)[:80]]
            out[ad + "_sutunlar"] = [str(c) for c in list(df.columns)[:6]]
            out[ad] = {str(i): [sayi(v) for v in list(df.loc[i].values)[:4]] for i in list(df.index)[:80]}
        except Exception as e:
            hata.append("%s: %s" % (ad, str(e)[:100]))
    return out, hata


def bp_deger(out, tablo, desenler):
    d = (out or {}).get(tablo) or {}
    for dz in desenler:
        for ad, v in d.items():
            if re.search(dz, ad, re.I) and v and v[0] is not None:
                return v[0], ad
    return None, None


# ---------- Kaynak 3 adaylari (sadece yoklama): hangisi dogru ve ayristirilabilir sekilde F/K, PD/DD veriyor? ----------
def sayfa(url, ek_baslik=None, uzun=False):
    h = dict(UA)
    if ek_baslik:
        h.update(ek_baslik)
    return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=40).read().decode("utf-8", "replace")


def parca_bul(metin, anahtarlar, pay=160, en_cok=4):
    out = []
    for a in anahtarlar:
        for m in list(re.finditer(a, metin))[:en_cok]:
            out.append(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", metin[max(0, m.start() - pay):m.end() + pay])))
    return out[:12]


def aday_kaynaklar(kod):
    r = {}
    # a) Yahoo quoteSummary (cerez + crumb gerekir)
    try:
        import http.cookiejar
        cj = http.cookiejar.CookieJar()
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
        op.addheaders = list(UA.items())
        try:
            op.open("https://fc.yahoo.com", timeout=20)
        except Exception:
            pass
        crumb = op.open("https://query1.finance.yahoo.com/v1/test/getcrumb", timeout=20).read().decode()
        u = "https://query1.finance.yahoo.com/v10/finance/quoteSummary/%s.IS?modules=defaultKeyStatistics,financialData,summaryDetail&crumb=%s" % (kod, crumb)
        j = json.load(op.open(u, timeout=30))["quoteSummary"]["result"][0]
        r["yahoo"] = {"trailingPE": (j.get("summaryDetail", {}).get("trailingPE") or {}).get("raw"),
                      "priceToBook": (j.get("defaultKeyStatistics", {}).get("priceToBook") or {}).get("raw"),
                      "marketCap": (j.get("summaryDetail", {}).get("marketCap") or {}).get("raw")}
    except Exception as e:
        r["yahoo"] = "hata: %s" % str(e)[:120]
    # b) Mynet, c) Fintables hisse sayfalari: sayfada F/K ve PD/DD gecen kisimlar
    for ad, url in (("mynet", "https://finans.mynet.com/borsa/hisseler/%s/" % kod.lower()),
                    ("fintables", "https://fintables.com/sirketler/%s" % kod),
                    ("isyatirim_kart", "https://www.isyatirim.com.tr/tr-tr/analiz/hisse/Sayfalar/sirket-karti.aspx?hisse=%s" % kod)):
        try:
            m = sayfa(url)
            r[ad] = {"boyut": len(m), "parcalar": parca_bul(m, [r"F/K", r"PD/DD", r"Fiyat/Kazan", r"Piyasa Değeri/Defter"])}
        except Exception as e:
            r[ad] = "hata: %s" % str(e)[:120]
    return r


def kaydet():
    H = list(SONUC["hisseler"].values())
    SONUC["ozet"] = {
        "hisse": len(H), "sure_sn": int(time.time() - BASLA),
        "isyatirim_veri_var": sum(1 for k in H if k["isyatirim"]),
        "borsapy_veri_var": sum(1 for k in H if k.get("borsapy") and k["borsapy"].get("kar_ttm") is not None),
        "kar_iki_kaynak_tutuyor": sum(1 for k in H if k["kar_tutuyor"]),
        "ozkaynak_iki_kaynak_tutuyor": sum(1 for k in H if k["ozkaynak_tutuyor"]),
        "fk_hazir_ile_tutuyor": sum(1 for k in H if k["fk_hazir_ile_tutuyor"]),
        "tutmayan_kar": [k["kod"] for k in H if k["isyatirim"] and k.get("borsapy") and k["kar_tutuyor"] is False][:40],
    }
    json.dump(SONUC, open("temel-test.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)


def main():
    try:
        liste = json.load(open("bist100.json", encoding="utf-8")).get("liste") or []
    except Exception:
        liste = []
    if not liste:
        print("bist100.json yok ya da bos")
        sys.exit(1)
    try:
        import borsapy as bp
    except Exception as e:
        bp = None
        print("borsapy yok:", e)
    # Once ham ornekler ve 3. kaynak adaylari (kisa); boylece sure dolsa bile en onemli bilgi kaydedilir
    SONUC["aday_kaynaklar"] = {}
    for kod in OZEL:
        try:
            SONUC["aday_kaynaklar"][kod] = aday_kaynaklar(kod)
        except Exception as e:
            SONUC["aday_kaynaklar"][kod] = "hata: %s" % e
        print("aday", kod, flush=True)
    kaydet()
    for i, kod in enumerate(liste):
        if time.time() - BASLA > SURE:
            SONUC["ozet_not"] = "sure doldu; %d hisse denendi" % i
            break
        k = {"kod": kod}
        try:
            isy, h1 = isy_temel(kod)
        except Exception as e:
            isy, h1 = None, [str(e)[:100]]
        k["isyatirim"], k["isy_hata"] = isy, h1[:3]
        bpv, h2 = (bp_temel(kod, bp) if bp else (None, ["borsapy yok"]))
        if bpv:
            kar, kad = bp_deger(bpv, "ttm_income_stmt", [r"ana ortakl.*d[öo]nem k[âa]r", r"net d[öo]nem k[âa]r", r"net income", r"net profit"])
            oz, oad = bp_deger(bpv, "quarterly_balance_sheet", [r"ana ortakl.*[öo]zkaynak", r"^[öo]zkaynaklar$", r"equity"])
            k["borsapy"] = {"piyasa_degeri": bpv.get("piyasa_degeri"), "fk_hazir": bpv.get("fk_hazir"), "fiyat": bpv.get("fiyat"),
                            "sektor": bpv.get("sektor"), "sanayi": bpv.get("sanayi"),
                            "kar_ttm": kar, "kar_satiri": kad, "ozkaynak": oz, "oz_satiri": oad}
            if kod in OZEL:
                SONUC["ham"][kod] = bpv
        k["bp_hata"] = h2[:3]
        # Karsilastirma
        a, b = (isy or {}), (k.get("borsapy") or {})
        def yakin(x, y, tol=0.03):
            return x is not None and y is not None and abs(x - y) <= tol * max(abs(x), abs(y), 1)
        k["kar_tutuyor"] = yakin(a.get("kar_ttm"), b.get("kar_ttm"))
        k["ozkaynak_tutuyor"] = yakin(a.get("ozkaynak"), b.get("ozkaynak"))
        pd_, kar_ = b.get("piyasa_degeri"), a.get("kar_ttm")
        k["fk_isy_ile"] = round(pd_ / kar_, 2) if pd_ and kar_ and kar_ > 0 else None
        k["pddd_isy_ile"] = round(pd_ / a["ozkaynak"], 2) if pd_ and a.get("ozkaynak") and a["ozkaynak"] > 0 else None
        k["fk_hazir_ile_tutuyor"] = yakin(k["fk_isy_ile"], b.get("fk_hazir"), 0.08) if k["fk_isy_ile"] and b.get("fk_hazir") else None
        SONUC["hisseler"][kod] = k
        if kod in OZEL and isy is None:
            SONUC["ham"][kod + "_isy_yok"] = h1
        print(i + 1, kod, "isy:", bool(isy), "bp:", bool(bpv), "kar:", k["kar_tutuyor"], "oz:", k["ozkaynak_tutuyor"], "fk:", k["fk_isy_ile"], "pddd:", k["pddd_isy_ile"], flush=True)
        if i % 5 == 4:
            kaydet()
        time.sleep(0.5)
    # Ham tablo ornegi: Is Yatirim satir aciklamalari (esleme dogru mu diye gozle bakmak icin)
    for kod in OZEL:
        try:
            grup = "UFRS" if kod == "AKBNK" else "XI_29"
            y = BUGUN.year
            for yy, pp in ((y, 9), (y, 6), (y - 1, 12)):
                t = isy_tablo(kod, grup, yy, pp, yy - 1, 12, yy - 1, pp)
                if t:
                    SONUC["ham"][kod + "_isy_satirlar"] = [[s.get("itemCode"), s.get("itemDescTr"), s.get("value1"), s.get("value2"), s.get("value3")] for s in t][:200]
                    break
        except Exception as e:
            SONUC["ham"][kod + "_isy_satirlar"] = "hata: %s" % e
    kaydet()
    print("Ozet:", SONUC["ozet"], flush=True)


def _eski_ozet():
    H = list(SONUC["hisseler"].values())
    SONUC["ozet"] = {
        "hisse": len(H),
        "isyatirim_veri_var": sum(1 for k in H if k["isyatirim"]),
        "borsapy_veri_var": sum(1 for k in H if k.get("borsapy") and k["borsapy"].get("kar_ttm") is not None),
        "kar_iki_kaynak_tutuyor": sum(1 for k in H if k["kar_tutuyor"]),
        "ozkaynak_iki_kaynak_tutuyor": sum(1 for k in H if k["ozkaynak_tutuyor"]),
        "fk_hazir_ile_tutuyor": sum(1 for k in H if k["fk_hazir_ile_tutuyor"]),
        "tutmayan_kar": [k["kod"] for k in H if k["isyatirim"] and k.get("borsapy") and k["kar_tutuyor"] is False][:40],
    }
    json.dump(SONUC, open("temel-test.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print("Ozet:", SONUC["ozet"])


if __name__ == "__main__":
    main()
