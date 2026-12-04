# KAP fon bildirimleri saglayicisi (borsapy'nin kap_holdings modulu) - kendi kendini onaran yukleyici
# Sorun (03.12.2026): borsapy'nin yeni surumleri PyPI'da artik bulunmayan "tradingview-screener>=3.0.0" paketini istiyor.
# pip bu yuzden cok eski borsapy 0.6.0'i kuruyor; o surumde kap_holdings yok -> fon_icerik.py ve nakit_fon.py KAP'i okuyamiyordu.
# Cozum (sirayla denenir, ilk calisan kullanilir):
#   1) Kurulu borsapy'de kap_holdings varsa normal yoldan
#   2) Kurulu paketin klasorunde kap_holdings.py varsa, paketin __init__'i calistirilmadan (eksik bagimlilik takilmaz)
#   3) PyPI'dan kap_holdings iceren surum bagimliliksiz (--no-deps) indirilir, yine __init__ calistirilmadan yuklenir
# Yuklemeden sonra sys.modules eski haline dondurulur; ayni islemdeki "import borsapy" kullanimi etkilenmez.
import os, sys, glob, types, zipfile, importlib, subprocess

DURUM = {}
SURUMLER = ("0.11.0", "0.10.2", "0.10.1", "0.10.0", "0.9.0")


def _dizinden(kok):
    """kok/borsapy/_providers/kap_holdings.py dosyasini paketin __init__'lerini calistirmadan yukler."""
    paket = os.path.join(kok, "borsapy")
    if not os.path.exists(os.path.join(paket, "_providers", "kap_holdings.py")):
        return None
    eski = {k: v for k, v in sys.modules.items() if k == "borsapy" or k.startswith("borsapy.")}
    for k in eski:
        del sys.modules[k]
    try:
        p1 = types.ModuleType("borsapy"); p1.__path__ = [paket]; sys.modules["borsapy"] = p1
        p2 = types.ModuleType("borsapy._providers"); p2.__path__ = [os.path.join(paket, "_providers")]
        sys.modules["borsapy._providers"] = p2; p1._providers = p2
        for _ in range(4):                       # eksik dis paket varsa (httpx vb.) bir kez kurulup tekrar denenir
            importlib.invalidate_caches()
            try:
                m = importlib.import_module("borsapy._providers.kap_holdings")
                return m.get_kap_holdings_provider()
            except ModuleNotFoundError as e:
                ad = (e.name or "").split(".")[0]
                if not ad or ad == "borsapy":
                    raise
                for k in [k for k in sys.modules if k.startswith("borsapy._providers.kap_holdings")]:
                    del sys.modules[k]
                DURUM.setdefault("kurulan", []).append(ad)
                subprocess.run([sys.executable, "-m", "pip", "install", "-q", ad.replace("_", "-")],
                               capture_output=True, text=True, timeout=180)
        return None
    finally:
        for k in [k for k in sys.modules if k == "borsapy" or k.startswith("borsapy.")]:
            del sys.modules[k]
        sys.modules.update(eski)


def kap_saglayici():
    # 1) normal yol
    try:
        from borsapy._providers.kap_holdings import get_kap_holdings_provider
        DURUM["kaynak"] = "kurulu borsapy"
        return get_kap_holdings_provider()
    except Exception as e:
        DURUM["kurulu"] = repr(e)[:160]
    # 2) kurulu paketin klasorunden
    try:
        import importlib.util
        sp = importlib.util.find_spec("borsapy")
        if sp and sp.submodule_search_locations:
            kok = os.path.dirname(list(sp.submodule_search_locations)[0])
            P = _dizinden(kok)
            if P is not None:
                DURUM["kaynak"] = "kurulu paket klasoru"
                return P
    except Exception as e:
        DURUM["klasor"] = repr(e)[:160]
    # 3) PyPI'dan bagimliliksiz indir
    for v in SURUMLER:
        d = "/tmp/kap_bp_" + v
        try:
            if not glob.glob(d + "/*.whl"):
                r = subprocess.run([sys.executable, "-m", "pip", "download", "-q", "--no-deps", "borsapy==" + v, "-d", d],
                                   capture_output=True, text=True, timeout=180)
                if r.returncode != 0:
                    DURUM.setdefault("indirme", []).append("%s: %s" % (v, (r.stderr or "")[-120:]))
                    continue
            whl = glob.glob(d + "/*.whl")
            if not whl:
                continue
            hedef = d + "/x"
            if not os.path.isdir(hedef):
                zipfile.ZipFile(whl[0]).extractall(hedef)
            P = _dizinden(hedef)
            if P is not None:
                DURUM["kaynak"] = "PyPI borsapy " + v + " (bagimliliksiz)"
                return P
            DURUM.setdefault("indirme", []).append("%s: kap_holdings yok" % v)
        except Exception as e:
            DURUM.setdefault("indirme", []).append("%s: %r" % (v, e))
    raise RuntimeError("KAP saglayicisi yuklenemedi: %s" % DURUM)
