# BIST 100 sirketlerinin onemli KAP aciklamalari (son 60 gun). Cikti: kap-haber.json. Yapay zeka KULLANILMAZ, yorum yazilmaz: konu ve sirketin kendi ozeti oldugu gibi alinir.
# Yontem temettu_tahmin.py ile ayni: KAP bildirim sorgusu (konu listesiyle). Genel ozel durum aciklamalarinda ozet sayfadan okunur.
# KAP'a ulasilamazsa onceki kayitlar korunur ve "sonTam" tarihi ilerlemez; panel en son ne zaman tarandigini yazar.
import datetime, html, json, re, time, urllib.request

DOSYA, SURUM = "kap-haber.json", 2      # siniflama degisince SURUM artar, son 60 gun bastan okunur
KAPU = "https://www.kap.org.tr"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36", "Accept-Language": "tr-TR,tr"}
SIMDI = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)
BASLA, BUTCE, GUN, EN_COK = time.time(), 9 * 60, 60, 15


def norm(s):
    s = str(s or "").replace("İ", "i").replace("I", "ı").lower()
    for a, b in zip("çğıöşüâî", "cgiosuai"):
        s = s.replace(a, b)
    return re.sub(r"\s+", " ", s).strip()


# Siradan ya da borclanma araci bildirimleri: alinmaz
ATLA = re.compile(r"itfa|kupon|borclanma arac|finansman bonosu|tahvil|sertifika|varant|ihrac tavan|ihrac belgesi|kira sertifika|varliga dayali|yapilandirilmis|sorumluluk beyani|"
                  r"bilgi formu|platformu duyurusu|esas sozlesme|izahname|faiz oran|nakit odeme|bagimsiz denetim kurulus|genel kurul|finansal takvim|yatirimci iliskileri|surdurulebilirlik|likidite saglayici|piyasa yapici|sunum|bulten|bilgilendirme notu|kurumsal yonetim(?! komite)|web site|internet site|sorumluluk sigorta|analist")
# (seviye, etiket, desen) — ilk uyan alinir. 2: dikkat, 1: onemli
KURAL = [
    (1, "Planlı üretim duruşu", r"(uretim|bakim|fabrika|tesis|rafineri).*(bakim|sayim|planli|stok plan).*(durus|ara ver)|bakim durus|(sayim|bakim|stok plan).*(ara ver|durus)"),
    (1, "İştirak sermaye artırımı", r"(istirak|bagli ortak|katilim).*sermaye art|sermaye art.*(istirak|katilim)|a\.s\.? ?(nin )?sermaye art"),
    (2, "İflas / konkordato", r"konkordato|iflas|temerrut|odeme guclug"),
    (2, "Faaliyet durdurma", r"faaliyet\w* (kismen|tamamen|durdur)|uretim\w* (ara ver|durdur)|uretime ara|grev|lokavt"),
    (2, "Ceza / soruşturma", r"\bceza(si|lar|ya|nin|sina)?\b|sorusturma|idari yaptirim"),
    (2, "Dava", r"\bdava|tahkim|ihtiyati tedbir|mahkeme"),
    (2, "Yangın / kaza", r"\byangin|patlama|is kazasi|dogal afet"),
    (2, "Bedelli sermaye artırımı", r"bedelli|ruchan|yeni pay alma hakk"),
    (2, "Tahsisli satış", r"tahsisli"),
    (1, "Bedelsiz sermaye artırımı", r"bedelsiz|ic kaynaklardan"),
    (2, "Sermaye azaltımı", r"sermaye azalt"),
    (2, "Sermaye artırımı", r"sermaye art"),
    (2, "Olağan dışı fiyat hareketi", r"olagan disi fiyat|fiyat ve miktar hareket"),
    (1, "Söylenti / haber açıklaması", r"soylenti|haber ve"),
    (1, "Birleşme / bölünme", r"birlesme|bolunme|devral|pay alim teklif|cagri"),
    (1, "Pay geri alımı", r"geri al"),
    (1, "Ortak / yönetici işlemi", r"pay alim satim|sermaye ve oy hakk|pay satis|hakim ortak|ana ortak"),
    (1, "Yönetim değişikliği", r"genel mudur|ust duzey yonetici|yonetim kurulu.*(uye|baskan|istifa|gorev)|istifa|\batama"),
    (1, "Rekabet Kurulu", r"rekabet kurulu"),
    (1, "Temettü", r"kar pay|temettu"),
    (1, "İhale", r"ihale"),
    (1, "Sözleşme / sipariş", r"yeni is iliskisi|sozlesme|siparis|is birligi|isbirligi|anlasma"),
    (1, "Yatırım / varlık alım satımı", r"yatirim(?!ci)|finansal duran varlik|maddi duran varlik|varlik (alim|satim|edinim|satis)|tesis|kapasite|fabrika|satin al"),
    (1, "Kredi notu", r"derecelendirme|kredi notu"),
    (1, "Beklenti / hedef", r"gelecege donuk|beklenti"),
]
ISTENEN = re.compile("|".join(k[2] for k in KURAL) + r"|ozel durum aciklamasi \(genel\)|ozel durum aciklamasi$")
GENEL = re.compile(r"^ozel durum aciklamasi( \(genel\))?$")


