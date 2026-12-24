"""«Rifai» dalla cronologia: audio solo in RAM, altro stile, altro motore, rotte."""
import http.client
import json
import threading
from collections import deque
from pathlib import Path
from types import SimpleNamespace

import pytest

from pinflow import pannello as pn
from pinflow import rifai


class NuvolaFinta:
    def __init__(self):
        self.chiamate = []

    def correggi(self, testo, imp, privato, stile="appunti"):
        self.chiamate.append((testo, stile, privato))
        return testo.capitalize() + ".", (testo, testo.capitalize() + ".")


def _app(tmp_path: Path, voci=None):
    copiati, trascritti = [], []
    app = SimpleNamespace(
        impostazioni={"lingua": "it", "pulizia": True, "dizionario": []}, _lock=threading.Lock(),
        dettature=deque(voci if voci is not None else []), stato="off", ultimo_audio=None, rms=0.0, file_statistiche=tmp_path / "s.json",
        _fn_copia=lambda t: copiati.append(t) or True,
        _fn_trascrivi=lambda wav, lingua, parole, secondi: trascritti.append(wav) or "ciao dal motore locale",
        _fn_stato_motore=lambda: {}, _nuvola=NuvolaFinta(), copiati=copiati, trascritti=trascritti)
    return app


def _voce(q=100.0, **extra):
    return {"testo": "Ciao a tutti.", "quando": q, "secondi": 2.0, "esito": "scritto", "grezzo": "ciao a tutti", "stile": "chat", "app": "x.exe", **extra}


def test_audio_solo_ultime_5_e_tetto(tmp_path):
    app = _app(tmp_path)
    for q in range(8):
        rifai.ricorda(app, float(q), b"x" * 10)
    assert list(app._rifai_stato["audio"]) == [3.0, 4.0, 5.0, 6.0, 7.0]
    rifai.ricorda(app, 9.0, None)
    assert 9.0 not in app._rifai_stato["audio"]
    rifai.ricorda(app, 10.0, b"y" * (rifai.MAX_BYTE - 5))
    assert list(app._rifai_stato["audio"]) == [10.0]


def test_elenco_segna_audio_e_non_tocca_originali(tmp_path):
    app = _app(tmp_path, [_voce(2.0), _voce(1.0)])
    rifai.ricorda(app, 2.0, b"a")
    el = rifai.elenco(app)
    assert [v["audio"] for v in el] == [True, False]
    assert "audio" not in app.dettature[0]


def test_solo_stile_codice_senza_rete(tmp_path):
    app = _app(tmp_path, [_voce()])
    r = rifai.rifai(app, 0, 100.0, stile="codice")
    assert r["ok"] and r["testo"] == "ciao a tutti"
    assert app._nuvola.chiamate == []
    assert app.dettature[0]["stile"] == "codice" and app.dettature[0]["testo"] == "ciao a tutti"
    assert app.copiati == ["ciao a tutti"]


def test_solo_stile_riparte_dal_grezzo_con_correzione(tmp_path):
    app = _app(tmp_path, [_voce()])
    r = rifai.rifai(app, 0, 100.0, stile="mail")
    assert r["ok"] and app._nuvola.chiamate == [("ciao a tutti", "mail", False)]
    assert app.dettature[0]["stile"] == "mail" and app.dettature[0]["grezzo"] == "ciao a tutti"
    assert app.copiati == ["Ciao a tutti."]


def test_motore_locale_con_audio(tmp_path):
    app = _app(tmp_path, [_voce()])
    rifai.ricorda(app, 100.0, b"WAV")
    r = rifai.rifai(app, 0, 100.0, motore="locale")
    assert r["ok"] and app.trascritti == [b"WAV"]
    assert app.dettature[0]["testo"] == "Ciao dal motore locale" and app.dettature[0]["stile"] == "chat"
    assert app.copiati == ["Ciao dal motore locale"]


def test_motore_groq_finto_e_senza_chiave(tmp_path, monkeypatch):
    app = _app(tmp_path, [_voce()])
    rifai.ricorda(app, 100.0, b"WAV", privato=True)
    monkeypatch.setattr(rifai.chiave, "chiave_groq", lambda *a: "")
    assert "chiave" in rifai.rifai(app, 0, 100.0, motore="groq")["errore"]
    monkeypatch.setattr(rifai.chiave, "chiave_groq", lambda *a: "k")
    monkeypatch.setattr(rifai.sforzo, "trascrivi_groq", lambda wav, lingua="it", *a, **k: "buongiorno a voi")
    r = rifai.rifai(app, 0, 100.0, motore="groq", stile="appunti")
    assert r["ok"] and app.dettature[0]["testo"] == "Buongiorno a voi." and app._nuvola.chiamate[-1][2] is True
    monkeypatch.setattr(rifai.sforzo, "trascrivi_groq", lambda *a, **k: None)
    assert not rifai.rifai(app, 0, 100.0, motore="groq")["ok"]


