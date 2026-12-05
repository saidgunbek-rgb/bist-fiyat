# Nakit kar payi (kupon) odeyen fonlar: KPA, KPD, GSP, KPH, AYA, FBC. Yapay zeka KULLANILMAZ.
# Kaynaklar (oncelik sirasiyla): 1) fon sirketi sayfalari (Kuveyt Turk Portfoy duyurulari, Ata Portfoy fon sayfasi)
# 2) KAP fon bildirimleri 3) dogrulanmis tohum kayitlar 4) yedek: temettufonlari.com takvimi (yuvarlak tutar -> "yaklasik").
# Ayni ay icin birden fazla kaynak varsa en guvenilir olan (q en yuksek) kalir. Dogrulanamayan yazilmaz ("—").
# Ayrica: TEFAS fiyat gecmisi (grafik + buyume), son 12 ay toplami (kesin / en az), yillik tahmin, valor.
import json, re, time, datetime, html
try:
    import tefas_yeni   # borsapy eskiyse gunceller (TEFAS eski adresleri kapandi)
except Exception:
    pass
from datetime import date, timedelta

BUGUN = (datetime.datetime.utcnow() + timedelta(hours=3)).date()
FONLAR = {
    "KPA": {"ad": "Kuveyt Türk Portföy Kâr Payı Ödeyen Katılım Hisse", "sik": "3 ayda bir", "kural": "ceyrek", "cikis": "2024-09-09"},
    "KPD": {"ad": "Kuveyt Türk Portföy Kâr Payı Ödeyen Katılım Serbest (Döviz)", "sik": "Aylık", "kural": "aylik", "cikis": "2024-11-18"},
    "GSP": {"ad": "Azimut Portföy Kâr Payı Ödeyen Hisse", "sik": "6 ayda bir", "kural": "yariyil", "cikis": "2009-10-13"},
    "KPH": {"ad": "İş Portföy Kâr Payı Ödeyen Hisse (TL)", "sik": "6 ayda bir", "kural": "yariyil", "cikis": "2024-07-02"},
    "AYA": {"ad": "Ata Portföy Kâr Payı Ödeyen Hisse (TL)", "sik": "3 ayda bir", "kural": "ceyrek", "cikis": None},
    "FBC": {"ad": "One Portföy Kâr Payı Ödeyen Katılım", "sik": "6 ayda bir", "kural": "yariyil", "cikis": "2023-06-15"},
}
# alis / satis valoru (is gunu). Kaynak: fintables fon kunyesi + KAP fon bilgileri; 5 fon icin T+1 / T+2 dogrulandi.
VALOR = {k: {"alis": 1, "satis": 2} for k in FONLAR}
ADET = {"aylik": 12, "ceyrek": 4, "yariyil": 2}
# q: 3 = resmi, tam tutar | 2 = resmi, yuvarlak tutar | 1 = ucuncu taraf (yuvarlak)
TOHUM = {
    "KPA": [{"t": "2025-04-02", "d": 0.01, "y": 1, "q": 2, "k": "Kuveyt Türk Portföy duyurusu"},
            {"t": "2026-01-02", "d": 0.0064, "o": 0.52, "y": 1, "q": 1, "k": "temettufonlari.com (yuvarlak)"},
            {"t": "2026-04-01", "d": 0.0026, "y": 1, "q": 2, "k": "Kuveyt Türk Portföy duyurusu"},
            {"t": "2026-07-01", "d": 0.02, "o": 1.22, "y": 1, "q": 1, "k": "temettufonlari.com (yuvarlak)"},
            {"t": "2026-10-01", "d": 0.003477099355, "q": 3, "k": "Kuveyt Türk Portföy / KAP duyurusu"}],
    "KPD": [{"t": "2025-09-01", "d": 0.125399663125, "q": 3, "k": "KAP genel açıklama"},
            {"t": "2025-12-01", "d": 0.131687294457, "q": 3, "k": "Kuveyt Türk Portföy duyurusu"},
            {"t": "2026-02-02", "d": 0.13, "y": 1, "q": 2, "k": "Kuveyt Türk Portföy duyurusu (Ocak dönemi)"},
            {"t": "2026-03-02", "d": 0.13, "y": 1, "q": 2, "k": "Kuveyt Türk Portföy duyurusu (Şubat dönemi)"},
            {"t": "2026-04-01", "d": 0.133828750180, "q": 3, "k": "KAP genel açıklama"},
            {"t": "2026-06-01", "d": 0.139281424056, "q": 3, "k": "Kuveyt Türk Portföy duyurusu"},
            {"t": "2026-07-01", "d": 0.142871309614, "q": 3, "k": "Kuveyt Türk Portföy duyurusu"},
            {"t": "2026-08-03", "d": 0.144489235170, "q": 3, "k": "KAP genel açıklama"},
            {"t": "2026-09-01", "d": 0.1474188170477262, "q": 3, "k": "KAP bildirimi 1656818"},
            {"t": "2026-10-01", "d": 0.146559629712, "q": 3, "k": "Kuveyt Türk Portföy / KAP duyurusu"}],
    "GSP": [{"t": "2022-07-01", "d": 0.006003689623, "no": 1, "q": 3, "k": "KAP bildirimi 1040657"},
            {"t": "2025-01-02", "d": 0.002380895322, "o": 0.64, "q": 3, "k": "KAP bildirimi 1371279"},
            {"t": "2026-01-02", "d": 0.0052, "o": 1.26, "y": 1, "q": 1, "k": "temettufonlari.com (yuvarlak)"},
            {"t": "2026-07-01", "d": 0.005737164932, "o": 1.03, "q": 3, "k": "KAP kupon ödemesi bildirimi"}],
    "KPH": [{"t": "2025-01-02", "d": 0.00576, "o": 0.56, "q": 3, "k": "İş Portföy duyurusu (net)"},
            {"t": "2025-07-01", "d": 0.041096, "o": 4.20, "q": 3, "k": "İş Portföy duyurusu (net)"},
            {"t": "2026-01-02", "d": 0.014773, "o": 1.32, "q": 3, "k": "İş Portföy duyurusu (net)"},
            {"t": "2026-07-01", "d": 0.03542161, "o": 2.65, "q": 3, "k": "İş Portföy duyurusu (net)"}],
    "AYA": [{"t": "2024-01-02", "d": 0.120840, "o": 1.15509, "q": 3, "k": "Ata Portföy duyurusu (net)"},
            {"t": "2024-04-01", "d": 0.1445, "o": 1.0870728, "q": 3, "k": "Ata Portföy duyurusu (net)"},
            {"t": "2024-07-01", "d": 0.499079, "o": 3.317027, "q": 3, "k": "Ata Portföy duyurusu (net)"},
            {"t": "2024-10-01", "d": 0.269308, "o": 1.94073, "q": 3, "k": "Ata Portföy duyurusu (net)"},
            {"t": "2025-01-02", "d": 0.141118, "o": 0.9862595, "q": 3, "k": "Ata Portföy duyurusu (net)"},
            {"t": "2025-04-02", "d": 0.354035, "q": 3, "k": "Ata Portföy fon sayfası (net)"},
            {"t": "2025-07-01", "d": 0.721164, "o": 5.0277444, "q": 3, "k": "Ata Portföy duyurusu (net)"},
            {"t": "2025-10-01", "d": 0.118344, "q": 3, "k": "Ata Portföy duyurusu (net)"},
            {"t": "2026-01-02", "d": 0.095939, "o": 0.5936351, "q": 3, "k": "Ata Portföy duyurusu (net)"},
            {"t": "2026-04-01", "d": 0.3238440, "o": 1.8398250, "q": 3, "k": "Ata Portföy fon sayfası (net)"},
            {"t": "2026-07-01", "d": 0.2666817, "q": 3, "k": "Ata Portföy fon sayfası (net)"},
            {"t": "2026-10-01", "d": 0.1310099, "q": 3, "k": "Ata Portföy fon sayfası (net)"}],
}
TOHUM["FBC"] = [
    {"t": "2024-01-02", "d": 0.13, "o": 10.55, "y": 1, "q": 1, "k": "temettufonlari.com (tutar yuvarlak)"},
    {"t": "2024-07-01", "d": 0.02, "o": 1.53, "y": 1, "q": 1, "k": "temettufonlari.com (tutar yuvarlak)"},
    {"t": "2025-01-07", "d": 0.01, "o": 0.68, "y": 1, "q": 2, "k": "KAP bildirimi 1373711 (0,01 TL)"},
    {"t": "2025-08-20", "d": 0.0107, "o": 0.64, "q": 1, "k": "temettufonlari.com"},
    {"t": "2026-01-05", "d": 0.11, "o": 5.65, "y": 1, "q": 2, "k": "Fon duyurusu (0,11 TL, %5,65)"},
    {"t": "2026-07-02", "d": 0.07, "o": 3.17, "y": 1, "q": 2, "k": "KAP bildirimi 1622913 (0,07 TL); oran temettufonlari.com"}]
