# Temettu: kurum tahminleri + KAP'ta aciklanan temettu (BIST 100). Yapay zeka KULLANILMAZ.
# 1) KAP bildirimleri ("Kar Payi Dagitim..." ve "Kar Payi Avansi..."): tutar, stopaj, hak kullanim ve odeme tarihi bildirimin tablosundan; brut-stopaj-net tutmuyorsa ALINMAZ.
# 2) Kurum tahminleri: Is Yatirim sirket karti (kendi tablosu) + Rota Borsa haberleri (kurum adi, yil ve "hisse basina X TL" ayni cumlede gecmeli).
# 3) Gecen yil odenen: once temettu.json (iki kaynakli, bolunmeye gore duzeltilmis), yoksa sirket karti.
# Kurallar: tahmin ancak kendi icinde tutarliysa alinir (hisse basi / kapanis = verim; gerceklesen yillar odeme tablosuyla uyumlu). Okunamayan ya da suphe duyulan hissede ONCEKI deger tarihiyle korunur.
# Cikti: temettu-tahmin.json (panel) + temettu-tahmin-kontrol.json (nedenleri)
import json, re, time, html, datetime, urllib.request, urllib.parse, collections
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36", "Accept-Language": "tr-TR,tr"}
SIMDI = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)
BUGUN = SIMDI.date().isoformat()
BASLA = time.time(); SURE = 21 * 60; KAP_SURE = 9 * 60
YIL = SIMDI.year + (1 if SIMDI.month >= 11 else 0)      # panelde gosterilen yil: Kasim'dan itibaren gelecek yil
ESKIME = 200                                            # gun: bundan eski kurum tahmini silinir


def oku(url, n=3, sn=40):
    for i in range(n):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=sn).read().decode("utf-8", "replace")
        except Exception:
            if i == n - 1:
                raise
            time.sleep(3 * (i + 1))


def sayi(s):
    return float(s.replace(".", "").replace(",", "."))


def metin(m):
    m = re.sub(r"<script.*?</script>|<style.*?</style>|<!--.*?-->", " ", m, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m)))


def odemeler(t, kod):
    """Gerceklesen/planlanan odemeler: [(tarih, brut TL, net/brut)]"""
    S = {}
    for g in re.finditer(r"\b%s\s+(\d\d)\.(\d\d)\.(20\d\d)\s+(\S+)\s+([\d.]+,\d{4})(?:\s+([\d.]+,\d+)\s+([\d.]+,\d+))?" % re.escape(kod), t):
        d = "%s-%s-%s" % (g.group(3), g.group(2), g.group(1)); b = sayi(g.group(5)); o = None
        if g.group(6) and g.group(7):
            x, y = sayi(g.group(6)), sayi(g.group(7))
            if x > 0 and 0.7 <= y / x <= 1:
                o = round(y / x, 4)
        if b > 0:
            S.setdefault((d, b), o)
    return sorted((d, b, o) for (d, b), o in S.items())


