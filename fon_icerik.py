# Fon portfoy icerigi (en buyuk pozisyonlar) - kaynak: KAP "Portfoy Dagilim Raporu" (fonun kendi aylik raporu)
# fon-icerik.yml tarafindan her gece calistirilir. Yapay zeka KULLANILMAZ; tablo dogrudan okunur ve iki sekilde dogrulanir:
#   1) Raporun ilk sayfasindaki fon adi bizim fonun adiyla eslesmeli (yanlis fonun raporu alinamaz)
#   2) Her satirda "Toplam Deger (TL)" ile "%" orani ayni orantiyi vermeli (yanlis sutun okunamaz)
# Dogrulanamayan rapor kullanilmaz; fonun bir onceki dogrulanmis raporu (kendi tarihiyle) kalir.
# Fon kimlikleri (KAP objId) degismez: bir kez bulunca kap-fon-id.json'a yazilir, TEFAS'a bir daha sorulmaz.
import json, io, re, time, datetime, traceback
from kap_yukle import kap_saglayici, DURUM as KAP_DURUM   # borsapy bagimlilik sorunu olsa da KAP saglayicisini bulur

BASLA = time.time()
SURE = 34 * 60
FON_SURE = 240          # tek fona en fazla ~2,5 dk (takilan fon tum isi durdurmasin)
P = kap_saglayici()
C = P._client
SIMDI = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=3)

def oku_json(ad, vars_):
    try:
        return json.load(open(ad, encoding="utf-8"))
    except Exception:
        return vars_

IDS = oku_json("kap-fon-id.json", {})
ESKI = oku_json("fon-icerik.json", {}).get("fonlar", {})
KONTROL = {"zaman": SIMDI.strftime("%Y-%m-%d %H:%M"), "fonlar": {}, "kap_kaynak": KAP_DURUM}

# ---------------------------------------------------------------- yardimcilar
import unicodedata, subprocess, sys
TRM = str.maketrans("İIıŞşĞğÜüÖöÇçÂâÎî", "IIISSGGUUOOCCAAII")
def sade(s):
    s = str(s or "").translate(TRM)
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s.upper()).strip()
BAS_RE = re.compile(r"PORTF.{0,2}Y\s*DE.{0,2}ER.{0,2}\s*TABLOSU")
SON_RE = re.compile(r"TOPLAM\s*DE.{0,2}ER.{0,2}\s*TABLOSU")
# Bazi raporlarda baslik iki satira bolunur ("III- FON PORTFOY DEGERI" / "TABLOSU"): bolum numarasindan da taniriz
BAS2_RE = re.compile(r"^III\s*[-.]?\s*FON\s*PORTF.{0,2}Y\s*DE.{0,2}ER")
SON2_RE = re.compile(r"^(IV|V|VI|VII|VIII|IX|X)\s*[-.]\s*[A-Z]")
try:
    import pdfplumber
except Exception:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pdfplumber"])
    try:
        import pdfplumber
    except Exception:
        pdfplumber = None

ISIN = re.compile(r"\b([A-Z]{2}[A-Z0-9]{9}[0-9])\b")
BOS = {"PORTFOY", "YONETIMI", "FONU", "FON", "HISSE", "SENEDI", "YOGUN", "SEMSIYE", "DEGISKEN", "SEPETI", "YABANCI", "SERBEST"}

def ad_esles(fon_ad, metin, kod=None):
    if kod and re.search(r"(?:^|[\s:)])%s\s*-\s*[A-Z0-9]" % re.escape(sade(kod)), sade(metin)[:900]):
        return True      # raporun basligi/fon adi satiri fonun KODUYLA basliyor (PDF yazi tipi harfleri bozsa da kod dogru okunur)
    m = re.sub(r"[^A-Z0-9]", "", sade(metin)[:12000])
    tk = [t for t in re.findall(r"[A-Z0-9]{3,}", sade(fon_ad)) if t not in BOS and t not in ("TL", "USD", "EUR")]
    if not tk:
        return True
    var = sum(1 for t in tk if t[:6] in m)
    return var / len(tk) >= 0.6

def bicim(metin):
    tr = len(re.findall(r"\d{1,3}(?:\.\d{3})+,\d+", metin))
    en = len(re.findall(r"\d{1,3}(?:,\d{3})+\.\d+", metin))
    return "tr" if tr > en else "en"

