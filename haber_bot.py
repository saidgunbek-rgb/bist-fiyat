#!/usr/bin/env python3
"""Haber botu: guvenilir kaynaklarin RSS basliklarini okur, haber.json yazar. Yatirim Uzmani bu dosyayi kullanir.
Kurallar:
 - Buyuk olay ancak en az 3 AYRI YAYIN GRUBU ayni seyi OLMUS olarak yazdiysa kaydedilir (iddia, ihtimal, uyari, cagri sayilmaz).
 - Yalniz baslik, kaynak, saat ve baglanti tutulur; yorum eklenmez.
 - Bir kaynak acilmazsa digerleriyle devam edilir; durum haber-kontrol.json'a yazilir.
Calisma: haber.yml bu dosyayi uzun sure acik tutar, 4-10 dakikada bir okur; is bitince siradaki baslar."""
import concurrent.futures as cf, datetime as dt, email.utils, html, json, os, re, subprocess, sys, time, urllib.request
import xml.etree.ElementTree as ET

# ad, yayin grubu, dil, adresler (ilki acilmazsa sonraki denenir)
KAYNAK = [
    ("AA", "aa", "tr", ["https://www.aa.com.tr/tr/rss/default?cat=guncel"]),
    ("TRT Haber", "trt", "tr", ["https://www.trthaber.com/sondakika_articles.rss", "https://www.trthaber.com/sondakika.rss"]),
    ("NTV", "ntv", "tr", ["https://www.ntv.com.tr/son-dakika.rss", "https://www.ntv.com.tr/gundem.rss"]),
    ("NTV Dünya", "ntv", "tr", ["https://www.ntv.com.tr/dunya.rss"]),
    ("Habertürk", "ht", "tr", ["https://www.haberturk.com/rss", "https://www.haberturk.com/rss/manset.xml"]),
    ("Bloomberg HT", "ht", "tr", ["https://www.bloomberght.com/rss/tum-haberler.xml", "https://www.bloomberght.com/rss"]),
    ("CNN Türk", "demiroren", "tr", ["https://www.cnnturk.com/feed/rss/all/news"]),
    ("Hürriyet", "demiroren", "tr", ["https://www.hurriyet.com.tr/rss/anasayfa", "https://www.hurriyet.com.tr/rss/gundem"]),
    ("Sözcü", "sozcu", "tr", ["https://www.sozcu.com.tr/feeds-rss-category-sozcu", "https://www.sozcu.com.tr/feeds-rss-category-gundem"]),
    ("Sabah", "sabah", "tr", ["https://www.sabah.com.tr/rss/sondakika.xml", "https://www.sabah.com.tr/rss/gundem.xml"]),
    ("TGRT Haber", "tgrt", "tr", ["https://www.tgrthaber.com/rss/manset"]),
    ("BBC Türkçe", "bbc", "tr", ["https://feeds.bbci.co.uk/turkce/rss.xml"]),
    ("DW Türkçe", "dw", "tr", ["https://rss.dw.com/rdf/rss-tur-all"]),
    ("Euronews", "euronews", "tr", ["https://tr.euronews.com/rss"]),
    ("BBC", "bbc", "en", ["https://feeds.bbci.co.uk/news/world/rss.xml"]),
    ("Al Jazeera", "aljazeera", "en", ["https://www.aljazeera.com/xml/rss/all.xml"]),
    ("Guardian", "guardian", "en", ["https://www.theguardian.com/world/rss"]),
    ("CNBC", "cnbc", "en", ["https://www.cnbc.com/id/100003114/device/rss/rss.html"]),
]
GRUP = {k[0]: k[1] for k in KAYNAK}
ONCE = ["AA", "NTV", "BBC Türkçe", "DW Türkçe", "Bloomberg HT", "Habertürk", "Euronews", "NTV Dünya", "CNN Türk", "Hürriyet", "TRT Haber", "Sözcü", "Sabah", "TGRT Haber"]
ESIK, PENCERE, SAKLA = 3, 6, 48          # en az grup, olay penceresi (saat), baslik saklama (saat)
SURE = int(os.environ.get("HABER_SURE", "19800"))
CIKTI, KONTROL = "haber.json", "haber-kontrol.json"
TZ = dt.timezone(dt.timedelta(hours=3))
YASAK = re.compile(r"BATIREL")
# spor, magazin, hava durumu ve asayis haberleri gundeme alinmaz
DISI = re.compile(r"\b(MAC|MACI|GOL|LIG|LIGI|LIGDE|FENERBAHCE|GALATASARAY|BESIKTAS|TRABZONSPOR|TRANSFER|TEKNIK DIREKTOR|FUTBOL|BASKETBOL|VOLEYBOL|VOLE|UEFA|FIFA|DIZI|DIZISI|DIZININ|FILM|OYUNCU|SARKICI|MAGAZIN|BURC|BURCLAR|ASTROLOJI|HAVA DURUMU|METEOROLOJI|YEMEK|TARIFI|SEVGILI|DUGUN|CINAYET|BICAKLI|KAVGA|TRAFIK KAZASI|KAZA|KAZADA|UYUSTURUCU|CEZAEVI|SAMPIYON|REAL MADRID|BARCELONA|SAKATLAN\w*|MILLI TAKIM|SAYISAL LOTO|SUPER LOTO|CILGIN SAYISAL|PIYANGO|KPSS|YKS|SINAV|KIMDIR|KAC YASINDA)\b")
BELIRSIZ = re.compile(r"IDDIA|IHTIMAL|OLASI|MUHTEMEL|HAZIRLIK|HAZIRLAN|UYARI|UYARDI|TEHDIT|CAGRI|CAGRISI|PLANI|PLANLIYOR|SENARYO|MASADA|GORUSME|GORUSUYOR|MUZAKERE|TEKLIF|BEKLENIYOR|BEKLENTI|TAHMIN|YALANLA|OLABILIR|EDEBILIR|YAPABILIR|VURABILIR|SALDIRABILIR|\bM[IU]\b|ANKET|YIL ONCE|YIL DONUMU|TARIHTE|MIYDI|\bAMA\b|REDDET|ALARM|OLURSA|EDERSE|TATBIKAT|KOSUL|SART|ENGELLE|ONLENDI|DURDURUL|ERTELE|HAZIR\b|KAPIDA|GUNDEMDE")
BELIRSIZ_EN = re.compile(r"\b(MAY|MIGHT|COULD|WOULD|WARN|WARNS|THREAT|THREATENS|THREATENED|CALLS|CALL|URGES|TALKS|PLAN|PLANS|IF|CONSIDER|CONSIDERS|CONSIDERING|WEIGHS|EXPLAINED|ANALYSIS|HOW|WHY|WHAT|WHO|PROPOSAL|PROPOSES|HOPES|POSSIBLE|EXPECTED|FEARS|BREAKS|COLLAPSES|COLLAPSED|VIOLATED|VIOLATIONS?|REJECTS?|DENIES)\b|\?")
ULKE = {"IRAN": r"\bIRAN\w*|TAHRAN|\bTEHRAN", "ISRAIL": r"ISRAIL\w*|\bISRAELI?\b|TEL AVIV", "ABD": r"\bABD\b|AMERIKA\w*|\bTRUMP\b|PENTAGON|CENTCOM", "TURKIYE": r"TURKIYE\w*|\bTSK\b|\bTURKEY\b|TURK (ASKER|GEMI|UCA|IHA|USS)", "RUSYA": r"RUSYA\w*|\bRUS\b|RUSLAR|\bRUSSIA\w*|MOSKOVA|PUTIN", "UKRAYNA": r"UKRAYNA\w*|\bUKRAIN\w*|\bKIEV|\bKYIV", "CIN": r"\bCIN\b|\bCINDE\w*|\bCININ\b|\bCHINA\b|PEKIN", "TAYVAN": r"TAYVAN\w*|TAIWAN\w*", "YUNANISTAN": r"YUNANISTAN\w*|\bGREECE\b", "NATO": r"\bNATO\b", "HINDISTAN": r"HINDISTAN\w*|\bINDIA\b", "PAKISTAN": r"PAKISTAN\w*"}
ULKE = {k: re.compile(v) for k, v in ULKE.items()}
TRAD = {"IRAN": "İran", "ISRAIL": "İsrail", "ABD": "ABD", "TURKIYE": "Türkiye", "RUSYA": "Rusya", "UKRAYNA": "Ukrayna", "CIN": "Çin", "TAYVAN": "Tayvan", "YUNANISTAN": "Yunanistan", "NATO": "NATO", "HINDISTAN": "Hindistan", "PAKISTAN": "Pakistan"}
IL = re.compile(r"\b(ADANA|ADIYAMAN|AFYON\w*|AGRI|AMASYA|ANKARA|ANTALYA|ARTVIN|AYDIN|BALIKESIR|BILECIK|BINGOL|BITLIS|BOLU|BURDUR|BURSA|CANAKKALE|CANKIRI|CORUM|DENIZLI|DIYARBAKIR|DUZCE|EDIRNE|ELAZIG|ERZINCAN|ERZURUM|ESKISEHIR|GAZIANTEP|GIRESUN|HAKKARI|HATAY|ISPARTA|MERSIN|ISTANBUL|IZMIR|KARS|KASTAMONU|KAYSERI|KIRSEHIR|KOCAELI|KONYA|KUTAHYA|MALATYA|MANISA|KAHRAMANMARAS|MARDIN|MUGLA|MUS|NEVSEHIR|NIGDE|ORDU|RIZE|SAKARYA|SAMSUN|SIIRT|SINOP|SIVAS|TEKIRDAG|TOKAT|TRABZON|TUNCELI|SANLIURFA|USAK|VAN|YOZGAT|ZONGULDAK|BARTIN|IGDIR|YALOVA|KARABUK|KILIS|OSMANIYE|SIRNAK|MARMARA)(DA|DE|TA|TE|DAKI|DEKI|TAKI|TEKI)?\b")
VUR = re.compile(r"SALDIRDI|SALDIRIYA UGRADI|SALDIRI\w* .*(HAYATINI KAYBETTI|KISI OLDU|YARALANDI|YASAMINI YITIRDI)|SALDIRIYOR|SALDIRI BASLAT|SALDIRILAR\w* (BASLA|SURUYOR|DEVAM)|(SALDIRI|HAREKAT|OPERASYON)\w* (DUZENLE|BASLA|GERCEKLES)|\bVURDU|VURULDU|VURUYOR|BOMBALA|FUZE (FIRLAT|ATTI|ATESLE)|SAVAS ILAN|ISGAL ETTI|SAVAS\w* (BASLADI|YENIDEN)|HEDEF ALINDI|HEDEF ALDI|MISILLEME (YAPTI|BASLAT)")
VUR_EN = re.compile(r"\b(STRIKES?|STRUCK|ATTACKS?|ATTACKED|BOMBS?|BOMBED|BOMBING|LAUNCH(ES|ED)?|INVADES?|INVADED|HITS?|WAR)\b")
SUREN = {("RUSYA", "UKRAYNA")}           # yillardir suren savas: gunluk saldirilari "yeni buyuk olay" sayilmaz
ATES = re.compile(r"ATESKES\w* (ILAN|YURURLUGE|ANLASMA\w* (SAGLAN|IMZALAN|VARILDI)|SAGLANDI|KABUL ETTI|BASLADI|UZLAS|UZATILDI)|ATESKES\w*.*(ILAN ETTI|ILAN EDILDI|YURURLUGE GIRDI|KABUL ETTI|UZLASTI|ANLASTI|SAGLANDI)|(BARIS|ATESKES) ANLASMASI\w* (IMZALANDI|SAGLANDI)")
ATES_EN = re.compile(r"CEASEFIRE.*(AGREED|TAKES EFFECT|BEGINS|ANNOUNCED|IN EFFECT|IN PLACE)|(AGREE|AGREES|ANNOUNCES?|REACH|ACCEPTS?) .*CEASEFIRE|PEACE DEAL (SIGNED|REACHED)")


