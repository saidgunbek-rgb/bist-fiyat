# BIST 30 / 50 / 100 karlilik verisi -> karlilik.json (bilanco onbellegi: karlilik-onbellek.json)
# Kaynak 1 (ana): Is Yatirim MaliTablo (KAP bilancolari). Kaynak 2: Yahoo fundamentals. Kaynak 3: TradingView tarayici.
# Kural: bir rakam ancak ikinci bir kaynakla (tolerans icinde) tutarsa "dogrulandi" sayilir.
#   Ikinci kaynak yoksa "tek" (sayfada sari etiket), kaynaklar celisiyorsa "celisiyor" (sayfada rakam GOSTERILMEZ).
# BIST 30 listesi donemsel degisir (1 Ocak, 1 Nisan, 1 Temmuz, 1 Ekim). Degisince asagidaki BIST30 satirini guncelle.
import json, os, sys, time, datetime, urllib.request, urllib.error, urllib.parse, http.cookiejar, calendar

BIST30 = ("AEFES AKBNK ASELS ASTOR BIMAS EKGYO ENKAI EREGL FROTO GARAN GUBRF ISCTR KCHOL KRDMD MGROS "
          "PETKM PGSUS SAHOL SASA SISE TAVHL TCELL THYAO TOASO TRALT TRMET TTKOM TUPRS VAKBN YKBNK").split()
BIST30_SABIT = list(BIST30)
BIST30 = os.environ.get("BIST30", "").replace(" ", "").split(",") if os.environ.get("BIST30") else BIST30
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept-Language": "tr-TR,tr;q=0.9"}
KALEMLER = {"3C": "satis", "3D": "brut", "3DF": "faal", "3Z": "net", "3L": "net_alt", "2O": "ozk", "2N": "ozk_alt",
            "1AA": "nakit", "1AB": "fyat", "2AA": "borc_k", "2BA": "borc_u",
            "4B": "amort", "4CAB": "amort2"}   # son dort: bilanco (donem sonu) nakit, finansal yatirim, kisa/uzun vadeli finansal borc
YEDEK = "--yedek" in sys.argv      # ana calistirma aksayinca is akisi bunu acar: borsapy yok, ucuncu kaynak taramasi
TOL = {"oran": 0.15, "mutlak": 0.06, "ceyrek": 0.15, "marj_pp": 8.0, "roe_pp": 6.0, "buyume_pp": 15.0}


def sayi(x):
    if isinstance(x, dict):
        x = x.get("raw")
    try:
        x = float(x)
    except Exception:
        return None
    return x if x == x else None


def get_json(url, data=None, deneme=3, zaman=40, ek=None):
    son = None
    for i in range(deneme):
        try:
            h = dict(UA)
            if ek:
                h.update(ek)
            return json.load(urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=zaman))
        except urllib.error.HTTPError as e:
            son = e
            if e.code in (400, 404):
                break
        except Exception as e:
            son = e
        time.sleep(2 + 3 * i)
    raise son


# ---------------- Kaynak 1: Is Yatirim ----------------
def maliyet(kod, grup, donemler):
    """donemler: [(yil, ay)] x4  ->  {kalem: [v1..v4]} (birikimli, yil basindan o doneme kadar)"""
    q = "&".join("year%d=%d&period%d=%d" % (i + 1, y, i + 1, p) for i, (y, p) in enumerate(donemler))
    u = ("https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/Common/Data.aspx/MaliTablo"
         "?companyCode=%s&exchange=TRY&financialGroup=%s&%s&_=%d") % (kod, grup, q, int(time.time() * 1000))
    j = get_json(u)
    d = {}
    for x in (j.get("value") or []):
        k = KALEMLER.get(x.get("itemCode"))
        if k:
            d[k] = [sayi(x.get("value%d" % i)) for i in (1, 2, 3, 4)]
    return d


def aday_donemler(simdi=None):
    now = simdi or datetime.datetime.now()
    son = (now.month - 2) // 3 * 3          # en gec acilmis olabilecek donem sonu (bir ay payi)
    out = []
    for y in (now.year, now.year - 1):
        for p in (12, 9, 6, 3):
            if (y, p) <= (now.year, son):
                out.append((y, p))
    return out[:4]


def onceki_donem(p):
    return {3: None, 6: 3, 9: 6, 12: 9}[p]


def toplam12(v, p):
    """v=[bu yil p, gecen yil 12, gecen yil p, ...] -> son 12 ay"""
    if v is None or v[0] is None:
        return None
    if p == 12:
        return v[0]
    if v[1] is None or v[2] is None:
        return None
    return v[1] + v[0] - v[2]


def gecmis_yillar(kod, y, fetch):
    """Gecmis yil sonu (Aralik) bilancolarindan net borc / ozkaynak ve net borc / FAVOK (hepsi KAP: FAVOK = faaliyet kari + amortisman).
    Donus: [{"y":yil,"net":net borc,"nb_ozk":%,"nb_favok":x veya None}] eskiden yeniye; hata olursa bos liste."""
    sonuc = {}
    for donemler in ([(y - 1, 12), (y - 2, 12), (y - 3, 12), (y - 4, 12)], [(y - 5, 12), (y - 5, 12), (y - 5, 12), (y - 5, 12)]):
        try:
            A = fetch(kod, "XI_29", donemler)
        except Exception as e:
            print("Gecmis yil HATA", kod, str(e)[:100])
            continue
        for i, (yy, _) in enumerate(donemler):
            if yy in sonuc:
                continue
            g = lambda k: (A.get(k) or [None] * 4)[i]
            bk, bu, nk, fyt, ozk = g("borc_k"), g("borc_u"), g("nakit"), g("fyat"), g("ozk")
            if None in (bk, bu, nk) or not ozk or ozk <= 0:
                continue
            net = (bk + bu) - (nk + (fyt or 0.0))
            faal, am = g("faal"), g("amort")
            if am is None:
                am = g("amort2")
            fv = (faal + abs(am)) if (faal is not None and am is not None) else None
            sonuc[yy] = {"y": yy, "net": net, "nb_ozk": net / ozk * 100.0,
                         "nb_favok": (net / fv) if (fv and fv > 0) else None}
    return [sonuc[k] for k in sorted(sonuc)]


