# Yatirim Uzmani (stratejist.html) icin iki dosya hazirlar. Yapay zeka KULLANILMAZ.
#  uzman-karne.json : uzmanin her hafta verdigi puanlar ve sonraki gercek sonuc (BIST 100 ile kiyas). Gecmis kayitlar DEGISTIRILMEZ.
#  takvim.json      : TCMB, TUIK tarihleri ve sirketlerin bilanco gunleri (KAP duyurusu varsa kesin, yoksa gecen yilki gun).
# Puan kurali stratejist.html icindeki V() ve pP() ile AYNIDIR; biri degisirse digeri de degismeli (KURAL sayisi artar).
import datetime, html, json, re, signal, sys
import kap_haber as K

KURAL, SURE = 1, 240      # SURE: KAP taramasina ayrilan en uzun sure (sn); bitmezse kaldigi yerden devam eder
SIMDI = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)
BUGUN = SIMDI.date()
oku = lambda f: json.load(open(f, encoding="utf-8"))


def eski(f):
    try:
        return oku(f)
    except Exception:
        return {}


def yaz(f, d):
    json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))


# ---------------------------------------------------------------- karne
def puanla(k, d, kar, hdf, kap, bugun=None):
    """(puan, sirket 0-1-2 ya da None, yon 0/1) ; yeterli veri yoksa None"""
    c = [r[4] for r in d]
    if len(c) < 240:
        return None
    son = c[-1]
    d200 = (son / (sum(c[-200:]) / 200) - 1) * 100
    g5 = (son / c[-6] - 1) * 100
    q = (kar or {}).get("deger") or {}
    v = lambda m: q[m]["v"] if q.get(m) and q[m].get("v") is not None and q[m].get("durum") != "celisiyor" else None
    f = ((kar or {}).get("ham") or {}).get("fiyat") or 0
    r = son / f if f > 0 else 1
    r = r if .6 < r < 1.6 else 1
    net, ly = v("net_ytd"), ((kar or {}).get("ly") or {}).get("net")
    fk = v("fk") * r if v("fk") is not None else None
    pd = v("pddd") * r if v("pddd") is not None else None
    nb, roe, qy = v("nb_favok"), v("roe"), v("net_q_yoy")
    T = [x[1] for x in ((net, net is not None and net > 0), (qy, qy is not None and qy > 0), (roe, roe is not None and roe >= 20), (fk, fk is not None and 0 < fk <= 15),
                        (pd, pd is not None and pd <= 2.5), (nb, nb is not None and nb <= 3)) if x[0] is not None]
    oran = sum(T) / len(T) if len(T) >= 4 else None
    zy = (nb is not None and nb > 3) or (net is not None and net > 0 and ly and ly > 0 and net < ly * .8)
    t = None if oran is None else 0 if oran < .4 or (net is not None and net < 0) else 2 if oran >= .6 and not zy else 1
    y = 1 if d200 > 0 else 0
    h = [x[1] for x in (hdf or {}).get("k") or [] if x[1] and x[1] > 0]
    hp = (sum(h) / len(h) / son - 1) * 100 if h else None
    dik = any(x[2] == 2 and ((bugun or BUGUN) - datetime.date.fromisoformat(x[0][:10])).days <= 30 for x in kap or [])
    return (t or 0) * 2 + (2 if y else 0) - (2 if g5 >= 12 else 0) + (1 if hp is not None and hp >= 15 and len(h) >= 3 else 0) - (1 if dik else 0), t, y


