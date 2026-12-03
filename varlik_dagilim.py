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
fonlar.sort(key=lambda k: (k in ESKI, ESKI.get(k, {}).get("tarih", "")))
SONUC = {k: v for k, v in ESKI.items() if k in fonlar}

def kaydet():
    json.dump({"guncel": SIMDI.strftime("%Y-%m-%d %H:%M"), "kaynak": "TEFAS", "fonlar": SONUC},
              open("varlik-dagilim.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    ok = sum(1 for k in fonlar if k in SONUC)
    KONTROL["ozet"] = {"fon": len(fonlar), "dogrulanmis": ok}
    json.dump(KONTROL, open("varlik-dagilim-kontrol.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False, default=str)

def is_(k):
    if time.time() - BASLA > SURE: return k, None, "sure doldu"
    try: s, h = fon_isle(k)
    except Exception: s, h = None, traceback.format_exc()[-120:]
    return k, s, h

with ThreadPoolExecutor(4) as ex:
    for k, s, h in ex.map(is_, fonlar):
        if s: SONUC[k] = s; KONTROL["fonlar"][k] = "ok"
        else: KONTROL["fonlar"][k] = h
kaydet()
print(KONTROL["ozet"])