# Dovizle defter tutan sirketler (THYAO, EREGL, ENKAI...): Is Yatirim yil sonu karini enflasyonla buyutulmus, ceyrekleri ilk aciklandigi gibi
# (27.12.2026: F/K duzeltmesi)
# saklar. Son 12 ay toplaminda gecen yilin rakami o yil sonunun parasina geri cevrilir; yoksa F/K oldugundan dusuk cikar.
DOVIZLI = {"BRSAN", "ENKAI", "EREGL", "ISDMR", "PGSUS", "TAVHL", "THYAO"}
# Birden cok pay grubu olan sirket: Is Yatirim kar ve ozkaynagi yalniz o grubun payi kadar verir (KRDMD: D grubu 780,2 / toplam 1140 milyon pay),
# piyasa degeri ise butun gruplarin toplamidir. Ayni tabana getirilir.
PAY_ORANI = {"KRDMD": 780226002 / 1140000000}
_GECMIS = {}


def dovizli(kod):
    try:
        if not _GECMIS:
            _GECMIS.update(json.load(open("bilanco-gecmis.json", encoding="utf-8"))["hisse"])
        h = _GECMIS[kod]
        a, b = h["d"]["2022/12"], h["d"].get("2023/3") or h["d"]["2023/6"]
        return h.get("g") == "XI_29" and b[1] > 0 and a[1] / b[1] <= 1.25
    except Exception:
        return kod in DOVIZLI


def yil_ici_enflasyon(y, p):
    """Gecen yil sonundan (y, p) donemine TUFE carpani; bilinmiyorsa None"""
    try:
        import kriz_deger
        C = kriz_deger.endeks((y, p))
        return C[(y, p)] / C[(y - 1, 12)]
    except Exception as e:
        print("enflasyon carpani yok", y, p, repr(e)[:80])
        return None


def is_yatirim(kod, fetch=maliyet, simdi=None):
    for grup in ("XI_29", "UFRS"):
        for (y, p) in aday_donemler(simdi):
            try:
                A = fetch(kod, grup, [(y, p), (y - 1, 12), (y - 1, p), (y - 2, 12)])
            except Exception as e:
                print("Is Yatirim HATA", kod, grup, y, p, str(e)[:100])
                break
            net = A.get("net") or A.get("net_alt")
            ozk = A.get("ozk") or A.get("ozk_alt")
            if not net or not ozk or not net[0] or not ozk[0]:
                continue
            r = {"y": y, "p": p, "grup": grup, "duz": 1}
            if grup == "XI_29" and p != 12 and dovizli(kod):
                c = yil_ici_enflasyon(y, p)
                if c:
                    for k in ("satis", "brut", "faal", "amort", "amort2", "net", "net_alt"):
                        if A.get(k) and A[k][1] is not None:
                            A[k][1] /= c
                else:
                    r["duz"] = 0            # carpan sonra gelir: bir sonraki calismada yeniden denenir
            ltm = {}
            for k in ("satis", "brut", "faal"):
                ltm[k] = toplam12(A.get(k), p)
            am = A.get("amort") if (A.get("amort") and A["amort"][0] is not None) else A.get("amort2")
            ltm["amort"] = toplam12(am, p)
            ltm["net"] = toplam12(net, p)
            ltm["ozk"] = ozk[0]
            r["ltm"] = ltm
            if grup == "XI_29":      # bankalarda (UFRS) borc/nakit kalemleri farkli: orada hesaplanmaz
                r["bs"] = {k: (A.get(k) or [None])[0] for k in ("nakit", "fyat", "borc_k", "borc_u")}
                r["gecmis"] = gecmis_yillar(kod, y, fetch)
            # ayni donem (bu yil birikimli) oranlari: birim sorunu olmayan, tek bilancodan
            ytd = {k: (A.get(k) or [None])[0] for k in ("satis", "brut", "faal")}
            ytd["net"] = net[0]
            r["ytd"] = ytd
            # gecen yilin ayni donemi (birikimli, ayni yontem): satis ve net kar karsilastirmasi icin
            r["ytd_ly"] = {"satis": (A.get("satis") or [None] * 4)[2], "net": net[2]}
            # son ceyrek
            pp = onceki_donem(p)
            try:
                if pp:
                    B = fetch(kod, grup, [(y, pp), (y - 1, pp), (y, pp), (y - 1, pp)])
                    bn = B.get("net") or B.get("net_alt") or [None, None]
                    q_simdi = net[0] - bn[0] if bn[0] is not None else None
                    q_gecen = net[2] - bn[1] if (net[2] is not None and bn[1] is not None) else None
                else:
                    q_simdi, q_gecen = net[0], net[2]
                r["net_q"], r["net_q_ly"] = q_simdi, q_gecen
            except Exception as e:
                print("Is Yatirim ceyrek HATA", kod, str(e)[:100])
                r["net_q"] = r["net_q_ly"] = None
            return r
    return None