def sayi(t, bc):
    if isinstance(t, (int, float)):
        return float(t)
    t = str(t).replace("%", "").replace("TL", "").strip()
    if not re.fullmatch(r"-?\d[\d.,]*", t):
        return None
    if bc == "tr":
        t = t.replace(".", "").replace(",", ".")
    else:
        t = t.replace(",", "")
    try:
        return float(t)
    except Exception:
        return None

ULKE = "US|LN|NA|SW|GY|GR|FP|JP|HK|CN|KS|TT|IM|SM|CA|AU|DC|SS|FH|NO|BB|ID|AV|PL|LX|IE|KY"
def kod_turet(isin, once):
    if not isin.startswith("TR") and once:
        t0 = str(once[0])
        m = re.fullmatch(r"([A-Z0-9]{1,6})(?:%s)-[A-Z]{4}" % ULKE, t0) or re.fullmatch(r"([A-Z0-9]{1,6})\.[A-Z]{1,2}", t0)
        if m:
            return m.group(1)
        if len(once) > 1 and re.fullmatch(r"[A-Z0-9]{1,6}", t0) and re.fullmatch(ULKE, str(once[1])):
            return t0
    for t in once:
        m = re.fullmatch(r"([A-Z0-9]{3,6})\.E", str(t))
        if m:
            return m.group(1)
    if isin.startswith("TRA") and isin[8:10] == "91":
        return isin[3:8].rstrip("W")
    return ""

def tur(isin, ad):
    a = sade(ad)
    if isin.startswith("TRA") and isin[8:10] == "91":
        return "hisse"
    if isin[:3] in ("TRT", "TRS", "TRF", "TRD", "TRB", "TRQ", "TRR"):
        return "borclanma"
    if re.search(r"\bETF\b|UCITS|\bFON\b|FUND|TRUST|SHARES", a):
        return "fon"
    return "hisse" if not isin.startswith("TR") else "diger"

# ---------------------------------------------------------------- rapor -> satirlar
def pdf_satirlar(b):
    """Sadece III. bolum (Fon Portfoy Degeri Tablosu). IV. bolume gelince durur (alim-satim defteri okunmaz)."""
    def sayfalar():
        if pdfplumber is not None:
            try:
                with pdfplumber.open(io.BytesIO(b)) as pdf:
                    for pg in pdf.pages:
                        yield pg.extract_text() or ""
                return
            except Exception:
                pass
        from pypdf import PdfReader
        for pg in PdfReader(io.BytesIO(b)).pages:
            yield pg.extract_text() or ""
    tum, basladi, ilk = [], False, ""
    for i, t in enumerate(sayfalar()):
        if i < 3:
            ilk += t + "\n"
        for s_ in t.split("\n"):
            ss = sade(s_)
            if not basladi and (BAS_RE.search(ss) or BAS2_RE.search(ss)) and not SON_RE.search(ss):
                basladi = True; tum = []; continue
            if basladi and (SON_RE.search(ss) or SON2_RE.search(ss)):
                return tum, ilk, True
            tum.append(s_)
        if i > 400:
            break
    return tum, ilk, basladi

def excel_satirlar(b):
    satir, ilk = [], ""
    if b[:2] == b"PK":
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(b), read_only=True, data_only=True)
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                satir.append([c for c in row if c not in (None, "")])
    else:
        import xlrd
        wb = xlrd.open_workbook(file_contents=b)
        for sh in wb.sheets():
            for i in range(sh.nrows):
                satir.append([c for c in sh.row_values(i) if c not in (None, "")])
    ilk = " ".join(" ".join(map(str, r)) for r in satir[:40])
    # III. bolum sinirlari
    bas, son = 0, len(satir)
    for i, r in enumerate(satir):
        ss = sade(" ".join(map(str, r)))
        if BAS_RE.search(ss) and not SON_RE.search(ss) and bas == 0:
            bas = i + 1
        elif bas and SON_RE.search(ss):
            son = i; break
    return satir[bas:son], ilk

