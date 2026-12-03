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
    """Daha once calisan adres en basa, sonra bilinen ve daha once kesfedilen tum adresler."""
    yollar = YOLLAR + [y for y in _oku("tefas-kaynak.json").get("kesfedilen", []) if y not in YOLLAR]
    s = [(h, y) for h in HOSTLAR for y in yollar]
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

_TIP = ["YAT"]

def _gecerli(rows, kod):
    """Cevap gercekten fon fiyat verisi mi? (alan adlari + mantikli fiyat; tek fonda o fon, listede yeterli sayida fon)"""
    ok = [x for x in rows if isinstance(x, dict) and x.get("fonKodu") and float(x.get("fiyat") or 0) > 0]
    if kod:
        return bool([x for x in ok if str(x["fonKodu"]).upper() == kod.upper()])
    return len(ok) >= (20 if _TIP[0] == "BYF" else 100)   # BYF (borsa yatirim fonu) sayisi az: ~40

def kesfet():
    """TEFAS sitesinin kendi kodunu (JavaScript dosyalari) okuyup /api/funds/... adreslerini bulur.
    TEFAS adres adini degistirirse yeni adi buradan ogrenir; bulunanlar tefas-kaynak.json'a kaydedilir."""
    import re
    bulunan, notlar = [], []
    for host in HOSTLAR:
        for sayfa in ("/", "/tr", "/tr/fon-analiz", "/tr/tarihsel-veriler", "/TarihselVeriler.aspx"):
            try:
                rq = urllib.request.Request(host + sayfa, headers={"User-Agent": UA, "Accept": "text/html"})
                html = urllib.request.urlopen(rq, timeout=30).read().decode("utf-8", "ignore")
            except Exception as e:
                notlar.append("%s%s: %s" % (host.split("//")[1], sayfa, repr(e)[:80])); continue
            js = set(re.findall(r'(?:src|href)="(/_next/static/[^"]+\.js)"', html))
            metinler = [html]
            for j in list(js)[:60]:
                try:
                    metinler.append(urllib.request.urlopen(urllib.request.Request(host + j, headers={"User-Agent": UA}), timeout=30).read().decode("utf-8", "ignore"))
                except Exception:
                    pass
            for m in metinler:
                for y in re.findall(r'/api/funds/[A-Za-z0-9_]+', m):
                    if y not in bulunan:
                        bulunan.append(y)
    # fiyat/genel bilgi veren adresler one alinir
    bulunan.sort(key=lambda y: (0 if ("GnlBlg" in y or "Fiyat" in y) else 1, y))
    SAGLIK["kesif"] = {"bulunan": bulunan[:40], "notlar": notlar[:10]}
    if bulunan:
        kk = _oku("tefas-kaynak.json")
        kk["kesfedilen"] = [y for y in bulunan if y not in YOLLAR][:20]
        json.dump(kk, open("tefas-kaynak.json", "w", encoding="utf-8"))
    return bulunan

_KESIF_YAPILDI = []

_OLU = []          # hicbir adres cevap vermiyorsa (sadece hata), ayni calismada tekrar tekrar beklenmez

def sorgula(tip, kod, bas, bit, onay_kod=None):
    if _OLU:
        return []
    rows = _sorgula(tip, kod, bas, bit, onay_kod)
    if not rows and not _KESIF_YAPILDI:
        _KESIF_YAPILDI.append(1)
        try:
            if kesfet():
                rows = _sorgula(tip, kod, bas, bit, onay_kod)
        except Exception as e:
            SAGLIK["kesif_hata"] = repr(e)[:150]
        if not rows and not _CEVAP:
            _OLU.append(1)
            SAGLIK["durum"] = "TEFAS'a hicbir adresten ulasilamadi; bagimsiz kutuphane ve kayitli veriler kullanilir"
    return rows

_CEVAP = []       # en az bir adres HTTP cevabi verdi mi (bos da olsa)

def _sorgula(tip, kod, bas, bit, onay_kod=None):
    _TIP[0] = tip
    """Adresleri sirayla dener; ilk onayli cevabi dondurur. Bos cevap hata degil, birkac kez tekrar denenir."""
    SAGLIK["zaman"] = (datetime.datetime.utcnow() + datetime.timedelta(hours=3)).strftime("%Y-%m-%d %H:%M")
    for host, yol in _adaylar():
        ad = host.split("//")[1] + yol
        for deneme in range(3):
            try:
                rows = _cagir(host, yol, tip, kod, bas, bit)
                if not _CEVAP:
                    _CEVAP.append(1)
                if _gecerli(rows, kod or onay_kod):
                    SAGLIK["denemeler"].append("%s: ONAYLI %d satir" % (ad, len(rows)))
                    SAGLIK["calisan"] = [host, yol]
                    kk = _oku("tefas-kaynak.json"); kk.update(calisan=[host, yol], zaman=SAGLIK["zaman"])
                    json.dump(kk, open("tefas-kaynak.json", "w", encoding="utf-8"))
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


