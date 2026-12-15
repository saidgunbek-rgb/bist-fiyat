# BIST 30 karlilik verisi -> karlilik.json
# Kaynak 1 (ana): Is Yatirim MaliTablo (KAP bilancolari). Kaynak 2: Yahoo fundamentals. Kaynak 3: TradingView tarayici.
# Kural: bir rakam ancak ikinci bir kaynakla (tolerans icinde) tutarsa "dogrulandi" sayilir.
#   Ikinci kaynak yoksa "tek" (sayfada sari etiket), kaynaklar celisiyorsa "celisiyor" (sayfada rakam GOSTERILMEZ).
# BIST 30 listesi donemsel degisir (1 Ocak, 1 Nisan, 1 Temmuz, 1 Ekim). Degisince asagidaki BIST30 satirini guncelle.
import json, os, sys, time, datetime, urllib.request, urllib.error, http.cookiejar, calendar

BIST30 = ("AEFES AKBNK ASELS ASTOR BIMAS EKGYO ENKAI EREGL FROTO GARAN GUBRF ISCTR KCHOL KRDMD MGROS "
          "PETKM PGSUS SAHOL SASA SISE TAVHL TCELL THYAO TOASO TRALT TRMET TTKOM TUPRS VAKBN YKBNK").split()
BIST30_SABIT = list(BIST30)
BIST30 = os.environ.get("BIST30", "").replace(" ", "").split(",") if os.environ.get("BIST30") else BIST30
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept-Language": "tr-TR,tr;q=0.9"}
KALEMLER = {"3C": "satis", "3D": "brut", "3DF": "faal", "3Z": "net", "3L": "net_alt", "2O": "ozk", "2N": "ozk_alt"}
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
            r = {"y": y, "p": p, "grup": grup}
            ltm = {}
            for k in ("satis", "brut", "faal"):
                ltm[k] = toplam12(A.get(k), p)
            ltm["net"] = toplam12(net, p)
            ltm["ozk"] = ozk[0]
            r["ltm"] = ltm
            # ayni donem (bu yil birikimli) oranlari: birim sorunu olmayan, tek bilancodan
            ytd = {k: (A.get(k) or [None])[0] for k in ("satis", "brut", "faal")}
            ytd["net"] = net[0]
            r["ytd"] = ytd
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
                  "quarterlyNetIncomeCommonStockholders,quarterlyStockholdersEquity,trailingEBITDA")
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
           "fd_favok": ["enterprise_value_to_ebitda_ttm", "enterprise_value_ebitda_ttm"]}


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
    """Son ceyrek: Yahoo'daki ceyreklik bilanco (tek basina ceyrek sutunu) tercih edilir; Is Yatirim'in turetilmis rakami kontrol icindir."""
    if yahoo_v is not None:
        if iy_v is not None and yakin(iy_v, yahoo_v, tip):
            return {"v": yahoo_v, "durum": "dogrulandi", "kaynak": ["Yahoo", "KAP"]}
        r = {"v": yahoo_v, "durum": "yahoo", "kaynak": ["Yahoo"]}
        if iy_v is not None:
            r["diger"] = {"Is Yatirim (turetilmis)": iy_v}
        return r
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