def kayitlar(satirlar, bc):
    """Her ISIN'li satir: (isin, once_tokenlar, sayilar). Metin satirlarinda alt satira kayan devami birlestirilir."""
    out = []
    KULLANILDI = set()
    i = 0
    while i < len(satirlar):
        r = satirlar[i]
        tok = r.split() if isinstance(r, str) else [str(x) if not isinstance(x, (int, float)) else x for x in r]
        isin = next((t for t in tok if isinstance(t, str) and ISIN.fullmatch(t)), None)
        if not isin:
            i += 1; continue
        k = tok.index(isin)
        once, sonra = tok[:k], list(tok[k + 1:])
        j = i
        # metin PDF: sayilar alt satira kaymis olabilir (en fazla 2 satir, yeni ISIN gelene kadar)
        while isinstance(r, str) and j + 1 < len(satirlar) and j - i < 2:
            nx = satirlar[j + 1]
            if ISIN.search(nx) or not re.search(r"\d", nx):
                break
            if sum(1 for t in nx.split() if sayi(t, bc) is not None) < 2:
                break
            j += 1; sonra += nx.split()
        sy = [x for x in (sayi(t, bc) for t in sonra) if x is not None]
        if len(sy) < 2 and isinstance(r, str):
            # ISIN, satirin altina sarkmis olabilir: sayilar ISIN'siz ONCEKI satirdadir (en fazla 3 satir geri, bir satir bir kez kullanilir)
            for g in range(i - 1, max(-1, i - 4), -1):
                pr = satirlar[g]
                if g in KULLANILDI or not isinstance(pr, str) or ISIN.search(pr):
                    continue
                py = [x for x in (sayi(t, bc) for t in pr.split()) if x is not None]
                if len(py) >= 4:
                    sy = py; KULLANILDI.add(g); break
        out.append((isin, once, sy))
        i = j + 1
    return out

HAMLAR = {}
def HAM(kod, satir):
    """Teshis: ilk 8 fonun III. bolum ham satirlari (yuzde toplami 100'u asan raporlari anlamak icin)."""
    if kod and len(HAMLAR) < 14 and kod not in HAMLAR:
        HAMLAR[kod] = [str(x)[:150] for x in satir[:40]] + ["..."] + [str(x)[:150] for x in satir[-25:]]
        KONTROL["ham"] = HAMLAR
def sayi_oto(t):
    t = t.strip(".,")
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", t):
        return float(t.replace(",", ""))
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", t):
        return float(t.replace(".", "").replace(",", "."))
    if re.fullmatch(r"\d+(?:[.,]\d+)?", t):
        return float(t.replace(",", "."))
    return None

def nav_adaylari(ilk):
    """Raporun kendi ilk sayfasindaki 'Toplam Deger / Net Varlik Degeri' (fon buyuklugu). Satir yuzdeleri buna gore dogrulanir."""
    m = sade(ilk)[:6000]
    out = []
    for x in re.finditer(r"TOPLAM\s*DE.{0,2}ER.{0,40}?(\d[\d.,]{6,})", m):
        v = sayi_oto(x.group(1))
        if v and v >= 1e5 and v not in out:
            out.append(v)
    return out[:3]

def satir_esle(kay, S):
    """Her satirda (sutun yeri fark etmeksizin) deger/S = yuzde olan sayi ciftini arar."""
    es, sayili = {}, 0
    for i, (_, _, sy) in enumerate(kay):
        if len(sy) < 2:
            continue
        sayili += 1
        bul = None
        for a in range(len(sy)):
            for b_ in range(a + 1, len(sy)):
                val, pc = sy[a], sy[b_]
                if val != 0 and 0.005 < abs(pc) <= 100 and (val > 0) == (pc > 0) and abs(val / S - pc) <= 0.011 + 0.01 * abs(pc):
                    if bul is None or abs(val) > abs(bul[0]):
                        bul = (val, pc)
        if bul:
            es[i] = bul
    return es, sayili

PCT = re.compile(r"-?\d{1,3}[.,]\d{2}%?")
def pct_say(t):
    t = t.rstrip("%")
    return float(t.replace(",", ".")) if t.count(",") + t.count(".") == 1 else None

