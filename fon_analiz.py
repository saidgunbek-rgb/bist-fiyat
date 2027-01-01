# Fon analiz verisi: hisse ve tematik fonlarin gunluk fiyat gecmisi (yaklasik 3 yil) -> fon-analiz.json
# Analiz sayfasi (analiz.html?k=fon) bu dosyadan Fibonacci bolgelerini, durumu ve kademeli alim tablosunu hesaplar.
# Kaynak: TEFAS (tefas_yeni: adres degisirse kendisi yeni adresi bulur; olmazsa tefas-crawler yedegi).
# Dogrulama: yeni gelen fiyatlar, botlarin daha once kaydettigi fiyatlarla (fon-seri.json / yabanci-seri.json / bu dosya)
# karsilastirilir; tutmuyorsa o fonun eski kaydi korunur, yeni veri yazilmaz. Bos ya da yanlis veri dosyada kalmaz.
import datetime
import json
import os
import re
import sys
import time

import tefas_yeni

GUN = 1000            # kac takvim gunu geriye
SAKLA = 650           # en fazla kac is gunu saklanir
DOSYA = "fon-analiz.json"
TATIL = []
KONTROL = {"zaman": None, "durum": "", "fon_sayisi": 0, "yazilan": 0, "korunan": [], "eksik": [], "dogrulama_yok": [],
           "reddedilen": [], "tefas_saglik": None}


def oku(ad, varsayilan=None):
    try:
        return json.load(open(ad, encoding="utf-8"))
    except Exception:
        return varsayilan


EK_FON = ["GSP", "KPA", "KPD", "AYA", "FBC"]     # nakit kar payi fonlari: gun ici fiyat bekcisi bunlari da izler

# Altin / gumus / kiymetli maden fonlari elle yazilmaz: TEFAS'in o gunku listesindeki RESMI fon adina gore bulunur.
METAL_TUR = ("Altın", "Gümüş", "Değerli metal")
BASLA = time.time()
BUTCE = 14 * 60       # yeni fonlarin gecmisi icin en fazla bu kadar sure; yetmezse kalan kisim sonraki calismada tamamlanir


def metal_turu(ad):
    a = " " + re.sub(r"[^A-ZÇĞİÖŞÜ0-9]+", " ", str(ad or "").replace("i", "İ").upper()) + " "
    a = a.replace(" ALTIN PORTFÖY ", " ")
    if " ÖZEL " in a:
        return None                                   # kisiye ozel fonlar halka acik degil
    altin, gumus = " ALTIN " in a, " GÜMÜŞ " in a
    if " KIYMETLİ MADEN" in a or " DEĞERLİ MADEN" in a or (altin and gumus):
        return "Değerli metal"
    return "Altın" if altin else "Gümüş" if gumus else None


ARA = 20              # TEFAS kisa surede ~10 sorgudan sonra "cok fazla istek" (429) diyor: sorgular arasi bekleme (sn)


def pencere_al(a, b):
    """a..b arasi tum fonlar. Alinamazsa 90 sn bekleyip 10 gunluk parcalarla dener; bir parca bile eksikse None."""
    def sor(x, y):
        return tefas_yeni.sorgula("YAT", "", datetime.datetime.combine(x, datetime.time()),
                                  datetime.datetime.combine(y, datetime.time()))
    rows = sor(a, b)
    if rows:
        return rows
    if time.time() - BASLA > BUTCE - 180:
        return None
    time.sleep(90)
    out, bas = [], a
    while bas <= b:
        bit = min(bas + datetime.timedelta(days=9), b)
        if time.time() - BASLA > BUTCE:
            return None
        r = sor(bas, bit)
        if not r and (bit - bas).days >= 4:
            return None
        out += r or []
        bas = bit + datetime.timedelta(days=1)
        time.sleep(ARA)
    return out or None


