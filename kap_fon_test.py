# borsapy'nin KAP fon raporunu nasil buldugunu inceler (panelde hicbir sey degistirmez; sadece kap-fon-test.json yazar)
import json, inspect, re, os, glob, datetime
import borsapy as bp

OUT = {"zaman": str(datetime.datetime.utcnow()), "surum": getattr(bp, "__version__", "?")}
OUT["get_holdings"] = inspect.getsource(bp.Fund.get_holdings)[1800:6000]
kok = os.path.dirname(bp.__file__)
OUT["dosyalar"] = []
for p in sorted(glob.glob(kok + "/**/*.py", recursive=True)):
    s = open(p, encoding="utf-8", errors="ignore").read()
    if re.search(r"PDR|Portf[öo]y Da[ğg][ıi]l[ıi]m|get_holdings|portfolio_distribution|BildirimPdf", s):
        OUT["dosyalar"].append({"dosya": os.path.relpath(p, kok), "boyut": len(s),
                                "satirlar": [m.group(0)[:200] for m in re.finditer(r".*(PDR|Portf[öo]y Da[ğg][ıi]l[ıi]m|BildirimPdf|memberDisclosure|disclosure|api/).*", s)][:40]})
# KAP saglayicisindaki fon-rapor fonksiyonlarinin kaynagi
OUT["fonksiyonlar"] = {}
for p in glob.glob(kok + "/**/*.py", recursive=True):
    s = open(p, encoding="utf-8", errors="ignore").read()
    for m in re.finditer(r"\n    def (\w*(?:holding|pdr|disclosure|portfolio_dist|find_report|fund_report)\w*)\(", s, re.I):
        i = m.start() + 1
        j = s.find("\n    def ", i + 10)
        OUT["fonksiyonlar"][os.path.relpath(p, kok) + "::" + m.group(1)] = s[i:j if j > 0 else i + 4000][:4500]
json.dump(OUT, open("kap-fon-test.json", "w"), indent=1, ensure_ascii=False, default=str)
print(len(OUT["dosyalar"]), len(OUT["fonksiyonlar"]))