def tahminler(t, kod, od):
    """{yil: (TL, 'T'|'G')}, neden"""
    son = "bolum yok"
    for g in re.finditer(r"Temett[üu]\s*Tahmin", t):
        b = t[g.end():g.end() + 3000]
        k = re.search(r"Mutlak\s+Rakamlar|Temett[üu]\s+Ger[çc]ekle[şs]en\s*/\s*Planlanan", b)
        if k:
            b = b[:k.start()]
        r = re.search(r"\b%s\s+([\d.]+(?:,\d+)?)\s" % re.escape(kod), b)
        if not r:
            continue
        kap = sayi(r.group(1)); bas, sat = b[:r.start()], b[r.end():]
        dur = [x[0] for x in re.findall(r"Tahmin|Ger[çc]ekle[şs]en", sat)]
        sz = re.split(r"Tahmin|Ger[çc]ekle[şs]en", sat)[0]
        tl = [sayi(x) for x in re.findall(r"(?<![\d.,-])-?[\d.]+,\d{4}(?!\d)", sz)]
        if not tl or len(tl) != len(dur):
            son = "sutun sayisi tutmuyor (%d/%d)" % (len(tl), len(dur)); continue
        yl = []
        for y in re.findall(r"\b(20\d\d)\b", bas):
            if int(y) not in yl:
                yl.append(int(y))
        if len(yl) != len(tl) or yl != sorted(yl, reverse=True):
            son = "yil listesi tutmuyor %s" % yl; continue
        top = collections.defaultdict(float)
        for d, a, _ in od:
            top[int(d[:4])] += a
        S = {}; hata = None
        verim = [sayi(x) for x in re.findall(r"(?<![\d.,-])-?\d[\d.]*,\d\d(?!\d)", sz)][:len(tl)]
        for i, (y, v, s) in enumerate(zip(yl, tl, dur)):
            if s == "G" and top.get(y) and abs(top[y] / v - 1) > 0.02 if v else False:
                hata = "%d gerceklesen %.4f, odeme tablosu %.4f" % (y, v, top[y])
            if s == "T" and v > 0:
                if kap <= 0 or len(verim) != len(tl) or abs(v / kap * 100 - verim[i]) > max(0.03, verim[i] * 0.02):
                    hata = "%d verim tutmuyor" % y
                if v / max(kap, 1e-9) > 0.6:
                    hata = "%d verim asiri yuksek" % y
            S[y] = (v, s)
        if hata:
            son = hata; continue
        return S, "ok"
    return None, son


def bolunme_carpani(kod, gun):
    """gun'den sonraki bedelsizler; okunamazsa None"""
    try:
        import borsapy as bp
        x = bp.Ticker(kod).splits; f = 1.0
        if x is None:
            return 1.0
        for r in x.reset_index().to_dict("records"):
            if str(r.get("Date"))[:10] > gun:
                f *= 1 + (float(r.get("BonusFromCapital") or 0) + float(r.get("BonusFromDividend") or 0)) / 100
        return f
    except Exception:
        return None


def norm(s):
    s = s.replace("İ", "i").replace("I", "ı").lower()
    for a, b in zip("çğıöşüâî", "cgiosuai"):
        s = s.replace(a, b)
    return re.sub(r"\s+", " ", s)


# ------------------------------------------------------------------ KAP
KAPU = "https://www.kap.org.tr"
OID_KP = "4028328d5988e2630159d5fb51c81fe6"             # Kar Payi Dagitim Islemlerine Iliskin Bildirim
SAYI = r"(\d[\d.]*(?:,\d+)?)"
TAR = r"(\d\d\.\d\d\.20\d\d)"


def kap_iste(yol, veri=None, n=3):
    b = dict(UA, Referer=KAPU + "/tr/bildirim-sorgu", Accept="*/*")
    if veri is not None:
        b["Content-Type"] = "application/json"
    for i in range(n):
        try:
            time.sleep(1.0)
            return urllib.request.urlopen(urllib.request.Request(KAPU + yol, headers=b, data=None if veri is None else json.dumps(veri).encode()), timeout=45).read().decode("utf-8", "replace")
        except Exception:
            if i == n - 1:
                raise
            time.sleep(6 * (i + 1))


def kap_metin(ham):
    p = re.findall(r'self\.__next_f\.push\(\[1,\s*("(?:[^"\\]|\\.)*")\]\)', ham)
    t = ""
    for x in p:
        try:
            t += json.loads(x)
        except Exception:
            pass
    return metin(t if "Ödeme Tutar" in t or "Avans" in t else ham)


def iso(d):
    return "%s-%s-%s" % (d[6:], d[3:5], d[:2])


