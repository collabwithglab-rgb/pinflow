"""PC W10 — riscrivi a voce il testo selezionato: R nel gancio, esclusione con la P, modello, sostituzione,
annulla che rimette l'originale. Mai tastiera, appunti o rete veri; mai testi nei log."""
import logging
import threading
import time
from pathlib import Path

import pytest

from pinflow import app, comandi_voce, impara
from pinflow import cattura_selezione as cs
from pinflow.barra_agente import CHIP_RISCRIVI
from pinflow.tasto import INIZIA
from pinflow.tasto_agente import AGENTE, CERVELLO, INVIA, RISCRIVI, VK_LEFT, VK_P, VK_R, VK_RETURN, GancioAgente, decidi

HWND = 42
ENTRAMBE, SOLO_R, SOLO_A = ("agente", "riscrivi"), ("riscrivi",), ("agente",)


# ---- Tasto ----
def test_decidi_r_in_registra_solo_col_riscrivi_acceso():
    assert decidi(VK_R, True, "registra", False, ENTRAMBE) == (RISCRIVI, 0, True)
    assert decidi(VK_R, False, "registra", False, SOLO_R) == (None, 0, True)  # il rilascio resta fermato
    assert decidi(VK_R, True, "registra", False, SOLO_A) == (None, 0, False)  # riscrivi spento: R è un tasto qualsiasi
    assert decidi(VK_R, True, "registra", False) == (None, 0, False)  # firma di prima: solo l'agente
    assert decidi(VK_P, True, "registra", False, SOLO_R) == (None, 0, False)  # agente spento: P arriva all'app
    assert decidi(VK_P, True, "registra", False, ENTRAMBE) == (AGENTE, 0, True)
    assert decidi(VK_RETURN, True, "registra", False, ENTRAMBE) == (None, 0, False)  # Invio vale solo dopo P o R
    assert decidi(VK_LEFT, True, "registra", True, SOLO_R) == (None, 0, False)  # frecce dei cervelli: solo con l'agente
    assert decidi(VK_LEFT, True, "registra", True, ENTRAMBE) == (CERVELLO, -1, True)


def test_decidi_modo_riscrivi_e_esclusione_con_la_p():
    assert decidi(VK_RETURN, True, "riscrivi", False, ENTRAMBE) == (INVIA, 0, True)
    assert decidi(VK_R, True, "riscrivi", False, ENTRAMBE) == (None, 0, True)  # ripremuta: ferma, nessun evento
    assert decidi(VK_P, True, "riscrivi", False, ENTRAMBE) == (None, 0, True)  # la R ha vinto: la P non arriva all'app
    assert decidi(VK_P, True, "riscrivi", False, SOLO_R) == (None, 0, False)  # agente spento: P normale
    assert decidi(VK_LEFT, True, "riscrivi", True, ENTRAMBE) == (None, 0, False)  # niente frecce dei cervelli
    assert decidi(VK_R, True, "agente", False, ENTRAMBE) == (None, 0, True)  # la P ha vinto: la R non arriva all'app
    assert decidi(VK_R, True, "agente", False, SOLO_A) == (None, 0, False)
    assert decidi(VK_R, True, "scheda", False, ENTRAMBE) == (None, 0, False)  # a scheda aperta R si scrive


def test_gancio_passa_la_r_se_il_riscrivi_e_spento():
    eventi, fatto = [], threading.Event()
    g = GancioAgente(lambda e, v: (eventi.append(e), fatto.set()), fn_premuto=lambda vks: False)
    g.modo = "registra"
    assert g.gestisci(VK_R, True) is False and g.gestisci(VK_R, False) is False  # default: solo l'agente
    g.funzioni = frozenset(ENTRAMBE)
    assert g.gestisci(VK_R, True) is True and fatto.wait(1)
    assert g.gestisci(VK_R, False) is True
    time.sleep(0.05)
    assert eventi == [RISCRIVI]


# ---- App ----
class _Gancio:
    def __init__(self, su_evento, modificatore):
        self.su_evento, self.modi, self.funzioni = su_evento, [], frozenset()

    def accendi(self, modo):
        self.modi.append(modo)

    def spegni(self):
        self.modi.append("")


def _app(tmp_path: Path, fn_riscrivi=lambda t, i: "Testo Nuovo", fn_agente=None, **kw):
    if not (tmp_path / "i.json").exists():
        (tmp_path / "i.json").write_text('{"riscrivi": true}', encoding="utf-8")  # nasce spenta
    base = dict(file_impostazioni=tmp_path / "i.json", file_statistiche=tmp_path / "s.json", fn_finestra=lambda: HWND,
                fn_registra=lambda **k: {"esito": "annullato"}, fn_trascrivi=lambda *a: "rendilo formale",
                fn_scalda=lambda *a: {"caldo": True}, fn_stato_motore=lambda: {"caldo": True}, fn_vk_e8=lambda: 2,
                fn_suono=lambda n: None, fn_gancio=_Gancio, fn_agente=fn_agente, fn_riscrivi=fn_riscrivi)
    base.update(kw)
    return app.AppDettatura(**base)


