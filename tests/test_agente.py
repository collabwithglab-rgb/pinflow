"""P e frecce, cervelli spenti, gancio solo a barra attiva, domanda mai persa, zero testi nei log."""
import logging
import threading
import time
from pathlib import Path

from pinflow import app, impostazioni
from pinflow.tasto import ANNULLA, INIZIA, INIZIA_BLOCCA, Tasto
from pinflow.tasto_agente import AGENTE, CERVELLO, CHIUDI, VK_ESCAPE, VK_LEFT, VK_P, VK_RIGHT, GancioAgente, decidi, prossimo


def test_decidi_blocca_solo_i_tasti_dell_agente():
    assert decidi(VK_P, True, "registra", False) == (AGENTE, 0, True)
    assert decidi(VK_P, False, "registra", False) == (None, 0, True)
    assert decidi(VK_P, True, "scheda", False) == (None, 0, False)  # a scheda aperta P si scrive normalmente
    assert decidi(VK_RIGHT, True, "registra", True) == (CERVELLO, 1, True)
    assert decidi(VK_LEFT, True, "scheda", True) == (CERVELLO, -1, True)
    assert decidi(VK_RIGHT, True, "scheda", False) == (None, 0, False)  # senza modificatore la freccia resta tua
    assert decidi(VK_ESCAPE, True, "scheda", False) == (CHIUDI, 0, True)
    assert decidi(VK_ESCAPE, True, "registra", False) == (None, 0, False)  # in dettatura Esc lo gestisce tasto.py
    assert decidi(0x41, True, "registra", True) == (None, 0, False)


def test_prossimo_salta_i_cervelli_spenti():
    assert prossimo("g", ["g", "p", "c"], 1) == "p"
    assert prossimo("c", ["g", "p", "c"], 1) == "g"
    assert prossimo("g", ["g", "p", "c"], -1) == "c"
    assert prossimo("p", ["p", "c"], 1) == "c"
    assert prossimo("g", ["p", "c"], 1) == "p"  # spento mentre era scelto: si va al primo acceso
    assert prossimo("c", ["c"], 1) == "c"


def test_gancio_ferma_anche_il_rilascio_e_lascia_passare_i_tasti_inviati():
    eventi: list[tuple[str, int]] = []
    fatto = threading.Event()
    g = GancioAgente(lambda e, v: (eventi.append((e, v)), fatto.set()), fn_premuto=lambda vks: False)
    assert g.gestisci(VK_P, True) is False  # spento: passa tutto
    g.modo = "registra"
    assert g.gestisci(VK_P, True, iniettato=True) is False  # il Ctrl+V della dettatura non si tocca
    assert g.gestisci(VK_P, True) is True and fatto.wait(1)
    assert g.gestisci(VK_P, True) is True  # ripetizione automatica: fermata, nessun evento nuovo
    assert g.gestisci(VK_P, False) is True
    assert g.gestisci(VK_P, False) is False  # un rilascio mai fermato giù passa
    time.sleep(0.05)
    assert eventi == [(AGENTE, 0)]


def test_tasto_non_annulla_la_dettatura_per_la_p():
    t = Tasto([0xA2, 0xA4], "tenuto")
    t.ignora = frozenset({VK_P})
    assert t.passo({0xA2, 0xA4}, 0) is None
    assert t.passo({0xA2, 0xA4}, 150) == INIZIA
    assert t.passo({0xA2, 0xA4, VK_P}, 200) is None  # senza ignora qui sarebbe ANNULLA
    t2 = Tasto([0xA2, 0xA4], "tenuto")
    t2.passo({0xA2, 0xA4}, 0)
    t2.passo({0xA2, 0xA4}, 150)
    assert t2.passo({0xA2, 0xA4, VK_P}, 200) == ANNULLA


def test_impostazioni_agente_normalizzate():
    base = impostazioni.normalizza({})["agente"]
    assert base == {"predefinito": "g", "attivi": ["g", "p", "c"], "modificatore": "shift", "acceso": False, "agire": False, "vault": False,
                    "mcp": False, "cartella": ""}
    a = impostazioni.normalizza({"agente": {"attivi": ["c", "x", "p"], "predefinito": "g", "modificatore": "alt"}})["agente"]
    assert a["attivi"] == ["p", "c"] and a["predefinito"] == "p" and a["modificatore"] == "alt"
    assert impostazioni.normalizza({"agente": {"attivi": []}})["agente"]["attivi"] == ["g", "p", "c"]