TOHUM["KPD"].append({"t": "2026-11-02", "d": 0.150406427986, "q": 3, "k": "KAP genel açıklama (Ekim dönemi)"})
AY = {"ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6, "temmuz": 7, "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12}
AYRE = "Ocak|Şubat|Mart|Nisan|Mayıs|Haziran|Temmuz|Ağustos|Eylül|Ekim|Kasım|Aralık"
KONTROL = {"zaman": (datetime.datetime.utcnow() + timedelta(hours=3)).strftime("%Y-%m-%d %H:%M"), "kaynaklar": {}}

def oku(ad, v):
    try:
        return json.load(open(ad, encoding="utf-8"))
    except Exception:
        return v

def sayi(s):
    s = s.strip()
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    else:
        s = s.replace(",", ".")
    return float(s)

def tarih_tr(s):
    m = re.search(r"(\d{1,2})\s+(" + AYRE + r")\s+(20\d\d)", s, re.I)
    if not m:
        return None
    try:
        return date(int(m.group(3)), AY[m.group(2).lower()], int(m.group(1))).isoformat()
    except Exception:
        return None

def get(url, tm=40):
    import urllib.request
    rq = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36", "Accept-Language": "tr-TR,tr;q=0.9"})
    with urllib.request.urlopen(rq, timeout=tm) as r:
        return r.read().decode("utf-8", "replace")