def nm(s):
    s = s.replace("’", " ").replace("'", " ")
    s = s.translate(str.maketrans("çğıöşüâîûÇĞİIÖŞÜÂÎÛ", "CGIOSUAIUCGIIOSUAIU")).upper()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9?.,% ]", " ", s)).strip()


def zaman(x):
    if not x:
        return None
    x = x.strip()
    for f in (lambda: email.utils.parsedate_to_datetime(x), lambda: dt.datetime.fromisoformat(x.replace("Z", "+00:00"))):
        try:
            d = f()
            return d if d.tzinfo else d.replace(tzinfo=TZ)
        except Exception:
            pass
    return None


def cozumle(b):
    """RSS, RDF ve Atom: [(baslik, baglanti, zaman)]"""
    b = b.lstrip(b"\xef\xbb\xbf \r\n\t")
    try:
        kok = ET.fromstring(b)
    except ET.ParseError:
        kok = ET.fromstring(re.sub(rb"&(?!#?\w+;)", b"&amp;", re.sub(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]", b"", b)))
    y = lambda t: t.rsplit("}", 1)[-1]
    R = []
    for o in kok.iter():
        if not isinstance(o.tag, str) or y(o.tag) not in ("item", "entry"):
            continue
        a = {}
        for c in o:
            k = y(c.tag)
            if k == "link":
                a.setdefault("link", (c.text or "").strip() or c.get("href") or "")
            elif k in ("title", "pubDate", "date", "published", "updated"):
                a.setdefault(k, "".join(c.itertext()).strip())
        t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html.unescape(html.unescape(a.get("title", ""))))).strip()
        if t:
            R.append((t, a.get("link", ""), zaman(a.get("pubDate") or a.get("published") or a.get("date") or a.get("updated"))))
    return R


