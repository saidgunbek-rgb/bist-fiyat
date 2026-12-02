# Panelde tuttugun TEFAS fonlarinin gunluk fiyatini fon-fiyat.json dosyasina yazar (panel bunu hisse fiyatlari gibi okur).
# Kaynak: TEFAS fiyat serisi (yabanci-seri.json / fon-seri.json: bu dosyalari zaten TEFAS'tan her gun ceken botlar yazar);
# bu dosyalarda yoksa borsapy ile TEFAS'a dogrudan sorulur. Yanlis veri yazilmaz: bir gunun fiyati bir kez yazilinca
# degismez, olagandisi sicrama (>%20) varsa o gun yazilmaz ve fon-fiyat-kontrol.json'a not dusulur.
# Yeni fon alinca asagidaki FONLAR listesine kodunu ekle.
import json, datetime

FONLAR = ["IJC"]
GUN = 60          # son kac takvim gunu yazilsin
SICRAMA = 0.20

def oku(ad, v):
    try:
        return json.load(open(ad, encoding="utf-8"))
    except Exception:
        return v

def seri_dosyadan(k):
    for ad in ("yabanci-seri.json", "fon-seri.json"):
        g = (oku(ad, {}).get("gun") or {}).get(k)
        if g:
            return {str(d)[:10]: float(p) for d, p in g if p and float(p) > 0}, ad
    return {}, None

def seri_tefas(k):
    import borsapy as bp
    df = bp.Fund(k).history(period="1mo")
    col = next(c for c in df.columns if str(c).lower() in ("price", "fiyat", "close"))
    return {str(i)[:10]: float(v) for i, v in df[col].items() if v and float(v) > 0}, "borsapy/TEFAS"

def ana():
    simdi = datetime.datetime.utcnow() + datetime.timedelta(hours=3)
    sinir = (simdi - datetime.timedelta(days=GUN)).strftime("%Y-%m-%d")
    eski = oku("fon-fiyat.json", {})
    days = {d: {"p": dict(v.get("p", {}))} for d, v in (eski.get("days") or {}).items()}
    kontrol = {"zaman": simdi.strftime("%Y-%m-%d %H:%M"), "fonlar": {}}
    for k in FONLAR:
        kt = kontrol["fonlar"].setdefault(k, {})
        s, kay = seri_dosyadan(k)
        if not s:
            try:
                s, kay = seri_tefas(k)
            except Exception as e:
                kt["durum"] = "HATA: " + repr(e)[:120]; continue
        kt["kaynak"] = kay
        ks = sorted(s)
        yazilan = 0
        for i, d in enumerate(ks):
            if d < sinir:
                continue
            p = s[d]
            if i and abs(p / s[ks[i - 1]] - 1) > SICRAMA:
                kt.setdefault("atlanan", []).append(d); continue
            mevcut = days.get(d, {}).get("p", {}).get(k)
            if mevcut:
                if abs(mevcut / p - 1) > 0.005:
                    kt.setdefault("celiski", []).append([d, mevcut, p])
                continue               # yazilmis gun degismez
            days.setdefault(d, {"p": {}})["p"][k] = round(p, 6); yazilan += 1
        kt["son"] = ks[-1] if ks else None
        kt["son_fiyat"] = s[ks[-1]] if ks else None
        kt["yeni"] = yazilan
        kt["durum"] = "ok"
    out = {"days": {d: days[d] for d in sorted(days)}, "kaynak": "TEFAS", "guncel": kontrol["zaman"]}
    json.dump(out, open("fon-fiyat.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(kontrol, open("fon-fiyat-kontrol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(kontrol["fonlar"])

if __name__ == "__main__":
    ana()
