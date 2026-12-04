# Fon varlik dagilimi (TEFAS "portfoy dagilimi": hisse / mevduat / repo ... yuzdeleri). Yapay zeka KULLANILMAZ.
# Dogrulama: yuzdeler 0-100 arasi olmali ve toplami 98,5-101,5 olmali; olmayan fon yazilmaz (panelde kutu gorunmez).
# Dogrulanamayan fonda onceki dogrulanmis kayit (kendi tarihiyle) kalir.
import json, time, datetime, traceback
from concurrent.futures import ThreadPoolExecutor
try:
    import tefas_yeni   # borsapy eskiyse gunceller (TEFAS eski adresleri kapandi)
except Exception:
    pass
import borsapy as bp
import urllib.request

BASLA = time.time(); SURE = 22 * 60
SIMDI = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=3)

def oku(ad, v):
    try: return json.load(open(ad, encoding="utf-8"))
    except Exception: return v

ESKI = {k: v for k, v in oku("varlik-dagilim.json", {}).get("fonlar", {}).items() if v.get("v") == 2}   # Ingilizce etiketli eski kayitlar atilir
KONTROL = {"zaman": SIMDI.strftime("%Y-%m-%d %H:%M"), "fonlar": {}, "tani": {}}
KOD = {"HS": "Yerli hisse senedi", "YHS": "Yabancı hisse senedi", "DT": "Devlet tahvili", "FB": "Finansman bonosu",
       "OST": "Özel sektör tahvili", "VM": "Mevduat", "R": "Repo", "TR": "Ters repo", "YBA": "Yabancı borçlanma aracı",
       "KM": "Kıymetli maden", "FKB": "Fon katılma belgesi", "D": "Diğer", "VDM": "Vadeli mevduat", "TPP": "Takasbank para piyasası"}

def sayi(x):
    try:
        if x is None: return None
        if isinstance(x, str): x = x.replace("%", "").replace(".", "").replace(",", ".") if "," in x else x.replace("%", "")
        v = float(x)
        return None if v != v else v
    except Exception: return None

def kayitlar(x):
    if x is None: return []
    if hasattr(x, "to_dict"):
        try:
            if hasattr(x, "reset_index"): x = x.reset_index()
            return list(x.to_dict("records"))
        except Exception: pass
    if isinstance(x, dict): return [x]
    return [r for r in x if isinstance(r, dict)] if isinstance(x, (list, tuple)) else []

def anahtar(r, adaylar):
    kucuk = {str(k).lower(): k for k in r}
    for a in adaylar:
        if a in kucuk: return kucuk[a]
    return None

def coz(raw):
    rs = kayitlar(raw)
    if not rs: return None, "bos"
    r0 = rs[0]
    ak = anahtar(r0, ("asset_type", "varlik", "tur", "type", "asset_name", "name", "asset"))
    ak2 = anahtar(r0, ("asset_type", "type", "code", "kod"))
    wk = anahtar(r0, ("weight", "percentage", "percent", "oran", "yuzde", "pct", "value"))
    dk = anahtar(r0, ("date", "tarih", "t"))
    if not ak or not wk: return None, "sutun bulunamadi: " + ",".join(map(str, r0))
    if dk:
        son = max(str(r.get(dk))[:10] for r in rs if r.get(dk) is not None)
        rs = [r for r in rs if str(r.get(dk))[:10] == son]
    else: son = ""
    d = {}
    for r in rs:
        ad = str(r.get(ak) or "").strip(); w = sayi(r.get(wk))
        if not ad or ad.lower() == "nan" or w is None: continue
        if ad.upper() in KOD: ad = KOD[ad.upper()]
        elif ak2 and str(r.get(ak2) or "").upper() in KOD and ad.upper() == str(r.get(ak2)).upper(): ad = KOD[ad.upper()]
        d[ad] = d.get(ad, 0) + w
    if not d: return None, "satir yok"
    top = sum(d.values())
    if any(v < -0.01 or v > 100.01 for v in d.values()): return None, "yuzde aralik disi"
    if not (98.5 <= top <= 101.5):
        # bazi kaynaklar oran yerine 0-1 verir
        if 0.985 <= top <= 1.015: d = {k: v * 100 for k, v in d.items()}; top = sum(d.values())
        else: return None, "toplam %%%.1f" % top
    liste = sorted(((k, round(v, 1)) for k, v in d.items() if v >= 0.05), key=lambda a: -a[1])
    kucuk = round(top - sum(v for _, v in liste), 1)
    if kucuk >= 0.1: liste.append(("Diğer", kucuk))
    return {"v": 2, "tarih": son, "d": [[a, b] for a, b in liste]}, None