def metin(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))

# ------------------------------------------------------------ kaynak 1a: Kuveyt Turk Portfoy (KPA / KPD) - tum kar payi duyurulari
KT_LISTE = "https://www.kuveytturkportfoy.com.tr/kurumsal/duyurular/fonlar/"
KT_SABIT = ["https://www.kuveytturkportfoy.com.tr/kurumsal/duyurular/fonlar/kpd-ve-kpa-fonlari-kar-payi-odemeleri/",
            "https://www.kuveytturkportfoy.com.tr/kurumsal/duyurular/fonlar/kpd-fonu-kar-payi-odemesi/",
            "https://www.kuveytturkportfoy.com.tr/kurumsal/duyurular/fonlar/01-agustos-31-agustos-2026-kpd-fonu-kar-payi-odemesi/"]
def kuveyt():
    out = {"KPA": [], "KPD": []}
    urls = list(KT_SABIT)
    try:
        for s in range(1, 4):
            h = get(KT_LISTE + ("" if s == 1 else "?page=%d" % s))
            for u in re.findall(r'href="([^"]*duyurular/fonlar/[^"]*kar-payi[^"]*)"', h, re.I):
                u = u if u.startswith("http") else "https://www.kuveytturkportfoy.com.tr" + u
                if u not in urls:
                    urls.append(u)
    except Exception as e:
        KONTROL["kaynaklar"]["kuveyt_liste"] = repr(e)[:120]
    n, hata = 0, 0
    for u in urls[:40]:
        try:
            t = metin(get(u))
        except Exception:
            hata += 1; continue
        for m in re.finditer(r"\((KPA|KPD)\)[,\s]*1 pay başına yaklaşık\s*([0-9]+(?:[.,][0-9]+)?)\s*TL(.{0,260}?)(\d{1,2}\s+(?:" + AYRE + r")\s+20\d\d)", t, re.I):
            tr = tarih_tr(m.group(4))
            ham = m.group(2)
            d = sayi(ham)
            if tr and d > 0:
                kesir = len(re.split(r"[.,]", ham)[-1]) if re.search(r"[.,]", ham) else 0
                r = {"t": tr, "d": d, "k": "Kuveyt Türk Portföy duyurusu", "q": 3 if kesir >= 5 else 2}
                if kesir < 5:
                    r["y"] = 1
                out[m.group(1).upper()].append(r); n += 1
    KONTROL["kaynaklar"]["kuveyt"] = {"durum": "ok" if n else "kayit bulunamadi", "bulunan": n, "sayfa": len(urls), "hata": hata}
    return out