class _Spie:
    def __init__(self, a, sel="testo vecchio", testa="", coda=""):
        self.stati, self.incollati, self.copiati, self.selezionati, self.suoni, self.viste = [], [], [], [], [], []
        self.catture = 0
        self.sel = None if sel is None else cs.Selezione(sel, False, 30, testa, coda)
        a.su_stato = lambda s, m: self.stati.append((s, m))
        a.su_agente = self.viste.append
        a._fn_incolla_esatto = lambda t, h: self.incollati.append((t, h)) or "scritto"
        a._fn_copia = lambda t: self.copiati.append(t) or True
        a._fn_seleziona = lambda n: self.selezionati.append(n) or True
        a._fn_suono = self.suoni.append
        a.fn_selezione = self._cattura

    def _cattura(self, h, continua):
        self.catture += 1
        return self.sel


def _premi_r(a, stato="ferma"):
    s = {"stato": stato, "hwnd": HWND, "cerca": False}
    a._sessione = s
    a._agente_inizio(s)
    a._evento_gancio(RISCRIVI, 0)
    a._sessione = None
    return s


def _lavoro(s):
    return {"hwnd": HWND, "secondi": 1.5, "riscrivi": True, "sessione": s}


def test_r_segna_la_sessione_e_accende_il_gancio_anche_ad_agente_spento(tmp_path: Path):
    a = _app(tmp_path)
    sp = _Spie(a)
    assert a.riscrivi_attivo() and VK_R in a.tasto.ignora and VK_P not in a.tasto.ignora
    s = _premi_r(a)
    a.chiudi()
    assert s["riscrivi"] is True and not s.get("agente")
    assert a.gancio.modi[:2] == ["registra", "riscrivi"] and a.gancio.funzioni == frozenset(SOLO_R)
    assert sp.viste[0] == {"fase": "agente", "cervello": CHIP_RISCRIVI}


def test_riscrivi_spento_niente_gancio_e_r_libera(tmp_path: Path):
    a = _app(tmp_path)
    a.aggiorna_impostazioni({"riscrivi": False})
    s = _premi_r(a)
    a.chiudi()
    assert not a.riscrivi_attivo() and VK_R not in a.tasto.ignora and "registra" not in a.gancio.modi and not s.get("riscrivi")
    b = _app(tmp_path, fn_riscrivi=None)  # senza modello (test, avvia vecchio): spento
    b.chiudi()
    assert not b.riscrivi_attivo() and b.tasto.ignora == frozenset()


def test_p_e_r_si_escludono_vince_la_prima(tmp_path: Path):
    a = _app(tmp_path, fn_agente=lambda *x: {"ok": True, "testo": "r"})
    _Spie(a)
    s = _premi_r(a)
    a._sessione = s
    a._evento_gancio(AGENTE, 0)
    assert s["riscrivi"] and not s.get("agente")
    s2 = {"stato": "ferma", "hwnd": HWND, "cerca": False}
    a._sessione = s2
    a._agente_inizio(s2)
    a._evento_gancio(AGENTE, 0)
    a._evento_gancio(RISCRIVI, 0)
    a._sessione = None
    a.chiudi()
    assert s2["agente"] and not s2.get("riscrivi") and a.gancio.funzioni == frozenset(ENTRAMBE)


def test_invio_dopo_la_r_ferma_la_registrazione(tmp_path: Path):
    a = _app(tmp_path)
    _Spie(a)
    s = {"stato": "ascolto", "hwnd": HWND, "cerca": False}
    a._sessione = s
    a._evento_gancio(RISCRIVI, 0)
    a._evento_gancio(INVIA, 0)
    a._sessione = None
    a.chiudi()
    assert s["stato"] == "ferma"


def test_senza_selezione_niente_toccato(tmp_path: Path):
    a = _app(tmp_path, fn_riscrivi=lambda t, i: pytest.fail("il modello non va chiamato"))
    sp = _Spie(a, sel="")
    s = _premi_r(a)
    a._agente_selezione(s)
    a._riscrivi_selezione("rendilo formale", _lavoro(s))
    a.chiudi()
    assert sp.incollati == [] and sp.copiati == [] and "errore" in sp.suoni
    assert sp.stati[-1] == ("fallita", "Seleziona prima il testo") and not a.dettature and a.ultimo_audio is None


def test_selezione_troncata_non_si_sostituisce(tmp_path: Path):
    a = _app(tmp_path, fn_riscrivi=lambda t, i: pytest.fail("il modello non va chiamato"))
    sp = _Spie(a)
    sp.sel = cs.Selezione("x" * 8000, True)
    s = _premi_r(a)
    a._agente_selezione(s)
    a._riscrivi_selezione("accorcialo", _lavoro(s))
    a.chiudi()
    assert sp.incollati == [] and sp.stati[-1] == ("fallita", "Selezione troppo lunga")


