# TEFAS'in yeni JSON adresinden fon listesi ve fiyati (Nisan 2026'da eski /api/DB/* adresleri kapandi).
# Kendi kendini iyilestirir: bilinen adreslerin hepsini sirayla dener, cevabi "dogru mu" diye sema ve icerikle onaylar,
# calisan adresi tefas-kaynak.json'a yazar (bir sonraki sefer once onu dener), hicbiri calismazsa nedenini tefas-saglik.json'a yazar.
import json, time, datetime, urllib.request

HOSTLAR = ["https://fonturkey.com.tr", "https://www.tefas.gov.tr"]
YOLLAR = ["/api/funds/fonGnlBlgSiraliGetirDosya", "/api/funds/fonGnlBlgSiraliGetir"]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
SAGLIK = {"zaman": "", "denemeler": [], "calisan": None}

def _oku(ad):
    try:
        return json.load(open(ad, encoding="utf-8"))
    except Exception:
        return {}

def _adaylar():
    """Daha once calisan adres en basa, sonra bilinen tum adresler."""
    s = [(h, y) for h in HOSTLAR for y in YOLLAR]
    son = _oku("tefas-kaynak.json").get("calisan")
    if son and tuple(son) in s:
        s.remove(tuple(son)); s.insert(0, tuple(son))
    return s

def _tarih(t):
    t = str(t or "")
    if len(t) >= 10 and t[4] == "-":
        return t[:10]
    if len(t) == 8 and t.isdigit():
        return t[:4] + "-" + t[4:6] + "-" + t[6:]
    if len(t) >= 10 and t[2] == ".":
        return t[6:10] + "-" + t[3:5] + "-" + t[:2]
    return ""

def _cagir(host, yol, tip, kod, bas, bit):
    govde = json.dumps({"dil": "TR", "fonTipi": tip, "sfonTurKod": None, "fonKod": kod, "fonGrup": None, "fonTurKod": None,
                        "fonUnvanTip": None, "kurucuKod": None, "basTarih": bas.strftime("%Y%m%d"), "bitTarih": bit.strftime("%Y%m%d"),
                        "fonTurAciklama": None}).encode()
    rq = urllib.request.Request(host + yol, data=govde, method="POST", headers={
        "Accept": "application/json, text/javascript, */*; q=0.01", "Content-Type": "application/json",
        "User-Agent": UA, "Referer": "https://fonturkey.com.tr/"})
    r = json.load(urllib.request.urlopen(rq, timeout=60))
    return r.get("resultList") or []

def _gecerli(rows, kod):
    """Cevap gercekten fon fiyat verisi mi? (alan adlari + mantikli fiyat; tek fonda o fon, listede yeterli sayida fon)"""
    ok = [x for x in rows if isinstance(x, dict) and x.get("fonKodu") and float(x.get("fiyat") or 0) > 0]
    if kod:
        return bool([x for x in ok if str(x["fonKodu"]).upper() == kod.upper()])
    return len(ok) >= 100

def sorgula(tip, kod, bas, bit, onay_kod=None):
    """Adresleri sirayla dener; ilk onayli cevabi dondurur. Bos cevap hata degil, birkac kez tekrar denenir."""
    SAGLIK["zaman"] = (datetime.datetime.utcnow() + datetime.timedelta(hours=3)).strftime("%Y-%m-%d %H:%M")
    for host, yol in _adaylar():
        ad = host.split("//")[1] + yol
        for deneme in range(3):
            try:
                rows = _cagir(host, yol, tip, kod, bas, bit)
                if _gecerli(rows, kod or onay_kod):
                    SAGLIK["denemeler"].append("%s: ONAYLI %d satir" % (ad, len(rows)))
                    SAGLIK["calisan"] = [host, yol]
                    json.dump({"calisan": [host, yol], "zaman": SAGLIK["zaman"]}, open("tefas-kaynak.json", "w", encoding="utf-8"))
                    return rows
                SAGLIK["denemeler"].append("%s: bos/gecersiz cevap (%d satir) deneme %d" % (ad, len(rows), deneme + 1))
            except Exception as e:
                SAGLIK["denemeler"].append("%s: HATA %s" % (ad, repr(e)[:140]))
                if "404" in repr(e) or "403" in repr(e):
                    break          # bu adres kapali, sonrakine gec
            time.sleep(5)
    return []

def yaz_saglik():
    try:
        json.dump(SAGLIK, open("tefas-saglik.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except Exception:
        pass

def liste(tip="YAT"):
    """Tum fonlar: [{fund_code, name, price, price_date, fund_type}]; son 7 gun icinde veri olan en yeni gun alinir."""
    bit = datetime.datetime.utcnow() + datetime.timedelta(hours=3)
    for geri in range(0, 8):
        g = bit - datetime.timedelta(days=geri)
        if g.weekday() >= 5:
            continue
        rows = sorgula(tip, "", g, g)
        if rows:
            out = []
            for x in rows:
                if x.get("fonKodu"):
                    out.append({"fund_code": str(x["fonKodu"]).upper().strip(), "name": x.get("fonUnvan") or "",
                                "price": x.get("fiyat"), "price_date": _tarih(x.get("tarih")), "fund_type": tip,
                                "fund_size": x.get("portfoyBuyukluk"), "investor_count": x.get("kisiSayisi")})
            yaz_saglik()
            return out
    yaz_saglik()
    raise RuntimeError("TEFAS yeni API: hicbir adres onayli veri vermedi: " + " | ".join(SAGLIK["denemeler"][-6:]))

def gecmis(kod, gun=400):
    """Tek fonun gunluk fiyatlari {tarih: fiyat}; 30 gunluk parcalar halinde."""
    kod = kod.upper()
    bit = datetime.datetime.utcnow() + datetime.timedelta(hours=3)
    out = {}
    for i in range(0, gun, 30):
        b = bit - datetime.timedelta(days=i)
        a = b - datetime.timedelta(days=29)
        for x in sorgula("YAT", kod, a, b):
            if str(x.get("fonKodu", "")).upper() == kod:
                t, p = _tarih(x.get("tarih")), float(x.get("fiyat") or 0)
                if t and p > 0:
                    out[t] = p
        time.sleep(1)
    yaz_saglik()
    return out