class _Gancio:
    def __init__(self, su_evento, modificatore):
        self.su_evento, self.modi = su_evento, []

    def accendi(self, modo):
        self.modi.append(modo)

    def spegni(self):
        self.modi.append("")


def _app(tmp_path: Path, fn_agente, registra, **kw):
    return app.AppDettatura(
        file_impostazioni=tmp_path / "i.json", file_statistiche=tmp_path / "s.json", fn_finestra=lambda: 42,
        fn_registra=registra, fn_trascrivi=lambda *a: "domanda segreta all'agente",
        fn_scalda=lambda *a: {"caldo": True}, fn_stato_motore=lambda: {"caldo": True},
        fn_vk_e8=lambda: 2, fn_suono=lambda n: None, fn_agente=fn_agente, fn_gancio=_Gancio, **kw)


def _registra_con_p(premi: list[tuple[str, int]]):
    """Microfono finto: mentre «registra» il gancio manda P (e frecce), poi la voce finisce."""
    def registra(**k):
        a = registra.app
        for ev, verso in premi:
            a.gancio.su_evento(ev, verso)
        return {"esito": "ok", "wav": b"RIFF", "secondi": 2.0}
    return registra


def test_p_manda_all_agente_e_non_scrive(tmp_path: Path, caplog):
    chieste, viste, scritti = [], [], []

    def agente(testo, cervello, su_evento):
        chieste.append((testo, cervello))
        return {"ok": True, "testo": "risposta segreta", "token": 120}

    reg = _registra_con_p([(AGENTE, 0), (CERVELLO, 1), (CERVELLO, 1)])
    a = _app(tmp_path, agente, reg, fn_scrivi=lambda t, h: scritti.append(t) or "scritto")
    reg.app = a
    a.su_agente = viste.append
    with caplog.at_level(logging.INFO, logger="voce_pc"):
        a.gestisci_evento_tasto(INIZIA)
        a.aspetta_coda() if a._sessione is None else None
        fine = time.monotonic() + 2
        while time.monotonic() < fine and not chieste:
            time.sleep(0.01)
        a.aspetta_coda()
    a.chiudi()
    assert chieste == [("Domanda segreta all'agente", "c")] and scritti == []  # g → p → c, niente nel campo
    assert [v["fase"] for v in viste] == ["agente", "cervello", "cervello", "pensa", "risposta"]
    assert viste[-1]["testo"] == "risposta segreta" and a.scheda_aperta and a.cervello == "c"
    assert a.gancio.modi[:4] == ["registra", "agente", "", "scheda"]  # Invio attivo dopo la P, spento mentre pensa
    assert "segreta" not in caplog.text


def test_senza_p_la_dettatura_resta_com_era(tmp_path: Path):
    scritti = []
    reg = _registra_con_p([])
    a = _app(tmp_path, lambda *x: {"ok": True}, reg, fn_scrivi=lambda t, h: scritti.append(t) or "scritto")
    reg.app = a
    a.gestisci_evento_tasto(INIZIA)
    fine = time.monotonic() + 2
    while time.monotonic() < fine and not scritti:
        time.sleep(0.01)
    a.chiudi()
    assert scritti == ["Domanda segreta all'agente"] and not a.scheda_aperta
    assert a.gancio.modi[:2] == ["registra", ""]  # acceso solo durante la registrazione (poi chiudi)


def test_agente_giu_la_domanda_va_negli_appunti(tmp_path: Path):
    copiati, viste = [], []
    reg = _registra_con_p([(AGENTE, 0)])
    a = _app(tmp_path, lambda *x: {"ok": False, "errore": "Pi spento"}, reg, fn_copia=lambda t: copiati.append(t) or True)
    reg.app = a
    a.su_agente = viste.append
    a.gestisci_evento_tasto(INIZIA)
    fine = time.monotonic() + 2
    while time.monotonic() < fine and not copiati:
        time.sleep(0.01)
    a.aspetta_coda()
    a.chiudi()
    assert copiati == ["Domanda segreta all'agente"] and not a.scheda_aperta
    assert viste[-1] == {"fase": "errore", "cervello": "g", "errore": "Pi spento", "appunti": True}