def test_errori_senza_audio_quando_diverso_e_voci_speciali(tmp_path):
    app = _app(tmp_path, [_voce(), _voce(5.0, snippet="x")])
    assert "audio" in rifai.rifai(app, 0, 100.0, motore="locale")["errore"]
    assert rifai.rifai(app, 0, 99.0, stile="mail")["errore"] == "La cronologia è cambiata, riprova."
    assert rifai.rifai(app, 7, 100.0, stile="mail")["errore"] == "La cronologia è cambiata, riprova."
    assert not rifai.rifai(app, 1, 5.0, stile="mail")["ok"]
    assert not rifai.rifai(app, 0, 100.0)["ok"] and not rifai.rifai(app, 0, 100.0, stile="rosa")["ok"]
    assert app.copiati == []


def test_un_rifacimento_alla_volta(tmp_path):
    app = _app(tmp_path, [_voce()])
    rifai._stato(app)["lavoro"].acquire()
    assert "già" in rifai.rifai(app, 0, 100.0, stile="mail")["errore"]


def test_non_tocca_statistiche(tmp_path):
    app = _app(tmp_path, [_voce()])
    rifai.rifai(app, 0, 100.0, stile="mail")
    assert not (tmp_path / "s.json").exists()


@pytest.fixture()
def aperto(tmp_path, monkeypatch):
    monkeypatch.setattr(pn, "vram", lambda *a: {"ok": False})
    app = _app(tmp_path, [_voce()])
    rifai.ricorda(app, 100.0, b"WAV")
    app.aggiorna_impostazioni = lambda d: app.impostazioni
    app.prova_microfono = lambda a: None
    comandi: list = []
    p = pn.Pannello(app, percorso_edge=tmp_path / "e.exe", popen=lambda a, **k: comandi.append(a))
    p.apri()
    url = next(x for x in comandi[0] if x.startswith("--app=")).removeprefix("--app=")
    porta = p.srv.server_address[1]
    c = http.client.HTTPConnection("127.0.0.1", porta, timeout=5)
    c.request("GET", url[url.index("/?t="):])
    r = c.getresponse()
    r.read()
    cookie = r.getheader("Set-Cookie").split(";")[0]
    c.close()

    def chiedi(metodo, via, corpo=None):
        c = http.client.HTTPConnection("127.0.0.1", porta, timeout=5)
        c.request(metodo, via, body=json.dumps(corpo) if corpo is not None else None, headers={"Cookie": cookie})
        r = c.getresponse()
        d = r.read()
        c.close()
        return r.status, json.loads(d) if d and r.getheader("Content-Type", "").startswith("application/json") else d

    yield app, chiedi
    p.chiudi()


def test_rotte_get_e_post(aperto):
    app, chiedi = aperto
    st, el = chiedi("GET", "/dettature")
    assert st == 200 and el[0]["audio"] is True
    st, r = chiedi("POST", "/dettature/rifai", {"indice": 0, "quando": 100.0, "stile": "codice"})
    assert st == 200 and r["ok"] and r["testo"] == "ciao a tutti"
    st, r = chiedi("POST", "/dettature/rifai", {"indice": 0, "quando": "x"})
    assert not r["ok"]
    st, r = chiedi("POST", "/dettature/rifai", {"indice": 0, "quando": 1.0, "stile": "mail"})
    assert r["errore"] == "La cronologia è cambiata, riprova."
    st, js = chiedi("GET", "/pannello_rifai.js")
    assert st == 200 and b"rifaiRiga" in js


def test_correzione_muta_non_sostituisce_il_testo_corretto_col_grezzo(tmp_path):
    """Revisione se la correzione non risponde, il rifacimento di solo stile non deve rimettere il testo grezzo."""
    app = _app(tmp_path, [_voce()])
    app._nuvola.correggi = lambda testo, imp, privato, stile="appunti": (testo, None)  # come quando Groq e Locale tacciono
    r = rifai.rifai(app, 0, 100.0, stile="mail")
    assert not r["ok"] and "correzione" in r["errore"]
    assert app.dettature[0]["testo"] == "Ciao a tutti." and app.dettature[0]["stile"] == "chat" and app.copiati == []
    assert rifai.rifai(app, 0, 100.0, stile="codice")["ok"]  # «codice» è proprio il testo grezzo: lì va bene
