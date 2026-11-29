# KAP Portfoy Dagilim Raporu okuma denemesi (panelde hicbir sey degistirmez; sadece kap-fon-test.json yazar)
import json, re, io, os, sys, time, datetime, urllib.request, urllib.error, glob

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept-Language": "tr-TR,tr;q=0.9", "Accept": "*/*"}
OUT = {"zaman": str(datetime.datetime.utcnow()), "adimlar": {}}

def iste(url, data=None, h=None, tm=40):
    hd = dict(UA); hd.update(h or {})
    r = urllib.request.urlopen(urllib.request.Request(url, data=data, headers=hd), timeout=tm)
    return r.status, dict(r.headers), r.read()

def dene(ad, fn):
    try:
        OUT["adimlar"][ad] = fn()
    except urllib.error.HTTPError as e:
        OUT["adimlar"][ad] = {"hata": "HTTP %s" % e.code}
    except Exception as e:
        OUT["adimlar"][ad] = {"hata": repr(e)[:300]}

ISIN = re.compile(r"\bTR[A-Z0-9]{10}\b")

def pdf_metin(b):
    from pypdf import PdfReader
    return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(b)).pages)

def tablo_oku(b):
    """Portfoy Degeri Tablosu: ISIN bazinda toplanan 'Toplam %' (ayni hisse birden fazla satirda olabilir)."""
    import pdfplumber
    agg = {}
    with pdfplumber.open(io.BytesIO(b)) as pdf:
        for pg in pdf.pages:
            for tb in pg.extract_tables() or []:
                for row in tb:
                    cells = [str(c or "").replace("\n", " ").strip() for c in row]
                    isin = next((c for c in cells if ISIN.fullmatch(c)), None)
                    if not isin:
                        continue
                    pct = None
                    for c in reversed(cells):
                        m = re.fullmatch(r"%?\s*(-?\d+(?:[.,]\d+)?)\s*%?", c)
                        if m and ("%" in c or True):
                            try:
                                pct = float(m.group(1).replace(",", "."))
                            except Exception:
                                pass
                            break
                    ad = next((c for c in cells if c and not ISIN.fullmatch(c) and re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]{4,}", c)), "")
                    d = agg.setdefault(isin, {"isin": isin, "ad": ad, "pct": 0.0, "satir": 0})
                    d["pct"] += pct or 0.0
                    d["satir"] += 1
    return sorted(agg.values(), key=lambda x: -x["pct"])

# 1) bilinen raporlar: erisim + bicim + tablo okuma
for ad, url in (("rapor_indir", "https://www.kap.org.tr/tr/api/file/download/4028328c9d4a029c019d6dcde1d5057f"),
                ("bildirim_pdf", "https://www.kap.org.tr/tr/api/BildirimPdf/1613848")):
    def f(url=url):
        st, hd, b = iste(url)
        o = {"durum": st, "tur": hd.get("Content-Type"), "boyut": len(b), "bas": b[:8].hex()}
        if b[:4] == b"%PDF":
            t = pdf_metin(b)
            o["metin_ilk"] = t[:400]
            o["portfoy_degeri_var"] = "PORTFÖY DEĞERİ" in t.upper() or "PORTFOY DEGERI" in t.upper()
            o["ilk10"] = tablo_oku(b)[:12]
        return o
    dene(ad, f)

# 2) borsapy: fon nesnesinde KAP / portfoy ile ilgili ozellikler
def bp_tani():
    import borsapy as bp
    o = {"surum": getattr(bp, "__version__", "?")}
    f = bp.Fund("YIT")
    o["fund_oznitelik"] = [n for n in dir(f) if not n.startswith("_")]
    o["bp_ust"] = [n for n in dir(bp) if not n.startswith("_")][:120]
    kaynak = os.path.dirname(bp.__file__)
    o["kap_gecen_dosyalar"] = []
    for p in glob.glob(kaynak + "/**/*.py", recursive=True):
        try:
            s = open(p, encoding="utf-8", errors="ignore").read()
        except Exception:
            continue
        if "kap.org.tr" in s:
            o["kap_gecen_dosyalar"].append([os.path.relpath(p, kaynak), sorted(set(re.findall(r"kap\.org\.tr[^\"' )]*", s)))[:15]])
    return o
dene("borsapy", bp_tani)

# 3) KAP fon sayfalari / API tahminleri (hangisi calisiyor?)
for ad, url in (("sayfa_genel", "https://www.kap.org.tr/tr/fon-bilgileri/genel/yit"),
                ("sayfa_arama", "https://www.kap.org.tr/tr/api/fund/search/YIT"),
                ("api_fon", "https://www.kap.org.tr/tr/api/fund/YIT"),
                ("api_fon_liste", "https://www.kap.org.tr/tr/api/fundList"),
                ("api_oid", "https://www.kap.org.tr/tr/api/search/combined/YIT")):
    def f(url=url):
        st, hd, b = iste(url)
        t = b.decode("utf-8", "replace")
        return {"durum": st, "tur": hd.get("Content-Type"), "boyut": len(b), "ilk": t[:400], "bildirim_linkleri": re.findall(r"/Bildirim/(\d+)", t)[:8], "pdr_gecen": "ortföy Dağılım" in t}
    dene(ad, f)

def kap_sorgu():
    govde = json.dumps({"fromDate": (datetime.date.today() - datetime.timedelta(days=35)).isoformat(), "toDate": datetime.date.today().isoformat(),
                        "year": "", "prd": "", "term": "", "ruleType": "", "bdkReview": "", "disclosureClass": "", "index": "", "market": "",
                        "isLate": "", "subjectList": [], "mainSector": "", "sector": "", "subSector": "", "memberType": "", "fromSrc": "N",
                        "srcCategory": "", "discIndex": []}).encode()
    st, hd, b = iste("https://www.kap.org.tr/tr/api/memberDisclosureQuery", govde, {"Content-Type": "application/json"})
    t = b.decode("utf-8", "replace")
    try:
        j = json.loads(t)
        pdr = [x for x in j if "ortföy Dağılım" in json.dumps(x, ensure_ascii=False)] if isinstance(j, list) else []
        return {"durum": st, "adet": len(j) if isinstance(j, list) else "?", "pdr_adet": len(pdr), "ornek": pdr[:2] or (j[:1] if isinstance(j, list) else t[:300])}
    except Exception:
        return {"durum": st, "ham": t[:300]}
dene("memberDisclosureQuery", kap_sorgu)

json.dump(OUT, open("kap-fon-test.json", "w"), indent=1, ensure_ascii=False, default=str)
print(json.dumps({k: ("hata: " + v["hata"] if isinstance(v, dict) and "hata" in v else "ok") for k, v in OUT["adimlar"].items()}, ensure_ascii=False))