# ------------------------------------------------------------ kaynak 1b: Ata Portfoy (AYA) fon sayfasi
def ata():
    out = []
    for u in ("https://ataportfoy.com.tr/FundDetails?fundCode=AYA",):
        try:
            t = metin(get(u))
            for m in re.finditer(r"(\d{1,2}\s+(?:" + AYRE + r")\s+20\d\d)[’'`a-zçğıöşü ]{0,25}pay başına net\s*([0-9]+[.,][0-9]+)\s*TL(.{0,160})", t, re.I):
                tr = tarih_tr(m.group(1))
                if not tr:
                    continue
                r = {"t": tr, "d": sayi(m.group(2)), "k": "Ata Portföy fon sayfası (net)", "q": 3}
                mo = re.search(r"verimi\s*%\s*([0-9]+[.,][0-9]+)", m.group(3))
                if mo:
                    r["o"] = sayi(mo.group(1))
                out.append(r)
            KONTROL["kaynaklar"]["ata"] = {"durum": "ok" if out else "kayit bulunamadi", "bulunan": len(out)}
        except Exception as e:
            KONTROL["kaynaklar"]["ata"] = {"durum": "HATA", "hata": repr(e)[:160]}
    # Not: sayfada her verim cumlesi bir SONRAKI odemeye ait olabiliyor; bu yuzden buradan alinan oran kullanilmaz,
    # oran her zaman fiyat ile yeniden hesaplanir (o_hesap). Tohumdaki resmi oranlar korunur.
    for r in out:
        r.pop("o", None)
    return {"AYA": out}

# ------------------------------------------------------------ kaynak 2: KAP (kupon / kar payi odemesi bildirimleri)
_SLUG = None
def kap_kimlik(k, P, IDS):
    """KAP fon kimligi (objId): kayitli dosya -> KAP'in kendi fon listesi sayfasi -> saglayicinin aramasi."""
    if IDS.get(k):
        return IDS[k], "kayit"
    global _SLUG
    if _SLUG is None:
        _SLUG = {}
        for kat in ("YF", "BYF", "YYF"):
            try:
                t = get("https://www.kap.org.tr/tr/YatirimFonlari/%s" % kat, 60)
                for tam, kod in re.findall(r"fon-bilgileri/(?:ozet|genel)/(([a-z0-9]{2,4})-[a-z0-9-]+)", t):
                    _SLUG.setdefault(kod.upper(), tam)
            except Exception:
                pass
    yol = _SLUG.get(k)
    if yol:
        for tur_ in ("genel", "ozet"):
            try:
                m = re.search(r'objId[\\"\':]+([A-Fa-f0-9]{32})', get("https://www.kap.org.tr/tr/fon-bilgileri/%s/%s" % (tur_, yol)))
                if m:
                    return m.group(1), "kap-liste"
            except Exception:
                pass
    try:
        x = P.get_fund_id(k)
        if x:
            return x, "saglayici"
    except Exception:
        pass
    return None, None

def kap_post(url, veri, tm=40):
    import urllib.request
    rq = urllib.request.Request(url, data=json.dumps(veri).encode(), method="POST", headers={
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
        "Accept-Language": "tr-TR,tr;q=0.9", "Content-Type": "application/json",
        "Accept": "application/json", "Referer": "https://www.kap.org.tr/tr/bildirim-sorgu"})
    with urllib.request.urlopen(rq, timeout=tm) as r:
        return json.loads(r.read().decode("utf-8", "replace"))

def _alan(x, *adlar):
    for a in adlar:
        if isinstance(x, dict) and x.get(a) not in (None, ""):
            return x.get(a)
    if isinstance(x, dict) and isinstance(x.get("basic"), dict):
        return _alan(x["basic"], *adlar)
    return None

