# -*- coding: utf-8 -*-
"""Yatirimci Plani "Gecmis dip" icin hisselerin 10 yillik donus noktalari: dip-gecmis.json (+ dip-gecmis-kontrol.json)

bist100.json 5 yil tutar. Burada her hissenin 5 yildan ESKI kapanislari iki kaynaktan (Yahoo, TradingView/borsapy) yuvarlanmadan
alinir; yalniz %20'lik donus noktalari (dip/zirve) yazilir. Sayfa bunlari kendi gunluk verisinin onune ekler, sayimi kendisi yapar.
- Borsada bir gunde %22'den fazla kapanis farki olamaz (sinir %10); olursa o kaynak bolunmeyi duzeltmemistir: diger kaynakta o gun
  normalse oncesi duzeltilir, ikisinde de anormalse gecmis o gunde kesilir.
- Bir gun ancak iki kaynagin kapanisi %1,5 icinde ayniysa alinir. Uzun sure (15 gun) uyusmazlarsa gecmis orada kesilir.
- Alinamayan hissenin eski kaydi korunur. Dosya taze ve tamsa bot hicbir sey indirmez.
"""
import json, os, signal, sys, time, datetime, urllib.request

DOSYA, KONTROL, GUNLUK = "dip-gecmis.json", "dip-gecmis-kontrol.json", "bist100.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; fiyat-bot)"}
TH, TAZE_GUN, BUTCE = 0.2, 6, 20 * 60
BASLA = time.time()


class Sure(BaseException):
    pass


def _alarm(*_):
    raise Sure("sure doldu")


def yahoo(kod):
    son = None
    for i, h in enumerate(("query1", "query2", "query1")):
        try:
            u = "https://%s.finance.yahoo.com/v8/finance/chart/%s.IS?range=10y&interval=1d" % (h, kod)
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=20) as r:
                x = json.loads(r.read().decode())["chart"]["result"][0]
            q, off, out = x["indicators"]["quote"][0], x["meta"].get("gmtoffset", 10800), {}
            for j, t in enumerate(x.get("timestamp") or []):
                c, l = q["close"][j], q["low"][j]
                if c and c > 0:
                    g = (datetime.datetime(1970, 1, 1) + datetime.timedelta(seconds=t + off)).strftime("%Y-%m-%d")
                    out[g] = [float(c), min(float(l or c), float(c))]
            if out:
                return out
            son = "bos sonuc"
        except Exception as e:
            son = str(e)[:100]
        time.sleep(2 * (i + 1))
    raise RuntimeError("yahoo: %s" % son)


def tv(kod):
    import borsapy as bp
    try:
        df = bp.Ticker(kod).history(period="10y")
    except Exception:
        df = bp.Ticker(kod).history(period="max")
    out = {}
    for i, r in df.iterrows():
        c, l = float(r["Close"]), float(r["Low"])
        if c == c and c > 0:
            out[str(i)[:10]] = [c, min(l if l == l and l > 0 else c, c)]
    if not out:
        raise RuntimeError("tv: bos sonuc")
    return out


def birlestir(A, B, f0, c0):
    """f0'dan ONCEKI ortak gunler, panelin f0 gunundeki fiyat duzeyinde: [[gun, kapanis, dusuk]] + kesilme nedeni"""
    ort = sorted(g for g in A if g in B)
    son = [g for g in ort if g >= f0]
    if not son or son[0] > (datetime.date.fromisoformat(f0) + datetime.timedelta(days=10)).isoformat():
        return [], "ortak gun yok"
    b = son[0]
    ka, kb, out, ayri = c0 / A[b][0], c0 / B[b][0], [], 0
    pa, pb, neden = A[b][0], B[b][0], ""
    for g in reversed([x for x in ort if x < b]):
        a, t = A[g], B[g]
        ra, rb = pa / a[0], pb / t[0]                    # bir gunluk degisim (iki kaynakta)
        xa, xb = not 0.78 < ra < 1.22, not 0.78 < rb < 1.22
        if xa and xb:
            neden = g + " iki kaynakta da siradisi degisim"
            break
        if xa:
            ka *= ra / rb
        if xb:
            kb *= rb / ra
        pa, pb = a[0], t[0]
        u, w = a[0] * ka, t[0] * kb
        if abs(u / w - 1) <= 0.015:
            if ayri == 0:                                # kucuk yuvarlama farklari birikmesin
                pass
            ayri = 0
            lu, lw = a[1] * ka, t[1] * kb
            out.append([g, u, lu if abs(lu / lw - 1) <= 0.03 else max(lu, lw)])
        else:
            ayri += 1
            if ayri >= 15:
                neden = g + " kaynaklar uzun sure uyusmadi"
                break
    out.reverse()
    return out, neden