def gecmis_tamamla(T, hedef, kapsam, ilk):
    """Yeni fonlarin gecmisi: 30 gunluk pencerede TUM fonlar tek sorguda gelir, hedef fonlar icinden alinir.
    kapsam[kod] = gecmisi eksiksiz cekilmis en eski gun. Sure dolarsa durur; sonraki calisma kaldigi yerden surer."""
    n = 0
    while time.time() - BASLA < BUTCE:
        kalan = [k for k in hedef if kapsam[k] > ilk]
        if not kalan:
            break
        ust = max(kapsam[k] for k in kalan)
        b = _gun(ust) - datetime.timedelta(days=1)
        a = max(b - datetime.timedelta(days=29), _gun(ilk))
        time.sleep(ARA)
        rows = pencere_al(a, b) if a <= b else [{}]
        if not rows:
            KONTROL["gecmis_not"] = "%s..%s araligi alinamadi; sonraki calismada tekrar denenecek" % (a, b)
            break
        ks = set(kalan)
        for x in rows:
            k = str(x.get("fonKodu") or "").upper().strip()
            if k in ks:
                t, p = tefas_yeni._tarih(x.get("tarih")), float(x.get("fiyat") or 0)
                if t and p > 0:
                    T.setdefault(k, {})[t] = p
        for k in kalan:
            if kapsam[k] == ust:
                kapsam[k] = a.isoformat()
        n += 1
        print("gecmis:", a, b, len(kalan), "fon", flush=True)
    KONTROL["gecmis_pencere"] = n
    KONTROL["gecmis_bekleyen"] = [k for k in hedef if kapsam[k] > ilk]


def fon_listesi():
    """{kod: (ad, tur)} hisse (fonlar.json) + tematik (yabanci.json)."""
    out = {}
    f = oku("fonlar.json", {}) or {}
    for x in f.get("fonlar") or []:
        if x.get("k"):
            out[x["k"].upper()] = (x.get("ad") or x["k"], "Hisse")
    y = oku("yabanci.json", {}) or {}
    for x in y.get("fonlar") or []:
        if x.get("k"):
            out[x["k"].upper()] = (x.get("ad") or x["k"], "Tematik")
    # Elde tutulan kâr payı fonları (panelin "Varlıklarım" kartı için); ad nakit-fon.json'dan
    n = (oku("nakit-fon.json", {}) or {})
    nf = n.get("fonlar") if isinstance(n.get("fonlar"), dict) else n
    for k in EK_FON:
        if k not in out:
            ad = ((nf or {}).get(k) or {}).get("ad") if isinstance((nf or {}).get(k), dict) else None
            out[k] = (ad or k, "Kâr payı")
    return out


def eski_fiyatlar(kod, eski_dosya):
    """Botlarin daha once kaydettigi gunluk fiyatlar {tarih: fiyat} (dogrulama icin)."""
    out = {}
    for ad in ("fon-seri.json", "yabanci-seri.json"):
        j = oku(ad, {}) or {}
        for t, p in ((j.get("gun") or {}).get(kod) or []):
            if p:
                out[str(t)] = float(p)
    for t, p in eski_dosya:
        out.setdefault(str(t), float(p))
    return out


def dogrula(yeni, ref):
    """True = tutuyor, False = tutmuyor, None = karsilastirilacak yeterli ortak gun yok."""
    ortak = [(t, p) for t, p in yeni.items() if t in ref and ref[t]]
    if len(ortak) < 5:
        return None
    tutan = sum(1 for t, p in ortak if abs(p / ref[t] - 1) <= 0.005)
    return tutan >= 0.95 * len(ortak)


def temizle(seri):
    """Tarihe gore sirala; bir gunden digerine %25'ten buyuk ve ertesi gun geri donen tek gunluk sicramalari at."""
    t = sorted(seri)
    ps = [seri[x] for x in t]
    atla = set()
    for i in range(1, len(ps) - 1):
        a, b, c = ps[i - 1], ps[i], ps[i + 1]
        if a > 0 and c > 0 and abs(b / a - 1) > 0.25 and abs(b / c - 1) > 0.25 and abs(c / a - 1) < 0.10:
            atla.add(t[i])
    return {x: seri[x] for x in t if x not in atla and seri[x] > 0}


def kopuk(seri):
    """Bir gunde yariya inen ya da ikiye katlanan fiyat (pay bolunmesi ya da kaynak hatasi): en son boyle gunun tarihi."""
    t = sorted(seri)
    son = None
    for a, b in zip(t, t[1:]):
        if not 0.5 < seri[b] / seri[a] < 2:
            son = b
    return son


def _CEVAP_VAR():
    return bool(getattr(tefas_yeni, "_CEVAP", None)) and not getattr(tefas_yeni, "_OLU", None)


def _gun(t):
    return datetime.date.fromisoformat(t)