def kap_dogrudan(k, fid, o):
    """KAP'in kendi bildirim-sorgu API'si: tum konular (kupon/kar payi dahil). Yil yil sorar."""
    bugun = date.today(); ds = []
    for y in (bugun.year - 1, bugun.year):
        bas = "%d-01-01" % y
        son = ("%d-12-31" % y) if y < bugun.year else bugun.isoformat()
        govde = {"fromDate": bas, "toDate": son, "fundTypeList": ["YF", "BYF", "EYF", "OKS", "GMF", "GSYF", "VFF"],
                 "fundOidList": [fid], "subjectList": [], "discClass": "", "mkkMemberOidList": []}
        try:
            r = kap_post("https://www.kap.org.tr/tr/api/disclosure/funds/byCriteria", govde)
        except Exception as e:
            o.setdefault("dogrudan_hata", repr(e)[:150]); continue
        lst = r if isinstance(r, list) else (r.get("data") or r.get("content") or []) if isinstance(r, dict) else []
        if lst and "ornek_alanlar" not in o:
            o["ornek_alanlar"] = sorted(list(lst[0].keys()))[:25] if isinstance(lst[0], dict) else str(type(lst[0]))
        for x in lst:
            tx = json.dumps(x, ensure_ascii=False)
            if fid not in tx and ('"%s"' % k) not in tx and (k + ",") not in tx:
                continue                      # filtre kabul edilmediyse baska fonlari ele
            ds.append({"disclosure_index": _alan(x, "disclosureIndex", "index"),
                       "publish_date": _alan(x, "publishDate", "date"),
                       "baslik": " ".join(str(_alan(x, a) or "") for a in ("subject", "title", "summary"))})
    gor = set(); tek = []
    for x in ds:
        if x["disclosure_index"] in gor: continue
        gor.add(x["disclosure_index"]); tek.append(x)
    o["dogrudan_sayi"] = len(tek)
    return tek

def tarih_iso(s):
    s = str(s or "")
    m = re.match(r"(20\d\d)-(\d\d)-(\d\d)", s)
    if m: return m.group(0)
    m = re.match(r"(\d\d)[./](\d\d)[./](20\d\d)", s)
    if m: return "%s-%s-%s" % (m.group(3), m.group(2), m.group(1))
    return ""

def kap():
    out = {}
    try:
        from kap_yukle import kap_saglayici, DURUM as KAP_DURUM
        P = kap_saglayici()
        KONTROL["kaynaklar"]["kap_saglayici"] = KAP_DURUM
    except Exception as e:
        KONTROL["kaynaklar"]["kap"] = {"durum": "HATA", "hata": "saglayici: " + repr(e)[:150]}
        return out
    IDS = oku("kap-fon-id.json", {})
    for k in FONLAR:
        o = {"durum": None}
        try:
            fid, o["id_kaynak"] = kap_kimlik(k, P, IDS)
            if not fid:
                o["durum"] = "KAP fon kimligi yok"; KONTROL["kaynaklar"]["kap_" + k] = o; continue
            try:
                P._fund_id_cache[k] = fid          # saglayici kimligi kendi aramadan degil buradan alsin
            except Exception:
                pass
            ds = kap_dogrudan(k, fid, o)
            if not ds:                     # yedek: saglayici (en fazla 365 gun destekliyor)
                for gun in (365, 200):
                    try:
                        ds = P.get_disclosures(k, days=gun) or []
                    except Exception as e:
                        o.setdefault("saglayici_hata", repr(e)[:150]); ds = []
                    if ds: break
            o["bildirim_sayisi"] = len(ds)
            ds = sorted(ds, key=lambda x: tarih_iso(x.get("publish_date")), reverse=True)   # en yeni once
            KAL = r"kupon|kar payı|kâr payı|kar payi|temettü"
            kup = [x for x in ds if re.search(KAL, str(x.get("baslik", "")), re.I)]
            if not kup:                    # konu/ozet bos ya da genelse: hepsine bak (en yeni 40)
                kup = [x for x in ds if re.search(KAL, " ".join(str(v) for v in x.values()), re.I)]
            o["kupon_bildirimi"] = len(kup)
            res = []
            for x in kup[:40]:
                idx = x.get("disclosure_index")
                try:
                    tx = metin(get("https://www.kap.org.tr/tr/Bildirim/%s" % idx))
                    m = re.search(r"pay başına[^0-9]{0,40}([0-9]+[.,][0-9]+)\s*(?:TL|TRY)?", tx, re.I)
                    tr = tarih_iso(x.get("publish_date")) or tarih_tr(tx)
                    if m and tr and re.match(r"20\d\d-\d\d-\d\d", tr):
                        ham = m.group(1)
                        kesir = len(re.split(r"[.,]", ham)[-1])
                        r = {"t": tr, "d": sayi(ham), "k": "KAP bildirimi %s" % idx, "q": 3 if kesir >= 5 else 2}
                        if kesir < 5:
                            r["y"] = 1
                        res.append(r)
                except Exception:
                    pass
            if res:
                out[k] = res
            o["durum"] = "ok" if res else "kupon tutari okunamadi"
        except Exception as e:
            o["durum"] = "HATA: " + repr(e)[:150]
        KONTROL["kaynaklar"]["kap_" + k] = o
    return out