def test_riuscito_sostituisce_cronologia_e_annulla_rimette_l_originale(tmp_path: Path, monkeypatch, caplog):
    chieste = []
    a = _app(tmp_path, fn_riscrivi=lambda t, i: chieste.append((t, i)) or "Gentile cliente, la contatteremo")
    sp = _Spie(a, sel="ciao ti chiamo", coda=" ")
    monkeypatch.setattr(impara, "aggiungi", lambda *x, **k: pytest.fail("una riscrittura non insegna al dizionario"))
    s = _premi_r(a)
    with caplog.at_level(logging.INFO, logger="voce_pc"):
        a._agente_selezione(s)
        a._riscrivi_selezione("rendilo formale", _lavoro(s))
        assert chieste == [("ciao ti chiamo", "rendilo formale")]
        assert sp.incollati == [("Gentile cliente, la contatteremo ", HWND)]  # lo spazio preso col doppio clic resta
        assert sp.stati[-1] == ("scritto", "") and sp.catture == 2  # cattura + ricontrollo prima di incollare
        voce = a.dettature[0]
        assert voce["testo"] == "Gentile cliente, la contatteremo" and voce["grezzo"] == "ciao ti chiamo"
        assert voce["tipo"] == "riscrivi" and voce["esito"] == "scritto" and voce["secondi"] == 1.5
        assert a.ultimo_audio is None
        assert a.annulla_correzione() == "sostituito"
    a.chiudi()
    assert sp.selezionati == [len("Gentile cliente, la contatteremo ")]
    assert sp.incollati[-1] == ("ciao ti chiamo ", HWND)
    assert a.annulla_correzione() == "niente"  # una volta sola
    assert "chiamo" not in caplog.text and "Gentile" not in caplog.text and "formale" not in caplog.text


def test_selezione_cambiata_nel_frattempo_va_negli_appunti(tmp_path: Path):
    a = _app(tmp_path)
    sp = _Spie(a)
    s = _premi_r(a)
    a._agente_selezione(s)
    s["cattura"].risultato()
    sp.sel = cs.Selezione("altro testo", False)  # l'utente ha cliccato altrove
    a._riscrivi_selezione("rendilo formale", _lavoro(s))
    a.chiudi()
    assert sp.incollati == [] and sp.copiati == ["Testo Nuovo"] and sp.stati[-1] == ("appunti", "Testo negli appunti")


def test_modello_fallito_niente_scritto(tmp_path: Path):
    for rotto in (lambda t, i: None, lambda t, i: (_ for _ in ()).throw(OSError("rete"))):
        a = _app(tmp_path, fn_riscrivi=rotto)
        sp = _Spie(a)
        s = _premi_r(a)
        a._agente_selezione(s)
        a._riscrivi_selezione("traducilo", _lavoro(s))
        a.chiudi()
        assert sp.incollati == [] and sp.copiati == [] and sp.stati[-1] == ("fallita", "Non riuscita") and not a.dettature


def test_flusso_completo_dalla_r_al_testo_sostituito(tmp_path: Path):
    def registra(**k):
        registra.app.gancio.su_evento(RISCRIVI, 0)
        return {"esito": "ok", "wav": b"RIFF", "secondi": 2.0}

    scritti = []
    a = _app(tmp_path, fn_registra=registra, fn_scrivi=lambda t, h: scritti.append(t) or "scritto")
    registra.app = a
    sp = _Spie(a)
    a.gestisci_evento_tasto(INIZIA)
    fine = time.monotonic() + 3
    while time.monotonic() < fine and not sp.incollati:
        time.sleep(0.01)
    a.aspetta_coda()
    a.chiudi()
    assert sp.incollati == [("Testo Nuovo", HWND)] and scritti == []  # l'istruzione non finisce nel campo
    assert a.ultimo_audio is None and a.dettature[0]["tipo"] == "riscrivi"


# ---- Annulla: casi dubbi solo negli appunti ----
def _annulla_dopo(a, scritto, esito="scritto", hwnd=HWND, eta=0.0):
    comandi_voce.nota_esatta(a, "originale\ncon due righe", scritto, esito, hwnd)
    a.ultima_dettatura["quando"] -= eta
    return comandi_voce.annulla(a)


@pytest.mark.parametrize("scritto,kw", [
    ("riga uno\nriga due", {}),  # più righe
    ("ciao 👍", {}),  # emoji: il cursore le salta a gruppi
    ("ok", {"hwnd": 7}),  # finestra cambiata
    ("ok", {"eta": 120.0}),  # troppo tempo
    ("x" * 3001, {}),  # troppo lungo
    ("ok", {"esito": "appunti"}),  # mai incollato
])
def test_annulla_esatto_nei_casi_dubbi_solo_appunti(tmp_path: Path, scritto, kw):
    a = _app(tmp_path)
    sp = _Spie(a)
    assert _annulla_dopo(a, scritto, **kw) == "appunti"
    a.chiudi()
    assert sp.selezionati == [] and sp.incollati == [] and sp.copiati == ["originale\ncon due righe"]


def test_annulla_esatto_rimette_anche_un_originale_su_piu_righe(tmp_path: Path):
    a = _app(tmp_path)
    sp = _Spie(a)
    assert _annulla_dopo(a, "una riga sola") == "sostituito"
    a.chiudi()
    assert sp.selezionati == [13] and sp.incollati == [("originale\ncon due righe", HWND)]