def sinifla(konu, ozet):
    k, o = norm(konu), norm(ozet)
    if ATLA.search(k) or ATLA.search(o):
        return None
    for s, ad, d in KURAL:                       # once ozet (daha ozel), sonra konu
        if re.search(d, o) or (not GENEL.match(k) and re.search(d, k)):
            return s, ad
    return (1, "Özel durum açıklaması") if o else None


def iste(yol, veri=None, n=3):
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
            time.sleep(5 * (i + 1))


def sayfa_ozet(ham):
    """Bildirim sayfasindaki 'Ozet Bilgi' alani; bulunamazsa bos."""
    p = re.findall(r'self\.__next_f\.push\(\[1,\s*("(?:[^"\\]|\\.)*")\]\)', ham)
    t = ham
    for x in p:
        try:
            t += " " + json.loads(x)
        except Exception:
            pass
    t = re.sub(r"<script.*?</script>|<style.*?</style>|<!--.*?-->", " ", t, flags=re.S | re.I)
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))
    for m in re.finditer(r"Özet Bilgi\s+(.{6,260}?)\s+(?:İlgili Şirketler|İlgili Fonlar|Türkçe|Yapılan Açıklama|Özel Durum Açıklaması|Bildirim Ekleri|Güncel Esas)", t):
        s = m.group(1).strip(" -|:")
        if len(s) > 5 and "{" not in s and "\\" not in s:
            return s
    return ""


def kisalt(s, n=170):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    s = re.sub(r"(?<=[^\W\d_.])\.?\?(?=[a-zçğıöşü])", "’", s)      # KAP ozetlerinde bozuk kesme isareti
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