# ------------------------------------------------------------ kaynak 4 (yedek): temettufonlari.com takvimi
def yedek():
    out = {}
    try:
        t = metin(get("https://temettufonlari.com/temettu-takvimi"))
        n = 0
        for m in re.finditer(r"\b(KPA|KPD|GSP|KPH|AYA)\b.{0,260}?(\d{1,2}\s+(?:" + AYRE + r")\s+20\d\d)\s*₺\s*([0-9]+(?:[.,][0-9]+)?)\s*%\s*([0-9]+(?:[.,][0-9]+)?)", t):
            tr = tarih_tr(m.group(2))
            if not tr:
                continue
            out.setdefault(m.group(1), []).append({"t": tr, "d": sayi(m.group(3)), "o": sayi(m.group(4)), "y": 1, "q": 1, "k": "temettufonlari.com (yuvarlak)"})
            n += 1
        KONTROL["kaynaklar"]["yedek"] = {"durum": "ok" if n else "kayit bulunamadi", "bulunan": n}
    except Exception as e:
        KONTROL["kaynaklar"]["yedek"] = {"durum": "HATA", "hata": repr(e)[:160]}
    return out

# ------------------------------------------------------------ fiyat gecmisi (TEFAS)
def yahoo_fiyat(sembol):
    u = "https://query1.finance.yahoo.com/v8/finance/chart/%s?range=2y&interval=1d" % sembol
    r = json.loads(get(u))["chart"]["result"][0]
    gmt = int(r.get("meta", {}).get("gmtoffset") or 10800)
    s = {}
    for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]):
        if c:
            s[datetime.datetime.utcfromtimestamp(t + gmt).strftime("%Y-%m-%d")] = float(c)
    return s

def fiyatlar(k):
    import borsapy as bp
    son_hata = None
    if FONLAR[k].get("yahoo"):
        try:
            s = yahoo_fiyat(FONLAR[k]["yahoo"])
            if len(s) > 20:
                KONTROL["kaynaklar"]["fiyat_" + k] = {"donem": "yahoo", "gun": len(s), "ilk": min(s), "son": max(s)}
                return s
        except Exception as e:
            son_hata = repr(e)[:120]
        KONTROL["kaynaklar"]["fiyat_" + k] = {"durum": "HATA", "hata": son_hata}
        return {}
    for per in ("max", "5y", "3y", "1y"):
        try:
            df = bp.Fund(k).history(period=per)
            col = next(c for c in df.columns if str(c).lower() in ("price", "fiyat", "close"))
            s = {}
            for idx, v in df[col].items():
                try:
                    v = float(v)
                except Exception:
                    continue
                if v > 0:
                    s[str(idx)[:10]] = v
            if len(s) > 20:
                KONTROL["kaynaklar"]["fiyat_" + k] = {"donem": per, "gun": len(s), "ilk": min(s), "son": max(s)}
                return s
        except Exception as e:
            son_hata = repr(e)[:120]
    # borsapy veremezse: TEFAS yeni API (tum fonlar tek seferde), olmazsa tefas-crawler. Kayitli seri varsa onunla
    # ortak gunlerde birebir tutmasi sart (yanlis kaynak kabul edilmez).
    try:
        import tefas_yeni
        sl, kk = tefas_yeni.seri_herhangi(k)
        s = {str(t): float(p) for t, p in sl if p and p > 0}
        if len(s) > 20:
            es = {d: v for d, v in (oku("nakit-fon-seri.json", {}).get("seri", {}).get(k) or [])}
            ortak = [d for d in s if d in es and es[d]]
            tutan = sum(1 for d in ortak if abs(s[d] / es[d] - 1) <= 0.005)
            if len(ortak) < 5 or tutan >= 0.95 * len(ortak):
                KONTROL["kaynaklar"]["fiyat_" + k] = {"donem": kk, "gun": len(s), "ilk": min(s), "son": max(s),
                                                     "onay": ("%d/%d ortak gun tutuyor" % (tutan, len(ortak))) if ortak else "kayitli seri yok (TEFAS resmi fiyat)"}
                return s
            son_hata = "yedek kaynak kayitli fiyatlarla tutmadi (%d/%d)" % (tutan, len(ortak))
        else:
            son_hata = (son_hata or "") + " | yedek: veri yok"
    except Exception as e:
        son_hata = (son_hata or "") + " | yedek: " + repr(e)[:100]
    KONTROL["kaynaklar"]["fiyat_" + k] = {"durum": "HATA", "hata": son_hata}
    return {}