def bosluk_doldur(T, eski_st, ilk, tatil):
    """Tum fonlarin tarihlerinin birlesiminde 5 takvim gununden uzun bosluk (tatil degil, eksik pencere) varsa
    o araligi 7 gunluk parcalarla, her parcayi 3 kez deneyerek yeniden ceker. Ilk tarihten oncesine bakilmaz."""
    tum = set()
    for v in T.values():
        tum |= set(v)
    for v in eski_st.values():
        tum |= set(t for t, _ in (v.get("s") or []))
    tum = sorted(t for t in tum if t >= ilk)
    bos = [(a, b) for a, b in zip(tum, tum[1:]) if (_gun(b) - _gun(a)).days > 5 and a + ".." + b not in tatil]
    dolan = []
    for a, b in bos:
        bas = _gun(a) + datetime.timedelta(days=1)
        son = _gun(b) - datetime.timedelta(days=1)
        while bas <= son:
            bit = min(bas + datetime.timedelta(days=6), son)
            for _ in range(3):
                try:
                    rows = tefas_yeni.sorgula("YAT", "", datetime.datetime.combine(bas, datetime.time()),
                                              datetime.datetime.combine(bit, datetime.time()))
                except Exception:
                    rows = []
                if rows:
                    for x in rows:
                        k = str(x.get("fonKodu") or "").upper().strip()
                        t, p = tefas_yeni._tarih(x.get("tarih")), float(x.get("fiyat") or 0)
                        if k and t and p > 0:
                            T.setdefault(k, {})[t] = p
                    break
                time.sleep(3)
            time.sleep(1)
            bas = bit + datetime.timedelta(days=1)
        yeni = sorted(t for v in T.values() for t in v if a < t < b)
        if not yeni and _CEVAP_VAR():
            tatil.append(a + ".." + b)          # TEFAS cevap verdi ama fiyat yok: resmi tatil; bir daha sorulmaz
        dolan.append("%s..%s: %s" % (a, b, "dolduruldu" if yeni else "TEFAS'ta bu aralikta fiyat yok (tatil olabilir)"))
    KONTROL["bosluk"] = dolan


