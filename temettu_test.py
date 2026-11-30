# TEMETTU kaynak testi: hangi kaynak (borsapy/Is Yatirim, Yahoo, KAP) temettu gecmisini ve yaklasan temettuyu veriyor? Panele yazmaz.
import json, datetime, urllib.request, time, traceback
UA = {"User-Agent": "Mozilla/5.0"}
OUT = {"tarih": datetime.date.today().isoformat(), "borsapy": {}, "yahoo": {}, "ozellikler": [], "notlar": []}
KODLAR = ["FROTO", "SAHOL", "ENJSA", "ANHYT", "BRYAT", "TUPRS", "ASELS", "BIMAS", "THYAO", "KCHOL"]

def get(url):
    for i in range(3):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40))
        except Exception as e:
            if i == 2: raise
            time.sleep(3 * (i + 1))

def tablo(x, n=4):
    try:
        if hasattr(x, "reset_index"):
            x = x.reset_index()
        if hasattr(x, "to_dict"):
            rs = x.to_dict("records")
            return {"kolonlar": [str(c) for c in getattr(x, "columns", [])], "satir": len(rs), "ilk": rs[:n], "son": rs[-n:]}
        return {"tip": type(x).__name__, "deger": str(x)[:400]}
    except Exception as e:
        return {"hata": str(e)[:200]}

try:
    import borsapy as bp
    t = bp.Ticker("FROTO")
    OUT["ozellikler"] = sorted(a for a in dir(t) if not a.startswith("_"))
    for k in KODLAR:
        r = {}
        for ad in ("dividends", "temettu", "calendar", "splits", "actions"):
            try:
                v = getattr(bp.Ticker(k), ad, None)
                if v is None: r[ad] = "yok"; continue
                v = v() if callable(v) else v
                r[ad] = tablo(v)
            except Exception as e:
                r[ad] = "hata: " + (type(e).__name__ + ": " + str(e))[:160]
        OUT["borsapy"][k] = r
        time.sleep(1)
except Exception:
    OUT["notlar"].append("borsapy: " + traceback.format_exc()[-300:])

for k in KODLAR:
    try:
        j = get("https://query1.finance.yahoo.com/v8/finance/chart/%s.IS?range=max&interval=1mo&events=div%%7Csplit" % k)["chart"]["result"][0]
        ev = j.get("events", {})
        dv = sorted((datetime.datetime.utcfromtimestamp(v["date"]).strftime("%Y-%m-%d"), v["amount"]) for v in (ev.get("dividends") or {}).values())
        OUT["yahoo"][k] = {"temettu_sayisi": len(dv), "ilk": dv[:3], "son": dv[-6:], "bolunme": len(ev.get("splits") or {}), "para": j["meta"].get("currency")}
    except Exception as e:
        OUT["yahoo"][k] = "hata: " + str(e)[:160]
    time.sleep(1)

json.dump(OUT, open("temettu-test.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
print("bitti")