# ---------------------------------------------------------------------------------------------------------------
# 1) Kutuphane kontrolu: borsapy'nin eski surumu TEFAS'in kapanan adreslerini kullanir. Bu modul ilk yuklendiginde
#    kurulu surumu kontrol eder, eskiyse once PyPI'dan, olmazsa GitHub'dan gunceller. (Bu modul borsapy'den ONCE import edilmeli.)
KUTUPHANE = {}

def _surum(x):
    try:
        return tuple(int(p) for p in str(x).split(".")[:3])
    except Exception:
        return (0,)

def kutuphane_guncelle(en_az="0.9.0"):
    import subprocess, sys
    try:
        from importlib.metadata import version
        v = version("borsapy")
    except Exception:
        v = "yok"
    KUTUPHANE["once"] = v
    if v != "yok" and _surum(v) >= _surum(en_az):
        KUTUPHANE["durum"] = "guncel"
        return
    for kaynak in ("borsapy>=" + en_az, "git+https://github.com/saidsurucu/borsapy"):
        try:
            r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", kaynak], capture_output=True, text=True, timeout=300)
            from importlib.metadata import version
            import importlib
            importlib.invalidate_caches()
            v2 = version("borsapy")
            KUTUPHANE.setdefault("denemeler", []).append("%s -> %s %s" % (kaynak, v2, (r.stderr or "")[-150:]))
            if _surum(v2) >= _surum(en_az):
                KUTUPHANE["durum"] = "guncellendi: " + v2
                return
        except Exception as e:
            KUTUPHANE.setdefault("denemeler", []).append("%s HATA %r" % (kaynak, e))
    KUTUPHANE["durum"] = "guncellenemedi (yedek: TEFAS yeni API kullanilir)"

try:
    kutuphane_guncelle()
except Exception as e:
    KUTUPHANE["durum"] = "kontrol hatasi %r" % e
SAGLIK["kutuphane"] = KUTUPHANE
# borsapy calismiyorsa (eski surum, guncellenemedi) her fonda bosuna denenip zaman kaybedilmez; botlar dogrudan yedege gecer
_D = str(KUTUPHANE.get("durum", ""))
BORSAPY_OK = _D == "guncel" or _D.startswith("guncellendi:")


# ---------------------------------------------------------------------------------------------------------------
# 2) Yedek: tum fonlarin fiyat gecmisi tek seferde (30 gunluk pencerelerle, tum fonlar birlikte). borsapy bir fonun
#    bilgisini/gecmisini veremezse botlar buradan alir. Bir kez cekilir, tum fonlar icin paylasilir.
import threading
_KILIT = threading.Lock()
_TOPLU = {}       # tip -> {"seri": {kod: {tarih: fiyat}}, "son": {kod: satir}}

