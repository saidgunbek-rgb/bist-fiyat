# Nakit kar payi (kupon) odeyen fonlar: KPA, KPD, GSP, KPH, AYA. Yapay zeka KULLANILMAZ.
# Kaynaklar (sirayla): 1) Kuveyt Turk Portfoy duyuru sayfasi (KPA/KPD), 2) KAP fon bildirimleri ("kupon/kar payi odemesi"),
# 3) dogrulanmis tohum kayitlar. Oran = pay basina tutar / odemeden onceki son fon fiyati (TEFAS). Dogrulanamayan yazilmaz ("—").
# Her kayit kaynagiyla tutulur; onceki sonuclar silinmez (gecmis zamanla birikir).
import json, re, time, datetime, html
from datetime import date, timedelta

BUGUN = (datetime.datetime.utcnow() + timedelta(hours=3)).date()
FONLAR = {
    "KPA": {"ad": "Kuveyt Türk Portföy Kâr Payı Ödeyen Katılım Hisse", "sik": "3 ayda bir", "kural": "ceyrek"},
    "KPD": {"ad": "Kuveyt Türk Portföy Kâr Payı Ödeyen Katılım Serbest (Döviz)", "sik": "Aylık", "kural": "aylik"},
    "GSP": {"ad": "Azimut Portföy Kâr Payı Ödeyen Hisse", "sik": "6 ayda bir", "kural": "yariyil"},
    "KPH": {"ad": "İş Portföy Kâr Payı Ödeyen Hisse (TL)", "sik": "6 ayda bir", "kural": "yariyil"},
    "AYA": {"ad": "Ata Portföy Kâr Payı Ödeyen Hisse (TL)", "sik": "3 ayda bir", "kural": "ceyrek"},
}
# dogrulanmis tohum (fon sirketi / KAP belgesinden okunan)
TOHUM = {
    # her kayit fon sirketi / KAP / fon sirketi X duyurusundan okunmustur; "y":1 = duyuruda yuvarlak ("yaklasik") yazilmis
    "KPA": [{"t": "2025-04-02", "d": 0.01, "y": 1, "k": "Kuveyt Türk Portföy duyurusu"},
            {"t": "2026-04-01", "d": 0.0026, "y": 1, "k": "Kuveyt Türk Portföy duyurusu"},
            {"t": "2026-10-01", "d": 0.003477099355, "k": "Kuveyt Türk Portföy / KAP duyurusu"}],
    "KPD": [{"t": "2026-04-01", "d": 0.133828750180, "k": "KAP genel açıklama"},
            {"t": "2026-06-01", "d": 0.139281424056, "k": "Kuveyt Türk Portföy duyurusu"},
            {"t": "2026-07-01", "d": 0.142871309614, "k": "Kuveyt Türk Portföy duyurusu"},
            {"t": "2026-08-03", "d": 0.144489235170, "k": "KAP genel açıklama"},
            {"t": "2026-09-01", "d": 0.1474188170477262, "k": "KAP bildirimi 1656818"},
            {"t": "2026-10-01", "d": 0.146559629712, "k": "Kuveyt Türk Portföy / KAP duyurusu"}],
    "GSP": [{"t": "2022-07-01", "d": 0.006003689623, "k": "KAP bildirimi 1040657"},
            {"t": "2025-01-02", "d": 0.002380895322, "o": 0.64, "k": "KAP bildirimi 1371279"},
            {"t": "2026-07-01", "d": 0.005737164932, "o": 1.03, "k": "KAP kupon ödemesi bildirimi"}],
    "KPH": [{"t": "2025-01-02", "d": 0.00576, "o": 0.56, "k": "İş Portföy duyurusu (net)"},
            {"t": "2025-07-01", "d": 0.041096, "o": 4.20, "k": "İş Portföy duyurusu (net)"},
            {"t": "2026-01-02", "d": 0.014773, "o": 1.32, "k": "İş Portföy duyurusu (net)"},
            {"t": "2026-07-01", "d": 0.03542161, "o": 2.65, "k": "İş Portföy duyurusu (net)"}],
    "AYA": [{"t": "2024-01-02", "d": 0.120840, "o": 1.15509, "k": "Ata Portföy duyurusu (net)"},
            {"t": "2024-04-01", "d": 0.1445, "o": 1.0870728, "k": "Ata Portföy duyurusu (net)"},
            {"t": "2024-07-01", "d": 0.499079, "o": 3.317027, "k": "Ata Portföy duyurusu (net)"},
            {"t": "2024-10-01", "d": 0.269308, "o": 1.94073, "k": "Ata Portföy duyurusu (net)"},
            {"t": "2025-01-02", "d": 0.141118, "o": 0.9862595, "k": "Ata Portföy duyurusu (net)"},
            {"t": "2025-07-01", "d": 0.721164, "o": 5.0277444, "k": "Ata Portföy duyurusu (net)"},
            {"t": "2025-10-01", "d": 0.118344, "k": "Ata Portföy duyurusu (net)"},
            {"t": "2026-01-02", "d": 0.095939, "o": 0.5936351, "k": "Ata Portföy duyurusu (net)"},
            {"t": "2026-10-01", "d": 0.1310099, "k": "Ata Portföy fon sayfası (net)"}],
}
AY = {"ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6, "temmuz": 7, "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12}
KONTROL = {"zaman": (datetime.datetime.utcnow() + timedelta(hours=3)).strftime("%Y-%m-%d %H:%M"), "kaynaklar": {}}