def bolunme_duzelt(s):
    # TEFAS'ta pay bolunmesi gibi tek gunluk >%40 sicramalari duzelt (hisse fonunda kar payi bunu yapamaz)
    ks = sorted(s)
    if len(ks) < 2:
        return s
    out = {ks[-1]: s[ks[-1]]}
    f = 1.0
    for i in range(len(ks) - 1, 0, -1):
        a, b = s[ks[i - 1]], s[ks[i]]
        r = b / a
        if r > 1.4 or r < 0.6:
            f *= r
        out[ks[i - 1]] = a * f
    return out

def seri_kucult(s):
    # son 2 yil gunluk, oncesi haftalik (her 5 is gunu)
    ks = sorted(s)
    sinir = (BUGUN - timedelta(days=730)).isoformat()
    out, say = [], 0
    for d in ks:
        if d >= sinir or say % 5 == 0 or d == ks[0]:
            out.append([d, round(s[d], 6)])
        say += 1
    return out

def onceki_fiyat(s, t):
    ks = [d for d in s if d < t]
    return (max(ks), s[max(ks)]) if ks else (None, None)

# ------------------------------------------------------------ odeme takvimi
def ilk_is_gunu(y, m):
    d = date(y, m, 1)
    while d.weekday() >= 5 or (d.month == 1 and d.day == 1) or (d.month == 5 and d.day == 1):
        d += timedelta(days=1)
    return d

def takvim(kural, bas, son):
    aylar = {"aylik": range(1, 13), "ceyrek": (1, 4, 7, 10), "yariyil": (1, 7)}[kural]
    out = []
    for y in range(bas.year, son.year + 1):
        for m in aylar:
            d = ilk_is_gunu(y, m)
            if bas <= d <= son:
                out.append(d)
    return out

def siradaki(kural):
    for d in takvim(kural, BUGUN, BUGUN + timedelta(days=400)):
        return {"t": d.isoformat(), "not": "program gereği; tutar açıklanmadı"}
    return None

def oran(r):
    if r.get("no"):
        return None
    return r.get("o") if r.get("o") is not None else r.get("o_hesap")

def son12(kural, lst, cikis):
    # son 1 yilin odemeleri: takvimdeki son N odeme gunu (bugunun odemesi henuz aciklanmadiysa onceki N gun)
    N = ADET[kural]
    ay = {r["t"][:7]: r for r in lst}
    gunler = takvim(kural, BUGUN - timedelta(days=800), BUGUN)
    if gunler and gunler[-1] >= BUGUN - timedelta(days=3) and gunler[-1].isoformat()[:7] not in ay:
        gunler = gunler[:-1]          # bugunku/yeni odeme henuz duyurulmadi
    gunler = gunler[-N:]
    if cikis:
        gunler = [g for g in gunler if g.isoformat() > cikis]
    top, bul, yak, eks = 0.0, 0, False, []
    for g in gunler:
        r = ay.get(g.isoformat()[:7])
        o = oran(r) if r else None
        if o is None:
            eks.append(g.isoformat()); continue
        top += o; bul += 1
        if r.get("y"):
            yak = True
    return {"toplam": round(top, 3), "bulunan": bul, "beklenen": len(gunler), "yaklasik": yak, "eksik": eks,
            "bas": gunler[0].isoformat() if gunler else None, "son": gunler[-1].isoformat() if gunler else None}

