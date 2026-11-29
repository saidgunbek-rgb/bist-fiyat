# KAP Portfoy Dagilim Raporu: borsapy'nin KAP bulucusu + kendi (yapay zekasiz) tablo okuyucumuz.
# Panelde hicbir sey degistirmez; sadece kap-fon-test.json yazar.
import json, io, re, time, datetime
import borsapy as bp
from borsapy._providers.kap_holdings import get_kap_holdings_provider

ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}\d$")
OUT = {"zaman": str(datetime.datetime.utcnow()), "fonlar": {}}
P = get_kap_holdings_provider()

def sayi(c):
    m = re.fullmatch(r"%?\s*(-?\d{1,3}(?:[.,]\d+)*)\s*%?", c.replace(" ", ""))
    if not m:
        return None
    t = m.group(1)
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".")
    elif "," in t:
        t = t.replace(",", ".")
    try:
        return float(t)
    except Exception:
        return None

def oku(b):
    import pdfplumber
    agg, ham, satir = {}, [], 0
    with pdfplumber.open(io.BytesIO(b)) as pdf:
        sayfa = len(pdf.pages)
        for pg in pdf.pages:
            for tb in pg.extract_tables() or []:
                for row in tb:
                    cells = [re.sub(r"\s+", " ", str(c or "")).strip() for c in row]
                    isin = next((c for c in cells if ISIN.match(c)), None)
                    if not isin:
                        continue
                    satir += 1
                    pct = None
                    for c in reversed(cells):
                        if c and "%" in c:
                            pct = sayi(c)
                            if pct is not None:
                                break
                    if len(ham) < 4:
                        ham.append(cells)
                    kod = next((c for c in cells if c and re.fullmatch(r"[A-Z0-9]{3,6}(\.E)?", c) and not ISIN.match(c)), "")
                    ad = next((c for c in cells if c and not ISIN.match(c) and re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]{5,}", c)), "")
                    d = agg.setdefault(isin, {"isin": isin, "kod": kod, "ad": ad[:40], "pct": 0.0, "satir": 0})
                    d["pct"] = round(d["pct"] + (pct or 0.0), 4)
                    d["satir"] += 1
    liste = sorted(agg.values(), key=lambda x: -x["pct"])
    return {"sayfa": sayfa, "tablo_satiri": satir, "benzersiz": len(liste), "toplam_pct": round(sum(x["pct"] for x in liste), 2),
            "ilk10": liste[:10], "ham_satirlar": ham}

def kodlar():
    ks = []
    for dosya in ("fonlar.json", "yabanci.json"):
        try:
            j = json.load(open(dosya, encoding="utf-8"))
            ks += [r["k"] for r in j["fonlar"]][:6]
        except Exception:
            pass
    return list(dict.fromkeys(["YIT", "AFT", "IJC"] + ks))[:14]

for k in kodlar():
    t0 = time.time(); o = {}
    try:
        ds = P.get_disclosures(k, days=365)
        o["rapor_adedi"] = len(ds)
        o["son_raporlar"] = [[d.get("year"), d.get("period"), d.get("publish_date"), d.get("disclosure_index")] for d in ds[:3]]
        d0 = ds[0]
        fid = P._get_file_id(d0["disclosure_index"])
        o["dosya_id"] = fid
        b = P._download_pdf(fid)
        o["pdf_boyut"] = len(b) if b else 0
        if b:
            o["okuma"] = oku(b)
    except Exception as e:
        o["hata"] = repr(e)[:300]
    o["sn"] = round(time.time() - t0, 1)
    OUT["fonlar"][k] = o
    time.sleep(1)

json.dump(OUT, open("kap-fon-test.json", "w"), indent=1, ensure_ascii=False, default=str)
print({k: ("hata" if "hata" in v else "ok") for k, v in OUT["fonlar"].items()})