def fon_isle(k):
    son_hata = ""
    for deneme in range(3):
        try:
            f = bp.Fund(k)
            raw = None
            for ad in ("allocation", "get_allocation", "asset_allocation"):
                a = getattr(f, ad, None)
                if a is None: continue
                raw = a() if callable(a) else a
                break
            if raw is None: son_hata = "allocation yok"; break
            if k not in KONTROL["tani"]:
                rs = kayitlar(raw); KONTROL["tani"][k] = {"tip": type(raw).__name__, "satir": len(rs), "ornek": rs[:3]}
            return coz(raw)
        except Exception as e:
            son_hata = (type(e).__name__ + ": " + str(e))[:120]; time.sleep(3 * (deneme + 1))
    return None, son_hata

fonlar = []
for dosya in ("fonlar.json", "yabanci.json"):
    for r in oku(dosya, {}).get("fonlar", []):
        if r.get("k") and r["k"] not in fonlar: fonlar.append(r["k"])

# ---- 1) DOGRUDAN TEFAS (tek istekte tum fonlar): borsapy eski/bozuk olsa da calisir -------------------------------
# TEFAS yeni adresi: /api/funds/dagilimSiraliGetirDosya (eski BindHistoryAllocation kapandi). Cevap: fon basina gun basina kisa kodlu yuzdeler.
HOSTLAR = ["https://fonturkey.com.tr", "https://www.tefas.gov.tr"]
YOLLAR = ["/api/funds/dagilimSiraliGetirDosya", "/api/funds/dagilimSiraliGetirT", "/api/funds/dagilimSiraliGetir"]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
ETIKET = {"HS": "Hisse Senedi", "YHS": "Yabancı Hisse Senedi", "DT": "Devlet Tahvili", "HB": "Hazine Bonosu",
          "KBA": "Kamu Dış Borçlanma Araçları", "KIBD": "Döviz Cinsi Kamu İç Borçlanma Araçları", "YBKB": "Yabancı Kamu Borçlanma Araçları",
          "KMKBA": "Kıymetli Madenler Cinsinden Kamu Borçlanma Araçları", "BB": "Banka Bonosu", "FB": "Finansman Bonosu",
          "OST": "Özel Sektör Tahvili", "OSDB": "Özel Sektör Dış Borçlanma Araçları", "YBOSB": "Yabancı Özel Sektör Borçlanma Araçları",
          "DB": "Döviz Ödemeli Bono", "DOT": "Dövize Ödemeli Tahvil", "VDM": "Varlığa Dayalı Menkul Kıymetler",
          "YBA": "Yabancı Borçlanma Aracı", "YMK": "Yabancı Menkul Kıymet", "R": "Repo", "TR": "Ters-Repo",
          "BPP": "Borsa İstanbul Para Piyasası", "TPP": "Takasbank Para Piyasası", "BTAA": "BİST Taahhütlü İşlem Pazarı Alım",
          "BTAS": "BİST Taahhütlü İşlem Pazarı Satım", "VM": "Vadeli Mevduat", "VMTL": "Mevduat (TL)", "VMD": "Mevduat (Döviz)",
          "VMAU": "Mevduat (Altın)", "KH": "Katılım Hesabı", "KHTL": "Katılma Hesabı (TL)", "KHD": "Katılma Hesabı (Döviz)",
          "KHAU": "Katılma Hesabı (Altın)", "KKS": "Kamu Kira Sertifikaları", "KKSTL": "Kamu Kira Sertifikaları (TL)",
          "KKSD": "Kamu Kira Sertifikaları (Döviz)", "KKSYD": "Kamu Yurt Dışı Kira Sertifikaları", "OSKS": "Özel Sektör Kira Sertifikaları",
          "OKSYD": "Özel Sektör Yurt Dışı Kira Sertifikaları", "KM": "Kıymetli Madenler", "KMBYF": "Kıymetli Madenler Cinsinden BYF",
          "KMKKS": "Kıymetli Madenler Cinsinden Kamu Kira Sertifikaları", "BYF": "Borsa Yatırım Fonları Katılma Payları",
          "YYF": "Yatırım Fonları Katılma Payları", "YBYF": "Yabancı Borsa Yatırım Fonları", "FKB": "Yatırım Fonları Katılma Payları",
          "GYY": "Gayrimenkul Yatırımları", "GAS": "Gayrimenkul Sertifikası", "GYKB": "Gayrimenkul Yatırım Fonları Katılma Payları",
          "GSYY": "Girişim Sermayesi Yatırımları", "GSYKB": "Girişim Sermayesi Yatırım Fonları Katılma Payları",
          "T": "Türev Araçları", "VINT": "Vadeli İşlemler Nakit Teminatları", "D": "Diğer", "EUT": "Eurobonds"}
