# BIST 100 hisselerinin 2008'den bugune ceyrek bilancolari: bilanco-gecmis.json (bilanco-gecmis.yml calistirir)
# Kaynak: Is Yatirim MaliTablo (KAP bilancolari), karlilik_veri.py'deki ayni okuma. Uydurma yok: gelmeyen ceyrek yazilmaz.
# Kayit: {"hisse": {KOD: {"g": grup, "d": {"2024/9": [yil basindan net kar, ozkaynak, odenmis sermaye]}, "tam": eski yillar bitti mi}}}
# Eski ceyrekler bir kez alinir ve saklanir; sonraki calismalarda yalniz eksikler ve son dort ceyrek istenir.
import concurrent.futures, datetime, json, sys, time

import karlilik_veri as kv

ILK = 2008
SURE = 38 * 60
kv.KALEMLER.update({"2OA": "sermaye"})
T0 = time.time()


def oku(f, y):
    try:
        return json.load(open(f, encoding="utf-8"))
    except Exception:
        return y


def ceyrekler(simdi=None):
    """En yeniden eskiye butun ceyrek sonlari."""
    s = kv.aday_donemler(simdi)[0]
    out = []
    for y in range(s[0], ILK - 1, -1):
        for p in (12, 9, 6, 3):
            if (y, p) <= s:
                out.append((y, p))
    return out


def al(kod, eski, grup, fetch=None):
    """Donen: (kayit, istek sayisi). Sure biterse yarim kayit doner, sonraki calisma tamamlar."""
    fetch = fetch or kv.maliyet
    R = {"g": eski.get("g"), "d": dict(eski.get("d") or {}), "tam": bool(eski.get("tam"))}
    C = ceyrekler()
    ist = C[:4] if R["tam"] else [c for i, c in enumerate(C) if i < 4 or "%d/%d" % c not in R["d"]]
    n = bos = hata = 0
    gruplar = [R["g"]] if R["g"] else ([grup] if grup else []) + [g for g in ("XI_29", "UFRS") if g != grup]
    for i in range(0, len(ist), 4):
        if time.time() - T0 > SURE:
            return R, n
        b = ist[i:i + 4]
        q = b + [b[-1]] * (4 - len(b))
        geldi = False
        for g in gruplar:
            try:
                A = fetch(kod, g, q)
                n += 1
            except Exception as e:
                hata += 1
                print(kod, g, b[0], "HATA", str(e)[:80])
                if hata >= 3:
                    return R, n
                continue
            net, ozk, ser = A.get("net") or A.get("net_alt"), A.get("ozk") or A.get("ozk_alt"), A.get("sermaye")
            for j, c in enumerate(b):
                if net and ozk and net[j] and ozk[j]:
                    R["d"]["%d/%d" % c] = [net[j], ozk[j], ser[j] if ser else None]
                    geldi = True
            if geldi:
                R["g"], gruplar = g, [g]
                break
        bos = 0 if geldi else bos + 1
        if bos >= 3:          # uc istek (3 yil) ust uste bos: sirket o yillarda halka acik degildi
            break
        time.sleep(0.15)
    if hata == 0 and R["d"]:
        R["tam"] = True
    return R, n


def main():
    b = oku("bist100.json", {})
    liste = b.get("liste") or list(b.get("stocks") or {})
    if not liste:
        sys.exit("hisse listesi okunamadi")
    j = oku("bilanco-gecmis.json", {})
    H = dict(j.get("hisse") or {})
    K = (oku("karlilik.json", {}) or {}).get("stocks") or {}
    # once hic kaydi olmayanlar ve buyuk sirketler
    en = lambda k: 0 if "BIST30" in ((K.get(k) or {}).get("endeks") or []) else 1
    sira = sorted(liste, key=lambda k: (bool((H.get(k) or {}).get("tam")), en(k)))
    top = 0
    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        fs = {ex.submit(al, k, H.get(k) or {}, (K.get(k) or {}).get("grup")): k for k in sira}
        for f in concurrent.futures.as_completed(fs):
            k = fs[f]
            try:
                r, n = f.result()
                top += n
                if r["d"]:
                    H[k] = r
            except Exception as e:
                print(k, "HATA", repr(e)[:100])
    cik = {"kaynak": "Is Yatirim MaliTablo (KAP)", "hisse": {k: dict(H[k], d=dict(sorted(H[k]["d"].items(), key=lambda x: tuple(map(int, x[0].split("/")))))) for k in sorted(H)}}
    if cik["hisse"] == (j.get("hisse") or {}):
        print("ayni")
        return
    cik["updatedAt"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    json.dump(cik, open("bilanco-gecmis.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    ilk = sorted(min(int(q.split("/")[0]) for q in v["d"]) for v in H.values())
    print("hisse", len(H), "| tam", sum(v["tam"] for v in H.values()), "| istek", top, "| sure %d sn" % (time.time() - T0), "| ilk yil dagilimi", {y: ilk.count(y) for y in sorted(set(ilk))})


if __name__ == "__main__":
    main()