def kap_coz(t, kod):
    """KAP bildirimi -> {"karar", "avans", "yok", "od": [[hak kullanim, brut, net, odeme, kesin]]}; taninmayan bicimde ValueError"""
    m = re.search(r"Karar Tarihi\s+" + TAR, t)
    R = {"karar": iso(m.group(1)) if m else None, "avans": False, "yok": False, "od": []}
    a = t.find("Ödeme Tutar ve Oranları")
    av = a < 0 and re.search(r"Avans\w*\s+Hak Kullanım Tarihi\s+" + TAR, t)
    pb = re.search(r"Para Birimi\s+([A-Z]{2,3})\b", t)
    if pb and pb.group(1) not in ("TRY", "TL"):
        raise ValueError("para birimi " + pb.group(1))

    def denk(b, by, st, n):
        return b > 0 and abs(by - b * 100) <= max(0.01, by * 0.002) and abs(n - b * (1 - st / 100)) <= max(2e-6, b * 0.002)
    if av:
        R["avans"] = True
        L = []
        for g in re.finditer(r"([^%()]{0,60}?)\s" + r"\s+".join([SAYI] * 5) + r"(?![\d,.])", t):
            v = [sayi(x) for x in g.groups()[1:]]
            if re.search(r"\b%s\b" % kod, g.group(1)) and denk(*v[:4]):
                L.append((v[0], v[3]))
        if len(set(L)) != 1:
            raise ValueError("avans tutari okunamadi")
        od = re.search(r"Ödeme Tarihi\s+(?:\(?\*?\)?\s*)" + TAR, t[av.start():])
        R["od"] = [[iso(av.group(1)), L[0][0], L[0][1], iso(od.group(1)) if od else "", 1]]
        return R
    if a < 0:
        raise ValueError("tutar tablosu yok")
    b = t.find("Pay Olarak Kar Payı", a); blm = t[a:b if b > 0 else a + 6000]
    k = blm.find("Kar Payı Ödeme Tarihleri"); tut, trh = (blm[:k], blm[k:]) if k > 0 else (blm, "")
    if re.search(r"Nakit Kar Payı Ödeme Şekli\s+Ödenmeyecek", t):
        R["yok"] = True
        return R
    # pay gruplari: her grup "..., KOD, ISIN" ile baslar
    par = re.split(r"((?:[A-ZÇĞİÖŞÜ0-9]+ Grubu, )?(?:İşlem Görmüyor|[A-Z0-9]{3,6}), ?TR[A-Z0-9]{10})", tut)
    T = {}
    for i in range(1, len(par), 2):
        if not re.search(r"(?:^|, |\s)%s," % kod, par[i]):
            continue
        for g in re.finditer(r"(Peşin|\d+\s*\.?\s*Taksit)\s+" + r"\s+".join([SAYI] * 5), par[i + 1]):
            v = [sayi(x) for x in g.groups()[1:]]
            if not denk(*v[:4]):
                raise ValueError("brut-stopaj-net tutmuyor")
            T.setdefault(re.sub(r"\D", "", g.group(1)) or "P", (v[0], v[3]))
    if not T:
        raise ValueError("tutar satiri bulunamadi")
    trh = trh.split("(1) Kar pay")[0]
    G = {}
    for g in re.finditer(r"(Peşin|\d+\s*\.?\s*Taksit)((?:\s+" + r"\d\d\.\d\d\.20\d\d" + r"){1,4})", trh):
        d = [iso(x) for x in re.findall(TAR, g.group(2))]
        # 4: teklif, kesin, odeme, kayit | 3: teklif, odeme, kayit | 1-2: teklif
        r = (d[1], d[2], 1) if len(d) == 4 else (d[0], d[1] if len(d) == 3 else "", 0)
        if r[1] and r[1] < r[0]:
            raise ValueError("odeme tarihi hak kullanimdan once")
        G[re.sub(r"\D", "", g.group(1)) or "P"] = r
    for e, (br, ne) in sorted(T.items()):
        g = G.get(e)
        R["od"].append([g[0] if g else "", br, ne, g[1] if g else "", g[2] if g else 0])
    return R


def kap_liste(bas, bit, KON):
    """[(yayin, no, [kodlar], konu)] eskiden yeniye"""
    oid = {OID_KP}
    try:
        for x in json.loads(kap_iste("/tr/api/disclosure/subjects/ODA/Y", n=2)):
            if "kar payi" in norm(x.get("subject") or ""):
                oid.add(x["subjectOid"])
    except Exception as e:
        KON["konu_listesi"] = str(e)[:120]
    S = {}; g = datetime.date.fromisoformat(bas); son = datetime.date.fromisoformat(bit)
    while g <= son:
        h = min(g + datetime.timedelta(days=29), son)
        L = json.loads(kap_iste("/tr/api/disclosure/members/byCriteria", {"fromDate": g.isoformat(), "toDate": h.isoformat(), "mkkMemberOidList": [], "subjectList": sorted(oid)}))
        if not isinstance(L, list):
            raise ValueError("KAP listesi beklenen gibi degil")
        for x in L:
            ks = re.findall(r"[A-Z0-9]{3,6}", (x.get("stockCodes") or "") + "," + (x.get("relatedStocks") or ""))
            if ks and "kar payi" in norm(x.get("subject") or ""):
                p = x["publishDate"]; S[int(x["disclosureIndex"])] = ("%s-%s-%s%s" % (p[6:10], p[3:5], p[:2], p[10:16]), int(x["disclosureIndex"]), ks, x.get("subject"))
        g = h + datetime.timedelta(days=1)
    return sorted(S.values())