def karne():
    J = oku("bist100-son.json")["stocks"]
    H = {k: (x["d"] if isinstance(x, dict) else x) for k, x in J.items()}
    bist = oku("durum.json")["bist"]
    G = {t: v for t, v in (bist.get("deger") or {}).items() if v}      # tatil gunu "b" bos gelir: son kapanan gun alinir
    D = max(G) if G else bist["d"]
    teyit = bool((bist.get("gunler") or {}).get(D)) or (bist.get("teyit") and D == bist["d"])
    bist = {"b": G.get(D) or bist["b"], "teyit": teyit}
    kar, hdf, kap = oku("karlilik.json")["stocks"], oku("hedef.json")["hisse"], eski("kap-haber.json").get("hisse") or {}
    E = eski("uzman-karne.json")
    R = E.get("kayit") or []
    tam = [k for k in H if H[k] and H[k][-1][0] == D]
    hf = lambda t: datetime.date.fromisoformat(t).isocalendar()[:2]
    # once eski kayitlarin sonucu: 20 ve 63 islem gunu sonra bir kez yazilir, bir daha degismez
    if len(tam) >= 80 and bist.get("teyit"):
        for r in R:
            for ad, gun in (("s20", 20), ("s63", 63)):
                if ad in r:
                    continue
                S = {}
                for k, p in r["p"].items():
                    d = H.get(k) or []
                    i = next((i for i, x in enumerate(d) if x[0] == r["t"]), None)
                    if i is not None and d[-1][0] == D and len(d) - 1 - i >= gun:
                        S[k] = (d[-1][4] / d[i][4] - 1) * 100
                if len(S) >= 80:
                    ort = lambda f: (lambda L: [round(sum(L) / len(L), 2), len(L)] if L else None)([S[k] for k in S if f(r["p"][k][0])])
                    r[ad] = {"t": D, "g": ort(lambda p: p >= 5), "z": ort(lambda p: p <= 1), "b": round((bist["b"] / r["b"] - 1) * 100, 2)}
        # yeni kayit: biten her hafta icin bir tane
        if (not R or hf(D) > hf(R[-1]["t"])) and (not R or hf(D) < tuple(BUGUN.isocalendar()[:2]) or BUGUN.weekday() >= 5):
            P = {}
            for k in sorted(tam):
                x = puanla(k, H[k], kar.get(k), hdf.get(k), kap.get(k))
                if x:
                    P[k] = list(x)
            if len(P) >= 80:
                R.append({"t": D, "b": bist["b"], "kural": KURAL, "p": P})
    print("karne:", len(R), "kayit, son:", R[-1]["t"] if R else None, "tam hisse:", len(tam))
    if R:
        yaz("uzman-karne.json", {"guncel": SIMDI.strftime("%Y-%m-%d %H:%M"), "kayit": R[-160:]})


# ---------------------------------------------------------------- takvim
PPK = "2027-01-21 2027-03-18 2027-04-22 2027-06-10 2027-07-22 2027-09-16 2027-10-21 2027-12-16".split()      # TCMB 2027 Para Politikasi metni, Ek 2
ENFR = "2027-02-11 2027-05-13 2027-08-12 2027-11-18".split()
TATIL = {"2027-03-09": "Ramazan Bayramı", "2027-03-10": "Ramazan Bayramı", "2027-03-11": "Ramazan Bayramı", "2027-04-23": "23 Nisan", "2027-05-17": "Kurban Bayramı", "2027-05-18": "Kurban Bayramı",
         "2027-05-19": "Kurban Bayramı ve 19 Mayıs", "2027-07-15": "15 Temmuz", "2027-08-30": "30 Ağustos", "2027-10-29": "29 Ekim"}
