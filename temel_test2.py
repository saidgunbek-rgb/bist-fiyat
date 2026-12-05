# F/K ve PD/DD kaynak testi 2 (panele veri yazmaz). Ciktisi: temel-test2.json
# Ilk testin bulgulari: borsapy mali tablolari Is Yatirim ile ayni kaynaktan geliyor ve TTM toplami hatali
# (kumulatif donemleri topluyor); Yahoo PD/DD tutarsiz; Is Yatirim sirket kartinda F/K ve PD/DD var.
# Bu test: secili hisselerde Is Yatirim ham mali tablosunu (8 ceyrek) ve sirket kartindaki oran bolumlerini
# genis baglamla kaydeder. Boylece hesap yontemi ve dogrulama kaynagi kesinlestirilir.
import json, re, time, datetime, urllib.request, traceback

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
HISSE = ["KCHOL", "AKBNK", "GARAN", "ANSGR", "TURSG", "VESTL", "PETKM", "EREGL", "ASELS", "ISMEN"]
OUT = {"updatedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "hisse": {}}


def oku(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read().decode("utf-8", "replace")


def malitablo(kod, grup, donemler):
    # donemler: [(yil, ay), ...] en fazla 4 tane bir istekte
    q = "".join("&year%d=%d&period%d=%d" % (i + 1, y, i + 1, p) for i, (y, p) in enumerate(donemler))
    u = ("https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/Common/Data.aspx/MaliTablo"
         "?companyCode=%s&exchange=TRY&financialGroup=%s%s") % (kod, grup, q)
    ham = oku(u)
    try:
        return json.loads(ham), None
    except Exception:
        return None, ham[:500]


def kart(kod):
    m = oku("https://www.isyatirim.com.tr/tr-tr/analiz/hisse/Sayfalar/sirket-karti.aspx?hisse=%s" % kod)
    temiz = re.sub(r"<script.*?</script>", " ", m, flags=re.S | re.I)
    temiz = re.sub(r"<style.*?</style>", " ", temiz, flags=re.S | re.I)
    parca = []
    for x in re.finditer(r"F/K|PD/DD|Piyasa De[ğg]eri|Halka A[çc][ıi]kl[ıi]k|Sermaye", temiz):
        s = temiz[max(0, x.start() - 700):x.end() + 700]
        parca.append({"etiket": x.group(0), "html": re.sub(r"\s+", " ", s)[:2500], "metin": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))})
    # ayni bolgeyi tekrar etmemek icin seyrelt
    sec, son = [], -10 ** 9
    for x, p in zip(re.finditer(r"F/K|PD/DD|Piyasa De[ğg]eri|Halka A[çc][ıi]kl[ıi]k|Sermaye", temiz), parca):
        if x.start() - son > 900:
            sec.append(p)
            son = x.start()
    return {"boyut": len(m), "parcalar": sec[:25]}


def main():
    y = datetime.date.today().year
    d1 = [(y, 9), (y, 6), (y, 3), (y - 1, 12)]
    d2 = [(y - 1, 9), (y - 1, 6), (y - 1, 3), (y - 2, 12)]
    for kod in HISSE:
        r = {}
        try:
            isle(kod, r, d1, d2)
        except BaseException:
            r["COKME"] = traceback.format_exc()[-1500:]
        OUT["hisse"][kod] = r
        print(kod, sorted(r.keys()), flush=True)
        json.dump(OUT, open("temel-test2.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        time.sleep(1)
    print("Tamam", flush=True)


def isle(kod, r, d1, d2):
    if True:
        for grup in ("XI_29", "XI_29K", "UFRS", "UFRS_K"):
            for ad, dl in (("son4", d1), ("onceki4", d2)):
                try:
                    j, hata = malitablo(kod, grup, dl)
                    if j is None:
                        r["%s_%s" % (grup, ad)] = {"json_degil": hata}
                    else:
                        v = j.get("value") if isinstance(j, dict) else j
                        r["%s_%s" % (grup, ad)] = {"anahtarlar": list(j.keys()) if isinstance(j, dict) else "liste",
                                                   "satir_sayisi": len(v or []),
                                                   "satirlar": [[s.get("itemCode"), s.get("itemDescTr"), s.get("value1"), s.get("value2"), s.get("value3"), s.get("value4")] for s in (v or [])][:140]}
                except Exception as e:
                    r["%s_%s" % (grup, ad)] = "hata: %s" % str(e)[:200]
                time.sleep(0.5)
        try:
            r["kart"] = kart(kod)
        except Exception as e:
            r["kart"] = "hata: %s" % str(e)[:200]


if __name__ == "__main__":
    main()