def yuzde_yedek(satirlar):
    """Son care (TL degeri okunamayan raporlar): satir sonundaki iki yuzde (grup %, fon toplami %) okunur.
    Dogrulama: yuzdelerin toplami %100'u asmaz; hisse/fon payi beklenenin altina dusmez (ust katmanda). TL degeri yazilmaz."""
    kay, es = [], {}
    for r in satirlar:
        if not isinstance(r, str):
            continue
        tok = r.split()
        if len(tok) < 4 or not (PCT.fullmatch(tok[-1]) and PCT.fullmatch(tok[-2])):
            continue
        a, b = pct_say(tok[-2]), pct_say(tok[-1])
        if a is None or b is None or not (0.005 < abs(b) <= 100) or abs(b) > abs(a) + 0.011:
            continue
        isin = next((t for t in tok if ISIN.fullmatch(t)), None)
        once = tok[:tok.index(isin)] if isin else tok[:-2]
        if not isin:
            tk = next((t for t in tok[:2] if re.fullmatch(r"[A-Z0-9]{3,6}\.E", t)), None)
            if not tk:
                continue
            isin = "XK:" + tk[:-2]
        es[len(kay)] = (0.0, b)
        kay.append((isin, once, [a, b]))
    return kay, es

def nav_ile(kay, ilk):
    """Fon toplam degerine dayali okuma (tablo duzeni ne olursa olsun). Doner sutun_bul ile ayni bicimde ya da None."""
    en = None
    for nav in nav_adaylari(ilk):
        S = nav / 100.0
        es, sayili = satir_esle(kay, S)
        if len(es) < 3:
            continue
        tp = sum(x[1] for x in es.values())
        if not (1 <= tp <= 100.8):
            continue
        r = (tp, S, len(es) / max(1, sayili), es)
        if en is None or len(es) > len(en[3]):
            en = r
    return en