# ---------------- Kaynak 2: Yahoo ----------------
def yahoo(kod, y, p):
    try:
        p2 = int(time.time()); p1 = p2 - 3 * 365 * 86400
        tipler = ("trailingNetIncomeCommonStockholders,trailingTotalRevenue,trailingGrossProfit,trailingOperatingIncome,"
                  "quarterlyNetIncomeCommonStockholders,quarterlyStockholdersEquity,trailingEBITDA,trailingDepreciationAndAmortization")
        u = ("https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/%s.IS"
             "?type=%s&period1=%d&period2=%d") % (kod, tipler, p1, p2)
        j = get_json(u)
        out = {}
        for r in j["timeseries"]["result"]:
            t = r["meta"]["type"][0]
            L = [x for x in (r.get(t) or []) if x and x.get("asOfDate")]
            if L:
                out[t] = sorted(L, key=lambda z: z["asOfDate"])
        hedef = datetime.date(y, p, calendar.monthrange(y, p)[1])

        def en_yakin(L, tarih, gun=12):
            if not L:
                return None
            best = min(L, key=lambda z: abs((datetime.date.fromisoformat(z["asOfDate"]) - tarih).days))
            if abs((datetime.date.fromisoformat(best["asOfDate"]) - tarih).days) > gun:
                return None
            if (best.get("currencyCode") or "TRY") != "TRY":
                return None
            return sayi(best.get("reportedValue"))
        res = {"net": en_yakin(out.get("trailingNetIncomeCommonStockholders"), hedef),
               "satis": en_yakin(out.get("trailingTotalRevenue"), hedef),
               "brut": en_yakin(out.get("trailingGrossProfit"), hedef),
               "faal": en_yakin(out.get("trailingOperatingIncome"), hedef)}
        ly = datetime.date(y - 1, p, calendar.monthrange(y - 1, p)[1])
        res["ozk"] = en_yakin(out.get("quarterlyStockholdersEquity"), hedef)
        res["favok"] = en_yakin(out.get("trailingEBITDA"), hedef)
        if res["favok"] is None:      # Yahoo hazir FAVOK vermezse: faaliyet kari + amortisman (tek Yahoo adayi olarak)
            da = en_yakin(out.get("trailingDepreciationAndAmortization"), hedef)
            if res["faal"] is not None and da is not None:
                res["favok"] = res["faal"] + abs(da)
        res["net_q"] = en_yakin(out.get("quarterlyNetIncomeCommonStockholders"), hedef)
        res["net_q_ly"] = en_yakin(out.get("quarterlyNetIncomeCommonStockholders"), ly)
        return res
    except Exception as e:
        print("Yahoo HATA", kod, str(e)[:100])
        return {}


# ---------------- Kaynak 3: TradingView ----------------
TV_ADAY = {"brut_marj": ["gross_margin_ttm"], "faal_marj": ["operating_margin_ttm"], "net_marj": ["net_margin_ttm"],
           "roe": ["return_on_equity_fq"], "net": ["net_income_ttm"], "satis": ["total_revenue_ttm", "revenue_ttm"],
           "fk": ["price_earnings_ttm"], "pddd": ["price_book_fq"], "mc": ["market_cap_basic"],
           "favok": ["ebitda_ttm", "ebitda"], "ev": ["enterprise_value_current", "enterprise_value_fq"],
           "fd_favok": ["enterprise_value_to_ebitda_ttm", "enterprise_value_ebitda_ttm"],
           "fiyat": ["close"], "borc": ["total_debt"], "nakit": ["cash_n_short_term_invest_fq", "cash_n_short_term_invest"], "netborc": ["net_debt"]}


def tradingview(kodlar):
    out = {k: {} for k in kodlar}
    tani = {}
    for ad, adaylar in TV_ADAY.items():
        for kolon in adaylar:
            try:
                body = json.dumps({"symbols": {"tickers": ["BIST:" + k for k in kodlar]}, "columns": [kolon]}).encode()
                j = get_json("https://scanner.tradingview.com/turkey/scan", data=body, deneme=2, zaman=30,
                             ek={"Content-Type": "application/json"})
                dolu = 0
                for row in j.get("data", []):
                    k = row["s"].split(":")[1]
                    v = sayi((row.get("d") or [None])[0])
                    if v is not None:
                        out.setdefault(k, {})[ad] = v
                        dolu += 1
                tani[ad] = {"kolon": kolon, "dolu": dolu}
                if dolu:
                    break
            except Exception as e:
                tani[ad] = {"kolon": kolon, "hata": str(e)[:80]}
    return out, tani


# ---------------- Endeks uyeleri (BIST 30 / 50 / 100) ----------------
ENDEKSLER = {"BIST30": ("XU030", 30), "BIST50": ("XU050", 50), "BIST100": ("XU100", 100)}


def endeks_uyeleri():
    """TradingView tarayicisindan endeks uyeleri. Liste ancak tutarliysa 'dogrulandi' yazilir:
    BIST30 listesi bu dosyadaki BIST30 ile birebir ayni, adetler beklenene yakin ve BIST30 < BIST50 < BIST100 olmali."""
    sonuc, ham = {}, {}
    for ad, (kod, adet) in ENDEKSLER.items():
        sonuc[ad] = {"durum": "dogrulanamadi", "hisseler": [], "yontem": None}
        govdeler = (("symbolset", {"symbols": {"symbolset": ["SYML:BIST;" + kod]}, "columns": ["name"], "range": [0, 300]}),
                    ("groups", {"symbols": {"query": {"types": []}, "tickers": [], "groups": [{"type": "index", "values": ["BIST:" + kod]}]},
                                "columns": ["name"], "range": [0, 300]}))
        for yontem, govde in govdeler:
            try:
                j = get_json("https://scanner.tradingview.com/turkey/scan", data=json.dumps(govde).encode(), deneme=2, zaman=30,
                             ek={"Content-Type": "application/json"})
                L = sorted({r["s"].split(":")[1] for r in j.get("data", []) if r.get("s", "").startswith("BIST:")})
            except Exception as e:
                print("Endeks HATA", ad, yontem, str(e)[:80])
                continue
            if adet <= len(L) <= adet + 3:
                ham[ad] = set(L)
                sonuc[ad] = {"durum": "ham", "hisseler": L, "yontem": yontem}
                break
    ok = all(a in ham for a in ENDEKSLER)
    ok = ok and ham["BIST30"] == set(BIST30_SABIT) and ham["BIST30"] <= ham["BIST50"] <= ham["BIST100"]
    for ad in ENDEKSLER:
        if ad in ham and ok:
            sonuc[ad]["durum"] = "dogrulandi"
        elif ad in ham:
            sonuc[ad]["durum"] = "dogrulanamadi"
            sonuc[ad]["not"] = "Listeler birbiriyle ya da BIST30 listesiyle tutmadi; kullanma"
    return sonuc


# ---------------- Ucuncu arama: Yahoo quoteSummary (ana calistirma eksik birakirsa) ----------------
import threading
_YC = {"op": None, "crumb": None}
_YC_KILIT = threading.Lock()