# (kod -> ad: TEFAS'in 54 kodunun tam listesi; listede olmayan yeni kod "Diğer"e toplanir, toplam yine dogrulanir)
META = {"TARIH", "FONKODU", "FONUNVAN", "BILFIYAT", "FIYAT", "FONTIPI", "FONTURKOD", "FONTURACIKLAMA", "PORTFOYBUYUKLUK",
        "KISISAYISI", "TEDAVULDEKIPAYSAYISI", "FONGRUP", "KURUCUKOD", "UNVANTIP", "SFONTURKOD", "FONUNVANTIP", "FONKOD", "KOD", "AD", "ID"}

def _istek(host, yol, tip, bas, bit):
    govde = json.dumps({"dil": "TR", "fonTipi": tip, "sfonTurKod": None, "fonKod": None, "fonGrup": None, "fonTurKod": None,
                        "fonUnvanTip": None, "kurucuKod": None, "basTarih": bas.strftime("%Y%m%d"), "bitTarih": bit.strftime("%Y%m%d"),
                        "fonTurAciklama": None}).encode()
    rq = urllib.request.Request(host + yol, data=govde, method="POST", headers={
        "Accept": "application/json, text/javascript, */*; q=0.01", "Content-Type": "application/json", "User-Agent": UA,
        "Referer": "https://fonturkey.com.tr/"})
    return json.load(urllib.request.urlopen(rq, timeout=60)).get("resultList") or []

def _tarih(t):
    t = str(t or "")
    if len(t) >= 10 and t[4] == "-": return t[:10]
    if len(t) == 8 and t.isdigit(): return t[:4] + "-" + t[4:6] + "-" + t[6:]
    if len(t) >= 10 and t[2] == ".": return t[6:10] + "-" + t[3:5] + "-" + t[:2]
    if t.isdigit() and len(t) >= 12:   # milisaniye
        return (datetime.datetime(1970, 1, 1) + datetime.timedelta(milliseconds=int(t), hours=3)).strftime("%Y-%m-%d")
    return ""

def satir_coz(r):
    """Tek fonun bir gunluk satirini dogrular: yuzdeler 0-100, toplam 98,5-101,5; degilse None."""
    d = {}
    for k, v in r.items():
        if str(k).upper() in META: continue
        w = sayi(v)
        if w is None or isinstance(v, (dict, list)): continue
        if abs(w) < 1e-9: continue
        ad = ETIKET.get(str(k).upper(), "Diğer")
        d[ad] = d.get(ad, 0) + w
    if not d: return None, "satir yok"
    top = sum(d.values())
    if any(v < -0.01 or v > 100.01 for v in d.values()): return None, "yuzde aralik disi"
    if not (98.5 <= top <= 101.5):
        if 0.985 <= top <= 1.015: d = {k: v * 100 for k, v in d.items()}; top = sum(d.values())
        else: return None, "toplam %%%.1f" % top
    liste = sorted(((k, round(v, 1)) for k, v in d.items() if v >= 0.05), key=lambda a: -a[1])
    kucuk = round(top - sum(v for _, v in liste), 1)
    if kucuk >= 0.1:
        liste = [(a, round(b + kucuk, 1)) if a == "Diğer" else (a, b) for a, b in liste]
        if not any(a == "Diğer" for a, _ in liste): liste.append(("Diğer", kucuk))
        liste.sort(key=lambda a: -a[1])
    return [[a, b] for a, b in liste], None

