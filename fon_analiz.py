# Fon analiz verisi: hisse ve tematik fonlarin gunluk fiyat gecmisi (yaklasik 3 yil) -> fon-analiz.json
# Analiz sayfasi (analiz.html?k=fon) bu dosyadan Fibonacci bolgelerini, durumu ve kademeli alim tablosunu hesaplar.
# Kaynak: TEFAS (tefas_yeni: adres degisirse kendisi yeni adresi bulur; olmazsa tefas-crawler yedegi).
# Dogrulama: yeni gelen fiyatlar, botlarin daha once kaydettigi fiyatlarla (fon-seri.json / yabanci-seri.json / bu dosya)
# karsilastirilir; tutmuyorsa o fonun eski kaydi korunur, yeni veri yazilmaz. Bos ya da yanlis veri dosyada kalmaz.
import datetime
import json
import os
import sys
import time

import tefas_yeni

GUN = 1000            # kac takvim gunu geriye
SAKLA = 650           # en fazla kac is gunu saklanir
DOSYA = "fon-analiz.json"
KONTROL = {"zaman": None, "durum": "", "fon_sayisi": 0, "yazilan": 0, "korunan": [], "eksik": [], "dogrulama_yok": [],
           "reddedilen": [], "tefas_saglik": None}


def oku(ad, varsayilan=None):
    try:
        return json.load(open(ad, encoding="utf-8"))
    except Exception:
        return varsayilan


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

    try:
        T = tefas_yeni.toplu("YAT", gun=GUN)["seri"]
    except Exception as e:
        T = {}
        KONTROL["toplu_hata"] = repr(e)[:160]

    yeni_st = {}
    for kod, (ad, tur) in sorted(liste.items()):
        eskis = ((eski_st.get(kod) or {}).get("s")) or []
        seri = dict(T.get(kod) or {})
        kaynak = "TEFAS yeni API"
        if len(seri) < 20:                                # toplu veride yoksa tek tek yedek kaynaklari dene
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
                birlesik.setdefault(t, p)
            birlesik = temizle(birlesik)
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
    KONTROL["durum"] = "tamam: %d fon yazildi, %d eski kayit korundu, %d eksik" % (KONTROL["yazilan"], len(KONTROL["korunan"]), len(KONTROL["eksik"]))
    json.dump({"updated": son_gun, "updatedAt": KONTROL["zaman"], "stocks": yeni_st}, open(DOSYA, "w", encoding="utf-8"),
              ensure_ascii=False, separators=(",", ":"))
    yaz_kontrol()
    return 0


def yaz_kontrol():
    json.dump(KONTROL, open("fon-analiz-kontrol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    sys.exit(main())
