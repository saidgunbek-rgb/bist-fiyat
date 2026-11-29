# Fon portfoy icerigi (en buyuk 10 pozisyon) - KAP "Portfoy Dagilim Raporu" - ILK SURUM (tani kayitli)
# Yapay zeka KULLANILMAZ. Rapor tablosu dogrudan okunur. Panelde hicbir sey degistirmez; kap-fon-test.json yazar.
import json, io, re, time, datetime, inspect
import borsapy as bp
from borsapy._providers.kap_holdings import get_kap_holdings_provider

BASLA = time.time(); SURE = 12 * 60          # 15 dk'lik is limitine takilmamak icin
ISIN = re.compile(r"\b([A-Z]{2}[A-Z0-9]{9}\d)\b")
OUT = {"zaman": str(datetime.datetime.utcnow()), "tani": {}, "fonlar": {}}
P = get_kap_holdings_provider()

# --- tani: borsapy fon bulucusunun kaynagi (bulamadigimiz fonlar icin) ---
for ad in ("get_fund_id", "_load_fund_list", "_fetch_fund_list", "_get_fund_list", "_get_file_id", "_download_pdf"):
    try:
        OUT["tani"][ad] = inspect.getsource(getattr(type(P), ad))[:3500]
    except Exception as e:
        OUT["tani"][ad] = "yok: " + repr(e)[:80]
for ad in dir(P):
    if ad.isupper() and isinstance(getattr(P, ad, None), (str, int)):
        OUT["tani"]["sabit_" + ad] = str(getattr(P, ad))[:200]

def sayi(t):
    t = t.replace("%", "").strip()
    if not re.fullmatch(r"-?\d[\d.,]*", t):
        return None
    if "," in t and "." in t:
        t = t.replace(",", "") if t.rfind(".") > t.rfind(",") else t.replace(".", "").replace(",", ".")
    elif "," in t:
        t = t.replace(",", ".") if len(t.split(",")[-1]) != 3 else t.replace(",", "")
    try:
        return float(t)
    except Exception:
        return None

def oku(b):
    import pdfplumber
    satirlar = []
    with pdfplumber.open(io.BytesIO(b)) as pdf:
        for pg in pdf.pages:
            satirlar += (pg.extract_text() or "").split("\n")
    agg, ornek, i = {}, [], 0
    while i < len(satirlar):
        s = satirlar[i]
        m = ISIN.search(s)
        if not m:
            i += 1; continue
        blok, j = s, i
        while "%" not in blok and j - i < 3 and j + 1 < len(satirlar) and not ISIN.search(satirlar[j + 1]):
            j += 1; blok += " " + satirlar[j]
        pct = None
        for t in reversed(blok.split()):
            if t.endswith("%"):
                pct = sayi(t); break
        if pct is not None:
            isin = m.group(1)
            once = blok[:blok.find(isin)].split()
            kod = once[0] if once and re.fullmatch(r"[A-Z0-9]{3,6}\.E|[A-Z]{3}", once[0]) else ""
            ad = " ".join(once[1:] if kod else once)[:60]
            d = agg.setdefault(isin, {"isin": isin, "k": kod.replace(".E", ""), "ad": ad, "w": 0.0, "n": 0})
            d["w"] = round(d["w"] + pct, 4); d["n"] += 1
            if len(ornek) < 4: ornek.append(blok[:220])
        i = j + 1
    liste = sorted(agg.values(), key=lambda x: -x["w"])
    return liste, ornek, len(satirlar)

def kodlar():
    ks = []
    for dosya in ("fonlar.json", "yabanci.json"):
        try:
            ks += [r["k"] for r in json.load(open(dosya, encoding="utf-8"))["fonlar"]]
        except Exception:
            pass
    return list(dict.fromkeys(ks))

for k in kodlar():
    if time.time() - BASLA > SURE:
        OUT["durdu"] = "sure doldu"; break
    t0 = time.time(); o = {}
    try:
        ds = P.get_disclosures(k, days=365)
        d0 = ds[0]
        o["donem"] = "%s-%02d" % (d0.get("year"), int(d0.get("period") or 0))
        o["yayin"] = d0.get("publish_date")
        fid = P._get_file_id(d0["disclosure_index"])
        b = P._download_pdf(fid)
        liste, ornek, nsat = oku(b)
        top = round(sum(x["w"] for x in liste), 2)
        o.update(satir=nsat, benzersiz=len(liste), toplam=top, ornek=ornek)
        if not liste:
            o["durum"] = "tablo_okunamadi"
        elif top > 100.5:
            o["durum"] = "oran_toplami_100_ustu"
        else:
            o["durum"] = "ok"
            o["poz"] = liste[:10]
            o["ilk10"] = round(sum(x["w"] for x in liste[:10]), 2)
    except Exception as e:
        o["durum"] = "hata"; o["hata"] = repr(e)[:200]
    o["sn"] = round(time.time() - t0, 1)
    OUT["fonlar"][k] = o
    time.sleep(0.5)

OUT["ozet"] = {}
for v in OUT["fonlar"].values():
    OUT["ozet"][v["durum"]] = OUT["ozet"].get(v["durum"], 0) + 1
json.dump(OUT, open("kap-fon-test.json", "w"), indent=1, ensure_ascii=False, default=str)
print(OUT["ozet"], len(OUT["fonlar"]))
