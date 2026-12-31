# Aracı kurumlarin hedef fiyat ve onerileri (BIST 100). Yapay zeka KULLANILMAZ.
# Kaynak: Rota Borsa "hedef fiyat" kategorisindeki GUNLUK ve HAFTALIK toplu listeler (WordPress API). Tek hisselik yazilar alinmaz: eski hedefleri de yazabilir.
# Kurallar: kurum + hisse kodu + "hedef fiyat X TL" ayni kayitta gecmeli; kurumu belli olmayan kayit ALINMAZ (kontrol dosyasina yazilir).
#   Ayni kurumun yeni hedefi eskisinin yerine gecer; hedeften sonra bedelsiz bolunme olduysa o hedef gosterilmez; 180 gunden eski hedef silinir.
#   Kaynak okunamazsa ONCEKI liste aynen korunur, yalniz fiyatlar tazelenir.
# Cikti: hedef.json (panel) + hedef-kontrol.json (nedenleri)
import json, re, time, html, datetime, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36", "Accept-Language": "tr-TR,tr"}
SIMDI = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)
API = "https://rotaborsa.com/wp-json/wp/v2/posts?categories=18608&after=%sT00:00:00&per_page=20&page=%d&_fields=date,slug,content"
AYL = "ocak subat mart nisan mayis haziran temmuz agustos eylul ekim kasim aralik".split()
ESKIME = 180
KURUM = ["Ahlatcı Yatırım", "Ak Yatırım", "A1 Capital", "Alnus Yatırım", "ALB Yatırım", "Anadolu Yatırım", "Ata Yatırım", "Bank of America", "BofA", "Barclays", "Bizim Menkul", "BGC Partners", "BNP Paribas", "Burgan Yatırım", "BulBank", "Citi", "Colendi Menkul", "Deniz Yatırım", "Deutsche Bank", "Dinamik Yatırım", "Garanti BBVA Yatırım", "Gedik Yatırım", "Global Menkul", "Goldman Sachs", "Halk Yatırım", "HSBC", "ICBC Yatırım", "İnfo Yatırım", "İntegral Yatırım", "İş Yatırım", "JPMorgan", "Kuveyt Türk Yatırım", "Marbaş Menkul", "Meksa Yatırım", "Morgan Stanley", "Osmanlı Yatırım", "Oyak Yatırım", "PhillipCapital", "Piramit Menkul", "QNB İnvest", "Şeker Yatırım", "Strateji Menkul", "Tacirler Yatırım", "Tera Yatırım", "TEB Yatırım", "UBS", "Ünlü & Co", "Vakıf Yatırım", "Wood & Company", "Yapı Kredi Yatırım", "Yatırım Finansman", "Ziraat Yatırım", "ING", "Trive Yatırım", "Pusula Yatırım", "InvestAZ", "Allbatross Yatırım", "Ikon Menkul"]


def norm(s):
    s = html.unescape(s).replace("İ", "i").replace("I", "i").replace("ı", "i").lower()
    for a, b in zip("çğöşüâî", "cgosuai"):
        s = s.replace(a, b)
    return re.sub(r"\s+", " ", re.sub(r"[̀-ͯ]", "", s)).strip()


KAD = {norm(k): k for k in KURUM}
KAD.update({"bofa": "Bank of America", "j.p. morgan": "JPMorgan", "jp morgan": "JPMorgan", "qnb invest": "QNB İnvest", "qnb yatirim": "QNB İnvest", "phillip capital": "PhillipCapital", "garanti bbva": "Garanti BBVA Yatırım",
            "garanti yatirim": "Garanti BBVA Yatırım", "unlu&co": "Ünlü & Co", "unlu &co": "Ünlü & Co", "unlu& co": "Ünlü & Co", "unlu ve co": "Ünlü & Co", "unlu & co": "Ünlü & Co", "denizyatirim": "Deniz Yatırım", "is yatirim": "İş Yatırım", "seker invest": "Şeker Yatırım", "citigroup": "Citi"})
