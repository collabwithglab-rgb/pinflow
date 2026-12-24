"""snippet vocali. Scrittura e appunti finti, mai quelli veri."""
import pytest

from pinflow import app_lavoro, comandi_voce, snippet, stile_app
from tests.test_app import _app
from tests.test_comandi_voce import _detta

VOCI = [{"dico": "il mio indirizzo", "testo": "Via Roma 1\n00100 Roma"}, {"dico": "Buongiorno a tutti", "testo": "Buongiorno,\nbuon lavoro"}]


@pytest.mark.parametrize("a,b", [
    ("Il mio indirizzo.", "il mio indirizzo"),
    ("  «Il  mio, indirizzo!» ", "il mio indirizzo"),
    ("Perché", "perché"),
    ("l'indirizzo", "l’indirizzo"),
])
def test_chiave(a, b):
    assert snippet.chiave(a) == snippet.chiave(b)


def test_chiave_tiene_gli_accenti():
    assert snippet.chiave("Perché") == "perché" and snippet.chiave("perche") != snippet.chiave("perché")
    assert snippet.chiave("...") == ""


def test_trova_solo_se_la_frase_e_da_sola():
    assert snippet.trova("Il mio indirizzo.", VOCI) == "Via Roma 1\n00100 Roma"
    assert snippet.trova("buongiorno a tutti", VOCI) == "Buongiorno,\nbuon lavoro"
    assert snippet.trova("scrivi il mio indirizzo", VOCI) is None
    assert snippet.trova("il mio indirizzo è bello", VOCI) is None
    assert snippet.trova("", VOCI) is None and snippet.trova("ciao", None) is None
    assert snippet.trova("ciao", [{"dico": "ciao", "testo": ""}, "x"]) is None


def _app_snippet(tmp_path, monkeypatch, frase, esito="scritto"):
    monkeypatch.setattr(stile_app, "finestra", lambda h: ("whatsapp.exe", "", ""))
    regs = {"parole": [], "frasi": [], "stat": []}
    monkeypatch.setattr(app_lavoro.parole, "registra_parole", lambda *a, **k: regs["parole"].append(a))
    monkeypatch.setattr(app_lavoro.frasi, "registra", lambda *a, **k: regs["frasi"].append(a))
    monkeypatch.setattr(app_lavoro.statistiche, "registra", lambda **k: regs["stat"].append(k))
    esatti, normali = [], []
    a = _app(tmp_path, lambda *x: frase, fn_scrivi=lambda t, h: normali.append(t) or "scritto")
    a._fn_incolla_esatto = lambda t, h: esatti.append((t, h)) or esito
    a.aggiorna_impostazioni({"snippet": VOCI, "statistiche_parole": True})
    return a, esatti, normali, regs


def test_snippet_incolla_esatto_senza_ai_ne_statistiche_di_parole(tmp_path, monkeypatch):
    a, esatti, normali, regs = _app_snippet(tmp_path, monkeypatch, "Il mio indirizzo.")

    class N:
        def audio(self, *x):
            return None

        def nota_locale(self, *x):
            pass

        def correggi(self, *x, **k):
            raise AssertionError("AI usata")

    a._nuvola = N()
    _detta(a)
    a.chiudi()
    assert esatti == [("Via Roma 1\n00100 Roma", 42)] and normali == []
    assert a.ultima_correzione is None and a.ultima_dettatura["finale"] == "Via Roma 1\n00100 Roma"
    voce = a.dettature[0]
    assert voce["snippet"] == "Il mio indirizzo." and voce["testo"] == "Via Roma 1\n00100 Roma" and "stile" not in voce
    assert regs["parole"] == [] and regs["frasi"] == []
    assert regs["stat"][0]["parole"] == 3  # solo le parole dette


def test_frase_dentro_un_discorso_resta_testo_normale(tmp_path, monkeypatch):
    a, esatti, normali, regs = _app_snippet(tmp_path, monkeypatch, "Questo è il mio indirizzo.")
    _detta(a)
    a.chiudi()
    assert esatti == [] and normali and "snippet" not in a.dettature[0] and regs["parole"]


def test_premi_invio_dopo_lo_snippet(tmp_path, monkeypatch):
    inv = []
    monkeypatch.setattr(comandi_voce, "premi_invio", lambda hwnd=0, **k: inv.append(hwnd) or True)
    a, esatti, _, _ = _app_snippet(tmp_path, monkeypatch, "il mio indirizzo, premi invio")
    _detta(a)
    a.chiudi()
    assert esatti and inv == [42]


def test_snippet_negli_appunti_non_preme_invio(tmp_path, monkeypatch):
    inv = []
    monkeypatch.setattr(comandi_voce, "premi_invio", lambda hwnd=0, **k: inv.append(hwnd) or True)
    a, esatti, _, _ = _app_snippet(tmp_path, monkeypatch, "il mio indirizzo, premi invio", esito="appunti")
    _detta(a)
    a.chiudi()
    assert esatti and inv == [] and a.dettature[0]["esito"] == "appunti"


def test_reincolla_con_a_capo_usa_incolla_esatto(tmp_path):
    esatti, normali = [], []
    a = _app(tmp_path, lambda *x: "x", fn_scrivi=lambda t, h: normali.append(t) or "scritto")
    a._fn_incolla_esatto = lambda t, h: esatti.append(t) or "scritto"
    a.ultima_dettatura = {"finale": "riga uno\nriga due", "grezzo": None}
    assert a.reincolla_ultima() == "scritto"
    a.ultima_dettatura = {"finale": "una riga sola", "grezzo": None}
    a.reincolla_ultima()
    a.chiudi()
    assert esatti == ["riga uno\nriga due"] and normali == ["una riga sola"]