def donusler(d):
    """Sayfadaki zigPiv ile ayni kural (kapanis, %20). Donus noktalari + devam eden bacagin ucu."""
    if not d:
        return []
    c = [x[1] for x in d]
    I, dr, hi, lo = {0}, 0, 0, 0
    for i in range(1, len(c)):
        if dr >= 0 and c[i] > c[hi]:
            hi = i
        if dr <= 0 and c[i] < c[lo]:
            lo = i
        if dr <= 0 and c[i] >= c[lo] * (1 + TH):
            I.add(lo); dr, hi = 1, i
        elif dr >= 0 and c[i] <= c[hi] * (1 - TH):
            I.add(hi); dr, lo = -1, i
    I |= {hi, lo} if dr == 0 else {hi} if dr == 1 else {lo}
    return [d[i] for i in sorted(I)]


def r5(x):
    return float("%.5g" % x)


def oku(a):
    try:
        with open(a, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def yaz(a, j, **k):
    with open(a + ".tmp", "w", encoding="utf-8") as f:
        json.dump(j, f, ensure_ascii=False, **k)
    os.replace(a + ".tmp", a)


def main():
    B, E = oku(GUNLUK).get("stocks") or {}, oku(DOSYA)
    eski, simdi = E.get("stocks") or {}, datetime.datetime.now(datetime.timezone.utc)
    if len(B) < 50:
        print("bist100.json okunamadi")
        return
    sinir = (simdi - datetime.timedelta(days=TAZE_GUN)).strftime("%Y-%m-%d")
    gerek = [k for k in sorted(B, key=lambda k: ((eski.get(k) or {}).get("t", ""), k)) if (eski.get(k) or {}).get("t", "") < sinir]
    if not gerek and "--hepsi" not in sys.argv:
        print("dosya taze, indirme yok")
        return
    if "--hepsi" in sys.argv:
        gerek = sorted(B)
    st, K = {k: eski[k] for k in B if k in eski}, {}
    signal.signal(signal.SIGALRM, _alarm)
    for k in gerek:
        if time.time() - BASLA > BUTCE:
            K[k] = "sure butcesi doldu, sonraki calismada"
            continue
        d = B[k]["d"]
        i = min(40, len(d) - 1)                          # panel verisiyle ~2 ay ust uste biner: panelin basi kaysa da bosluk olmaz
        f0, c0 = d[i][0], d[i][4]
        try:
            signal.alarm(90)
            s, neden = birlestir(yahoo(k), tv(k), f0, c0)
            signal.alarm(0)
            # panelle ust uste binen gunler tutmali
            P = {r[0]: r[4] for r in d[:i]}
            sap = sorted(abs(x[1] / P[x[0]] - 1) for x in s if x[0] in P)
            if sap and sap[len(sap) // 2] > 0.03:
                raise RuntimeError("panel verisiyle uyusmadi: %%%.1f" % (sap[len(sap) // 2] * 100))
            st[k] = {"t": simdi.strftime("%Y-%m-%d"), "bas": s[0][0] if s else d[0][0], "f0": f0, "c0": c0, "gun": len(s),
                     "p": [[x[0], r5(x[1]), r5(x[2])] for x in donusler(s)]}
            K[k] = "%s - %s, %d gun%s" % (st[k]["bas"], f0, len(s), "; " + neden if neden else "")
        except (Exception, Sure) as e:
            signal.alarm(0)
            K[k] = "ALINAMADI: " + str(e)[:200]
        time.sleep(1)
    yaz(DOSYA, {"updatedAt": simdi.strftime("%Y-%m-%dT%H:%M:%SZ"), "stocks": st}, separators=(",", ":"))
    yaz(KONTROL, {"calisma": simdi.strftime("%Y-%m-%dT%H:%M:%SZ"), "hisseler": K}, indent=1)
    print("yazildi:", len(st), "hisse; alinamayan:", [k for k in K if K[k].startswith("ALINAMADI")])


if __name__ == "__main__":
    main()