KRE = re.compile(r"(?<![a-z0-9])(" + "|".join(re.escape(k) for k in sorted(KAD, key=len, reverse=True)) + r")(?![a-z0-9])")
OGE = re.compile(r"<(h2|h3|h4|p|li|table)\b[^>]*>(.*?)</\1>", re.S | re.I)
GUN = re.compile(r"(?:^|[^\d-])(\d{1,2}) (%s)\b" % "|".join(AYL))
HAFTA = re.compile(r"\d{1,2}(?: \w+)? ?- ?(\d{1,2}) (%s) haftasi" % "|".join(AYL))
ANA = {"YKBNK": "Yapı Kredi Yatırım", "GARAN": "Garanti BBVA Yatırım", "ISCTR": "İş Yatırım", "AKBNK": "Ak Yatırım", "VAKBN": "Vakıf Yatırım", "HALKB": "Halk Yatırım"}   # kurum kendi bankasina oneri vermez: boyle kayit banka adinin kurum sanilmasidir, ALINMAZ
KOD = re.compile(r"\(([A-Z][A-Z0-9]{3,5})\)")
SAYI = r"(\d{1,3}(?:\.\d{3})+,\d+|\d+,\d+|\d{1,3}(?:\.\d{3})+(?!\d)|\d+\.\d{1,2}(?!\d)|\d+)"


def oku(url, n=4):
    for i in range(n):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read().decode("utf-8", "replace")
        except Exception:
            if i == n - 1:
                raise
            time.sleep(8 * (i + 1))


def duz(m):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<!--.*?-->", " ", m, flags=re.S)))).strip()


def sayi(s):
    if re.fullmatch(r"\d+\.\d{1,2}", s):                 # 365.09 = 365,09
        return float(s)
    return float(s.replace(".", "").replace(",", "."))


def oneri(s):
    n = norm(s)
    if re.search(r"endeks\w* (?:alti|altinda)|\bsat\b|\bazalt|underperform|\bsell\b", n):
        return "s"
    if re.search(r"\btut\b|notr|paralel|\bkoru\b|neutral|\bhold\b", n):
        return "t"
    if re.search(r"\bal\b|endeks\w* (?:ustu|uzeri|uzerinde)|\bekle\b|\bartir\b|outperform|\bbuy\b|agirligini artir", n):
        return "a"
    return ""


def tarih(g, ay, yayin):
    a = AYL.index(ay) + 1; y = int(yayin[:4]) - (1 if a > int(yayin[5:7]) else 0)
    try:
        d = datetime.date(y, a, int(g)).isoformat()
    except ValueError:
        return None
    return d if d <= yayin else None