def liste(bas, bit, oid, KON):
    S, g = {}, bas
    adim = 7
    while g <= bit:
        h = min(g + datetime.timedelta(days=adim - 1), bit)
        L = json.loads(iste("/tr/api/disclosure/members/byCriteria", {"fromDate": g.isoformat(), "toDate": h.isoformat(), "mkkMemberOidList": [], "subjectList": oid}))
        if not isinstance(L, list):
            raise ValueError("liste beklenen gibi degil: " + str(L)[:120])
        if len(L) >= 1900 and adim > 1:          # ust sinira takildi: araligi kucult
            adim = max(1, adim // 3)
            continue
        KON["satir"] = KON.get("satir", 0) + len(L)
        if L and "alan" not in KON:
            KON["alan"] = sorted(L[0])[:30]
        for x in L:
            p = str(x.get("publishDate") or "")
            if re.match(r"\d\d\.\d\d\.\d{4}", p) and x.get("disclosureIndex"):
                S[int(x["disclosureIndex"])] = ("%s-%s-%s%s" % (p[6:10], p[3:5], p[:2], p[10:16]), re.findall(r"[A-Z0-9]{3,6}", "%s,%s" % (x.get("stockCodes") or "", x.get("relatedStocks") or "")),
                                                re.sub(r"\s+", " ", str(x.get("subject") or "")).strip(), str(x.get("summary") or "").strip())
        g = h + datetime.timedelta(days=1)
    return S


def main():
    evren = set(json.load(open("bist100-son.json", encoding="utf-8"))["stocks"])
    try:
        E = json.load(open(DOSYA, encoding="utf-8"))
    except Exception:
        E = {}
    if E.get("surum") != SURUM:
        E = {}
    KON, bugun = {}, SIMDI.date()
    sinir = (bugun - datetime.timedelta(days=GUN)).isoformat()
    K = {k: {int(x[1]): x for x in v} for k, v in (E.get("hisse") or {}).items()}
    gorulen, bekleyen = set(E.get("no") or []), 0
    son = E.get("sonTam") or ""
    bas = max(bugun - datetime.timedelta(days=GUN), datetime.date.fromisoformat(son[:10]) - datetime.timedelta(days=2)) if son else bugun - datetime.timedelta(days=GUN)
    try:
        oid = sorted({x["subjectOid"] for x in json.loads(iste("/tr/api/disclosure/subjects/ODA/Y")) if x.get("subjectOid") and ISTENEN.search(norm(x.get("subject"))) and not ATLA.search(norm(x.get("subject")))})
        KON["konu"] = len(oid)
        if not oid:
            raise ValueError("konu listesi bos")
        S = liste(bas, bugun, oid, KON)
        for no in sorted(S, reverse=True):       # en yeniden eskiye: sure yetmezse eskiler sonraki calismaya kalir
            t, kodlar, konu, ozet = S[no]
            kod = [k for k in dict.fromkeys(kodlar) if k in evren]
            if not kod or no in gorulen or t[:10] < sinir:
                continue
            if ATLA.search(norm(konu)):
                gorulen.add(no)
                continue
            if GENEL.match(norm(konu)) and (not ozet or GENEL.match(norm(ozet))):
                if time.time() - BASLA > BUTCE:
                    bekleyen += 1
                    continue
                try:
                    ozet = sayfa_ozet(iste("/tr/Bildirim/%d" % no, n=2))
                    if not ozet or norm(ozet).startswith("ozel durum aciklamasi"):
                        ozet = "Konusu okunamadı, bildirimin aslına bak"
                except Exception as e:
                    KON["sayfa_hata"] = str(e)[:100]
                    bekleyen += 1
                    continue
            gorulen.add(no)
            r = sinifla(konu, ozet)
            if r:
                for k in kod:
                    K.setdefault(k, {})[no] = [t, no, r[0], r[1], kisalt(ozet if ozet and norm(ozet) != norm(konu) else konu)]
        if not bekleyen:
            son = SIMDI.strftime("%Y-%m-%d %H:%M")
        elif not son:
            son = ""
    except Exception as e:
        KON["hata"] = "%s: %s" % (type(e).__name__, str(e)[:160])
    KON["bekleyen"] = bekleyen
    hisse = {}
    for k, v in sorted(K.items()):
        L = sorted((x for x in v.values() if x[0][:10] >= sinir), reverse=True)
        # dikkat gerektirenler sayi sinirina takilmaz
        say, Y = {}, []
        for x in L:                              # ayni turden cok tekrar eden siradan bildirimler en fazla 6
            say[x[3]] = say.get(x[3], 0) + 1
            if x[2] == 2 or say[x[3]] <= 6:
                Y.append(x)
        L = [x for i, x in enumerate(Y) if i < EN_COK or x[2] == 2]
        if L:
            hisse[k] = L
    print(KON, "hisse:", len(hisse), "kayit:", sum(map(len, hisse.values())))
    json.dump({"surum": SURUM, "guncel": SIMDI.strftime("%Y-%m-%d %H:%M"), "sonTam": son, "gun": GUN, "kontrol": KON, "no": sorted(gorulen)[-4000:], "hisse": hisse},
              open(DOSYA, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