def test_estensione_spenta_niente_gancio(tmp_path: Path):
    reg = _registra_con_p([])
    a = _app(tmp_path, None, reg, fn_scrivi=lambda t, h: "scritto")
    reg.app = a
    a.gestisci_evento_tasto(INIZIA)
    fine = time.monotonic() + 2
    while time.monotonic() < fine and a._sessione is not None:
        time.sleep(0.01)
    a.aspetta_coda()
    a.chiudi()
    assert "registra" not in a.gancio.modi and a.tasto.ignora == frozenset()


def test_scheda_copia_e_si_chiude_con_una_dettatura_nuova(tmp_path: Path):
    viste, copiati = [], []
    reg = _registra_con_p([(AGENTE, 0)])
    a = _app(tmp_path, lambda t, c, s: {"ok": True, "testo": "risposta intera"}, reg, fn_copia=lambda t: copiati.append(t) or True)
    reg.app = a
    a.su_agente = viste.append
    a.gestisci_evento_tasto(INIZIA)
    fine = time.monotonic() + 2
    while time.monotonic() < fine and not a.scheda_aperta:
        time.sleep(0.01)
    a.aspetta_coda()
    a.copia_risposta()
    assert copiati == ["risposta intera"]
    a._agente_inizio({"cerca": False})  # Ctrl+Alt di nuovo non chiude la scheda
    assert a.scheda_aperta and {"fase": "chiusa"} not in viste
    a._agente_fine_registrazione()  # niente P: la dettatura è normale e la scheda si chiude
    a.chiudi()
    assert not a.scheda_aperta and viste[-1] == {"fase": "chiusa"}


def test_c3_con_p_la_scheda_resta_e_la_risposta_nuova_la_sostituisce(tmp_path: Path):
    viste = []
    risposte = iter(["prima", "seconda"])
    a = _app(tmp_path, lambda t, c, s: {"ok": True, "testo": next(risposte)}, _registra_con_p([]))
    a.su_agente = viste.append
    a.scheda_aperta = True
    a._sessione = {"cerca": False, "hwnd": 1}
    a._agente_inizio(a._sessione)
    a._evento_gancio(AGENTE, 0)  # P durante la nuova dettatura
    assert a._sessione["agente"] and not a.scheda_aperta and {"fase": "chiusa"} not in viste
    a._sessione = None
    a._agente_fine_registrazione()  # con P non chiude nulla (nessun «chiusa»)
    assert {"fase": "chiusa"} not in viste
    a._chiedi_agente("domanda", "g")
    assert a.scheda_aperta and viste[-1]["fase"] == "risposta" and viste[-1]["testo"] == "prima"
    a.chiudi()


def _registra_bloccata(a_ref: list, azione: str):
    """Microfono finto: registrazione bloccata, P premuta, poi l'utente clicca ✕ (annulla) o stop (ferma)."""
    def registra(controlla_stato, **k):
        a = a_ref[0]
        a.gancio.su_evento(AGENTE, 0)
        if azione == "x":
            a.annulla_registrazione()
        else:
            a.ferma_da_barra()
        return {"esito": "annullato"} if controlla_stato() == "annulla" else {"esito": "ok", "wav": b"RIFF", "secondi": 2.0}
    return registra


def _prova_clic_bloccato(tmp_path: Path, azione: str):
    chieste, ref = [], []
    reg = _registra_bloccata(ref, azione)
    a = _app(tmp_path, lambda t, c, ev: chieste.append((t, c)) or {"ok": True, "testo": "r", "token": 1}, reg)
    ref.append(a)
    a.gestisci_evento_tasto(INIZIA_BLOCCA)
    fine = time.monotonic() + 2
    while time.monotonic() < fine and a._sessione is not None:
        time.sleep(0.01)
    a.aspetta_coda()
    a.chiudi()
    return chieste


def test_bloccata_poi_p_stop_invia_all_agente(tmp_path: Path):
    assert _prova_clic_bloccato(tmp_path, "s") == [("Domanda segreta all'agente", "g")]


def test_bloccata_poi_p_x_annulla_senza_invio(tmp_path: Path):
    assert _prova_clic_bloccato(tmp_path, "x") == []