def coz(icerik, yayin):
    """yazi -> [(kod, kurum, hedef, oneri, gun, eski|None)], [atlanan]"""
    t0 = norm(duz(icerik))
    if not re.search(r"araci kurumlardan \S+ hisse sened\w+ icin hedef fiyat", t0):
        return None, []                                   # toplu liste degil
    bas = t0[:t0.index("araci kurumlardan")]
    h = list(HAFTA.finditer(bas)); g = list(GUN.finditer(bas))
    gun = (tarih(h[-1].group(1), h[-1].group(2), yayin) if h else tarih(g[-1].group(1), g[-1].group(2), yayin) if g else None) or yayin
    kod = kurum = None; R = []; A = []
    for m in OGE.finditer(icerik):
        et, ic = m.group(1).lower(), m.group(2); d = duz(ic)
        if not d:
            continue
        if et in ("h2", "h3", "h4"):
            kurum = None; k = KOD.findall(d); x = re.fullmatch(r"(\d{1,2}) (%s)(?: \w+)?" % "|".join(AYL), norm(d))
            if x:
                gun = tarih(x.group(1), x.group(2), yayin) or gun; kod = None
            else:
                kod = k[-1] if k else None
        elif et == "table":
            for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", ic, re.S | re.I):
                c = [duz(x) for x in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", tr, re.S | re.I)]
                if len(c) < 2 or norm(c[0]).startswith("araci kurum"):
                    continue
                s = re.fullmatch(SAYI + r"\s*(?:TL|₺)?", c[1])
                if not kod or not s:
                    A.append(" | ".join([kod or "?"] + c)[:120]); continue
                b = KRE.search(norm(c[0]))
                if not b and not re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]{2}", c[0]):
                    A.append(" | ".join([kod] + c)[:120]); continue
                R.append((kod, KAD[b.group(1)] if b else c[0][:40], sayi(s.group(1)), oneri(c[2]) if len(c) > 2 else "", gun, None))
        else:
            n = norm(d); k = KOD.search(d) or re.match(r"([A-Z][A-Z0-9]{3,5}) için", d) or (re.match(r"(?=TÜPRAŞ)()", d)); b = KRE.search(n[:n.find("(")] if k and "(" in n else n)
            hf = re.search(r"hedef fiyat\w*\s+(?:%s\s*TL\s*[’'`´]?\s*den\s+)?%s\s*TL" % (SAYI, SAYI), d, re.I)
            if k and hf:
                # tek hisselik cumle: kurum cumlenin basinda; listede: liste oncesindeki giris cumlesinde
                ku = (kurum if et == "li" else None) or (KAD[b.group(1)] if b and n.find(b.group(1)) < 4 else None)
                son = d[hf.end():]; i = norm(son).find("tavsiye"); on = ""
                if i >= 0:
                    q = re.findall(r"[“\"«]([^”\"»]+)[”\"»]", son); on = oneri(q[-1]) if q else oneri(re.sub(r"olarak.*", "", son[son.lower().find("tavsiye"):]))
                if ku:
                    R.append((k.group(1) or "TUPRS", ku, sayi(hf.group(2)), on, gun, sayi(hf.group(1)) if hf.group(1) else None))
                else:
                    A.append(d[:120])
            elif et == "p":
                if b and re.search(r"hedef fiyat|portfoy|strateji|rapor", n):
                    kurum = KAD[b.group(1)]
                    g = GUN.search(n)
                    if g and tarih(g.group(1), g.group(2), yayin):
                        gun = tarih(g.group(1), g.group(2), yayin)
                elif re.search(r"hedef fiyat", n) and len(n) < 200 and not k:
                    kurum = None                          # yeni bir liste basliyor ama kurumu taninmiyor
            elif et == "li" and re.search(r"hedef fiyat", n):
                A.append(d[:120])
    return R, A