YARIM = {"2027-03-08": "Ramazan arifesi", "2027-10-28": "29 Ekim arifesi"}
AY = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()
KESIN = {"GARAN": "2027-02-04", "CCOLA": "2027-03-01", "AEFES": "2027-03-02", "MGROS": "2027-03-02", "AGHOL": "2027-03-03"}   # ilan edilmis ilk tarihler
GECEN = dict(x.split(":") for x in """AKBNK:0202 AKCNS:0212 AKFYE:0309 AKSA:0219 AKSEN:0305 ALARK:0311 ALBRK:0213 ALTNY:0310 ANHYT:0128 ANSGR:0129 ARCLK:0130 ASELS:0224 ASTOR:0217 AYGAZ:0209 BERA:0311 BIMAS:0311
BINHO:0302 BRSAN:0226 BRYAT:0306 BTCIM:0220 CANTE:0311 CIMSA:0226 CVKMD:0217 CWENE:0207 DOAS:0227 DOHOL:0303 ECILC:0303 ECZYT:0303 EGEEN:0302 EGGUB:0305 EKGYO:0307 ENJSA:0302 ENKAI:0304 ENTRA:0311 EREGL:0217
EUREN:0302 FROTO:0210 GLRMK:0305 GLYHO:0305 GRSEL:0310 GWIND:0226 HALKB:0220 HEKTS:0306 ISCTR:0206 ISDMR:0217 ISMEN:0305 KARSN:0225 KATMR:0217 KCAER:0226 KCHOL:0211 KORDS:0226 KRDMD:0310 LMKDC:0227 MAVI:0317
MPARK:0306 OBAMS:0311 ODAS:0311 OTKAR:0210 OYAKC:0227 PAHOL:0302 PETKM:0305 PGSUS:0304 RGYAS:0225 SAHOL:0304 SASA:0310 SISE:0216 SNGYO:0311 SOKM:0309 TABGD:0227 TAVHL:0218 TCELL:0305 TCKRC:0310 THYAO:0304
TKFEN:0306 TOASO:0209 TRALT:0227 TRENJ:0309 TRGYO:0311 TRMET:0309 TSKB:0203 TTKOM:0304 TTRAK:0209 TUKAS:0302 TUPRS:0206 TURSG:0126 ULKER:0310 VAKBN:0216 VESTL:0311 YKBNK:0205 ZOREN:0227""".split())  # 2025 yil sonu bilancosunun 2026'daki aciklanma gunleri
KONU = re.compile(r"finansal takvim|(finansal|mali tablo|bilanco).{0,80}(aciklan|yayin|ilan|tarih|takvim)|(aciklan|yayin|ilan).{0,60}(finansal (tablo|rapor|sonuc)|bilanco)|sessiz donem")
OID = re.compile(r"^ozel durum aciklamasi( \(genel\))?$|finansal takvim")


def is_gunu(g):
    while g.weekday() >= 5 or g.isoformat() in TATIL:
        g += datetime.timedelta(days=1)
    return g


def makro():
    M = [[t, "Merkez Bankası faiz kararı", "14:00", 1, "ppk"] for t in PPK] + [[t, "Merkez Bankası Enflasyon Raporu", "", 1, "rapor"] for t in ENFR]
    for a in range(1, 13):
        t = is_gunu(datetime.date(2027, a, 3)).isoformat()
        M.append([t, AY[(a - 2) % 12] + " enflasyonu (TÜİK)", "10:00", 1 if a == 1 else 0, "enf"])      # ocak ilan edildi; digerleri TUIK'in olagan gunu
    M += [[t, "Borsa kapalı: " + a, "", 1, "tatil"] for t, a in TATIL.items()] + [[t, "Borsa yarım gün: " + a, "", 1, "tatil"] for t, a in YARIM.items()]
    return sorted(M)


def duz(ham):
    t = ham
    for x in re.findall(r'self\.__next_f\.push\(\[1,\s*("(?:[^"\\]|\\.)*")\]\)', ham):
        try:
            t += " " + json.loads(x)
        except Exception:
            pass
    t = re.sub(r"<script.*?</script>|<style.*?</style>|<!--.*?-->", " ", t, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))


def tarih_bul(metin, bugun=None):
    """Finansal tablolarin aciklanacagi TEK ve GELECEK gun; suphe varsa None"""
    b, n, S = bugun or BUGUN, K.norm(metin), set()
    ay = {K.norm(a): i + 1 for i, a in enumerate(AY)}
    for m in re.finditer(r"(\d{1,2})[./](\d{1,2})[./](20\d\d)|(\d{1,2}) (%s) (20\d\d)" % "|".join(ay), n):
        try:
            t = datetime.date(int(m[3]), int(m[2]), int(m[1])) if m[1] else datetime.date(int(m[6]), ay[m[5]], int(m[4]))
        except ValueError:
            continue
        on, ar = n[max(0, m.start() - 170):m.start()], n[m.end():m.end() + 130]
        if b < t <= b + datetime.timedelta(days=110) and t.weekday() < 7 and re.search(r"finansal (tablo|rapor|sonuc)|mali tablo|bilanco", on + ar) and re.search(r"aciklan|yayin|ilan|duyur|kamuya", on[-90:] + ar) \
                and not re.search(r"(genel kurul|toplanti|telekonferans|webcast|sunum)[^.]{0,40}$", on) and not re.match(r"[^.]{0,40}(genel kurul|toplanti|telekonferans|webcast|sunum)", ar):
            S.add(t)
    L = sorted(S)                                # iki gun varsa ancak ayri ceyreklerse (60+ gun) ilki alinir
    return L[0].isoformat() if L and all((b - a).days >= 60 for a, b in zip(L, L[1:])) else None