DOGRUDAN = {}
def dogrudan(tipler=("YAT",)):
    KONTROL["dogrudan"] = {"denemeler": [], "satir": 0, "fon": 0}
    bit = SIMDI.date(); bas = bit - datetime.timedelta(days=12)
    for tip in tipler:
        rows = []
        for host in HOSTLAR:
            for yol in YOLLAR:
                for deneme in range(3):
                    try:
                        rows = _istek(host, yol, tip, bas, bit)
                        KONTROL["dogrudan"]["denemeler"].append("%s%s %s: %d satir" % (host.split("//")[1], yol, tip, len(rows)))
                        if rows and any(isinstance(x, dict) and x.get("fonKodu") for x in rows): break
                        rows = []; time.sleep(8)
                    except Exception as e:
                        KONTROL["dogrudan"]["denemeler"].append("%s%s HATA %s" % (host.split("//")[1], yol, repr(e)[:100]))
                        if "404" in repr(e) or "403" in repr(e): break
                        time.sleep(8)
                if rows: break
            if rows: break
        KONTROL["dogrudan"]["satir"] += len(rows)
        if rows and "ornek" not in KONTROL["dogrudan"]: KONTROL["dogrudan"]["ornek"] = [rows[0]]
        son = {}
        for x in rows:
            if not isinstance(x, dict) or not x.get("fonKodu"): continue
            t = _tarih(x.get("tarih"))
            if not t: continue
            k = str(x["fonKodu"]).upper()
            if k not in son or t > son[k][0]: son[k] = (t, x)
        for k, (t, x) in son.items():
            d, h = satir_coz(x)
            if d: DOGRUDAN[k] = {"v": 2, "tarih": t, "d": d}
            else: KONTROL["fonlar"].setdefault("d_" + k, h)
    KONTROL["dogrudan"]["fon"] = len(DOGRUDAN)

try:
    dogrudan()
except Exception:
    KONTROL["dogrudan"] = {"hata": traceback.format_exc()[-200:]}

fonlar.sort(key=lambda k: (k in ESKI, ESKI.get(k, {}).get("tarih", "")))
SONUC = {k: v for k, v in ESKI.items() if k in fonlar}

def kaydet():
    json.dump({"guncel": SIMDI.strftime("%Y-%m-%d %H:%M"), "kaynak": "TEFAS", "fonlar": SONUC},
              open("varlik-dagilim.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    ok = sum(1 for k in fonlar if k in SONUC)
    bugun = SIMDI.strftime("%Y-%m-%d")
    eski = sum(1 for k in fonlar if k in SONUC and (datetime.date.fromisoformat(bugun) - datetime.date.fromisoformat(SONUC[k]["tarih"])).days > 5)
    KONTROL["ozet"] = {"fon": len(fonlar), "dogrulanmis": ok, "bes_gunden_eski": eski}
    json.dump(KONTROL, open("varlik-dagilim-kontrol.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False, default=str)

def is_(k):
    if time.time() - BASLA > SURE: return k, None, "sure doldu"
    try: s, h = fon_isle(k)
    except Exception: s, h = None, traceback.format_exc()[-120:]
    return k, s, h

for k in fonlar:   # dogrudan alinan, dogrulanmis kayit eskisinden yeni ya da ayni tarihliyse yazilir
    n = DOGRUDAN.get(k)
    if n and n["tarih"] >= SONUC.get(k, {}).get("tarih", ""):
        SONUC[k] = n; KONTROL["fonlar"][k] = "ok (dogrudan)"
eksik = [k for k in fonlar if KONTROL["fonlar"].get(k) != "ok (dogrudan)"]
KONTROL["borsapy_denenen"] = len(eksik)
with ThreadPoolExecutor(4) as ex:
    for k, s, h in ex.map(is_, eksik):
        if s: SONUC[k] = s; KONTROL["fonlar"][k] = "ok"
        else: KONTROL["fonlar"][k] = h
kaydet()
print(KONTROL["ozet"])