def fark(a, b):
    return (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days


def isle(H, r):
    """kaydi listeye isler; degistiyse True"""
    kod, ku, h, on, gun, eski = r
    L = H.setdefault(kod, []); o = next((q for q in L if q[0] == ku), None)
    if o:
        ayni = abs(o[1] - h) < 0.005
        if ayni and abs(fark(o[3], gun)) <= 7:            # gunluk ve haftalik listede ayni hedef: ilk (kesin) gun kalir
            g = min(o[3], gun); on = o[2] or on; e = eski or (o[4] if len(o) > 4 else None)
        elif gun == o[3]:                                 # ayni gun farkli deger: kaynaktaki son yazi gecerli
            g = gun; e = eski or (o[4] if len(o) > 4 else None)
        elif gun < o[3]:
            if len(o) < 5 and not ayni:    # sonradan bulunan onceki hedef
                e = h; h, on, g = o[1], o[2], o[3]
            else:
                return False
        else:
            g = gun; e = eski or (o[1] if not ayni else (o[4] if len(o) > 4 else None))
        L.remove(o)
    else:
        g = gun; e = eski
    y = [ku, h, on, g] + ([e] if e and abs(e - h) > 0.005 and 1 / 2.5 <= h / e <= 2.5 else [])
    L.append(y)
    return y != o


def bolunme(kod, gun):
    """gun'den sonra bedelsiz bolunme oldu mu; okunamazsa None"""
    try:
        import borsapy as bp
        x = bp.Ticker(kod).splits
        if x is None:
            return False
        return any(gun < str(r.get("Date"))[:10] <= SIMDI.date().isoformat() and (float(r.get("BonusFromCapital") or 0) + float(r.get("BonusFromDividend") or 0)) > 0 for r in x.reset_index().to_dict("records"))
    except Exception:
        return None


def yukle(ad, bos):
    try:
        return json.load(open(ad, encoding="utf-8"))
    except Exception:
        return bos


def ana():
    KON = {"guncel": SIMDI.strftime("%Y-%m-%d %H:%M"), "yazi": {}, "atlanan": [], "bolunme": [], "uyumsuz": []}
    E = yukle("hedef.json", {}); B = yukle("bist100.json", {})
    FY = {}
    for k, v in (B.get("stocks") or {}).items():
        d = v.get("d") if isinstance(v, dict) else v
        if d and d[-1][4]:
            FY[k] = d[-1][4]
    EH = E.get("hisse") or {}
    evren = set(B.get("liste") or []) or set(EH)
    H = {}
    for k, v in EH.items():                               # eski kayitlar da ayni ad ve kurallarla gecer
        for q in v["k"]:
            b = KRE.fullmatch(norm(q[0])); q = [KAD[b.group(1)] if b else q[0]] + list(q[1:])
            if ANA.get(k) != q[0] and not any(z[0] == q[0] and z[3] >= q[3] for z in H.get(k, [])):
                H[k] = [z for z in H.get(k, []) if z[0] != q[0]] + [q]
    bas = (SIMDI.date() - datetime.timedelta(days=12 if E.get("dolu") else 45)).isoformat()
    ok = False; Y = []
    for s in range(1, 40):
        try:
            L = json.loads(oku(API % (bas, s)))
            if not isinstance(L, list):
                raise ValueError("beklenmeyen yanit")
            ok = True; Y += L
        except Exception as e:
            if "400" not in str(e):                       # 400 = sayfa bitti
                KON["hata"] = "sayfa %d: %s" % (s, str(e)[:150]); ok = ok and False
            break
        if len(L) < 20:
            break
    yeni = 0; toplu = 0
    for x in sorted(Y, key=lambda x: x["date"]):          # eskiden yeniye
        R, A = coz(x["content"]["rendered"], x["date"][:10])
        if R is None:
            continue
        toplu += 1; n = 0
        for r in R:
            if r[0] not in evren or ANA.get(r[0]) == r[1]:
                continue
            f = FY.get(r[0])
            if f and not 0.3 <= r[2] / f <= 5:
                KON["uyumsuz"].append("%s %s %s (fiyat %s)" % (r[0], r[1], r[2], f)); continue
            n += 1; yeni += isle(H, r)
        KON["yazi"][x["slug"][:80]] = "%s · %d kayit, BIST 100: %d" % (x["date"][:10], len(R), n); KON["atlanan"] += A
    sin = (SIMDI.date() - datetime.timedelta(days=ESKIME)).isoformat(); C = {}
    for k in sorted(H):
        L = [q for q in H[k] if q[3] >= sin]
        if k not in evren or not L:
            continue
        if bolunme(k, min(q[3] for q in L)):
            D = [q for q in L if bolunme(k, q[3])]
            KON["bolunme"] += ["%s %s %s" % (k, q[0], q[3]) for q in D]; L = [q for q in L if q not in D]
        f = FY.get(k) or (EH.get(k) or {}).get("f")
        if L and f:
            C[k] = {"f": f, "k": sorted(L, key=lambda q: (q[3], q[0]), reverse=True)}
    KON["ozet"] = {"yazi": len(Y), "toplu_liste": toplu, "degisen": yeni, "hisse": len(C), "hedef": sum(len(v["k"]) for v in C.values()), "al": sum(q[2] == "a" for v in C.values() for q in v["k"]), "tut": sum(q[2] == "t" for v in C.values() for q in v["k"])}
    KON["atlanan"] = KON["atlanan"][:60]
    if len(C) < 0.8 * len(EH):
        KON["hata"] = "liste beklenmedik kadar kisaldi (%d -> %d), onceki korundu" % (len(EH), len(C)); C = EH; ok = False
    json.dump({"guncel": KON["guncel"] if ok else E.get("guncel", KON["guncel"]), "dolu": 1 if (ok and toplu) or E.get("dolu") else 0, "hisse": C}, open("hedef.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(KON, open("hedef-kontrol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(KON["ozet"], KON.get("hata", ""))


if __name__ == "__main__":
    ana()