def toplu(tip="YAT", gun=5 * 366 + 20):
    with _KILIT:
        if tip in _TOPLU:
            return _TOPLU[tip]
        seri, son = {}, {}
        bit = datetime.datetime.utcnow() + datetime.timedelta(hours=3)
        bos = 0
        for i in range(0, gun, 30):
            b = bit - datetime.timedelta(days=i)
            a = b - datetime.timedelta(days=29)
            rows = sorgula(tip, "", a, b)
            if not rows and i == 0 and not seri:
                rows = sorgula(tip, "", a - datetime.timedelta(days=5), b - datetime.timedelta(days=5))
                if not rows:
                    break                 # en yeni pencere de bos: kaynak calismiyor, digerlerini deneme
            if not rows:
                bos += 1
                if bos >= 3 and i > 400:      # fonlarin cogu bu kadar eski degil; 3 bos pencereden sonra dur
                    break
                continue
            for x in rows:
                k = str(x.get("fonKodu") or "").upper().strip()
                t, p = _tarih(x.get("tarih")), float(x.get("fiyat") or 0)
                if k and t and p > 0:
                    seri.setdefault(k, {})[t] = p
                    if k not in son or t > _tarih(son[k].get("tarih")):
                        son[k] = x
            time.sleep(1)
        SAGLIK["toplu_" + tip] = "%d fon, %d pencere" % (len(seri), (gun + 29) // 30)
        yaz_saglik()
        _TOPLU[tip] = {"seri": seri, "son": son}
        return _TOPLU[tip]

def bilgi(kod, tip="YAT"):
    """borsapy Fund.info yerine: ad, fiyat, buyukluk, yatirimci (getiri/valor/risk/ucret yok -> bos kalir)."""
    x = toplu(tip)["son"].get(kod.upper())
    if not x:
        raise RuntimeError("TEFAS yeni API'de %s yok" % kod)
    return {"name": x.get("fonUnvan") or "", "price": x.get("fiyat"), "fund_size": x.get("portfoyBuyukluk"),
            "investor_count": x.get("kisiSayisi"), "_kaynak": "TEFAS yeni API"}

def seri_listesi(kod, tip="YAT"):
    """[(date, fiyat), ...] borsapy Fund.history yerine."""
    s = toplu(tip)["seri"].get(kod.upper()) or {}
    return sorted((datetime.date.fromisoformat(t), p) for t, p in s.items())


# ---------------------------------------------------------------------------------------------------------------
# 3) Onay: yedek kaynaktan gelen fiyatlar, botun daha once kaydettigi (eski kaynaktan alinmis) fiyatlarla karsilastirilir.
#    Ortak gunlerin en az 5'inde fiyatlar %0,5 icinde ayniysa yeni kaynak "dogru" kabul edilir; degilse fon listeye alinmaz.
_ESKI = {}

def eski_tutuyor(kod, seri, dosya):
    if dosya not in _ESKI:
        try:
            _ESKI[dosya] = {k: dict(v) for k, v in (json.load(open(dosya, encoding="utf-8")).get("gun") or {}).items()}
        except Exception:
            _ESKI[dosya] = {}
    eski = _ESKI[dosya].get(kod.upper()) or {}
    ortak = [(str(t), p) for t, p in seri if str(t) in eski and eski[str(t)]]
    if len(ortak) < 5:
        return False
    tutan = sum(1 for t, p in ortak if abs(p / eski[t] - 1) <= 0.005)
    return tutan >= 0.95 * len(ortak)



# ---------------------------------------------------------------------------------------------------------------
# 4) TEFAS'a dogrudan ulasilamazsa: bagimsiz gelistiricilerin TEFAS kutuphaneleri (adres degisince onlar gunceller;
#    her calismada en yeni surumu kurulur) ve botun daha once onayladigi kayitli veriler.
def _kur(paket):
    import subprocess, sys
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", paket], capture_output=True, text=True, timeout=300)
        return True
    except Exception:
        return False

_TC = []
def crawler_seri(kod, yil=5):
    """tefas-crawler (bagimsiz kutuphane) ile fonun fiyat gecmisi: [(date, fiyat)]."""
    if not _TC:
        _kur("tefas-crawler"); _TC.append(1)
    from tefas import Crawler
    bit = datetime.date.today(); bas = bit - datetime.timedelta(days=yil * 365)
    df = Crawler().fetch(start=bas.isoformat(), end=bit.isoformat(), name=kod.upper(), columns=["code", "date", "price"])
    out = []
    for _, r in df.iterrows():
        t, p = r.get("date"), float(r.get("price") or 0)
        t = t if isinstance(t, datetime.date) else datetime.date.fromisoformat(str(t)[:10])
        if p > 0:
            out.append((t, p))
    SAGLIK.setdefault("tefas_crawler", 0); SAGLIK["tefas_crawler"] += 1
    return sorted(out)

def kayitli(dosya):
    """Botun son basarili calismasinin fon kayitlari {kod: kayit}."""
    try:
        d = json.load(open(dosya, encoding="utf-8"))
        return {str(x.get("k")).upper(): x for x in (d.get("fonlar") or []) if x.get("k")}
    except Exception:
        return {}

def kayitli_liste(dosya):
    """Fon listesi hic alinamazsa: daha once listede olan fonlar (fon evreni yavas degisir)."""
    return [{"fund_code": k, "name": x.get("ad") or "", "_kayitli": True} for k, x in kayitli(dosya).items()]

def bilgi_tam(kod, dosya, tip="YAT"):
    """borsapy Fund.info yerine: canli TEFAS (ad, fiyat, buyukluk, yatirimci) + son onayli kayittan
    valor/risk/ucret/kurucu/kategori (bunlar nadiren degisir). Canli veri yoksa tamamen kayittan."""
    k = kayitli(dosya).get(kod.upper()) or {}
    info = {"name": k.get("ad"), "category": k.get("kat"), "fund_size": k.get("buyukluk"), "investor_count": k.get("yatirimci"),
            "buy_valor": k.get("vb"), "sell_valor": k.get("vs"), "risk_value": k.get("risk"), "management_fee": k.get("ucret"),
            "founder": k.get("kurucu"), "_kaynak": "son onayli kayit"}
    try:
        canli = bilgi(kod, tip)
        info.update({a: b for a, b in canli.items() if b not in (None, "")})
        info["_kaynak"] = "TEFAS yeni API + son onayli kayit"
    except Exception:
        pass
    if not info.get("name"):
        raise RuntimeError("%s icin ne canli ne kayitli bilgi var" % kod)
    return info

def seri_herhangi(kod, tip="YAT"):
    """Fiyat gecmisi: once TEFAS yeni API (toplu), olmazsa tefas-crawler."""
    try:
        s = seri_listesi(kod, tip)
        if s:
            return s, "TEFAS yeni API"
    except Exception as e:
        SAGLIK.setdefault("seri_hata", []).append(repr(e)[:100])
    try:
        s = crawler_seri(kod)
        if s:
            return s, "tefas-crawler"
    except Exception as e:
        SAGLIK.setdefault("seri_hata", []).append("crawler " + repr(e)[:100])
    return [], None