def oku(ad, v):
    try:
        return json.load(open(ad, encoding="utf-8"))
    except Exception:
        return v

def tarih_tr(s):
    m = re.search(r"(\d{1,2})\s+(Ocak|Şubat|Mart|Nisan|Mayıs|Haziran|Temmuz|Ağustos|Eylül|Ekim|Kasım|Aralık)\s+(20\d\d)", s, re.I)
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

# ------------------------------------------------------------ kaynak 1: Kuveyt Turk Portfoy (KPA / KPD)
KT_URLS = ["https://www.kuveytturkportfoy.com.tr/kurumsal/duyurular/fonlar/kpd-ve-kpa-fonlari-kar-payi-odemeleri/"]
def kuveyt():
    out = {"KPA": [], "KPD": []}
    for u in KT_URLS:
        try:
            h = get(u)
            t = html.unescape(re.sub(r"<[^>]+>", " ", h))
            t = re.sub(r"\s+", " ", t)
            n = 0
            for m in re.finditer(r"\((KPA|KPD)\)[,\s]*1 pay başına yaklaşık\s*([0-9]+(?:[.,][0-9]+)?)\s*TL(.{0,260}?)(\d{1,2}\s+(?:Ocak|Şubat|Mart|Nisan|Mayıs|Haziran|Temmuz|Ağustos|Eylül|Ekim|Kasım|Aralık)\s+20\d\d)", t, re.I):
                tr = tarih_tr(m.group(4))
                d = float(m.group(2).replace(",", "."))
                if tr and d > 0:
                    out[m.group(1).upper()].append({"t": tr, "d": d, "k": "Kuveyt Türk Portföy duyurusu"}); n += 1
            KONTROL["kaynaklar"]["kuveyt"] = {"durum": "ok" if n else "kayit bulunamadi", "bulunan": n, "boyut": len(h)}
        except Exception as e:
            KONTROL["kaynaklar"]["kuveyt"] = {"durum": "HATA", "hata": repr(e)[:160]}
    return out