def yahoo_ozet(kod):
    """Yahoo'nun hazir oranlari: PD/DD, F/K, FAVOK, FD/FAVOK. Cerez ve crumb gerekir; olmazsa bos doner."""
    try:
        with _YC_KILIT:
          if _YC.get("olmadi"):
              return {}
          if not _YC["crumb"]:
              _YC["olmadi"] = True      # crumb alinamazsa her hissede tekrar denenmesin; basarirsa asagida geri alinir
              op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
              try:
                  op.open(urllib.request.Request("https://fc.yahoo.com", headers=UA), timeout=20)
              except urllib.error.HTTPError:
                  pass
              crumb = op.open(urllib.request.Request("https://query1.finance.yahoo.com/v1/test/getcrumb", headers=UA), timeout=20).read().decode().strip()
              if not crumb or "<" in crumb:
                  return {}
              _YC["op"], _YC["crumb"], _YC["olmadi"] = op, crumb, False
        u = ("https://query1.finance.yahoo.com/v10/finance/quoteSummary/%s.IS?modules=financialData,defaultKeyStatistics,summaryDetail&crumb=%s"
             % (kod, urllib.parse.quote(_YC["crumb"])))
        j = json.load(_YC["op"].open(urllib.request.Request(u, headers=UA), timeout=25))
        r = j["quoteSummary"]["result"][0]
        g = lambda m, a: sayi((r.get(m) or {}).get(a))
        # Yahoo bazi hisselerde bilanco paralarini USD verir; fiyat TL oldugu icin F/K, FAVOK ve FD/FAVOK karisik birimle hesaplanir. Yalniz TL bilancolu olanlar kullanilir.
        if str((r.get("financialData") or {}).get("financialCurrency") or "").upper() != "TRY":
            return {}
        return {"pddd": g("defaultKeyStatistics", "priceToBook"), "fk": g("summaryDetail", "trailingPE"),
                "favok": g("financialData", "ebitda"), "fd_favok": g("defaultKeyStatistics", "enterpriseToEbitda")}
    except Exception as e:
        print("Yahoo ozet HATA", kod, str(e)[:80])
        return {}


# ---------------- Birlestirme ----------------
def oran(a, b):
    return a / b * 100 if (a is not None and b) else None


def yakin(a, b, tip):
    if a is None or b is None:
        return False
    if tip == "oran":
        return abs(a - b) <= TOL["oran"] * max(abs(a), abs(b))
    if tip in ("mutlak", "ceyrek"):
        return abs(a - b) <= TOL[tip] * max(abs(a), abs(b), 1)
    return abs(a - b) <= TOL[tip]


def karar(deger, digerler, tip):
    """deger: ana kaynak rakami; digerler: [(kaynak, rakam)]  ->  {v, durum, kaynak}"""
    if deger is None:
        return {"v": None, "durum": "yok", "kaynak": []}
    mevcut = [(k, v) for k, v in digerler if v is not None]
    if not mevcut:
        return {"v": deger, "durum": "tek", "kaynak": ["Is Yatirim"]}
    ok = [k for k, v in mevcut if yakin(deger, v, tip)]
    if ok:
        return {"v": deger, "durum": "dogrulandi", "kaynak": ["Is Yatirim"] + ok}
    return {"v": deger, "durum": "celisiyor", "kaynak": ["Is Yatirim"], "diger": {k: v for k, v in mevcut}}


def kap(deger, digerler, tip):
    """KAP bilancosundan (tek donem, tek bilanco) gelen rakam: dogru kabul edilir. Ikinci kaynak tutarsa 'dogrulandi', tutmazsa 'kap' (yine gosterilir)."""
    if deger is None:
        return {"v": None, "durum": "yok", "kaynak": []}
    mevcut = [(k, v) for k, v in digerler if v is not None]
    ok = [k for k, v in mevcut if yakin(deger, v, tip)]
    if ok:
        return {"v": deger, "durum": "dogrulandi", "kaynak": ["KAP"] + ok}
    r = {"v": deger, "durum": "kap", "kaynak": ["KAP"]}
    if mevcut:
        r["diger"] = {k: v for k, v in mevcut}
    return r


def ceyrek(iy_v, yahoo_v, tip):
    """Son ceyrek: iki kaynak tutarsa dogrulandi. Tutmazsa KAP (resmi bilanco, birikimli farki) yazilir, Yahoo 'diger'de saklanir:
    Yahoo bazi hisselerde yanlis donemi (gecen yilin 9 aylik toplamini) ceyrek diye veriyor. Yalniz Yahoo varsa Yahoo (yedek kaynak)."""
    if yahoo_v is not None:
        if iy_v is not None and yakin(iy_v, yahoo_v, tip):
            return {"v": yahoo_v, "durum": "dogrulandi", "kaynak": ["Yahoo", "KAP"]}
        if iy_v is not None:
            return {"v": iy_v, "durum": "kap", "kaynak": ["KAP (turetilmis)"], "diger": {"Yahoo": yahoo_v}}
        return {"v": yahoo_v, "durum": "yahoo", "kaynak": ["Yahoo"]}
    if iy_v is not None:
        return {"v": iy_v, "durum": "tek", "kaynak": ["KAP (turetilmis)"]}
    return {"v": None, "durum": "yok", "kaynak": []}


T0 = time.time()


class _Zaman(Exception):
    pass


def _alarm(sn, f):
    """borsapy bazen takilir: en fazla sn saniye bekle."""
    import signal
    def h(signum, frame):
        raise _Zaman()
    eski = signal.signal(signal.SIGALRM, h)
    signal.alarm(sn)
    try:
        return f()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, eski)


def borsapy_oran(kod):
    if time.time() - T0 > 14 * 60:      # toplam sure doluyorsa borsapy atlanir (TradingView ve bilanco yeter)
        return {}
    try:
        return _alarm(20, lambda: _borsapy_oran(kod))
    except Exception as e:
        print("borsapy HATA/ZAMAN", kod, type(e).__name__)
        return {}


