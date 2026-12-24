"""PC DET-02 — W2 «premi invio» a fine frase e W1 annulla la correzione AI."""
import time
from pathlib import Path

import pytest

from pinflow import comandi_voce
from pinflow.tasto import BLOCCA, INIZIA  # noqa: F401
from tests.test_app import _app, _attendi


@pytest.mark.parametrize("detto,atteso", [
    ("Ciao come stai. Premi invio.", "Ciao come stai."),
    ("ciao come stai, premi invio", "ciao come stai"),
    ("Ciao Marco ci vediamo alle sei, premi, invio!", "Ciao Marco ci vediamo alle sei"),
    ("Va bene. Manda invio", "Va bene."),
    ("ok. E premi il tasto invio.", "ok."),
    ("grazie mille. Invia.", "grazie mille."),
    ("grazie mille, invia", "grazie mille"),
    ("Premi Enter", ""),
    ("premi invio.", ""),
    ("ciao, e invio", "ciao"),
])
def test_invio_a_fine_frase(detto, atteso):
    assert comandi_voce.estrai_invio(detto) == (atteso, True)


@pytest.mark.parametrize("detto", [
    "premi invio per continuare",  # a metà: mai
    "poi premi invio e vediamo cosa succede",
    "ho fatto l'invio del pacco",
    "lo invia domani",  # «invia» senza confine di frase: discorso normale
    "è la data di invio",
    "",
])
def test_non_e_un_comando(detto):
    assert comandi_voce.estrai_invio(detto) == (detto.strip(), False)


def _nuvola(prima_dopo):
    class N:
        def audio(self, *a):
            return None

        def correggi(self, testo, imp, privato):
            return prima_dopo[1], prima_dopo

        def nota_locale(self, *a):
            pass

    return N()


def _detta(a):
    a.gestisci_evento_tasto(INIZIA)
    _attendi(lambda: a._sessione is None)
    a.aspetta_coda()


def test_invio_dopo_incolla_e_correzione_non_lo_vede(tmp_path: Path, monkeypatch):
    ordine, visti = [], []
    monkeypatch.setattr(comandi_voce, "premi_invio", lambda hwnd=0, **k: ordine.append(("invio", hwnd)) or True)
    a = _app(tmp_path, lambda *x: "ciao a tutti come state. Premi invio.",
             fn_scrivi=lambda t, h: ordine.append(("testo", t)) or "scritto")

    class N:
        def audio(self, *a):
            return None

        def nota_locale(self, *a):
            pass

        def correggi(self, testo, imp, privato):
            visti.append(testo)
            return testo + "!", (testo, testo + "!")

    a._nuvola = N()
    _detta(a)
    a.chiudi()
    assert visti == ["Ciao a tutti come state."]  # la correzione riceve il testo senza la frase di comando
    assert ordine == [("testo", "Ciao a tutti come state.!"), ("invio", 42)]


def test_invio_non_parte_se_il_testo_e_finito_negli_appunti(tmp_path: Path, monkeypatch):
    premuto = []
    monkeypatch.setattr(comandi_voce, "premi_invio", lambda *a, **k: premuto.append(1) or True)
    a = _app(tmp_path, lambda *x: "ciao a tutti. premi invio", fn_scrivi=lambda t, h: "appunti")
    _detta(a)
    a.chiudi()
    assert premuto == []


def test_solo_premi_invio_preme_il_tasto(tmp_path: Path, monkeypatch):
    premuto = []
    monkeypatch.setattr(comandi_voce, "premi_invio", lambda hwnd=0, **k: premuto.append(hwnd) or True)
    a = _app(tmp_path, lambda *x: "Premi invio.", fn_scrivi=lambda t, h: pytest.fail("niente testo"))
    _detta(a)
    a.chiudi()
    assert premuto == [42]


def test_invio_spento_dalle_impostazioni(tmp_path: Path, monkeypatch):
    premuto, scritti = [], []
    monkeypatch.setattr(comandi_voce, "premi_invio", lambda *a, **k: premuto.append(1) or True)
    a = _app(tmp_path, lambda *x: "ciao a tutti. premi invio", fn_scrivi=lambda t, h: scritti.append(t) or "scritto")
    a.impostazioni["invio_a_voce"] = False
    _detta(a)
    a.chiudi()
    assert premuto == [] and "invio" in scritti[0].lower()


def _app_corretta(tmp_path, scritti, copiati, **kw):
    a = _app(tmp_path, lambda *x: "ciao a tutti come state oggi",
             fn_scrivi=lambda t, h: scritti.append((t, h)) or "scritto", fn_copia=lambda t: copiati.append(t) or True, **kw)
    a._nuvola = _nuvola(("Ciao a tutti come state oggi", "Ciao a tutti, come state oggi?"))
    return a


def test_annulla_sostituisce_il_testo_corretto(tmp_path: Path):
    scritti, copiati, selezionati = [], [], []
    a = _app_corretta(tmp_path, scritti, copiati)
    a._fn_seleziona = lambda n: selezionati.append(n) or True
    _detta(a)
    assert a.dettature[0]["grezzo"] == "Ciao a tutti come state oggi"
    assert a.annulla_correzione() == "sostituito"
    assert selezionati == [len("Ciao a tutti, come state oggi?") + 1]  # testo + spazio finale
    assert scritti[-1] == ("Ciao a tutti come state oggi", 42)
    assert a.annulla_correzione() == "niente"  # già annullata
    a.chiudi()


def test_annulla_finestra_cambiata_o_vecchia_va_negli_appunti(tmp_path: Path):
    scritti, copiati = [], []
    a = _app_corretta(tmp_path, scritti, copiati)
    a._fn_seleziona = lambda n: pytest.fail("non deve selezionare")
    _detta(a)
    a._fn_finestra = lambda: 99  # il fuoco è altrove
    assert a.annulla_correzione() == "appunti"
    assert copiati == ["Ciao a tutti come state oggi"]
    a._fn_finestra = lambda: 42
    a.ultima_dettatura["grezzo"] = "Ciao a tutti come state oggi"
    a.ultima_dettatura["quando"] = time.monotonic() - 500  # troppo tempo
    assert a.annulla_correzione() == "appunti"
    a.chiudi()


def test_annulla_senza_correzione_non_fa_niente(tmp_path: Path):
    copiati = []
    a = _app(tmp_path, lambda *x: "ciao a tutti come state", fn_scrivi=lambda t, h: "scritto", fn_copia=copiati.append)
    _detta(a)
    assert a.annulla_correzione() == "niente" and copiati == []
    a.chiudi()


def test_copia_grezzo_dal_pannello(tmp_path: Path):
    copiati = []
    a = _app_corretta(tmp_path, [], copiati)
    _detta(a)
    assert a.copia(0, grezzo=True) and a.copia(0)
    assert copiati == ["Ciao a tutti come state oggi", "Ciao a tutti, come state oggi?"]
    a.chiudi()


def test_tasti_inviati_con_user32_finto():
    class U:
        def __init__(self):
            self.n = []

        def SendInput(self, n, arr, dim):
            self.n.append(n)
            return n

        def GetForegroundWindow(self):
            return 7

    u = U()
    assert comandi_voce.premi_invio(7, user32=u, dormi=lambda s: None) and u.n == [2]
    assert not comandi_voce.premi_invio(8, user32=u, dormi=lambda s: None)
    assert comandi_voce.seleziona_indietro(250, user32=u) and u.n[1:] == [2 + 400, 2 + 100]
