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


HOSTLAR = ["https://fonturkey.com.tr", "https://www.tefas.gov.tr"]
YOL = "/api/funds/fonGnlBlgSiraliGetirDosya"       # TEFAS'in Nisan 2026 sonrasi yeni (eski /api/DB/* kapandi) fon fiyat adresi

def seri_yeni_api(k, kt):
    """TEFAS'in yeni JSON adresinden fonun son ~30 gunluk fiyatini ceker (kod basina tek istek)."""
    import urllib.request, time
    bit = datetime.datetime.utcnow() + datetime.timedelta(hours=3)
    bas = bit - datetime.timedelta(days=29)
    govde = json.dumps({"dil": "TR", "fonTipi": "YAT", "sfonTurKod": None, "fonKod": k, "fonGrup": None, "fonTurKod": None,
                        "fonUnvanTip": None, "kurucuKod": None, "basTarih": bas.strftime("%Y%m%d"), "bitTarih": bit.strftime("%Y%m%d"),
                        "fonTurAciklama": None}).encode()
    notlar = kt.setdefault("yeni_api", [])
    for h in HOSTLAR:
        for deneme in range(3):
            try:
                rq = urllib.request.Request(h + YOL, data=govde, method="POST", headers={
                    "Accept": "application/json, text/javascript, */*; q=0.01", "Content-Type": "application/json",
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
                    "Referer": "https://fonturkey.com.tr/"})
                r = json.load(urllib.request.urlopen(rq, timeout=40))
                rows = r.get("resultList") or []
                notlar.append("%s deneme %d: %d satir" % (h.split("//")[1], deneme + 1, len(rows)))
                out = {}
                for x in rows:
                    if str(x.get("fonKodu", "")).upper() != k:
                        continue
                    t = str(x.get("tarih", ""))[:10]
                    if len(t) == 8 and t.isdigit():
                        t = t[:4] + "-" + t[4:6] + "-" + t[6:]
                    elif "." in t[:3] + t[2:3] and len(t) == 10:        # GG.AA.YYYY
                        t = t[6:] + "-" + t[3:5] + "-" + t[:2]
                    p = float(x.get("fiyat") or 0)
                    if p > 0 and len(t) == 10:
                        out[t] = p
                if out:
                    return out, "TEFAS yeni API (" + h.split("//")[1] + ")"
            except Exception as e:
                notlar.append("%s deneme %d HATA: %s" % (h.split("//")[1], deneme + 1, repr(e)[:150]))
            time.sleep(4)
    return {}, None

def ana():
    simdi = datetime.datetime.utcnow() + datetime.timedelta(hours=3)
    sinir = (simdi - datetime.timedelta(days=GUN)).strftime("%Y-%m-%d")
    eski = oku("fon-fiyat.json", {})
    days = {d: {"p": dict(v.get("p", {}))} for d, v in (eski.get("days") or {}).items()}
    kontrol = {"zaman": simdi.strftime("%Y-%m-%d %H:%M"), "fonlar": {}}
    for k in FONLAR:
        kt = kontrol["fonlar"].setdefault(k, {})
        s, kay = seri_dosyadan(k)
        dosya, canli = dict(s), {}
        kaynaklar = [kay] if kay else []
        # Dosyadaki seri TEFAS fon botlarina bagli; onlar bozulursa fiyat gelmez. Bu yuzden canli kaynaklar da denenir
        # (ilk veri veren kullanilir): once TEFAS'in yeni JSON adresi, olmazsa borsapy.
        def _ty():
            import tefas_yeni           # adres kesfi + bagimsiz kutuphane (tefas-crawler) yedegi
            s2, kk = tefas_yeni.seri_herhangi(k)
            return {str(t): p for t, p in s2}, kk
        for ad, fn in (("yeni_api", lambda: seri_yeni_api(k, kt)), ("borsapy", lambda: seri_tefas(k)), ("tefas_yeni", _ty)):
            try:
                c, ck = fn()
            except Exception as e:
                kt.setdefault("canli_hata", []).append(ad + ": " + repr(e)[:120]); continue
            if c:
                canli = c
                for d, p in c.items():
                    if d not in s:
                        s[d] = p
                kaynaklar.append(ck)
                break
        if not s:
            kt["durum"] = "HATA: hicbir kaynaktan fiyat alinamadi"; continue
        kay = " + ".join(x for x in kaynaklar if x)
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
                # TEFAS bir gunun fiyatini sonradan duzeltirse: iki kaynak (bot serisi + canli TEFAS) ayni degerdeyse duzeltilir
                if abs(mevcut / p - 1) > 0.0005 and d in dosya and d in canli and abs(dosya[d] / canli[d] - 1) <= 0.0005:
                    days[d]["p"][k] = round(canli[d], 6)
                    kt.setdefault("duzeltilen", []).append([d, mevcut, canli[d]])
                    continue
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
    try:
        import sys
        if "tefas_yeni" in sys.modules:
            kontrol["tefas_saglik"] = sys.modules["tefas_yeni"].SAGLIK
    except Exception:
        pass
    json.dump(kontrol, open("fon-fiyat-kontrol.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(kontrol["fonlar"])

if __name__ == "__main__":
    ana()