# ------------------------------------------------------------ kaynak 2: KAP (kupon / kar payi odemesi bildirimleri)
def kap():
    out = {}
    try:
        from borsapy._providers.kap_holdings import get_kap_holdings_provider
        P = get_kap_holdings_provider()
        C = P._client
    except Exception as e:
        KONTROL["kaynaklar"]["kap"] = {"durum": "HATA", "hata": "saglayici: " + repr(e)[:150]}
        return out
    IDS = oku("kap-fon-id.json", {})
    ornek = []
    for k in FONLAR:
        o = {"durum": None}
        try:
            fid = IDS.get(k) or P.get_fund_id(k)
            if not fid:
                o["durum"] = "KAP fon kimligi yok"; KONTROL["kaynaklar"]["kap_" + k] = o; continue
            ds = P.get_disclosures(k, days=1100) or []
            o["bildirim_sayisi"] = len(ds)
            if ds and not ornek:
                ornek = [{a: str(b)[:80] for a, b in x.items()} for x in ds[:3]]
            kup = [x for x in ds if re.search(r"kupon|kar payı|kâr payı|temettü", " ".join(str(v) for v in x.values()), re.I)]
            o["kupon_bildirimi"] = len(kup)
            res = []
            for x in kup[:30]:
                idx = x.get("disclosure_index")
                try:
                    tx = get("https://www.kap.org.tr/tr/Bildirim/%s" % idx)
                    tx = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", tx)))
                    m = re.search(r"pay başına[^0-9]{0,40}([0-9]+[.,][0-9]+)\s*(?:TL|TRY)?", tx, re.I)
                    tr = tarih_tr(tx) or (str(x.get("publish_date") or "")[:10] or None)
                    if m and tr:
                        res.append({"t": tr, "d": float(m.group(1).replace(",", ".")), "k": "KAP bildirimi %s" % idx})
                except Exception:
                    pass
            if res:
                out[k] = res
            o["durum"] = "ok" if res else "kupon tutari okunamadi"
        except Exception as e:
            o["durum"] = "HATA: " + repr(e)[:150]
        KONTROL["kaynaklar"]["kap_" + k] = o
    if ornek:
        KONTROL["kaynaklar"]["kap_ornek_bildirim"] = ornek
    return out

# ------------------------------------------------------------ fiyat (oran icin)
def fiyatlar(k):
    try:
        import borsapy as bp
        df = bp.Fund(k).history(period="5y")
        col = next(c for c in df.columns if str(c).lower() in ("price", "fiyat", "close"))
        s = {}
        for idx, v in df[col].items():
            s[str(idx)[:10]] = float(v)
        return s
    except Exception as e:
        KONTROL["kaynaklar"]["fiyat_" + k] = repr(e)[:120]
        return {}

def onceki_fiyat(s, t):
    ks = [d for d in s if d < t]
    return (max(ks), s[max(ks)]) if ks else (None, None)

# ------------------------------------------------------------ sonraki odeme (fon izahnamesindeki program)
def ilk_is_gunu(y, m):
    d = date(y, m, 1)
    while d.weekday() >= 5 or (d.month == 1 and d.day == 1):
        d += timedelta(days=1)
    return d

def siradaki(kural):
    if not kural:
        return None
    aylar = {"aylik": range(1, 13), "ceyrek": (1, 4, 7, 10), "yariyil": (1, 7)}[kural]
    for y in (BUGUN.year, BUGUN.year + 1):
        for m in aylar:
            d = ilk_is_gunu(y, m)
            if d >= BUGUN:
                return {"t": d.isoformat(), "not": "program gereği; tutar açıklanmadı"}
    return None

def ana():
    ESKI = oku("nakit-fon.json", {}).get("fonlar", {})
    kv, kp = kuveyt(), kap()
    sonuc = {}
    for k, f in FONLAR.items():
        kay = {}
        for kaynak in (ESKI.get(k, {}).get("odemeler", []), TOHUM.get(k, []), kv.get(k, []), kp.get(k, [])):
            for r in kaynak:
                if r.get("d") and r.get("t"):
                    kay[r["t"]] = dict(kay.get(r["t"], {}), **{a: b for a, b in r.items() if b is not None})
        fy = fiyatlar(k) if kay else {}
        lst = []
        for t in sorted(kay, reverse=True):
            r = dict(kay[t])
            if fy:
                ft, fp = onceki_fiyat({d: v for d, v in fy.items() if v > 0}, t)
                if fp and not r.get("y"):
                    r["f"] = round(fp, 6); r["o_hesap"] = round(r["d"] / fp * 100, 3)
            lst.append(r)
        sonuc[k] = {"ad": f["ad"], "sik": f["sik"], "odemeler": lst, "siradaki": siradaki(f["kural"]), "fiyat": (round(fy[max(fy)], 6) if fy and fy[max(fy)] > 0 else None), "fiyat_t": (max(fy) if fy and fy[max(fy)] > 0 else None)}
    json.dump({"guncel": KONTROL["zaman"], "fonlar": sonuc}, open("nakit-fon.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(KONTROL, open("nakit-fon-kontrol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print({k: len(v["odemeler"]) for k, v in sonuc.items()})

if __name__ == "__main__":
    ana()
