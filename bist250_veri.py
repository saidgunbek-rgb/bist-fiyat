# BIST 100 disindaki en likit 150 hisse icin gunluk mum verisi (bist250.yml calistirir).
# Ciktilar: bist250-ek.json, bist250-kontrol.json.  bist100.json ve bist100_veri.py'ye DOKUNMAZ.
# 1) Aday liste: BIST 500 hisseleri (Mynet). BIST 100'de olanlar cikarilir.
#    Liste kaynagi tek olabilir: bir kodun fiyat verisi iki kaynakta (Yahoo, borsapy) dogrulanamazsa zaten alinmaz.
# 2) Secim: adaylarin son 60 gunluk islem hacmi (TL) medyani; en yuksek 150 hisse secilir (ay basi yenilenir).
#    Siralama icin tek kaynak (Yahoo) yeter; alinan hissenin mumlari yine bist100_veri.hisse_verisi ile iki kaynakta dogrulanir.
# 3) Mum verisi: bist100_veri.py ile ayni dogrulama (kapanis en az iki kaynakta ayni degilse Is Yatirim, o da olmazsa gun alinmaz).
import json, os, signal, sys, time, datetime
import analiz_veri as av
import bist100_veri as bv

EK_SAYI = 150
SECIM_GUN = 30
EN_AZ_ADAY = 300          # BIST 500 listesi bundan azsa kaynak bozuk sayilir; onceki secim korunur
SIRALAMA_MIN_GUN = 250    # siralamaya girmek icin en az bu kadar gunluk veri
TAZE_GUN = 10             # son mumu bundan eskiyse (islem durmus) hisse secilmez
DOSYA = "bist250-ek.json"
KONTROL_DOSYA = "bist250-kontrol.json"
SIRALAMA_SN = int(os.environ.get("SIRALAMA_DK", "14")) * 60   # siralama asamasina ayrilan en fazla sure
SIRALAMA_HISSE_SN = 60


def yukle(ad):
    try:
        return json.load(open(ad, encoding="utf-8"))
    except Exception:
        return {}


def bist500_adaylari():
    s = bv.html_al("https://finans.mynet.com/borsa/endeks/xu500-bist-500/endekshisseleri/")
    return bv.tablo_kodlari(s)