def oku(k):
    ad, _, dil, url = k
    son = ""
    for u in url:
        try:
            t0 = time.time()
            r = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (compatible; GNBK-haber/1.0)", "Accept": "application/rss+xml, application/xml, text/xml, */*", "Origin": "https://saidgunbek-rgb.github.io"})
            with urllib.request.urlopen(r, timeout=15) as c:
                b, izin = c.read(4000000), c.headers.get("Access-Control-Allow-Origin")
            L = cozumle(b)
            if L:
                z = [x[2] for x in L if x[2]]
                return ad, dil, L, {"ok": 1, "n": len(L), "son": max(z).astimezone(TZ).strftime("%d.%m %H:%M") if z else None, "sn": round(time.time() - t0, 1), "izin": izin, "adres": u}
            son = "bos liste"
        except Exception as e:
            son = "%s: %s" % (type(e).__name__, str(e)[:90])
    return ad, dil, [], {"ok": 0, "hata": son}


def siniflar(t, dil):
    """Basligin anlattigi OLMUS buyuk olaylar: [anahtar]. Belirsizlik varsa bos."""
    s, en, R = nm(t), dil == "en", []
    if en:
        s = re.sub(r"\bUS\b|\bU\.S\.?|\bUNITED STATES\b", "ABD", nm(re.sub(r"\bU\.?S\.?(?=\W|$)", "United States", t)))
    if (BELIRSIZ_EN if en else BELIRSIZ).search(s) or (not en and "?" in t):
        return R
    u = [k for k, r in ULKE.items() if r.search(s)]
    if (ATES_EN if en else ATES).search(s):
        ana = [x for x in ("IRAN", "UKRAYNA", "ISRAIL", "TAYVAN") if x in u]
        if ana:
            return ["ateskes:" + ana[0]]
        return R
    if "IRAN" in u and ("ABD" in u or "ISRAIL" in u) and (VUR_EN if en else VUR).search(s):
        return ["savas:IRAN"]
    if (VUR_EN if en else VUR).search(s):
        if "TURKIYE" in u and re.search(r"TURKIYE\w* (SALDIR|VUR)|TURKIYEYE (SALDIR|FUZE)|SAVAS ILAN", s):
            R.append("savas:TURKIYE")
        elif {"CIN", "TAYVAN"} <= set(u):
            R.append("savas:TAYVAN")
        elif "NATO" in u and "RUSYA" in u:
            R.append("savas:NATO")
        elif {"HINDISTAN", "PAKISTAN"} <= set(u):
            R.append("savas:HINDISTAN")
        elif {"RUSYA", "UKRAYNA"} <= set(u):
            R.append("savas:UKRAYNA")
    m = re.search(r"(\d)[.,](\d)", s)
    if "DEPREM" in s and m and 6 <= float(m.group(1) + "." + m.group(2)) < 9 and IL.search(s):
        R.append("deprem:TR")
    if re.search(r"FAIZ", s) and re.search(r"INDIRDI|ARTIRDI|YUKSELTTI|DUSURDU|SABIT (TUTTU|BIRAKTI)|PAS GECTI|DEGISTIRMEDI", s):
        y = "indirim" if re.search(r"INDIRDI|DUSURDU", s) else "artis" if re.search(r"ARTIRDI|YUKSELTTI", s) else "sabit"
        if re.search(r"TCMB|(?<!AVRUPA )(?<!INGILTERE )(?<!JAPONYA )\bMERKEZ BANKASI\b", s) and not re.search(r"AVRUPA|INGILTERE|JAPONYA|RUSYA|ISVICRE|\bABD\b|BANKASI BASKANI", s):
            R.append("tcmb:" + y)
        elif re.search(r"\bFED\b", s):
            R.append("fed:" + y)
    if re.search(r"MOODY|FITCH|STANDARD (AND )?POOR|\bS P\b", s) and "TURKIYE" in u and "NOT" in s:
        y = "artis" if re.search(r"ARTIRDI|YUKSELTTI", s) else "indirim" if re.search(r"DUSURDU|INDIRDI", s) else None
        if y:
            R.append("not:" + y)
    if "YAPTIRIM" in s and re.search(r"TURKIYEYE|TURKIYE YE", s) and re.search(r"KARARI ALDI|UYGULAYACAK|ACIKLADI|GETIRDI|BASLATTI|ONAYLA", s):
        R.append("yaptirim:TR")
    if re.search(r"GUMRUK VERGI|TARIFE", s) and "ABD" in u and re.search(r"ACIKLADI|IMZALADI|GETIRDI|ARTIRDI|YURURLUGE GIRDI|DUYURDU", s):
        R.append("tarife:ABD")
    if re.search(r"ERKEN SECIM\w* (KARARI ALINDI|TARIHI BELLI|ILAN)|SECIM KARARI (ALINDI|RESMI GAZETE)", s):
        R.append("secim:TR")
    return R


METIN = {"savas:IRAN": "İran’da savaş: ABD/İsrail ile İran arasında karşılıklı saldırılar yaşanıyor.", "savas:TURKIYE": "Türkiye’yi doğrudan ilgilendiren bir saldırı haberi var.", "savas:TAYVAN": "Çin ile Tayvan arasında saldırı haberleri var.", "savas:NATO": "Rusya ile NATO arasında saldırı haberleri var.", "savas:HINDISTAN": "Hindistan ile Pakistan arasında saldırı haberleri var.", "ateskes:IRAN": "İran savaşında ateşkes sağlandı.", "ateskes:UKRAYNA": "Rusya–Ukrayna savaşında ateşkes sağlandı.", "ateskes:ISRAIL": "İsrail’in taraf olduğu çatışmada ateşkes sağlandı.", "ateskes:TAYVAN": "Tayvan çatışmasında ateşkes sağlandı.", "deprem:TR": "Türkiye’de 6 ve üstü büyüklükte deprem oldu.", "tcmb:indirim": "Merkez Bankası faizi indirdi.", "tcmb:artis": "Merkez Bankası faizi artırdı.", "tcmb:sabit": "Merkez Bankası faizi değiştirmedi.", "fed:indirim": "Fed faizi indirdi.", "fed:artis": "Fed faizi artırdı.", "fed:sabit": "Fed faizi değiştirmedi.", "not:artis": "Türkiye’nin kredi notu yükseltildi.", "not:indirim": "Türkiye’nin kredi notu düşürüldü.", "yaptirim:TR": "Türkiye’ye yönelik yaptırım kararı haberi var.", "tarife:ABD": "ABD yeni gümrük vergisi açıkladı.", "secim:TR": "Erken seçim kararı haberi var."}
TUR = {"savas": "savas", "ateskes": "ateskes", "deprem": "deprem", "tcmb": "faiz", "fed": "abdfaiz", "not": "not", "yaptirim": "yaptirim", "tarife": "tarife", "secim": "secim"}
ILGI = re.compile(r"BORSA|BIST|DOLAR|EURO|ALTIN|GUMUS|FAIZ|ENFLASYON|MERKEZ BANKASI|TCMB|\bFED\b|PETROL|BRENT|DOGAL ?GAZ|EKONOMI|IHRACAT|IHALE|VERGI|ZAM|ASGARI UCRET|HAZINE|TUIK|KREDI|BANKA|SIRKET|YATIRIM|SANAYI|TARIFE|YAPTIRIM|IRAN|ISRAIL|RUSYA|UKRAYNA|HURMUZ|SAVAS|ATESKES|FUZE|SALDIR|NATO|TRUMP|PUTIN|ERDOGAN|SIMSEK|KARAHAN|MECLIS|KABINE|SECIM|DEPREM|THY|TURK HAVA YOLLARI|ASELSAN|TUPRAS|SAVUNMA|F 35|F 16|CIN\b|OPEC")
DUR = set("VE ILE ICIN BIR BU DA DE SON DAKIKA YENI GIBI DAHA COK EN OLARAK OLDU EDILDI ETTI NE KAC NASIL DEN DAN SONRA KADAR ISTE HABERI HABERLERI ACIKLAMA ACIKLAMASI ACIKLADI DEDI".split())


def kok(t):
    return {w[:5] for w in re.findall(r"[A-Z0-9]{3,}", nm(t)) if w not in DUR}


def gundem(B, simdi):
    """Ayni haberi anlatan basliklari toplar; en cok ayri grubun yazdiklari one gelir."""
    K = []
    for b in B:
        if b["d"] == "en" or not ILGI.search(nm(b["b"])) or DISI.search(nm(b["b"])) or simdi - b["_z"] > dt.timedelta(hours=18):
            continue
        k = kok(b["b"])
        if len(k) < 2:
            continue
        e = max(K, key=lambda c: len(c["k"] & k) / max(1, min(len(c["k"]), len(k))), default=None)
        o = len(e["k"] & k) if e else 0
        if o >= 3 and o / min(len(e["k"]), len(k)) >= .5 or o == 2 and min(len(e["k"]), len(k)) <= 3:
            e["L"].append(b)
        else:
            K.append({"k": k, "L": [b]})
    R = []
    for c in K:
        g = {GRUP[x["k"]] for x in c["L"]}
        if len(g) < 2:
            continue
        L = [x for x in c["L"] if not re.search(r"KATIL|SIYONIST|SOK|FLAS|BOMBA GIBI", nm(x["b"]))] or c["L"]
        t = min(L, key=lambda x: (ONCE.index(x["k"]) if x["k"] in ONCE else 99, -x["_z"].timestamp()))
        R.append({"b": t["b"], "k": t["k"], "l": t["l"], "z": t["z"], "n": len(g), "_s": max(x["_z"] for x in c["L"])})
    R.sort(key=lambda r: (-(r["n"] - (simdi - r["_s"]).total_seconds() / 3600 / 4), r["b"]))
    for r in R:
        r.pop("_s")
    return R[:12]


def olaylar(B, eski, simdi):
    O, ES = [], {o["id"]: o for o in eski}
    A = {}
    for b in B:
        for s in b["s"]:
            A.setdefault(s, []).append(b)
    for s, L in A.items():
        if s == "savas:UKRAYNA":
            continue
        y = [b for b in L if simdi - b["_z"] <= dt.timedelta(hours=PENCERE)]
        g = {GRUP[b["k"]] for b in y}
        o = ES.get(s)
        if len(g) < ESIK and not o:
            continue
        sonu = max(b["_z"] for b in L)
        if not o:
            # esigin asildigi olayin ilk basligi
            o = {"id": s, "tur": TUR[s.split(":")[0]], "metin": METIN[s], "ilk": min(b["_z"] for b in y).isoformat(timespec="minutes")}
        o = dict(o)
        o["son"] = max(sonu.isoformat(timespec="minutes"), o.get("son", "")) if len(g) >= ESIK or sonu.isoformat(timespec="minutes") > o.get("son", "") else o["son"]
        if y:
            t, gor = [], set()
            for b in sorted(y, key=lambda b: (b["d"] == "en", ONCE.index(b["k"]) if b["k"] in ONCE else 99, -b["_z"].timestamp())):
                if GRUP[b["k"]] not in gor:
                    gor.add(GRUP[b["k"]]); t.append({"b": b["b"], "k": b["k"], "l": b["l"], "z": b["z"]})
            o["haber"], o["n"] = t[:5], max(len(g), 1)
        ES[s] = o
    for s, o in ES.items():
        yas = simdi - dt.datetime.fromisoformat(o["son"])
        if yas <= dt.timedelta(days=4 if o["tur"] in ("savas", "ateskes") else 7):
            O.append(o)
    # ayni savasta ateskes varsa savas kaydi kapanir. Ateskes haberlerinde eski saldirilar da anilir; bu yuzden savasa donmek icin
    # ateskesten en az 3 saat sonra, son 3 saatte 3+ grubun saldiri yazmasi ve bunun ateskes yazanlardan cok olmasi gerekir
    g3 = lambda a: len({GRUP[b["k"]] for b in A.get(a, []) if simdi - b["_z"] <= dt.timedelta(hours=3)})
    for o in [x for x in O if x["tur"] == "ateskes"]:
        sv = "savas:" + o["id"].split(":")[1]
        x = next((x for x in O if x["id"] == sv), None)
        if x:
            yeniden = simdi - dt.datetime.fromisoformat(o["ilk"]) > dt.timedelta(hours=3) and g3(sv) >= ESIK and g3(sv) > g3(o["id"])
            O.remove(o if yeniden else x)
    return sorted(O, key=lambda o: o["son"], reverse=True)


def tur_at(veri):
    simdi = dt.datetime.now(TZ)
    with cf.ThreadPoolExecutor(8) as h:
        S = list(h.map(oku, KAYNAK))
    B, gor = [], set()
    for b in veri.get("basliklar", []):
        b = dict(b); b["_z"] = dt.datetime.fromisoformat(b["z"]); b["s"] = b.get("s", []); B.append(b); gor.add((b["k"], b["b"]))
    for ad, dil, L, _ in S:
        for t, l, z in L[:80]:
            if (ad, t) in gor or YASAK.search(nm(t)):
                continue
            gor.add((ad, t))
            z = z.astimezone(TZ) if z else simdi
            if z - simdi > dt.timedelta(minutes=10) and z - simdi < dt.timedelta(hours=3, minutes=10):
                z -= dt.timedelta(hours=3)   # CNN Turk yerel saati UTC diye yaziyor: 3 saat ileri gorunur
            z = min(z, simdi)
            if simdi - z > dt.timedelta(hours=SAKLA):
                continue
            s = siniflar(t, dil)
            if s or (ILGI.search(nm(t)) and not DISI.search(nm(t)) and dil == "tr"):
                B.append({"b": t[:180], "k": ad, "l": l if l.startswith("http") else "", "z": z.isoformat(timespec="minutes"), "d": dil, "s": s, "_z": z})
    B = sorted((b for b in B if simdi - b["_z"] <= dt.timedelta(hours=SAKLA)), key=lambda b: b["_z"], reverse=True)
    O, G = olaylar(B, veri.get("olaylar", []), simdi), gundem(B, simdi)
    # basliklar: olay bildirenler hep, digerleri en yeni 220
    B = [b for i, b in enumerate(B) if b["s"] or i < 220][:320]
    for b in B:
        b.pop("_z")
    ok = sum(1 for x in S if x[3]["ok"])
    yeni = {"updatedAt": simdi.isoformat(timespec="seconds"), "kaynak": ok, "toplam": len(KAYNAK), "olaylar": O, "gundem": G, "basliklar": B,
            "bildirilen": veri.get("bildirilen"), "sabahGun": veri.get("sabahGun", ""), "kurulum": veri.get("kurulum", 0)}
    return yeni, {"updatedAt": simdi.isoformat(timespec="seconds"), "calisan": ok, "toplam": len(KAYNAK), "kaynaklar": {x[0]: x[3] for x in S}}


def oz(v):
    return json.dumps([v.get("olaylar"), v.get("gundem"), [b["b"] for b in v.get("basliklar", [])[:40]]], ensure_ascii=False, sort_keys=True)


def kaydet(v, k):
    def yaz():
        for ad, x in ((CIKTI, v), (KONTROL, k)) + ((("sabah.json", v["_sabah"]),) if v.get("_sabah") else ()):
            x = {a: b for a, b in x.items() if not a.startswith("_")}
            json.dump(x, open(ad, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    yaz()
    if os.environ.get("HABER_GIT") != "1":
        return True
    sh = lambda *a: subprocess.run(a, capture_output=True, text=True)
    for i in range(5):
        sh("git", "fetch", "-q", "--depth", "1", "origin", "main"); sh("git", "reset", "-q", "--hard", "origin/main")
        yaz(); sh("git", "add", *[f for f in (CIKTI, KONTROL, "sabah.json") if os.path.exists(f)])
        if sh("git", "diff", "--cached", "--quiet").returncode == 0:
            return True
        sh("git", "commit", "-q", "-m", "Haberler")
        if sh("git", "push", "-q", "origin", "HEAD:main").returncode == 0:
            print("kaydedildi", flush=True)
            return True
        time.sleep(3 + 4 * i)
    print("UYARI: kaydedilemedi", flush=True)
    return False


GUNAD = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
AYAD = ["", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
SIMGE = {"savas": "⚠️", "ateskes": "🕊️", "deprem": "⚠️", "faiz": "🏦", "abdfaiz": "🏦", "not": "📊", "yaptirim": "⚠️", "tarife": "📦", "secim": "🗳️"}
ALT = "\n\n---\nBu bildirimi panelindeki Yatırım Uzmanı otomatik gönderdi. Alım-satım önerisi değildir."


def bildir(baslik, govde):
    """Telefon bildirimi: GitHub kaydi acilip kapatilir; GitHub uygulamasi ve e-posta haber verir (panel-uyari ile ayni yol)."""
    depo, sahip = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_REPOSITORY_OWNER")
    if os.environ.get("HABER_GIT") != "1" or not depo:
        print("BILDIRIM (deneme):", baslik); return True
    r = subprocess.run(["gh", "issue", "create", "--repo", depo, "--title", baslik[:250], "--body", govde + ALT, "--assignee", sahip], capture_output=True, text=True)
    if r.returncode:
        print("bildirim gonderilemedi:", r.stderr[:200]); return False
    subprocess.run(["gh", "issue", "close", r.stdout.strip(), "--repo", depo], capture_output=True, text=True)
    print("bildirim gonderildi:", baslik)
    return True


def satir(h):
    t = h["b"].replace("[", "(").replace("]", ")")
    return "- " + ("[%s](%s)" % (t, h["l"]) if h.get("l") else t) + " · %s %s" % (h["k"], h["z"][11:16])


def acil(v):
    """Yeni dogrulanan buyuk olay: bir kez bildirilir. Ayni olay 24 saat icinde, gunde 5'ten fazla bildirim gonderilmez."""
    simdi = dt.datetime.now(TZ)
    if v.get("bildirilen") is None:          # ilk calisma: bilinen olaylar yeni sayilmaz
        v["bildirilen"] = {o["id"]: simdi.isoformat(timespec="minutes") for o in v["olaylar"]}
        return
    B = {k: z for k, z in v["bildirilen"].items() if simdi - dt.datetime.fromisoformat(z) < dt.timedelta(days=10)}
    for o in v["olaylar"]:
        z = B.get(o["id"])
        if z:
            # olay aralıksiz suruyorsa kaydi taze tutulur; kaybolup geri gelirse yeniden haber verilir
            es = ("ateskes:" if o["tur"] == "savas" else "savas:") + o["id"].split(":")[1]
            dondu = o["tur"] in ("savas", "ateskes") and B.get(es, "") > z      # ateskes bozuldu ya da savas durdu: durum degisti
            if o["id"] in v.get("_suren", []) or (simdi - dt.datetime.fromisoformat(z) < dt.timedelta(hours=24) and not dondu):
                continue
        if sum(1 for x in B.values() if x[:10] == simdi.date().isoformat()) >= 5:
            break
        if bildir("%s %s" % (SIMGE.get(o["tur"], "📰"), o["metin"]), "%d ayrı yayın grubu yazdı:\n\n%s\n\nHisselerine olası etkisi için panelde Yatırım Uzmanı’na sor." % (o["n"], "\n".join(satir(h) for h in o["haber"]))):
            B[o["id"]] = simdi.isoformat(timespec="minutes")
    v["bildirilen"] = B


PIYASA = re.compile(r"\b(BORSA|BIST|DOLAR|EURO|ALTIN(?!DA|A\b|DAN)|FAIZ|ENFLASYON|MERKEZ BANKASI|PETROL|BRENT|LNG|HURMUZ|HAZINE(?!S)|PIYASA|YAPTIRIM|AKARYAKIT|IHRACAT)")
COP = re.compile(r"ASTROLOG|DEPREM MI|SON DEPREMLER|NE KADAR|KAC TL|EMEKLI|MEMUR|SAMPIYON|TARIF|OTOPARK|KART AIDAT|SAGANAK|BEBEK|FENOMEN|MEMIS|HAYRAN|YASA\w* (ALTIN|GETIR)|FIYATLARI \d|CANLI")


def sabah_hazirla(v, simdi):
    """Is gunu 09.20: gece ne oldu, bugun ne var. Genel nottur; portfoy bilgisi icermez."""
    def ac(f):
        try:
            return json.load(open(f, encoding="utf-8"))
        except Exception:
            return {}
    bugun, tk = simdi.date().isoformat(), ac("takvim.json")
    if any(m[0] == bugun and m[4] == "tatil" for m in tk.get("makro", [])):
        return None
    dun = simdi.date() - dt.timedelta(days=3 if simdi.weekday() == 0 else 1)
    L = {"gun": bugun, "ad": "%d %s %s" % (simdi.day, AYAD[simdi.month], GUNAD[simdi.weekday()]), "saat": simdi.strftime("%H:%M"), "olay": [o["metin"] for o in v["olaylar"]]}
    L["gece"] = []
    for g in v["gundem"]:
        a = kok(g["b"])
        if g["n"] >= 3 and not COP.search(nm(g["b"])) and all(len(a & kok(x["b"])) < 3 for x in L["gece"]) and len(L["gece"]) < 4:
            L["gece"].append(g)
    gor, P = {g["b"] for g in L["gece"]}, []
    for b in v["basliklar"]:
        t = nm(b["b"])
        if b["d"] == "tr" and b["b"] not in gor and PIYASA.search(t) and not COP.search(t) and not DISI.search(t) and b["b"] != b["b"].upper() and simdi - dt.datetime.fromisoformat(b["z"]) < dt.timedelta(hours=16):
            k = kok(b["b"])
            if all(len(k & kok(x["b"])) < 3 for x in P):
                P.append({x: b[x] for x in "bklz"})
    L["piyasa"] = P[:4]
    L["bugun"] = [[m[1], m[2] or ""] for m in tk.get("makro", []) if m[0] == bugun] + [["%s bilançosu" % k, ""] for k, x in tk.get("kesin", {}).items() if x[0] == bugun]
    es, K = "%s 18:00" % dun.isoformat(), []
    for k, x in ac("kap-haber.json").get("hisse", {}).items():
        for z in x:
            if z[2] == 2 and z[0] >= es:
                K.append([k, z[3], z[4][:110], z[1], z[0]])
    L["kap"] = sorted(K, key=lambda z: z[4], reverse=True)[:6]
    R = ac("uzman-karne.json").get("kayit", [])
    if R:
        L["bist"] = [R[-1]["t"], R[-1]["b"], round((R[-1]["b"] / R[-2]["b"] - 1) * 100, 1) if len(R) > 1 and R[-2].get("b") else None]
    return L


def sabah_metin(L):
    M = []
    if L["olay"]:
        M.append("**Süren olay:** " + " ".join(L["olay"]))
    if L["bugun"]:
        M.append("**Bugün**\n" + "\n".join("- %s%s" % (a, ", saat " + b.replace(":", ".") if b else "") for a, b in L["bugun"]))
    if L["gece"]:
        M.append("**En çok yazılanlar**\n" + "\n".join(satir(h) for h in L["gece"]))
    if L["piyasa"]:
        M.append("**Piyasa**\n" + "\n".join(satir(h) for h in L["piyasa"]))
    if L["kap"]:
        M.append("**Dikkat isteyen KAP (BIST 100)**\n" + "\n".join("- %s · %s: [%s](https://www.kap.org.tr/tr/Bildirim/%s)" % (k[0], k[1], k[2].replace("[", "(").replace("]", ")"), k[3]) for k in L["kap"]))
    if L.get("bist"):
        t, b, g = L["bist"]
        M.append("**Son kapanış:** BIST 100 %s puan%s (%s)" % ("{:,.0f}".format(b).replace(",", "."), "" if g is None else ", %s%%%s" % ("−" if g < 0 else "+", str(abs(g)).replace(".", ",")), ".".join(reversed(t.split("-")))))
    return "\n\n".join(M)


def sabah(v):
    simdi = dt.datetime.now(TZ)
    if simdi.weekday() > 4 or v.get("sabahGun") == simdi.date().isoformat() or not (9, 20) <= (simdi.hour, simdi.minute) < (11, 0):
        return None
    L = sabah_hazirla(v, simdi)
    if L is None:
        v["sabahGun"] = simdi.date().isoformat(); return None
    if bildir("☀️ Sabah notu · " + L["ad"], sabah_metin(L)):
        v["sabahGun"] = simdi.date().isoformat()
        return L
    return None


def main():
    sys.stdout.reconfigure(line_buffering=True)
    bas = time.time()
    try:
        veri = json.load(open(CIKTI, encoding="utf-8"))
    except Exception:
        veri = {}
    son_oz, son_yaz = "", 0
    kendim = open(os.path.abspath(__file__), "rb").read()
    while True:
        t0 = time.time()
        try:
            yeni, kon = tur_at(veri)
            print(dt.datetime.now(TZ).strftime("%H:%M"), "kaynak %d/%d" % (kon["calisan"], kon["toplam"]), "baslik", len(yeni["basliklar"]), "olay", [o["id"] for o in yeni["olaylar"]])
            if kon["calisan"]:
                yeni["_suren"] = [o["id"] for o in veri.get("olaylar", [])]
                if not yeni["kurulum"] and bildir("✅ Yatırım Uzmanı bildirimleri açıldı", "Bu bir deneme bildirimidir, bir kez gönderilir. Bundan sonra doğrulanan büyük olaylar ve iş günleri 09.20 sabah notu buradan gelecek."):
                    yeni["kurulum"] = 1
                acil(yeni); yeni["_sabah"] = sabah(yeni)
                veri, o = yeni, oz(yeni) + json.dumps([yeni["bildirilen"], yeni["sabahGun"], yeni["kurulum"]], sort_keys=True)
                # degisiklik varsa hemen; yoksa 30 dakikada bir "calisiyorum" kaydi
                if (o != son_oz or time.time() - son_yaz > 1800) and kaydet(yeni, kon):
                    son_oz, son_yaz = o, time.time()
            else:
                print("UYARI: hicbir kaynak acilmadi:", {k: x.get("hata") for k, x in kon["kaynaklar"].items()})
        except Exception as e:
            print("HATA", type(e).__name__, e)
        if open(os.path.abspath(__file__), "rb").read() != kendim:
            print("bot guncellendi, yeni surum devralir"); return
        s = dt.datetime.now(TZ)
        ara = 240 if 8 <= s.hour < 24 else 600
        if time.time() - bas + ara + 60 > SURE:
            print("sure doldu, siradaki calisma devralir"); return
        time.sleep(max(20, ara - (time.time() - t0)))


if __name__ == "__main__":
    main()