TPMAX = 100.8     # yuzde toplami (ayni pozisyon tekrar sayilirsa) 100'u asamaz
DIAG = []
def sutun_bul(kay):
    """Deger (TL) ve yuzde sutununu raporun kendi tutarliligindan bulur.
    1) Sabit sutun adaylarindan en cok satirda deger/yuzde orani ayni (S) olani secilir -> S bulunur.
    2) Her satirda (sutun yeri farkli olsa bile) deger/S = yuzde olan sayi cifti aranir.
    Doner: (yuzde_toplami, S, tutarli_oran, {satir_no: (deger, yuzde)})"""
    en_iyi = None
    del DIAG[:]
    for p in (-1, -2, -3, -4):
        for v in (-2, -3, -4, -5, -6):
            if v >= p:
                continue
            rows = [(i, s[v], s[p]) for i, (_, _, s) in enumerate(kay) if len(s) >= -v and s[v] > 0 and s[p] > 0.005]
            if len(rows) < 3:
                continue
            oranlar = sorted(val / pc for _, val, pc in rows)
            S = oranlar[len(oranlar) // 2]
            if S <= 0:
                continue
            iyi = [i for i, val, pc in rows if abs(val / S - pc) <= 0.011 + 0.01 * pc]
            if len(iyi) < 3:
                continue
            tp = sum(kay[i][2][p] for i in iyi)
            DIAG.append([p, v, len(rows), len(iyi), round(tp, 1)])
            if not (1 <= tp <= TPMAX):
                continue
            if en_iyi is None or len(iyi) > en_iyi[0] + 1 or (abs(len(iyi) - en_iyi[0]) <= 1 and (tp < en_iyi[1] - 0.01 or (abs(tp - en_iyi[1]) <= 0.01 and S > en_iyi[2]))):
                en_iyi = (len(iyi), tp, S)
    if not en_iyi:
        return None
    S = en_iyi[2]
    es, sayili = {}, 0
    for i, (_, _, sy) in enumerate(kay):
        if len(sy) < 2:
            continue
        sayili += 1
        bul = None
        for a in range(len(sy)):
            for b_ in range(a + 1, len(sy)):
                val, pc = sy[a], sy[b_]
                if val > 0 and 0.005 < pc <= 100 and abs(val / S - pc) <= 0.011 + 0.01 * pc:
                    if bul is None or val > bul[0]:
                        bul = (val, pc)
        if bul:
            es[i] = bul
    tp = sum(x[1] for x in es.values())
    if not (1 <= tp <= TPMAX) or len(es) < 3:
        return None
    return (tp, S, len(es) / max(1, sayili), es)

def rapor_coz(b, fon_ad, beklenen=None, kod=None):
    bolum = None
    if b[:4] == b"%PDF":
        satir, ilk, bolum = pdf_satirlar(b)
        kaynak = "pdf"
    elif b[:2] == b"PK" or b[:4] == b"\xd0\xcf\x11\xe0":
        satir, ilk = excel_satirlar(b)
        kaynak = "excel"
    else:
        return None, "bilinmeyen dosya bicimi"
    if not ad_esles(fon_ad, ilk, kod):
        return None, "rapordaki fon adi eslesmedi", sade(ilk)[:300]
    metin = "\n".join(x if isinstance(x, str) else " ".join(map(str, x)) for x in satir)
    bc = bicim(metin)
    kay, gor = [], set()
    for x in kayitlar(satir, bc):
        anah = (x[0], tuple(x[2]))
        if x[2] and anah in gor:
            continue
        gor.add(anah); kay.append(x)
    ham_sorun = None
    if len(kay) < 3:
        ham_sorun = ("portfoy tablosunda yeterli satir yok (%d)" % len(kay), {"bolum": bolum if kaynak == "pdf" else None, "ornek": [str(x)[:160] for x in satir[:8]], "ilk": sade(ilk)[:300]})
        s = None
    else:
        s = nav_ile(kay, ilk) or sutun_bul(kay)
    yedek = False
    if not s:
        HAM(kod, satir)
        k2, e2 = yuzde_yedek(satir)
        tp2 = sum(x[1] for x in e2.values())
        if len(e2) >= 3 and 1 <= tp2 <= 100.8:
            kay, s, yedek = k2, (tp2, 0, 1.0, e2), True
    if not s and ham_sorun:
        return None, ham_sorun[0], ham_sorun[1]
    if not s:
        return None, "deger/yuzde sutunlari tutarli bulunamadi", {"aday": DIAG[:12], "satir": len(kay), "ornek": [(a, o[-3:] if o else [], y[-6:]) for a, o, y in kay[:5]]}
    tp, S, oran, es = s
    agg = {}
    for i, (isin, once, sy) in enumerate(kay):
        if i not in es:
            continue
        d = agg.setdefault(isin, {"isin": isin, "k": kod_turet(isin, once), "ad": "", "w": 0.0, "tl": 0.0})
        if not d["ad"]:
            ad = " ".join(str(t) for t in once if isinstance(t, str) and re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]{2,}", t) and not re.fullmatch(r"[A-Z0-9]{3,6}\.E", t))
            ad = " ".join(w for w in ad.split() if w.upper() not in ("TL", "USD", "EUR", "GBP", "CHF", "JPY", "HKD", d["k"]) and not re.fullmatch(ULKE, w)
                          and not re.fullmatch(r"[A-Z0-9]{1,6}(?:%s)-[A-Z]{4}|[A-Z0-9]{1,6}\.[A-Z]{1,2}" % ULKE, w))
            d["ad"] = re.sub(r"\s+", " ", ad).strip()[:48]
        d["tl"] += es[i][0]; d["w"] += es[i][1]
    L = []
    for d in agg.values():
        d["t"] = tur(d["isin"], d["ad"])
        if d["t"] == "borclanma":
            continue
        d["w"] = round(d["w"], 2); d["tl"] = round(d["tl"])
        d["yab"] = not (d["isin"].startswith("TR") or d["isin"].startswith("XK:"))
        if yedek:
            d["tl"] = 0
        L.append(d)
    L.sort(key=lambda x: -x["w"])
    if not L:
        return None, "hisse/fon pozisyonu yok"
    hs = round(sum(x["w"] for x in L), 2)
    if oran < 0.6:
        HAM(kod, satir)
        return None, "satirlarin bir kismi tutarsiz (%.2f)" % oran
    if beklenen is not None and hs < beklenen:
        HAM(kod, satir)
        return None, "eksik okuma: hisse/fon toplami %%%.1f, en az %%%.0f bekleniyor" % (hs, beklenen)
    return {"poz": L[:10], "ilk10": round(sum(x["w"] for x in L[:10]), 2), "toplam_menkul": round(tp, 2), "hisse_toplam": hs, "kural": 2,
            "satir": len(kay), "tutarlilik": round(oran, 3), "bicim": kaynak, "dogrulama": "yuzde" if yedek else "deger"}, None

# ---------------------------------------------------------------- KAP
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36", "Accept-Language": "tr-TR,tr;q=0.9", "Connection": "close"}
SLUG = None
TANI = KONTROL.setdefault("tani", {})

def tekrar(fn, *a, **kw):
    """KAP cok istek gelince baglantiyi kesiyor: bekleyip yeniden dener."""
    for i in range(5):
        try:
            return fn(*a, **kw)
        except Exception as e:
            if i == 4:
                raise
            KONTROL.setdefault("tekrar_sayisi", 0)
            KONTROL["tekrar_sayisi"] += 1
            time.sleep(6 * (i + 1) ** 2)

def kap_get(u, tm=30):
    return tekrar(C.get, u, timeout=tm, headers=UA, follow_redirects=True)

def slug_listesi():
    """KAP'in kendi fon listesi sayfalarindan kod -> sayfa adresi (TEFAS'a sorulmaz)."""
    global SLUG
    if SLUG is not None:
        return SLUG
    SLUG = {}
    for kat in ("YF", "BYF", "YYF"):
        try:
            t = kap_get("https://www.kap.org.tr/tr/YatirimFonlari/%s" % kat, 60).text
            bul = re.findall(r"fon-bilgileri/(?:ozet|genel)/(([a-z0-9]{2,4})-[a-z0-9-]+)", t)
            for tam, kod in bul:
                SLUG.setdefault(kod.upper(), tam)
            TANI["liste_" + kat] = {"boyut": len(t), "bulunan": len(bul)}
        except Exception as e:
            TANI["liste_" + kat] = repr(e)[:150]
    return SLUG

def slug_uret(k, ad):
    a = sade(ad).lower()
    a = re.sub(r"[^a-z0-9]+", "-", a).strip("-")
    return "%s-%s" % (k.lower(), a)

def objid_sayfa(yol):
    for tur_ in ("genel", "ozet"):
        try:
            r = kap_get("https://www.kap.org.tr/tr/fon-bilgileri/%s/%s" % (tur_, yol))
            m = re.search(r'objId[\\"\':]+([A-Fa-f0-9]{32})', r.text)
            if m:
                return m.group(1)
        except Exception:
            pass
    return None

def fon_id(k, ad):
    if k in IDS:
        return IDS[k], "kayit"
    yollar = []
    s1 = slug_listesi().get(k)
    if s1:
        yollar.append(("kap-liste", s1))
    yollar.append(("kap-ad", slug_uret(k, ad)))
    for kaynak, yol in yollar:
        x = objid_sayfa(yol)
        if x:
            return x, kaynak
    try:                                              # son care: TEFAS (tek deneme, beklemesiz)
        P._fund_id_cache.pop(k, None)
        x = P.get_fund_id(k)
        if x:
            return x, "tefas"
    except Exception:
        pass
    if "ornek_basarisiz" not in TANI:
        TANI["ornek_basarisiz"] = {"kod": k, "denenen": yollar}
    return None, None

def raporlar(k):
    for gun in (365, 200):
        try:
            ds = tekrar(P.get_disclosures, k, days=gun)
            if ds:
                return ds
        except Exception as e:
            TANI.setdefault("rapor_hata", repr(e)[:150])
    return []

def dosyalar(idx):
    t = kap_get("%s/%s" % (P.DISCLOSURE_PAGE_URL, idx)).text
    return list(dict.fromkeys(re.findall(r"file/download/([a-f0-9]{32})", t)))

def indir(fid):
    b = kap_get("%s/%s" % (P.FILE_DOWNLOAD_URL, fid), 60).content
    for imza in (b"%PDF-", b"PK\x03\x04", b"\xd0\xcf\x11\xe0"):
        i = b.find(imza)
        if i != -1:
            return b[i:]
    return None

def gecen_ay():
    d = SIMDI.date().replace(day=1) - datetime.timedelta(days=1)
    return "%d-%02d" % (d.year, d.month)

def fon_isle(k, ad, beklenen):
    o = {}
    fid, kaynak = fon_id(k, ad)
    o["id_kaynak"] = kaynak
    if not fid:
        o["durum"] = "KAP fon kimligi bulunamadi"; return None, o
    P._fund_id_cache[k] = fid
    IDS[k] = fid                                       # kimlik degismez: hemen kaydedilir (sonraki gece TEFAS/KAP aramasi yok)
    ds = raporlar(k)
    if not ds:
        o["durum"] = "KAP'ta portfoy dagilim raporu yok"; return None, o
    sorun = []
    t_bas = time.time()
    for d in ds[:2]:                                   # en yeni rapor; dogrulanamazsa bir onceki
        donem = "%s-%02d" % (d.get("year"), int(d.get("period") or 0))
        if ESKI.get(k, {}).get("donem", "") > donem:
            break
        for f in dosyalar(d["disclosure_index"])[:3]:
            if time.time() - t_bas > FON_SURE:
                o["durum"] = "fon suresi doldu (sonraki gece)"; o["sorun"] = sorun[:6]; return None, o
            b = indir(f)
            if not b:
                sorun.append([donem, "dosya inmedi"]); continue
            r = rapor_coz(b, ad, beklenen, k)
            if r[0]:
                IDS[k] = fid
                res = dict(r[0], donem=donem, yayin=(d.get("publish_date") or "")[:10], bildirim=d.get("disclosure_index"))
                o["durum"] = "ok"; o["donem"] = donem
                return res, o
            sorun.append([donem] + list(r[1:]))
    o["durum"] = "dogrulanamadi"; o["sorun"] = sorun[:6]
    return None, o

# ---------------------------------------------------------------- ana akis
def kaydet():
    """Her fondan sonra yazilir: is zaman asimina ugrasa bile o ana kadar okunanlar kaybolmaz."""
    oz = {}
    for v in KONTROL["fonlar"].values():
        oz[v["durum"]] = oz.get(v["durum"], 0) + 1
    KONTROL["ozet"] = oz
    KONTROL["kapsam"] = "%d / %d fon" % (len([k for k, _, _ in fonlar if k in SONUC]), len(fonlar))
    json.dump({"guncel": SIMDI.strftime("%Y-%m-%d %H:%M"), "kaynak": "KAP Portföy Dağılım Raporu", "fonlar": SONUC},
              open("fon-icerik.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(IDS, open("kap-fon-id.json", "w", encoding="utf-8"), indent=0, ensure_ascii=False, sort_keys=True)
    json.dump(KONTROL, open("fon-icerik-kontrol.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False, default=str)

fonlar, BEK = [], {}
for dosya, tr in (("fonlar.json", "hisse"), ("yabanci.json", "tema")):
    for r in oku_json(dosya, {}).get("fonlar", []):
        fonlar.append((r["k"], r.get("ad") or "", tr))
        if tr == "hisse":
            BEK[r["k"]] = 75.0
        else:
            h = (r.get("yab") or 0) + (r.get("yur") or 0)
            BEK[r["k"]] = max(30.0, h - 15) if h > 0 else 50.0
# eski kurallarla (kontrolsuz) kaydedilmis sonuclar silinir, yeniden okunur
ESKI = {k: v for k, v in ESKI.items() if v.get("kural") == 2}
GA = gecen_ay()
sira = sorted(fonlar, key=lambda x: (x[0] in ESKI, ESKI.get(x[0], {}).get("donem", "")))
SONUC = dict(ESKI)
def isle(k, ad, tr):
    t0 = time.time()
    try:
        res, o = fon_isle(k, ad, BEK.get(k))
        if res:
            SONUC[k] = res
    except Exception as e:
        o = {"durum": "hata", "hata": repr(e)[:200]}
    o["sn"] = round(time.time() - t0, 1)
    KONTROL["fonlar"][k] = o
    kaydet()
    time.sleep(2.5)

for k, ad, tr in sira:
    if ESKI.get(k, {}).get("donem") == GA:
        KONTROL["fonlar"][k] = {"durum": "guncel"}; continue
    if time.time() - BASLA > SURE:
        KONTROL["durdu"] = "sure doldu (kalanlar sonraki gece)"; break
    isle(k, ad, tr)
# baglanti hatasi alan fonlar: sakinlesip bir kez daha
for k, ad, tr in sira:
    if KONTROL["fonlar"].get(k, {}).get("durum") == "hata" and time.time() - BASLA < SURE + 4 * 60:
        time.sleep(20)
        isle(k, ad, tr)

kaydet()
oz = {}
for v in KONTROL["fonlar"].values():
    oz[v["durum"]] = oz.get(v["durum"], 0) + 1
KONTROL["ozet"] = oz
KONTROL["kapsam"] = "%d / %d fon" % (len([k for k, _, _ in fonlar if k in SONUC]), len(fonlar))
json.dump({"guncel": SIMDI.strftime("%Y-%m-%d %H:%M"), "kaynak": "KAP Portföy Dağılım Raporu", "fonlar": SONUC},
          open("fon-icerik.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
json.dump(IDS, open("kap-fon-id.json", "w", encoding="utf-8"), indent=0, ensure_ascii=False, sort_keys=True)
json.dump(KONTROL, open("fon-icerik-kontrol.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False, default=str)
print(KONTROL["ozet"], KONTROL["kapsam"])