def _borsapy_oran(kod):
    try:
        import borsapy as bp
        fi = bp.Ticker(kod).fast_info
        fi = dict(fi) if hasattr(fi, "keys") else {}
        return {"fk": sayi(fi.get("pe_ratio")), "pddd": sayi(fi.get("pb_ratio")), "mc": sayi(fi.get("market_cap"))}
    except Exception as e:
        print("borsapy HATA", kod, str(e)[:80])
        return {}


def aile(k):
    return k.split()[0]      # kaynak ailesi: TradingView, Yahoo, KAP, borsapy (ayni aileden iki aday birbirini dogrulamaz)


def uzlas(adaylar, tip, oncelik=None):
    """adaylar: [(kaynak, rakam)]. En az iki FARKLI kaynak ailesi birbirine yakinsa 'dogrulandi' (yakin olanlarin ortancasi).
    Tek aile varsa 'tek'. Aileler tutmuyorsa: oncelik verilmisse o kaynagin rakami 'tek' (sari nokta) olarak yazilir
    (FAVOK icin kullanici istegi: en yakin dogru deger), verilmemisse 'celisiyor' (gosterilmez)."""
    a = [(k, v) for k, v in adaylar if v is not None and v > 0]
    if not a:
        return {"v": None, "durum": "yok", "kaynak": []}
    if len({aile(k) for k, _ in a}) == 1:
        vs = sorted(v for _, v in a)
        return {"v": vs[len(vs) // 2] if len(vs) % 2 else vs[0], "durum": "tek", "kaynak": [aile(a[0][0])]}
    en_iyi = []
    for k, v in a:
        grup = [(k2, v2) for k2, v2 in a if yakin(v, v2, tip)]
        if (len({aile(z) for z, _ in grup}), len(grup)) > (len({aile(z) for z, _ in en_iyi}), len(en_iyi)):
            en_iyi = grup
    if len({aile(k) for k, _ in en_iyi}) >= 2:
        vs = sorted(v for _, v in en_iyi)
        orta = vs[len(vs) // 2] if len(vs) % 2 else (vs[len(vs) // 2 - 1] + vs[len(vs) // 2]) / 2
        return {"v": orta, "durum": "dogrulandi", "kaynak": [k for k, _ in en_iyi]}
    diger = {k: v for k, v in a}
    if oncelik and oncelik in diger:
        return {"v": diger[oncelik], "durum": "tek", "kaynak": [oncelik], "diger": diger, "not": "kaynaklar tutmadi"}
    return {"v": a[0][1], "durum": "celisiyor", "kaynak": [a[0][0]], "diger": diger}


def hisse(kod, iy, yh, tv, bpo=None, ya2=None):
    """Tum akis rakamlari tek bilancodan (bilanco donemi, birikimli): donemler arasi enflasyon duzeltmesi sorunu olmaz."""
    Y, p, ozk = iy["ytd"], iy["p"], iy["ltm"]["ozk"]
    banka = iy["grup"] == "UFRS"
    yh = yh or {}
    tv = tv or {}
    satis = None if banka else Y.get("satis")
    d = {}
    d["net_ytd"] = kap(Y.get("net"), [], "mutlak")
    d["satis_ytd"] = kap(satis, [], "mutlak")
    yoran = lambda a: oran(yh.get(a), yh.get("satis"))
    for ad, pay in (("brut_marj", Y.get("brut")), ("faal_marj", Y.get("faal")), ("net_marj", Y.get("net"))):
        v = oran(pay, satis) if satis else None
        y_pay = {"brut_marj": "brut", "faal_marj": "faal", "net_marj": "net"}[ad]
        d[ad] = kap(v, [("Yahoo", yoran(y_pay)), ("TradingView", tv.get(ad))], "marj_pp") if not banka else {"v": None, "durum": "banka", "kaynak": []}
    roe = oran(Y["net"] * 12.0 / p, ozk) if Y.get("net") is not None else None
    d["roe"] = kap(roe, [("TradingView", tv.get("roe")), ("Yahoo", oran(yh.get("net"), ozk))], "roe_pp")
    d["net_q"] = ceyrek(iy.get("net_q"), yh.get("net_q"), "ceyrek")
    q, ql, yq, yql = iy.get("net_q"), iy.get("net_q_ly"), yh.get("net_q"), yh.get("net_q_ly")
    buy = (q / ql - 1) * 100 if (q is not None and ql and ql > 0) else None
    ybuy = (yq / yql - 1) * 100 if (yq is not None and yql and yql > 0) else None
    if ybuy is not None and buy is not None and not yakin(buy, ybuy, "buyume_pp"):
        d["net_q_yoy"] = {"v": buy, "durum": "kap", "kaynak": ["KAP (turetilmis)"], "diger": {"Yahoo": ybuy}}
    elif ybuy is not None:
        d["net_q_yoy"] = {"v": ybuy, "durum": "dogrulandi" if (buy is not None and yakin(buy, ybuy, "buyume_pp")) else "yahoo", "kaynak": ["Yahoo"]}
    elif buy is not None:
        d["net_q_yoy"] = {"v": buy, "durum": "tek", "kaynak": ["KAP (turetilmis)"]}
    else:
        d["net_q_yoy"] = {"v": None, "durum": "yok", "kaynak": []}
    bpo = bpo or {}
    ya2 = ya2 or {}
    mc = tv.get("mc") or bpo.get("mc")
    if mc and kod in PAY_ORANI:
        mc *= PAY_ORANI[kod]
    zarar = Y.get("net") is not None and Y["net"] < 0
    pb_hesap = mc / ozk if (mc and ozk and ozk > 0) else None
    yozk = yh.get("ozk")
    pb_yahoo = mc / yozk if (mc and yozk and yozk > 0) else None
    d["pddd"] = uzlas([("TradingView", tv.get("pddd")), ("borsapy", bpo.get("pddd")), ("KAP ozkaynagi", pb_hesap),
                       ("Yahoo ozkaynagi", pb_yahoo), ("Yahoo ozet", ya2.get("pddd"))], "oran")
    if pb_hesap:         # piyasa degeri / son resmi bilancodaki ozkaynak kesin sonuctur; digerleri yalniz teyit icindir
        d["pddd"] = kap(pb_hesap, [("TradingView", tv.get("pddd")), ("borsapy", bpo.get("pddd")), ("Yahoo ozkaynagi", pb_yahoo), ("Yahoo ozet", ya2.get("pddd"))], "oran")
    ltm = iy["ltm"].get("net")
    yn = yh.get("net")
    fk_adaylar = [("TradingView", tv.get("fk")), ("borsapy", bpo.get("fk")),
                  ("Yahoo", (mc / yn) if (mc and yn and yn > 0) else None),
                  ("KAP 12 ay", (mc / ltm) if (mc and ltm and ltm > 0) else None),
                  ("Yahoo ozet", ya2.get("fk"))]
    d["fk"] = uzlas(fk_adaylar, "oran")
    # Zarar: hicbir kaynak pozitif F/K vermiyorsa ve bilancodaki 12 aylik net kar eksiyse F/K anlamsizdir
    if zarar or (d["fk"]["durum"] == "yok" and ltm is not None and ltm <= 0):
        d["fk"] = {"v": None, "durum": "zarar", "kaynak": []}
    elif not banka and mc and ltm is not None:
        # Banka disi: esas olan resmi bilancodaki son 12 ay (enflasyon muhasebesinde donemler ayni paradadir). Diger siteler farkli paradaki
        # ceyrekleri toplar; onlar yalniz teyit icindir.
        if ltm <= 0:
            d["fk"] = {"v": None, "durum": "zarar", "kaynak": []}
        elif mc / ltm > 200:
            d["fk"] = {"v": None, "durum": "yok", "kaynak": ["KAP 12 ay"], "not": "12 aylik kar sifira yakin"}
        else:
            d["fk"] = kap(mc / ltm, [x for x in fk_adaylar if x[0] != "KAP 12 ay"], "oran")
    # FAVOK (12 ay) ve FD/FAVOK: banka degil. Iki bagimsiz kaynak: TradingView ve Yahoo. Firma degeri (FD) TradingView'dan.
    if banka:
        d["favok"] = {"v": None, "durum": "banka", "kaynak": []}
        d["fd_favok"] = {"v": None, "durum": "banka", "kaynak": []}
    else:
        d["favok"] = uzlas([("TradingView", tv.get("favok")), ("Yahoo", yh.get("favok")), ("Yahoo ozet", ya2.get("favok"))], "oran", oncelik="TradingView")
        ev, yf = tv.get("ev"), yh.get("favok")
        d["fd_favok"] = uzlas([("TradingView", tv.get("fd_favok")),
                               ("Yahoo FAVOK ile", (ev / yf) if (ev and yf and yf > 0) else None),
                               ("Yahoo ozet", ya2.get("fd_favok"))], "oran", oncelik="TradingView")
    # DEFTER DEGERI (hisse basina ozkaynak, TL) = KAP ana ortaklik ozkaynagi / hisse sayisi; hisse sayisi = TradingView piyasa degeri / fiyat
    fy = tv.get("fiyat")
    if mc and fy and ozk and ozk > 0:
        d["defter"] = {"v": ozk * fy / mc, "durum": "dogrulandi" if d["pddd"]["durum"] == "dogrulandi" else "kap", "kaynak": ["KAP", "TradingView"]}
    else:
        d["defter"] = {"v": None, "durum": "yok", "kaynak": []}
    # BORC (bilanco donem sonu, KAP): toplam finansal borc (kisa + uzun vadeli, kiralama dahil), nakit (+ finansal yatirimlar), net borc.
    # Ikinci kaynak TradingView; tutarsa 'dogrulandi', tutmazsa KAP rakami 'kap' (resmi bilanco) olarak yazilir.
    BORC = ("borc", "nakit", "net_borc", "nb_ozk", "nb_favok")
    bs = iy.get("bs") or {}
    if banka:
        for k in BORC:
            d[k] = {"v": None, "durum": "banka", "kaynak": []}
    else:
        bk, bu, nk, fyt = bs.get("borc_k"), bs.get("borc_u"), bs.get("nakit"), bs.get("fyat")
        borc = (bk + bu) if (bk is not None and bu is not None) else None
        nakit = (nk + (fyt or 0.0)) if nk is not None else None
        net = (borc - nakit) if (borc is not None and nakit is not None) else None
        d["borc"] = kap(borc, [("TradingView", tv.get("borc"))], "oran")
        d["nakit"] = kap(nakit, [("TradingView", tv.get("nakit"))], "oran")
        d["net_borc"] = kap(net, [("TradingView", tv.get("netborc"))], "oran")
        nd = d["net_borc"]["durum"]
        if net is not None and ozk:
            d["nb_ozk"] = {"v": net / ozk * 100.0, "durum": "dogrulandi" if nd == "dogrulandi" else "kap", "kaynak": ["KAP"]}
        else:
            d["nb_ozk"] = {"v": None, "durum": "yok", "kaynak": []}
        fv = d["favok"].get("v")
        if net is not None and fv and fv > 0:
            ok = nd == "dogrulandi" and d["favok"]["durum"] == "dogrulandi"
            d["nb_favok"] = {"v": net / fv, "durum": "dogrulandi" if ok else "tek", "kaynak": ["KAP", d["favok"]["kaynak"][0] if d["favok"]["kaynak"] else "?"]}
        else:
            d["nb_favok"] = {"v": None, "durum": "yok", "kaynak": []}
    # grafik icin: son donem net borc / FAVOK, gecmis yillarla AYNI yontemle (KAP: faaliyet kari + amortisman, son 12 ay)
    nbk = None
    L = iy.get("ltm") or {}
    if iy["grup"] == "XI_29" and L.get("faal") is not None and L.get("amort") is not None:
        bs2 = iy.get("bs") or {}
        try:
            n2 = (bs2["borc_k"] + bs2["borc_u"]) - (bs2["nakit"] + (bs2.get("fyat") or 0.0))
            f2 = L["faal"] + abs(L["amort"])
            nbk = n2 / f2 if f2 > 0 else None
        except Exception:
            nbk = None
    return {"donem": "%d/%d" % (iy["y"], iy["p"]), "ay": p, "grup": iy["grup"], "deger": d, "nb_favok_kap": nbk, "ly": iy.get("ytd_ly"),
            "ham": {"fiyat": fy, "net_ytd": Y.get("net"), "satis_ytd": Y.get("satis"), "ozk": ozk, "net_q": q, "net_q_ly": ql},
            "gecmis": iy.get("gecmis") or []}


def tv_adlar(kodlar):
    """Hisse adlari (TradingView 'description'); sayfada AD listesinde olmayan hisseler icin."""
    try:
        body = json.dumps({"symbols": {"tickers": ["BIST:" + k for k in kodlar]}, "columns": ["description"]}).encode()
        j = get_json("https://scanner.tradingview.com/turkey/scan", data=body, deneme=2, zaman=30, ek={"Content-Type": "application/json"})
        return {r["s"].split(":")[1]: str((r.get("d") or [""])[0]).strip() for r in j.get("data", []) if r.get("d") and r["d"][0]}
    except Exception as e:
        print("Ad HATA", str(e)[:80])
        return {}


def evren_sirasi(eu):
    """Okunacak hisseler: once BIST30, sonra BIST50'ye ozgu, sonra BIST100'e ozgu. Listeler dogrulanmadiysa yalniz BIST30."""
    try:
        if not all(eu.get(a, {}).get("durum") == "dogrulandi" for a in ENDEKSLER):
            return list(BIST30), {}
        u = {a: set(eu[a]["hisseler"]) for a in ENDEKSLER}
        s = list(BIST30) + sorted(u["BIST50"] - set(BIST30)) + sorted(u["BIST100"] - u["BIST50"])
        return s, {k: [a for a in ENDEKSLER if k in u[a]] for k in s}
    except Exception:
        return list(BIST30), {}


ANAHTAR = ("pddd", "fk", "favok", "fd_favok")


def eksik(h):
    """Dort ana oranda dogrulanmamis ve aranmasi anlamli olan var mi? (zarar ve banka beklenen durumlardir)"""
    return [m for m in ANAHTAR if h["deger"][m]["durum"] not in ("dogrulandi", "kap", "zarar", "banka")]


# ---------------- Calistirma plani ----------------
# Bilanco verisi (Is Yatirim + Yahoo bilanco) yalniz ceyrekte bir degisir; her gun 100 hissenin bilancosunu bastan indirmek
# hem yavas hem kirilgan. Bu yuzden bilanco karlilik-onbellek.json'da saklanir ve yalniz gerektiginde yenilenir:
#   - onbellekte yoksa, ya da yeni bilanco donemi beklenirken 20 saatten eskiyse, ya da 5 gunden eskiyse.
# Fiyata bagli oranlar (F/K, PD/DD, FD/FAVOK) her calistirmada TradingView'dan 100 hisse icin TOPLU ve taze alinir.
# Yenileme paralel (6 is parcacigi) ve sure butceli yapilir; butce dolarsa kalanlar onbellekle hesaplanir. Sonuc:
# calistirma her zaman ~birkac dakikada biter, hicbir hisse bos kalmaz, bilanco en gec 5 gunde (bilanco doneminde 1 gunde) tazelenir.
ONBELLEK = "karlilik-onbellek.json"
BUTCE_BILANCO = 12 * 60      # saniye: bilanco yenileme
BUTCE_OZET = 17 * 60         # saniye: Yahoo hazir oranlari (yalniz eksik kalanlar)
BUTCE_BORSAPY = 20 * 60      # saniye: borsapy (yalniz BIST30'da F/K veya PD/DD hala dogrulanmadiysa)


def paralel(isler, f, bitis, adet=6, is_siniri=120):
    """isler listesini adet is parcacigiyla calistirir. 'bitis' zamanindan sonra yeni is baslatmaz; tek bir is
    'is_siniri' saniyeden uzun surerse beklenmez (takilan baglanti calistirmayi uzatamaz; is parcaciklari daemon)."""
    import queue
    q, sonuc, kilit, aktif = queue.Queue(), {}, threading.Lock(), {}
    for i in isler:
        q.put(i)

    def isci(n):
        while time.time() < bitis:
            try:
                i = q.get_nowait()
            except queue.Empty:
                break
            aktif[n] = time.time()
            try:
                r = f(i)
            except Exception as e:
                print("HATA", i, str(e)[:80])
                r = None
            with kilit:
                sonuc[i] = r
            aktif.pop(n, None)
        aktif.pop(n, None)
    ts = [threading.Thread(target=isci, args=(n,), daemon=True) for n in range(adet)]
    for t in ts:
        t.start()
    while time.time() < bitis and any(t.is_alive() for t in ts):
        if q.empty() and all(time.time() - s > is_siniri for s in list(aktif.values())):
            break        # kuyruk bitti, kalanlar takili: bekleme
        time.sleep(0.5)
    with kilit:
        return dict(sonuc)


def yenilenmeli(kayit, simdi, kod=None):
    if not kayit or not kayit.get("iy"):
        return True
    if kayit["iy"].get("grup") == "XI_29" and ("bs" not in kayit["iy"] or "gecmis" not in kayit["iy"] or "amort" not in (kayit["iy"].get("ltm") or {}) or "ytd_ly" not in kayit["iy"]):
        return True        # borc/nakit kalemleri sonradan eklendi: eski onbellek kayitlari bir kez yenilenir
    if kayit["iy"].get("grup") == "XI_29" and not kayit["iy"].get("duz") and dovizli(kod):
        return True        # dovizle defter tutanlarda 12 aylik toplam yeni kuralla hesaplanir
    yas = simdi - kayit.get("t", 0)
    en_yeni = aday_donemler()[0]
    if [kayit["iy"].get("y"), kayit["iy"].get("p")] != list(en_yeni) and yas > 20 * 3600:
        return True
    return yas > 5 * 86400


def oku_json(ad):
    try:
        return json.load(open(ad, encoding="utf-8"))
    except Exception:
        return {}


def main():
    t0 = time.time()
    eski = oku_json("karlilik.json")
    ob = oku_json(ONBELLEK).get("hisse", {})
    sonuc = {"stocks": {}, "hata": [], "onceki_veri": []}

    # 1) Endeks listeleri. Bugun dogrulanamazsa onceki dogrulanmis listeler kullanilir (BIST 50/100 bir gunluk aksamada kaybolmaz).
    try:
        eu = endeks_uyeleri()
    except Exception as e:
        print("Endeks uyeleri HATA", str(e)[:80])
        eu = {}
    if not all(eu.get(a, {}).get("durum") == "dogrulandi" for a in ENDEKSLER):
        e0 = eski.get("endeks_uyeleri") or {}
        if all(e0.get(a, {}).get("durum") == "dogrulandi" for a in ENDEKSLER) and set(e0["BIST30"]["hisseler"]) == set(BIST30_SABIT):
            eu = e0
            sonuc["endeks_kaynagi"] = "onceki calistirma"
    sonuc["endeks_uyeleri"] = eu
    evren, uye = evren_sirasi(eu)

    # 2) Fiyata bagli veriler: TradingView, 100 hisse toplu (birkac istek)
    tv, tani = tradingview(evren)
    sonuc["tradingview_tani"] = tani
    adlar = tv_adlar(evren) if len(evren) > len(BIST30) else {}

    # 3) Bilanco: yalniz gerekenler, paralel ve butceli. BIST30 once.
    simdi = time.time()
    yenile = [k for k in evren if yenilenmeli(ob.get(k), simdi, k)]
    yenile.sort(key=lambda k: (k not in BIST30, k in ob, ob.get(k, {}).get("t", 0)))

    def bilanco(kod):
        iy = is_yatirim(kod)
        if not iy:
            return None
        return {"iy": iy, "yh": yahoo(kod, iy["y"], iy["p"]), "t": time.time()}
    taze = paralel(yenile, bilanco, t0 + BUTCE_BILANCO, adet=2 if YEDEK else 4)   # kaynaklari bogmamak icin olculu
    for k, r in taze.items():
        if r:
            ob[k] = r
    sonuc["bilanco_yenilenen"] = sorted(k for k, r in taze.items() if r)
    sonuc["bilanco_yenilenemeyen"] = sorted(k for k in yenile if not taze.get(k))

    # 4) Hesap (hizli, ag yok)
    def hesapla(kod, bpo=None, ya2=None):
        r = ob[kod]
        h = hisse(kod, r["iy"], r.get("yh") or {}, tv.get(kod), bpo or {}, ya2 or {})
        h["endeks"] = uye.get(kod) or ["BIST30"]
        h["bilanco_tarihi"] = datetime.datetime.fromtimestamp(r["t"], datetime.timezone(datetime.timedelta(hours=3))).strftime("%Y-%m-%d")
        if adlar.get(kod) or r.get("ad"):
            h["ad"] = adlar.get(kod) or r.get("ad")
            r["ad"] = h["ad"]
        return h
    H = {k: hesapla(k) for k in evren if k in ob and ob[k].get("iy")}

    # 5) Ucuncu kaynak: dogrulanamayanlar icin Yahoo hazir oranlari (paralel, butceli)
    ek = [k for k in H if eksik(H[k])]
    ozet = paralel(ek, yahoo_ozet, t0 + BUTCE_OZET, adet=4)
    ucuncu = {}
    for k, ya2 in ozet.items():
        if ya2:
            h2 = hesapla(k, ya2=ya2)
            coz = [m for m in eksik(H[k]) if h2["deger"][m]["durum"] == "dogrulandi"]
            if coz:
                ucuncu[k] = coz
            H[k] = h2
            H[k]["_ya2"] = ya2
    sonuc["ucuncu_arama"] = ucuncu

    # 6) Dorduncu kaynak: BIST30'da F/K veya PD/DD hala dogrulanmadiysa borsapy (yalniz o hisseler, ana is parcaciginda)
    if not YEDEK:
        for k in [k for k in BIST30 if k in H and any(m in ("fk", "pddd") for m in eksik(H[k]))]:
            if time.time() - t0 > BUTCE_BORSAPY:
                break
            bpo = borsapy_oran(k)
            if bpo:
                H[k] = hesapla(k, bpo=bpo, ya2=H[k].get("_ya2"))
    for h in H.values():
        h.pop("_ya2", None)

    # 7) Bilancosu hic okunamayan hisse: onceki calistirmanin dogru verisi korunur (bos satir yok)
    for k in evren:
        if k in H:
            sonuc["stocks"][k] = H[k]
        elif k in (eski.get("stocks") or {}) and (eski["stocks"][k].get("deger")):
            sonuc["stocks"][k] = eski["stocks"][k]
            sonuc["onceki_veri"].append(k)
        else:
            sonuc["hata"].append(k)

    zt = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3)))
    sonuc["updated"] = zt.strftime("%Y-%m-%d %H:%M")
    sonuc["updatedAt"] = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    sonuc["liste"] = evren
    sonuc["sure_sn"] = int(time.time() - t0)
    if YEDEK:
        sonuc["yedek"] = {"zaman": sonuc["updated"], "neden": os.environ.get("YEDEK_NEDEN", "ana calistirma tamamlanamadi")}
    if sum(1 for k in BIST30 if k in H) < (10 if YEDEK else 25):
        print("Cok az BIST30 hissesi hesaplanabildi; eski dosya korunuyor")
        sys.exit(3)          # is akisi bunu 'ana calistirma basarisiz' sayar ve yedek aramayi baslatir
    json.dump({"hisse": ob}, open(ONBELLEK, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(sonuc, open("karlilik.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if os.path.exists("karlilik-hata.json"):
        os.remove("karlilik-hata.json")
    print("yazildi: %d hisse, %d sn; bilanco yenilenen %d, yenilenemeyen %d; onceki veri %s; hata %s; ucuncu %d"
          % (len(sonuc["stocks"]), sonuc["sure_sn"], len(sonuc["bilanco_yenilenen"]), len(sonuc["bilanco_yenilenemeyen"]),
             sonuc["onceki_veri"], sonuc["hata"], len(ucuncu)))
    sys.stdout.flush()


if __name__ == "__main__":
    main()
    os._exit(0)      # takili kalan daemon baglanti varsa beklemeden cik
