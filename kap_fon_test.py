# borsapy Fund.get_holdings denemesi (panelde hicbir sey degistirmez; sadece kap-fon-test.json yazar)
import json, inspect, time, datetime, traceback
import borsapy as bp

OUT = {"zaman": str(datetime.datetime.utcnow()), "surum": getattr(bp, "__version__", "?"), "fonlar": {}}
try:
    OUT["get_holdings_doc"] = (bp.Fund.get_holdings.__doc__ or "")[:1500]
    OUT["get_holdings_kaynak"] = inspect.getsource(bp.Fund.get_holdings)[:3000]
except Exception as e:
    OUT["kaynak_hata"] = repr(e)[:200]

def duz(x, n=15):
    try:
        import pandas as pd
        if isinstance(x, pd.DataFrame):
            return {"tur": "DataFrame", "kolonlar": list(map(str, x.columns)), "satir": len(x),
                    "ilk": json.loads(x.head(n).to_json(orient="records", force_ascii=False))}
    except Exception:
        pass
    if isinstance(x, (list, tuple)):
        return {"tur": type(x).__name__, "satir": len(x), "ilk": [str(i)[:300] for i in x[:n]]}
    if isinstance(x, dict):
        return {"tur": "dict", "anahtar": list(map(str, x.keys()))[:30], "ornek": json.dumps(x, ensure_ascii=False, default=str)[:1500]}
    return {"tur": type(x).__name__, "ham": str(x)[:800]}

def kodlar():
    ks = []
    for dosya in ("fonlar.json", "yabanci.json"):
        try:
            j = json.load(open(dosya, encoding="utf-8"))
            ks += [r["k"] for r in j["fonlar"]][:6]
        except Exception:
            pass
    return list(dict.fromkeys(["YIT", "AFT", "IJC"] + ks))[:14]

for k in kodlar():
    t0 = time.time()
    try:
        OUT["fonlar"][k] = {"sn": None, "sonuc": duz(bp.Fund(k).get_holdings())}
    except Exception as e:
        OUT["fonlar"][k] = {"sn": None, "hata": repr(e)[:300]}
    OUT["fonlar"][k]["sn"] = round(time.time() - t0, 1)
    time.sleep(1)

json.dump(OUT, open("kap-fon-test.json", "w"), indent=1, ensure_ascii=False, default=str)
print({k: ("hata" if "hata" in v else "ok") for k, v in OUT["fonlar"].items()})
