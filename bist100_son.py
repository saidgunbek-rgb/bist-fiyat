# bist100.json (5 MB) icinden her hissenin son 260 gunluk mumunu alip kucuk bir dosya uretir: bist100-son.json
# Favoriler ve hizli ekranlar bunu kullanir; tam dosya yalnizca Hisse analizi sayfasinda gerekir.
import json, sys
try:
    d = json.load(open("bist100.json", encoding="utf-8"))
    st = {}
    for k, v in (d.get("stocks") or {}).items():
        sr = v.get("d") or []
        if len(sr) >= 150:
            st[k] = {"ad": v.get("ad", ""), "d": sr[-260:], "son": sr[-1][0]}
    if d.get("updated") and len(st) >= 50:
        o = {"updated": d["updated"], "updatedAt": d.get("updatedAt"), "adlar": d.get("adlar") or {}, "stocks": st}
        json.dump(o, open("bist100-son.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        print("bist100-son.json:", len(st), "hisse")
    else:
        print("yetersiz veri; dosya degistirilmedi")
except Exception as e:
    print("bist100-son atlandi:", e)