def likidite(kod):
    """Son 60 gunluk (kapanis x hacim) medyani (TL). Veri yetersiz/eski ise None."""
    y = av.yahoo(kod)
    gun = sorted(y)
    if len(gun) < SIRALAMA_MIN_GUN:
        return None
    son_t = datetime.date.fromisoformat(gun[-1])
    if (av.BUGUN - son_t).days > TAZE_GUN:
        return None
    t = sorted((y[d]["c"] or 0) * (y[d].get("v") or 0) for d in gun[-60:])
    return t[len(t) // 2]


def yaz_kontrol(durum):
    bv.KONTROL.update({"updatedAt": av.SIMDI.strftime("%Y-%m-%dT%H:%M:%SZ"), "durum": durum,
                       "sure_sn": int(time.time() - bv.BASLA)})
    json.dump(bv.KONTROL, open(KONTROL_DOSYA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main():
    onceki = yukle(DOSYA)
    b100 = yukle("bist100.json")
    b100_liste = set(b100.get("liste") or [])
    secim = onceki.get("secim") or {}
    liste = list(secim.get("liste") or [])
    adlar = dict(onceki.get("adlar") or {})
    signal.signal(signal.SIGALRM, bv._alarm)

    # ---- 1) Secim (30 gunde bir ya da secim yoksa) ----
    secim_eski = True
    try:
        gun = (av.BUGUN - datetime.date.fromisoformat(secim.get("tarih", "2000-01-01"))).days
        secim_eski = gun >= SECIM_GUN or len(liste) < 100
    except Exception:
        pass
    if secim_eski:
        try:
            adaylar = bist500_adaylari()
        except Exception as e:
            adaylar = {}
            bv.KONTROL["aday_hata"] = str(e)[:300]
        adaylar = {k: a for k, a in adaylar.items() if k not in b100_liste}
        bv.KONTROL["aday_sayisi"] = len(adaylar)
        print("BIST 500 adaylari (BIST 100 haric):", len(adaylar))
        if len(adaylar) + len(b100_liste) < EN_AZ_ADAY:
            print("Aday listesi yetersiz; onceki secim korunuyor")
            if not liste:
                yaz_kontrol("aday listesi alinamadi; secim yok")
                return
        else:
            lik = onceki.get("likidite") or {}
            lik_tarih = onceki.get("likidite_tarih") or ""
            try:
                eski_mi = (av.BUGUN - datetime.date.fromisoformat(lik_tarih)).days >= SECIM_GUN
            except Exception:
                eski_mi = True
            if eski_mi:
                lik, lik_tarih = {}, av.BUGUN.isoformat()
            baslangic = time.time()
            for k in sorted(k for k in adaylar if k not in lik):
                if time.time() - baslangic > SIRALAMA_SN or bv.kalan() < 600:
                    break
                signal.alarm(SIRALAMA_HISSE_SN)
                try:
                    lik[k] = likidite(k)
                except bv.Sure:
                    lik[k] = None
                except Exception:
                    lik[k] = None
                finally:
                    signal.alarm(0)
                time.sleep(0.25)
            eksik_aday = [k for k in adaylar if k not in lik]
            print("Siralama: %d/%d aday islendi" % (len(lik), len(adaylar)))
            gecici = dict(onceki, likidite=lik, likidite_tarih=lik_tarih)
            if not eksik_aday:
                sirali = sorted((k for k in adaylar if lik.get(k)), key=lambda k: -lik[k])
                yeni = sirali[:EK_SAYI]
                if len(yeni) >= 100:
                    liste = yeni
                    secim = {"tarih": av.BUGUN.isoformat(), "liste": liste, "aday_sayisi": len(adaylar),
                             "min_likidite": round(lik[yeni[-1]])}
                    adlar.update({k: adaylar.get(k, "") for k in liste})
                    gecici["secim"] = secim
                    gecici["liste"] = liste
                    gecici["adlar"] = {k: adlar.get(k, "") for k in liste}
            # siralama ilerlemesi kaybolmasin
            tum = dict(onceki.get("stocks") or {})
            gecici["stocks"] = tum
            json.dump(gecici, open(DOSYA, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
            onceki = gecici
            if eksik_aday and not liste:
                yaz_kontrol("siralama suruyor (%d/%d); sonraki calismada devam eder" % (len(lik), len(adaylar)))
                print("Siralama bitmedi; sonraki calismada devam edilecek")
                return
    if not liste:
        yaz_kontrol("liste yok")
        return
    # BIST 100'e sonradan girmis hisse varsa listeden cikar (tekrar taranmasin)
    liste = [k for k in liste if k not in b100_liste]

    # ---- 2) Mum verisi ----
    try:
        import borsapy  # noqa: F401
        bp_var = True
    except Exception:
        bp_var = False
    eski = onceki.get("stocks") or {}
    stocks, korunan, eksik, yapilmayan = {}, [], [], []
    sira = sorted(liste, key=lambda k: ((eski.get(k) or {}).get("son") or "0000", k))

    def yaz(son_mu):
        tum, kor = dict(stocks), list(korunan)
        for k in liste:
            if k not in tum and (eski.get(k) or {}).get("d"):
                tum[k] = eski[k]
                if k not in kor:
                    kor.append(k)
        if not tum:
            return None
        son = max(s["son"] for s in tum.values())
        taze = [k for k in stocks if k not in korunan]
        tam = len(taze) >= 0.8 * len(liste)
        ua = av.SIMDI.strftime("%Y-%m-%dT%H:%M:%SZ") if tam else (onceki.get("updatedAt") or "")
        veri = {"updated": son, "updatedAt": ua, "denendiAt": av.SIMDI.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "yenilenen": len(taze), "kismi": not tam, "liste": liste, "adlar": {k: adlar.get(k, "") for k in liste},
                "korunan": kor, "eksik": [k for k in liste if k not in tum], "yapilmayan": yapilmayan,
                "secim": secim, "likidite": onceki.get("likidite") or {}, "likidite_tarih": onceki.get("likidite_tarih") or "",
                "stocks": tum}
        if son_mu or len(stocks) % 15 == 0:
            json.dump(veri, open(DOSYA, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
            bv.KONTROL.update({"yenilenen": veri["yenilenen"], "kismi": veri["kismi"], "hisse_sayisi": len(tum),
                               "eksik": veri["eksik"], "yapilmayan": yapilmayan})
            yaz_kontrol("veri yaziliyor")
        return veri

    for i, kod in enumerate(sira):
        if bv.kalan() < 60:
            yapilmayan.append(kod)
            continue
        signal.alarm(int(max(5, min(bv.HISSE_SN, bv.kalan() - 30))))
        try:
            seri = bv.hisse_verisi(kod, eski.get(kod), bp_var)
        except bv.Sure as e:
            seri = []
            bv.KONTROL["hisseler"].setdefault(kod, {})["hatalar"] = [str(e)]
            bv.KONTROL["hisseler"][kod].setdefault("ozet", {})
        except Exception as e:
            seri = []
            bv.KONTROL["hisseler"].setdefault(kod, {})["hatalar"] = [str(e)[:200]]
        finally:
            signal.alarm(0)
        if len(seri) >= av.EN_AZ_GUN:
            stocks[kod] = {"ad": adlar.get(kod, ""), "d": seri, "son": seri[-1][0]}
        elif (eski.get(kod) or {}).get("d"):
            stocks[kod] = eski[kod]
            korunan.append(kod)
        else:
            eksik.append(kod)
        print(i + 1, kod, len(seri), "kalan sure %d sn" % bv.kalan(), flush=True)
        yaz(False)
        time.sleep(0.3)
    veri = yaz(True)
    if not veri:
        print("Hic hisse verisi alinamadi; dosya degistirilmedi")
        yaz_kontrol("veri yok")
        sys.exit(0)
    yaz_kontrol("tamam")
    print("Tamam.", len(veri["stocks"]), "hisse (yenilenen %d). Yapilmayan: %d. Eksik: %s" % (veri["yenilenen"], len(yapilmayan), veri["eksik"]))


if __name__ == "__main__":
    main()
