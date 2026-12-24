"""Invio manda la domanda all'agente; Shift+P (o l'icona microfono) a scheda aperta riparla all'agente."""
import time
from pathlib import Path

from pinflow.tasto import FERMA, INIZIA_BLOCCA, VK_LCONTROL, VK_LMENU, Tasto
from pinflow.tasto_agente import AGENTE, INVIA, RISPONDI, VK_P, VK_RETURN, decidi
from tests.test_agente import _app


def test_decidi_invio_e_shift_p():
    assert decidi(VK_RETURN, True, "agente", False) == (INVIA, 0, True)
    assert decidi(VK_RETURN, False, "agente", False) == (None, 0, True)
    assert decidi(VK_RETURN, True, "registra", False) == (None, 0, False)  # senza P l'Invio resta dell'app
    assert decidi(VK_RETURN, True, "scheda", False) == (None, 0, False)
    assert decidi(VK_P, True, "agente", False) == (AGENTE, 0, True)  # una seconda P non si scrive
    assert decidi(VK_P, True, "scheda", True) == (RISPONDI, 0, True)
    assert decidi(VK_P, True, "scheda", False) == (None, 0, False)  # P da sola si scrive (scelta utente: Shift+P)


def test_blocca_esterno_poi_ctrl_alt_ferma():
    t = Tasto()
    t.blocca_esterno(0)
    assert t.passo({VK_LCONTROL, VK_LMENU}, 100) == FERMA


def _registra_lenta(a_ref: list, durante):
    def registra(controlla_stato, **k):
        durante(a_ref[0])
        fine = time.monotonic() + 2
        while controlla_stato() not in ("ferma", "annulla") and time.monotonic() < fine:
            time.sleep(0.01)
        return {"esito": "annullato"} if controlla_stato() == "annulla" else {"esito": "ok", "wav": b"RIFF", "secondi": 2.0}
    return registra


def _aspetta(cond, s=2.0):
    fine = time.monotonic() + s
    while time.monotonic() < fine and not cond():
        time.sleep(0.01)


def test_invio_manda_la_domanda(tmp_path: Path):
    chieste, ref = [], []

    def durante(a):
        a.gancio.su_evento(AGENTE, 0)
        assert a.gancio.modi[-1] == "agente"
        a.gancio.su_evento(INVIA, 0)

    a = _app(tmp_path, lambda t, c, ev: chieste.append((t, c)) or {"ok": True, "testo": "r"}, _registra_lenta(ref, durante))
    ref.append(a)
    a.gestisci_evento_tasto(INIZIA_BLOCCA)
    _aspetta(lambda: bool(chieste))
    a.aspetta_coda()
    a.chiudi()
    assert chieste == [("Domanda segreta all'agente", "g")]


def test_invio_senza_p_ferma_solo_a_mani_libere(tmp_path: Path):
    """Cambio approvato l'prima Invio senza P non fermava mai; ora a mani libere ferma (e scrive), nella tenuta no."""
    a = _app(tmp_path, lambda *x: {"ok": True, "testo": "r"}, lambda **k: {"esito": "annullato"})
    a._sessione = {"cerca": False, "stato": "ascolto"}
    a._evento_gancio(INVIA, 0)
    assert a._sessione["stato"] == "ascolto"
    a._sessione = {"cerca": False, "stato": "bloccato"}
    a._evento_gancio(INVIA, 0)
    assert a._sessione["stato"] == "ferma"
    a._sessione = None
    a.chiudi()


def test_shift_p_a_scheda_aperta_riparla_all_agente(tmp_path: Path):
    chieste, ref, viste = [], [], []
    risposte = iter(["prima", "seconda"])

    def durante(a):
        if len(ref) > 1:  # seconda registrazione: partita da Shift+P, già agganciata all'agente
            assert a._sessione.get("agente") == a.cervello
            a.gancio.su_evento(INVIA, 0)
        else:
            a.gancio.su_evento(AGENTE, 0)
            a.gancio.su_evento(INVIA, 0)

    a = _app(tmp_path, lambda t, c, ev: chieste.append(c) or {"ok": True, "testo": next(risposte)}, _registra_lenta(ref, durante))
    ref.append(a)
    a.su_agente = viste.append
    a.gestisci_evento_tasto(INIZIA_BLOCCA)
    _aspetta(lambda: a.scheda_aperta)
    a.aspetta_coda()
    assert a.scheda_aperta and a._sessione is None
    ref.append("seconda")
    a._evento_gancio(RISPONDI, 0)  # Shift+P (o icona «rs» ➜ rispondi_scheda)
    _aspetta(lambda: len(chieste) == 2)
    a.aspetta_coda()
    _aspetta(lambda: a.scheda_aperta)
    a.chiudi()
    assert chieste == ["g", "g"] and viste[-1]["testo"] == "seconda" and {"fase": "chiusa"} not in viste


def test_rispondi_ignorato_se_registri_o_spento(tmp_path: Path):
    a = _app(tmp_path, None, lambda **k: {"esito": "annullato"})
    a.scheda_aperta = True
    a.rispondi_scheda()  # agente spento: niente
    assert a._sessione is None
    a.chiudi()