def kap_isle(K, kod, no, yayin, r):
    """K: {kod: {"od": [[hak, brut, net, odeme, kesin, no, avans, karar]], "yok": tarih}}"""
    k = K.setdefault(kod, {"od": []})
    if r["yok"]:
        k["yok"] = yayin[:10]
        k["od"] = [o for o in k["od"] if o[4] or o[0] < yayin[:10] or o[6]]
        return
    k.pop("yok", None)

    def ayni(o, y):
        if o[6] != int(r["avans"]) or (o[0] and o[0] < yayin[:10] and o[4]):
            return False                                 # odenmis/gecmis taksit kalir
        yakin = o[0] and y[0] and abs((datetime.date.fromisoformat(o[0]) - datetime.date.fromisoformat(y[0])).days) <= 45
        return (r["karar"] and o[7] == r["karar"]) or yakin or not o[0]
    k["od"] = [o for o in k["od"] if not any(ayni(o, y) or (o[0] == y[0] and o[6] == int(r["avans"])) for y in r["od"])]
    k["od"] += [y + [no, int(r["avans"]), r["karar"]] for y in r["od"]]
    k["od"].sort(key=lambda o: o[0] or "9")


def kap_tara(evren, ESKI, KON):
    """KAP durumunu gunceller; hata olursa eski durum aynen kalir."""
    K = {k: {"od": [list(o) for o in v.get("od", [])], **({"yok": v["yok"]} if v.get("yok") else {})} for k, v in (ESKI.get("kap") or {}).items()}
    islenen = list(ESKI.get("kapNo") or []); son = ESKI.get("kapSon") or (SIMDI.date() - datetime.timedelta(days=240)).isoformat()
    try:
        L = kap_liste((datetime.date.fromisoformat(son) - datetime.timedelta(days=2)).isoformat(), BUGUN, KON)
    except Exception as e:
        KON["liste"] = "hata: " + str(e)[:140]
        return K, islenen, ESKI.get("kapSon")
    KON["liste"] = len(L); ilk_eksik = None; at = 0; gorulen = set(islenen); H = {}
    for yayin, no, ks, konu in L:
        kod = [k for k in ks if k in evren]
        if not kod or no in gorulen:
            continue
        if time.time() - BASLA > KAP_SURE or at >= 6:
            ilk_eksik = ilk_eksik or yayin[:10]; continue
        try:
            t = kap_metin(kap_iste("/tr/Bildirim/%d" % no, n=2)); at = 0
        except Exception as e:
            at += 1; H[str(no)] = "%s sayfa: %s" % (kod[0], str(e)[:60]); ilk_eksik = ilk_eksik or yayin[:10]; continue
        gorulen.add(no); islenen.append(no)
        for k in dict.fromkeys(kod):
            try:
                kap_isle(K, k, no, yayin, kap_coz(t, k)); H[str(no)] = k + " ok"
            except ValueError as e:
                H[str(no)] = "%s atlandi: %s" % (k, e)
    KON["bildirim"] = H
    eski = "%d-01-01" % (YIL - 1)
    for k in list(K):
        K[k]["od"] = [o for o in K[k]["od"] if not o[0] or o[0] >= eski]
        if not K[k]["od"] and not K[k].get("yok"):
            del K[k]
    yeni = ilk_eksik or BUGUN
    return K, islenen[-600:], max(yeni, (SIMDI.date() - datetime.timedelta(days=240)).isoformat())