def ana():
    ESKI = oku("nakit-fon.json", {}).get("fonlar", {})
    ES = oku("nakit-fon-seri.json", {}).get("seri", {})
    kv, at, kp, yd = kuveyt(), ata(), kap(), yedek()
    sonuc, seri = {}, {}
    for k, f in FONLAR.items():
        kay = {}
        for kaynak in (ESKI.get(k, {}).get("odemeler", []), TOHUM.get(k, []), yd.get(k, []), kp.get(k, []), kv.get(k, []), at.get(k, [])):
            for r in kaynak:
                if not (r.get("d") and r.get("t")):
                    continue
                r = {a: b for a, b in r.items() if b is not None and a not in ("f", "o_hesap")}
                r.setdefault("q", 2)
                ay = r["t"][:7]
                e = kay.get(ay)
                if e is None or r["q"] >= e["q"]:
                    if e is not None and r["q"] == e["q"] and e.get("o") is not None and r.get("o") is None:
                        r["o"] = e["o"]       # ayni guvenilirlikte resmi oran kaybolmasin
                    if e is not None and e.get("no"):
                        r["no"] = 1
                    kay[ay] = r
        try:
            fy = bolunme_duzelt(fiyatlar(k))
        except Exception as e:
            KONTROL["kaynaklar"]["fiyat_" + k] = {"durum": "HATA", "hata": repr(e)[:120]}
            fy = {}
        fy_eski = False
        if not fy and ES.get(k):          # TEFAS cevap vermediyse son kaydedilen fiyat serisiyle devam et
            fy = {d: v for d, v in ES[k]}; fy_eski = True
            KONTROL["kaynaklar"]["fiyat_" + k] = {"durum": "TEFAS yok, kayitli seri kullanildi", "son": max(fy)}
        eski_o = {r.get("t"): r for r in ESKI.get(k, {}).get("odemeler", [])}
        lst = []
        for ay in sorted(kay, reverse=True):
            r = dict(kay[ay])
            if fy and not r.get("no") and not (fy_eski and eski_o.get(r["t"], {}).get("o_hesap") is not None):
                ft, fp = onceki_fiyat(fy, r["t"])
                if fp and ft >= (date.fromisoformat(r["t"]) - timedelta(days=10)).isoformat():
                    r["f"] = round(fp, 6); r["o_hesap"] = round(r["d"] / fp * 100, 3)
            if r.get("o_hesap") is None and not r.get("no") and eski_o.get(r["t"], {}).get("o_hesap") is not None:
                r["f"] = eski_o[r["t"]].get("f"); r["o_hesap"] = eski_o[r["t"]]["o_hesap"]    # fiyat bulunamazsa eski hesap silinmesin
            lst.append(r)
        cik = f["cikis"]
        veri_bas = min(fy) if fy else None
        s12 = son12(f["kural"], lst, cik)
        son_o = next((oran(r) for r in lst if oran(r) is not None), None)
        sonuc[k] = {"ad": f["ad"], "sik": f["sik"], "kural": f["kural"], "adet": ADET[f["kural"]],
                    "cikis": cik, "veri_bas": veri_bas, "valor": VALOR[k], "odemeler": lst,
                    "son12": s12, "yillik_tahmin": (round(son_o * ADET[f["kural"]], 3) if son_o is not None and not f.get("degisken") else None),
                    "degisken": bool(f.get("degisken")),
                    "siradaki": siradaki(f["kural"]),
                    "fiyat": (round(fy[max(fy)], 6) if fy else ESKI.get(k, {}).get("fiyat")),
                    "fiyat_t": (max(fy) if fy else ESKI.get(k, {}).get("fiyat_t"))}
        if fy and not fy_eski:
            seri[k] = seri_kucult(fy)
    json.dump({"guncel": KONTROL["zaman"], "fonlar": sonuc}, open("nakit-fon.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    if seri:
        es = ES
        for k in FONLAR:
            if k not in seri and k in es:
                seri[k] = es[k]          # bu calismada fiyat gelmediyse eski seri kalir
        json.dump({"guncel": KONTROL["zaman"], "seri": seri}, open("nakit-fon-seri.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(KONTROL, open("nakit-fon-kontrol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print({k: (len(v["odemeler"]), v["son12"]["bulunan"], v["son12"]["beklenen"]) for k, v in sonuc.items()})

if __name__ == "__main__":
    ana()