class SureBitti(BaseException):               # Exception degil: kap_haber icindeki yeniden denemeler yutmasin
    pass


def dur(*a):
    raise SureBitti("sure bitti, sonraki calismada devam eder")


def takvim(kap=True):
    E, J = eski("takvim.json"), oku("karlilik.json")["stocks"]
    evren = sorted(J)
    S = E.get("kesin") or {k: [t, 0] for k, t in KESIN.items()}
    bak, KON, yeni = set(E.get("no") or []), {}, set()
    try:
        if not kap:
            raise InterruptedError("KAP adimi sonra")
        signal.signal(signal.SIGALRM, dur)
        signal.alarm(SURE)
        oid = sorted({x["subjectOid"] for x in json.loads(K.iste("/tr/api/disclosure/subjects/ODA/Y")) if x.get("subjectOid") and OID.search(K.norm(x.get("subject")))})
        son = E.get("sonTam")
        bas = datetime.date.fromisoformat(son) - datetime.timedelta(days=2) if son else BUGUN - datetime.timedelta(days=45)
        L = K.liste(max(bas, BUGUN - datetime.timedelta(days=60)), BUGUN, oid, KON)
        bek = 0
        for no in sorted(L, reverse=True):       # en yeni duyuru once
            t, kodlar, konu, ozet = L[no]
            kod = [k for k in dict.fromkeys(kodlar) if k in J]
            if not kod or no in bak or not KONU.search(K.norm(konu + " " + ozet)):
                continue
            try:
                g = tarih_bul(duz(K.iste("/tr/Bildirim/%d" % no, n=1)))
            except Exception:
                bek += 1
                continue
            bak.add(no)
            KON["aday"] = KON.get("aday", 0) + 1
            if g and len(kod) == 1 and kod[0] not in yeni:
                yeni.add(kod[0])
                S[kod[0]] = [g, no]
                KON["bulunan"] = KON.get("bulunan", 0) + 1
        if not bek:
            E["sonTam"] = BUGUN.isoformat()
    except (Exception, SureBitti) as e:
        KON["hata"] = "%s: %s" % (type(e).__name__, str(e)[:140])
    if kap:
        signal.alarm(0)
    # yeni donem bilancosu panele geldigi gun kaydedilir: seneye "gecen yilki gun" kendiliginden olusur
    A = E.get("gelen") or {}
    for k in evren:
        d, G = J[k].get("donem"), A.setdefault(k, {})
        if d and d not in G:
            G[d] = BUGUN.isoformat() if G else ""
    C = {}
    for k in evren:
        r = {}
        if k in S and S[k][0] >= (BUGUN - datetime.timedelta(days=3)).isoformat():
            r["p"], r["no"] = S[k]
        if k in GECEN and BUGUN.isoformat() <= "2027-03-31":
            r["g"] = "2026-%s-%s" % (GECEN[k][:2], GECEN[k][2:])
        if r:
            C[k] = r
    print("takvim:", KON, "kesin:", sum("p" in x for x in C.values()), "sirket:", len(C))
    yaz("takvim.json", {"guncel": SIMDI.strftime("%Y-%m-%d %H:%M"), "sonTam": E.get("sonTam") or "", "kontrol": KON, "makro": makro(), "sirket": C, "kesin": S, "gelen": A, "no": sorted(bak)[-1500:]})


if __name__ == "__main__":
    hata = 0
    # "hizli": ag gerektirmeyen kisim, hemen kaydedilir. "kap": sirketlerin ilan ettigi bilanco gunleri.
    for f in ((karne, lambda: takvim(False)) if sys.argv[1:] == ["hizli"] else (takvim,)):
        try:
            f()
        except Exception as e:
            hata = 1
            print("HATA", f.__name__, type(e).__name__, e)
    raise SystemExit(hata)
