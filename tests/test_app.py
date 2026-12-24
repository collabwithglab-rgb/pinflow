"""Il giro intero con microfono, Whisper e finestra finti; e le porte chiuse del pannello."""
import http.client
import json
import time

import pytest

from dettatura import app as modulo
from dettatura import cerca, config, pannello


class MotoreFinto:
    dove = "cpu/int8"

    def __init__(self, testo="ehm prova prova di dettatura"):
        self.testo, self.chiesti = testo, []

    def trascrivi(self, wav, cartella, lingua, calde=(), dispositivo="auto"):
        self.chiesti.append((wav, lingua, list(calde)))
        return self.testo

    def riposa(self, minuti):
        return False


@pytest.fixture
def casa(tmp_path, monkeypatch):
    for nome, valore in (("CARTELLA", tmp_path), ("FILE", tmp_path / "i.json"), ("MODELLI", tmp_path / "m")):
        monkeypatch.setattr(config, nome, valore)
    c = cerca.cartella_di("a/uno", tmp_path / "m")
    c.mkdir(parents=True)
    (c / "completo.json").write_text("{}")
    return tmp_path


def _app(motore, **k):
    stati, scritti = [], []
    a = modulo.App(lambda n, v=0.0: stati.append(n), motore, lambda stato, ev, mic: {"esito": "ok", "wav": b"W"},
                   lambda testo, finestra: scritti.append((testo, finestra)) or "scritto", lambda: 77, **k)
    return a, stati, scritti


def _attendi(f):
    fine = time.monotonic() + 3
    while not f() and time.monotonic() < fine:
        time.sleep(0.01)
    assert f()


def test_dal_tasto_al_testo(casa):
    m = MotoreFinto()
    a, stati, scritti = _app(m)
    a.aggiorna({"modello": "a/uno", "dizionario": [{"dico": "dettatura", "scrivi": "Dettatura"}]})
    import threading
    threading.Thread(target=a._lavora, daemon=True).start()
    a.evento(modulo.INIZIA)
    _attendi(lambda: "scritto" in stati)
    a.chiudi()
    assert scritti == [("Prova di Dettatura", 77)] and m.chiesti == [(b"W", "it", ["Dettatura"])] and stati[0] == "ascolto"


def test_senza_modello_non_registra(casa):
    a, stati, _ = _app(MotoreFinto())
    a.evento(modulo.INIZIA)
    assert stati == ["senza_modello"] and a._sessione is None


def test_impostazioni_sbagliate_tornano_buone():
    i = config.normalizza({"tasto": ["x"], "modo": "boh", "lingua": "xx", "spegni_dopo_min": -3, "dizionario": [{"dico": "A"}, {"dico": "a"}, 3],
                           "snippet": [{"dico": "s"}]})
    assert i == {**config.PREDEFINITE, "dizionario": [{"dico": "A", "scrivi": ""}]}


def test_il_pannello_si_apre_solo_con_la_chiave_e_una_volta(casa):
    a, _, _ = _app(MotoreFinto())
    p = pannello.Pannello(a, apri=lambda u: None)
    indirizzo = p.apri()
    porta = p.srv.server_address[1]

    def chiama(metodo, via, corpo=None, **testate):
        c = http.client.HTTPConnection("127.0.0.1", porta, timeout=5)
        c.request(metodo, via, corpo, {k.replace("_", "-"): v for k, v in testate.items()})
        r = c.getresponse()
        return r.status, r.read(), r
    try:
        assert chiama("GET", "/stato")[0] == 403
        chiave = "/?t=" + indirizzo.split("t=")[1]
        codice, _, r = chiama("GET", chiave)
        b = r.getheader("Set-Cookie").split(";")[0]
        assert codice == 302 and chiama("GET", chiave)[0] == 403, "la chiave vale una volta"
        assert chiama("GET", "/stato", Cookie=b, Host="male.example")[0] == 403
        stato = json.loads(chiama("GET", "/stato", Cookie=b)[1])
        assert stato["ok"] and stato["scelto"] is not None or stato["pc"]
        buona = f"http://127.0.0.1:{porta}"
        assert chiama("POST", "/imposta", '{"lingua":"en"}', Cookie=b)[0] == 403, "senza Origin niente scritture"
        assert chiama("POST", "/imposta", '{"lingua":"en"}', Cookie=b, Origin="http://male.example")[0] == 403
        assert json.loads(chiama("POST", "/imposta", '{"lingua":"en"}', Cookie=b, Origin=buona)[1])["imp"]["lingua"] == "en"
        assert json.loads(chiama("POST", "/scarica", '{"repo":"../x"}', Cookie=b, Origin=buona)[1]) == {"ok": False, "motivo": "repo"}
    finally:
        p.chiudi()