# ------------------------------------------------------------------ Kurum tahminleri (haber)
KURUM = ["Yatırım Finansman", "Garanti BBVA", "Yapı Kredi Yatırım", "Kuveyt Türk Yatırım", "İş Yatırım", "Ak Yatırım", "Gedik Yatırım", "Deniz Yatırım", "Şeker Yatırım", "Tacirler Yatırım", "Vakıf Yatırım",
         "Halk Yatırım", "Ziraat Yatırım", "QNB Finansinvest", "QNB Invest", "QNB Yatırım", "TEB Yatırım", "OYAK Yatırım", "İnfo Yatırım", "Ahlatcı Yatırım", "Tera Yatırım", "ÜNLÜ & Co", "Global Menkul", "Bulls Yatırım",
         "A1 Capital", "PhillipCapital", "İntegral Yatırım", "Destek Yatırım", "Pusula Yatırım", "Marbaş Menkul", "Ata Yatırım", "Alnus Yatırım", "Meksa Yatırım", "ICBC Yatırım", "HSBC", "J.P. Morgan", "JP Morgan", "Morgan Stanley", "Citi", "Goldman Sachs", "BofA", "UBS"]
KRE = re.compile("|".join(r"(?<!\w)" + re.escape(k) + r"(?!\w)" for k in KURUM), re.I)
KAD = {norm(k): k for k in KURUM}
OLCU = re.compile(r"(?:hisse|pay) başına\s+(?:brüt\s+)?(?:yüzde\s+[\d.,]+\s+oranında\s+|%\s?[\d.,]+\s+oranında\s+)?(\d[\d.]*(?:,\d+)?)\s*(?:TL|₺)", re.I)


AYL = "ocak subat mart nisan mayis haziran temmuz agustos eylul ekim kasim aralik".split()


def haber_coz(t):
    """metin -> {kurum: (TL, rapor ayi ya da None)}  (yalniz YIL icin, tahmin cumlesi)"""
    S = {}; son = None
    tek = {KAD[norm(x)] for x in KRE.findall(t)}
    for c in re.split(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ“\"*-])", t):
        ad = [(m.start(), KAD[norm(m.group(0))]) for m in KRE.finditer(c)]
        yil = re.search(r"\b%d(?:[’']\w+| yılında| yılı)\b" % YIL, c) or re.search(r"\b%d yılı (?:kazan|k[aâ]r|net k[aâ]r)" % (YIL - 1), c)
        if yil and "temett" in norm(c) and re.search(r"tahmin|bekl|öngör", c, re.I):
            for m in OLCU.finditer(c):
                if m.start() < yil.start():
                    continue
                once = [a for p, a in ad if p < m.start()]
                k = once[-1] if once else (son if re.match(r"\W*Kurum\b", c) else (next(iter(tek)) if len(tek) == 1 else None))
                if k:
                    a = re.search(r"\b(ocak|subat|mart|nisan|mayis|haziran|temmuz|agustos|eylul|ekim|kasim|aralik) ayinda (?:yayin|acikla)", norm(c))
                    S[k] = (sayi(m.group(1)), AYL.index(a.group(1)) + 1 if a else None)
        if ad:
            son = ad[-1][1]
    return S


def haberler(evren, bas, KON):
    """{kod: {kurum: (TL, tarih)}}"""
    B = {}; n = 0
    for q in ("temettü tahmin %d" % YIL, "hisse başına temettü %d" % YIL):
        for s in range(1, 6):
            try:
                L = json.loads(oku("https://rotaborsa.com/wp-json/wp/v2/posts?search=%s&after=%sT00:00:00&per_page=40&page=%d&_fields=date,link,title,content" % (urllib.parse.quote(q), bas, s), n=2))
            except Exception as e:
                if s == 1:
                    KON["haber"] = "hata: " + str(e)[:120]
                break
            for x in L:
                ba = metin(x["title"]["rendered"]); t = metin(x["content"]["rendered"]); n += 1
                kd = {k for k in re.findall(r"\b[A-Z0-9]{4,6}\b", ba) if k in evren} or {k for k in re.findall(r"\(([A-Z0-9]{4,6})\)", t) if k in evren}
                if len(kd) != 1:
                    continue
                for ku, (v, ay) in haber_coz(t.split("Benzer Hedef Fiyat Haberleri")[0]).items():
                    e = B.setdefault(kd.copy().pop(), {}); d = x["date"][:10]
                    if ay and ay != int(d[5:7]):         # haberde eski rapor ayi yaziyorsa yalniz ay yazilir (gun 00)
                        d = "%d-%02d-00" % (int(d[:4]) - (ay > int(d[5:7])), ay)
                    if ku not in e or e[ku][1] < d:
                        e[ku] = (v, d)
            if len(L) < 40:
                break
    KON["haber_yazi"] = n
    return B