def main():
    simdi = datetime.datetime.utcnow() + datetime.timedelta(hours=3)
    KONTROL["zaman"] = simdi.strftime("%Y-%m-%d %H:%M")
    liste = fon_listesi()
    KONTROL["fon_sayisi"] = len(liste)
    if not liste:
        KONTROL["durum"] = "fon listesi (fonlar.json / yabanci.json) okunamadi"
        yaz_kontrol(); return 1
    eski = oku(DOSYA, {}) or {}
    eski_st = eski.get("stocks") or {}
    global TATIL
    TATIL = list(eski.get("tatil") or [])

    # Ilk calismada ~3 yil cekilir; sonraki calismalarda sadece son 45 gun (eski kayit zaten var), eksik araliklar ayrica doldurulur.
    gecmis_var = sum(1 for v in eski_st.values() if len(v.get("s") or []) >= 200) >= 0.5 * len(liste)
    try:
        TT = tefas_yeni.toplu("YAT", gun=45 if gecmis_var else GUN)
        T, SON = TT["seri"], TT["son"]
    except Exception as e:
        T, SON = {}, {}
        KONTROL["toplu_hata"] = repr(e)[:160]
    T = {k: dict(v) for k, v in T.items()}
    ilk = (simdi.date() - datetime.timedelta(days=GUN - 30)).isoformat()
    try:
        bosluk_doldur(T, eski_st, ilk, TATIL)
    except Exception as e:
        KONTROL["bosluk_hata"] = repr(e)[:160]

    # Altin/gumus fonlari: once kayitli olanlar (TEFAS cevap vermezse kaybolmasin), sonra bugunku resmi listede bulunanlar
    for kod, v in eski_st.items():
        if v.get("tur") in METAL_TUR and kod not in liste:
            liste[kod] = (v.get("ad") or kod, v["tur"])
    for kod, x in SON.items():
        tur = metal_turu(x.get("fonUnvan"))
        if tur and (kod not in liste or liste[kod][1] in METAL_TUR):
            liste[kod] = (x.get("fonUnvan"), tur)
    KONTROL["fon_sayisi"] = len(liste)

    # Yeni eklenen fonlarin gecmisi (toplu ve sureli)
    kapsam = {k: v for k, v in (eski.get("kapsam") or {}).items() if k in liste and (eski_st.get(k) or {}).get("s")}
    if gecmis_var:
        for kod in liste:
            if not ((eski_st.get(kod) or {}).get("s")) and len(T.get(kod) or {}) >= 20:   # 20 gunden yeni fonun cekilecek gecmisi yok
                kapsam.setdefault(kod, (simdi.date() - datetime.timedelta(days=45)).isoformat())
    try:
        gecmis_tamamla(T, sorted(kapsam), kapsam, ilk)
    except Exception as e:
        KONTROL["gecmis_hata"] = repr(e)[:160]
    kapsam = {k: v for k, v in kapsam.items() if v > ilk}

    yeni_st = {}
    for kod, (ad, tur) in sorted(liste.items()):
        eskis = ((eski_st.get(kod) or {}).get("s")) or []
        seri = dict(T.get(kod) or {})
        kaynak = "TEFAS yeni API"
        if len(seri) < 20 and len(eskis) < 20 and tur not in METAL_TUR and time.time() - BASLA < BUTCE:   # hic veri yoksa yedek kaynaklari dene
            try:
                lst, kay = tefas_yeni.seri_herhangi(kod)
                seri = {str(t): float(p) for t, p in lst}
                kaynak = kay or "yok"
            except Exception as e:
                seri = {}
        seri = {str(t): float(p) for t, p in seri.items() if p}
        if len(seri) >= 20:
            ok = dogrula(seri, eski_fiyatlar(kod, eskis))
            if ok is False:
                KONTROL["reddedilen"].append(kod)         # yeni veri botlarin kaydiyla tutmuyor: eski kayit kalir
                seri = {}
            elif ok is None:
                KONTROL["dogrulama_yok"].append(kod)
        if len(seri) >= 20:
            birlesik = {str(t): float(p) for t, p in eskis}
            # yeni gelen gunler eklenir; eski gunler degismez (yalniz yeni kaynak onaylandiysa)
            for t, p in seri.items():
                e = birlesik.setdefault(t, p)
                if ok and 0.00001 < abs(p / e - 1) < 0.2:      # (01.01.2027: esik 0.0005 idi, kucuk duzeltmeler kaciyordu) TEFAS o gunun fiyatini sonradan duzeltmis; kaynak onayli oldugu icin yenisi alinir
                    birlesik[t] = p
                    KONTROL.setdefault("duzeltilen", []).append([kod, t, e, p])
            birlesik = temizle(birlesik)
            kg = kopuk(birlesik)                          # fiyat olcegi degismis: iki farkli olcek ayni grafige konmaz
            if kg:
                KONTROL.setdefault("kopuk", {})[kod] = kg
                birlesik = {t: p for t, p in birlesik.items() if t >= kg}
            son = sorted(birlesik)[-SAKLA:]
            yeni_st[kod] = {"ad": ad, "tur": tur, "grup": "altin", "fon": 1, "kaynak": kaynak,
                            "s": [[t, round(birlesik[t], 6)] for t in son]}
            KONTROL["yazilan"] += 1
        elif eskis:
            yeni_st[kod] = eski_st[kod]
            KONTROL["korunan"].append(kod)
        else:
            KONTROL["eksik"].append(kod)

    KONTROL["tefas_saglik"] = tefas_yeni.SAGLIK
    if not yeni_st:
        KONTROL["durum"] = "hic veri alinamadi; dosya degistirilmedi"
        yaz_kontrol(); return 1
    son_gun = max((s["s"][-1][0] for s in yeni_st.values() if s.get("s")), default="")
    KONTROL["metal"] = {k: [v[0], v[1], len((yeni_st.get(k) or {}).get("s") or [])] for k, v in sorted(liste.items()) if v[1] in METAL_TUR}
    KONTROL["durum"] = "tamam: %d fon yazildi, %d eski kayit korundu, %d eksik" % (KONTROL["yazilan"], len(KONTROL["korunan"]), len(KONTROL["eksik"]))
    json.dump({"updated": son_gun, "updatedAt": KONTROL["zaman"], "tatil": TATIL, "kapsam": kapsam, "stocks": yeni_st}, open(DOSYA, "w", encoding="utf-8"),
              ensure_ascii=False, separators=(",", ":"))
    yaz_kontrol()
    return 0


def yaz_kontrol():
    json.dump(KONTROL, open("fon-analiz-kontrol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    sys.exit(main())