def uzlas(adaylar, tip):
    """adaylar: [(kaynak, rakam)]. En az iki kaynak birbirine yakinsa 'dogrulandi' (yakin olanlarin ortancasi); tek kaynaksa 'tek'; hic yakin yoksa ana kaynagin rakami 'celisiyor'."""
    a = [(k, v) for k, v in adaylar if v is not None and v > 0]
    if not a:
        return {"v": None, "durum": "yok", "kaynak": []}
    if len(a) == 1:
        return {"v": a[0][1], "durum": "tek", "kaynak": [a[0][0]]}
    en_iyi = []
    for k, v in a:
        grup = [(k2, v2) for k2, v2 in a if yakin(v, v2, tip)]
        if len(grup) > len(en_iyi):
            en_iyi = grup
    if len(en_iyi) >= 2:
        vs = sorted(v for _, v in en_iyi)
        return {"v": vs[len(vs) // 2] if len(vs) % 2 else (vs[len(vs) // 2 - 1] + vs[len(vs) // 2]) / 2, "durum": "dogrulandi", "kaynak": [k for k, _ in en_iyi]}
    return {"v": a[0][1], "durum": "celisiyor", "kaynak": [a[0][0]], "diger": {k: v for k, v in a}}


def hisse(kod, iy, yh, tv, bpo=None):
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
    if ybuy is not None:
        d["net_q_yoy"] = {"v": ybuy, "durum": "dogrulandi" if (buy is not None and yakin(buy, ybuy, "buyume_pp")) else "yahoo", "kaynak": ["Yahoo"]}
    elif buy is not None:
        d["net_q_yoy"] = {"v": buy, "durum": "tek", "kaynak": ["KAP (turetilmis)"]}
    else:
        d["net_q_yoy"] = {"v": None, "durum": "yok", "kaynak": []}
    bpo = bpo or {}
    mc = tv.get("mc") or bpo.get("mc")
    zarar = Y.get("net") is not None and Y["net"] < 0
    pb_hesap = mc / ozk if (mc and ozk and ozk > 0) else None
    yozk = yh.get("ozk")
    pb_yahoo = mc / yozk if (mc and yozk and yozk > 0) else None
    d["pddd"] = uzlas([("TradingView", tv.get("pddd")), ("borsapy", bpo.get("pddd")), ("KAP ozkaynagi", pb_hesap),
                       ("Yahoo ozkaynagi", pb_yahoo)], "oran")
    ltm = iy["ltm"].get("net")
    yn = yh.get("net")
    fk_adaylar = [("TradingView", tv.get("fk")), ("borsapy", bpo.get("fk")),
                  ("Yahoo", (mc / yn) if (mc and yn and yn > 0) else None),
                  ("KAP 12 ay", (mc / ltm) if (mc and ltm and ltm > 0) else None)]
    d["fk"] = uzlas(fk_adaylar, "oran")
    # Zarar: hicbir kaynak pozitif F/K vermiyorsa ve bilancodaki 12 aylik net kar eksiyse F/K anlamsizdir
    if zarar or (d["fk"]["durum"] == "yok" and ltm is not None and ltm <= 0):
        d["fk"] = {"v": None, "durum": "zarar", "kaynak": []}
    # FAVOK (12 ay) ve FD/FAVOK: banka degil. Iki bagimsiz kaynak: TradingView ve Yahoo. Firma degeri (FD) TradingView'dan.
    if banka:
        d["favok"] = {"v": None, "durum": "banka", "kaynak": []}
        d["fd_favok"] = {"v": None, "durum": "banka", "kaynak": []}
    else:
        d["favok"] = uzlas([("TradingView", tv.get("favok")), ("Yahoo", yh.get("favok"))], "oran")
        ev, yf = tv.get("ev"), yh.get("favok")
        d["fd_favok"] = uzlas([("TradingView", tv.get("fd_favok")),
                               ("Yahoo FAVOK ile", (ev / yf) if (ev and yf and yf > 0) else None)], "oran")
    return {"donem": "%d/%d" % (iy["y"], iy["p"]), "ay": p, "grup": iy["grup"], "deger": d,
            "ham": {"net_ytd": Y.get("net"), "satis_ytd": Y.get("satis"), "ozk": ozk, "net_q": q, "net_q_ly": ql}}


def main():
    sonuc = {"stocks": {}, "hata": []}
    tv, tani = tradingview(BIST30)
    sonuc["tradingview_tani"] = tani
    try:
        sonuc["endeks_uyeleri"] = endeks_uyeleri()
    except Exception as e:
        print("Endeks uyeleri HATA", str(e)[:80])
        sonuc["endeks_uyeleri"] = {}
    for kod in BIST30:
        try:
            iy = is_yatirim(kod)
            if not iy:
                sonuc["hata"].append(kod)
                continue
            yh = yahoo(kod, iy["y"], iy["p"])
            sonuc["stocks"][kod] = hisse(kod, iy, yh, tv.get(kod), borsapy_oran(kod))
        except Exception as e:
            print("HATA", kod, e)
            sonuc["hata"].append(kod)
        time.sleep(0.4)
    simdi = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3)))
    sonuc["updated"] = simdi.strftime("%Y-%m-%d %H:%M")
    sonuc["updatedAt"] = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    sonuc["liste"] = BIST30
    if os.path.exists("karlilik.json") and len(sonuc["stocks"]) < 10:
        print("Cok az hisse okundu; eski dosya korunuyor")
        sys.exit(0)
    json.dump(sonuc, open("karlilik.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("yazildi:", len(sonuc["stocks"]), "hisse; hata:", sonuc["hata"])


if __name__ == "__main__":
    main()