# ------------------------------------------------------------------ birlestirme
def kart_coz(kod, t, tj):
    if not re.search(r"\b%s\b" % re.escape(kod), t) or len(t) < 3000:
        raise ValueError("sayfa beklenen gibi degil")
    od = odemeler(t, kod); S, neden = tahminler(t, kod, od); r = {}
    oy = YIL - 1; y = ((tj.get(kod) or {}).get("y") or {}).get(str(oy)); L = [o for o in od if o[0][:4] == str(oy) and o[0] <= BUGUN]
    if y and y.get("t") == 1 and (y["d"] > 0 or not L):
        r["o"] = round(y["d"], 4)
    elif L:
        if bolunme_carpani(kod, L[0][0]) == 1.0:
            r["o"] = round(sum(o[1] for o in L), 4)
    elif S is not None or od:
        r["o"] = 0
    r["plan"] = [[d, round(b, 4), round(b * (o or 0.85), 4), "", 1, 0, 0, None] for d, b, o in od if d[:4] == str(YIL)]
    if S is None and neden != "bolum yok":
        r["uyari"] = neden
    if S and S.get(YIL) and S[YIL][1] == "T" and S[YIL][0] > 0:
        r["t"] = round(S[YIL][0], 4)
    elif S and S.get(YIL) and S[YIL][1] == "T":
        r["sifir"] = True                                 # kurum o yil temettu beklemiyor
    r["tam"] = bool(S and S.get(YIL) and S[YIL][1] == "G")
    return r


def kurum_ekle(L, ad, v, tarih):
    """L: [[kurum, TL, tarih, eski TL, degisim tarihi]]"""
    for x in L:
        if x[0] == ad:
            if tarih < x[2]:
                return
            if abs(v / x[1] - 1) > 0.005:
                x[3:] = [x[1], tarih]
            x[1], x[2] = v, tarih
            return
    L.append([ad, v, tarih])


def ana():
    def js(f):
        try:
            return json.load(open(f, encoding="utf-8"))
        except Exception:
            return {}
    E = js("temettu-tahmin.json"); EH = E.get("hisse", {}); TJ = js("temettu.json").get("hisseler", {}); EN = {}
    for k, v in (js("karlilik.json").get("stocks") or {}).items():
        u = v.get("endeks") or []
        if "BIST100" in u:
            EN[k] = 30 if "BIST30" in u else 50 if "BIST50" in u else 100
    if len(EN) < 90:                                      # endeks listesi okunamazsa onceki liste
        EN = {k: v["e"] for k, v in EH.items() if v.get("e")}
    kod = set(EN)
    KON = {"kap": {}, "haber": {}, "kart": {}}; ayni_yil = E.get("yil") == YIL
    K, NO, KS = kap_tara(kod, E, KON["kap"])
    HB = haberler(kod, (SIMDI.date() - datetime.timedelta(days=100)).isoformat(), KON["haber"])

    # Sirket kartlari TEK TEK okunur (30.12.2026: ayni anda 4 istek atilinca site yanitlamadi). Once en uzun suredir okunmayan,
    # sonra BIST 30; okunamayanlar ayni calismada bir kez daha denenir, sure yetmezse sonraki calisma kaldigi yerden surer.
    KR = {}; sira = sorted(kod, key=lambda k: (EH.get(k, {}).get("g", ""), EN[k], k))
    for tur in (1, 2, 3):
        kalan = []; ard = 0
        for k in sira:
            if time.time() - BASLA > SURE:
                KON["kart"].setdefault(k, "sure doldu"); kalan.append(k); continue
            try:
                r = kart_coz(k, metin(oku("https://www.isyatirim.com.tr/tr-tr/analiz/hisse/Sayfalar/sirket-karti.aspx?hisse=%s" % k, 1, 25)), TJ); ard = 0
                KR[k] = r; KON["kart"][k] = r.pop("uyari", "ok") + ((" · tahmin %s" % r["t"]) if r.get("t") else ""); time.sleep(0.8)
            except ValueError as e:
                KON["kart"][k] = "hata: " + str(e)[:120]; kalan.append(k); time.sleep(0.8)
            except Exception as e:
                KON["kart"][k] = "hata: " + str(e)[:120]; kalan.append(k); ard += 1
                time.sleep(min(60, 5 * ard))
        sira = kalan
        if not sira or time.time() - BASLA > SURE - 40:
            break
        time.sleep(20)
    SON = {}; fiyat = {}
    for f in ("bist100.json", "bist250-ek.json"):
        j = js(f)
        for k, v in j.get("stocks", j).items():
            try:
                d = v.get("d") if isinstance(v, dict) else v; fiyat[k] = d[-1][4]
            except Exception:
                pass
    sinir = (SIMDI.date() - datetime.timedelta(days=ESKIME)).isoformat()
    for k in sorted(kod):
        e = EH.get(k, {}); r = KR.get(k); h = {"e": EN[k]}
        T = [list(x) for x in e.get("k", []) if x[2] >= sinir] if ayni_yil else []
        for ku, (v, d) in HB.get(k, {}).items():
            if fiyat.get(k) and 0 < v < fiyat[k] * 0.6 and d >= sinir and not (ku == "İş Yatırım" and r and r.get("t")):
                kurum_ekle(T, ku, round(v, 4), d)
        if r and r.get("t"):
            kurum_ekle(T, "İş Yatırım", r["t"], BUGUN)
        if r and r.get("sifir"):                          # kurum tahminini sifira indirdi
            T = [x for x in T if x[0] != "İş Yatırım"]
        if T:
            h["k"] = sorted(T, key=lambda x: -x[1])
        o = r.get("o") if r else None
        if o is None and ayni_yil:
            o = e.get("o")
        if o is not None:
            h["o"] = o
        kp = K.get(k, {}); A = [x for x in kp.get("od", []) if (x[0] or "%d" % YIL)[:4] == str(YIL)]
        for p in (r or {}).get("plan", []):              # KAP'ta gorulmeyen planli odeme sirket kartindan
            if not any(x[0] and abs((datetime.date.fromisoformat(x[0]) - datetime.date.fromisoformat(p[0])).days) <= 10 for x in A):
                A.append(p)
        if not A and not r and ayni_yil and e.get("a"):
            A = e["a"]
        if A:
            h["a"] = sorted(A, key=lambda x: x[0] or "9")
        if kp.get("yok", "")[:4] == str(YIL):
            h["y"] = kp["yok"]
        if not T and ((r and r.get("sifir")) or (not r and ayni_yil and e.get("s"))):
            h["s"] = 1
        if fiyat.get(k) or e.get("f"):
            h["f"] = fiyat.get(k) or e["f"]
        g = BUGUN if r else e.get("g")                    # kartin en son okundugu gun
        if g:
            h["g"] = g
        SON[k] = h
    z = SIMDI.strftime("%Y-%m-%d %H:%M")
    KON["ozet"] = {"hisse": len(kod), "kart_okunan": sum(1 for r in KR.values() if r), "tahmini_olan": sum(1 for h in SON.values() if h.get("k")), "tahmin_sayisi": sum(len(h.get("k", [])) for h in SON.values()), "aciklanan": sorted(k for k, h in SON.items() if h.get("a"))}
    json.dump({"guncel": z, "yil": YIL, "kapSon": KS, "kapNo": NO, "kap": K, "hisse": SON}, open("temettu-tahmin.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    json.dump(dict(KON, guncel=z), open("temettu-tahmin-kontrol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, sort_keys=True)
    print(KON["ozet"], {k: v for k, v in KON["kap"].items() if k != "bildirim"}, KON["haber"])


if __name__ == "__main__":
    ana()
