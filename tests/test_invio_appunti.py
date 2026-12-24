"""PC, 08/12 (decisioni dell'utente): Invio ferma la dettatura a mani libere come il secondo tocco di Ctrl+Alt,
e il testo dettato RESTA negli appunti (torna il 04/11, W4 spento). Solo finti: mai tastiera, gancio o appunti veri."""
import time
from pathlib import Path

import pytest

from pinflow import app, scrivi
from pinflow.tasto import BLOCCA, INIZIA, INIZIA_BLOCCA
from pinflow.tasto_agente import INVIA, VK_RETURN, GancioAgente, decidi
from tests.test_appunti import NIENTE, ClipFinta

HWND = 101
TESTO = "ciao a tutti"


# ---- 1. Invio a mani libere ----
def test_decidi_invio_a_mani_libere_ferma_e_blocca_il_tasto():
    assert decidi(VK_RETURN, True, "registra", False, frozenset(), mani_libere=True) == (INVIA, 0, True)
    assert decidi(VK_RETURN, False, "registra", False, frozenset(), mani_libere=True) == (None, 0, True)
    assert decidi(VK_RETURN, True, "registra", False, ("agente", "riscrivi"), mani_libere=True) == (INVIA, 0, True)
    # tenuta (Ctrl+Alt giù): l'Invio resta dell'app come prima
    assert decidi(VK_RETURN, True, "registra", False, frozenset(), mani_libere=False) == (None, 0, False)
    assert decidi(VK_RETURN, True, "scheda", False, frozenset(), mani_libere=True) == (None, 0, False)
    assert decidi(VK_RETURN, True, "agente", False, mani_libere=False) == (INVIA, 0, True)  # agente come prima


def test_gancio_a_mani_libere_ferma_anche_il_rilascio_dell_invio():
    eventi = []
    g = GancioAgente(lambda e, v: eventi.append(e), fn_premuto=lambda vks: False, fn_sopra=lambda: False)
    g.modo, g.funzioni, g.mani_libere = "registra", frozenset(), True
    assert g.gestisci(VK_RETURN, True) is True and g.gestisci(VK_RETURN, False) is True
    g.mani_libere = False
    assert g.gestisci(VK_RETURN, True) is False and g.gestisci(VK_RETURN, False) is False
    fine = time.monotonic() + 2
    while time.monotonic() < fine and not eventi:
        time.sleep(0.01)
    assert eventi == [INVIA]


class _GancioSenzaWindows(GancioAgente):
    """Il gancio vero (decidi, funzioni, mani libere) senza il thread né l'aggancio a Windows."""

    def __init__(self, su_evento, modificatore):
        super().__init__(su_evento, modificatore, fn_premuto=lambda vks: False, fn_sopra=lambda: False)
        self.modi: list[str] = []

    def accendi(self, modo):
        self.modo = modo
        self.modi.append(modo)

    def spegni(self):
        self.modo = ""
        self.modi.append("")


def _app(tmp_path: Path, durante, fn_agente=None, fn_riscrivi=None):
    """App con microfono finto: `durante(app)` gira a registrazione aperta, poi si aspetta «ferma» (o 1 s, poi annulla)."""
    scritti: list[tuple[str, int]] = []
    ref: list = []

    def registra(controlla_stato, **k):
        durante(ref[0])
        fine = time.monotonic() + 1.0
        while controlla_stato() not in ("ferma", "annulla") and time.monotonic() < fine:
            time.sleep(0.01)
        if controlla_stato() != "ferma":
            return {"esito": "annullato"}
        return {"esito": "ok", "wav": b"RIFF", "secondi": 2.0}

    a = app.AppDettatura(
        file_impostazioni=tmp_path / "i.json", file_statistiche=tmp_path / "s.json", fn_finestra=lambda: HWND,
        fn_registra=registra, fn_trascrivi=lambda *x, **k: TESTO, fn_scalda=lambda *x: {"caldo": True},
        fn_stato_motore=lambda: {"caldo": True}, fn_vk_e8=lambda: 2, fn_suono=lambda n: None,
        fn_scrivi=lambda t, h: scritti.append((t, h)) or "scritto", fn_copia=lambda t: True,
        fn_agente=fn_agente, fn_gancio=_GancioSenzaWindows, fn_riscrivi=fn_riscrivi)
    ref.append(a)
    return a, scritti


def _fine(a) -> None:
    fine = time.monotonic() + 3
    while time.monotonic() < fine and a._sessione is not None:
        time.sleep(0.01)
    a.aspetta_coda()
    a.chiudi()


@pytest.mark.parametrize("agente", [False, True], ids=["agente_spento", "agente_acceso"])
def test_invio_a_mani_libere_ferma_e_scrive(tmp_path: Path, agente: bool):
    bloccati, chieste = [], []

    def durante(a):
        bloccati.append(a.gancio.gestisci(VK_RETURN, True))  # il gancio ferma l'Invio: non arriva all'app aperta
        bloccati.append(a.gancio.gestisci(VK_RETURN, False))

    fn_agente = (lambda t, c, ev: chieste.append(t) or {"ok": True, "testo": "r"}) if agente else None
    a, scritti = _app(tmp_path, durante, fn_agente=fn_agente)
    a.gestisci_evento_tasto(INIZIA_BLOCCA)
    _fine(a)
    assert bloccati == [True, True]
    assert scritti == [("Ciao a tutti", HWND)] and chieste == []  # testo scritto nell'app, nessuna domanda all'agente
    assert a.gancio.modi[0] == "registra" and a.gancio.modi[-1] == ""  # acceso anche ad agente spento, poi spento
    assert not a.tasto.a_riposo()  # come il secondo tocco: aspetta il rilascio dei tasti, poi torna a riposo
    a.tasto.passo(set(), 10_000)
    assert a.tasto.a_riposo()


def test_invio_dopo_ctrl_alt_tenuti_poco_e_lasciati_ferma(tmp_path: Path):
    bloccati = []

    def durante(a):
        a.gestisci_evento_tasto(BLOCCA)  # Ctrl+Alt lasciati presto: da tenuta a mani libere
        bloccati.append(a.gancio.gestisci(VK_RETURN, True))

    a, scritti = _app(tmp_path, durante)
    a.gestisci_evento_tasto(INIZIA)
    _fine(a)
    assert bloccati == [True] and scritti == [("Ciao a tutti", HWND)]


def test_invio_con_ctrl_alt_tenuti_non_cambia(tmp_path: Path):
    visti = []

    def durante(a):
        visti.append(a.gancio.gestisci(VK_RETURN, True))  # l'Invio arriva all'app come prima
        time.sleep(0.1)
        visti.append(a._sessione["stato"])
        a.annulla_registrazione()

    a, scritti = _app(tmp_path, durante)
    a.gestisci_evento_tasto(INIZIA)
    _fine(a)
    assert visti == [False, "ascolto"] and scritti == []
    assert "registra" not in a.gancio.modi  # tenuta ad agente spento: il gancio resta spento come prima


def test_invio_arrivato_su_una_tenuta_non_ferma(tmp_path: Path):
    a, _ = _app(tmp_path, lambda a: None)
    a._sessione = {"cerca": False, "stato": "ascolto"}
    a._evento_gancio(INVIA, 0)
    assert a._sessione["stato"] == "ascolto"
    a._sessione = None
    a.chiudi()


# ---- 2. Il testo dettato resta negli appunti ----
class _U32:
    def __init__(self) -> None:
        self.inviati: list[int] = []

    def GetForegroundWindow(self):  # noqa: N802
        return HWND

    def GetAsyncKeyState(self, vk):  # noqa: N802
        return 0

    def SendInput(self, n, arr, cb):  # noqa: N802
        self.inviati.append(n)
        return n


def _resta(clip: ClipFinta, testo: str) -> None:
    nuvola = clip.formati["CanUploadToCloudClipboard"]
    assert clip.dati == {13: testo, nuvola: (0).to_bytes(4, "little")}  # niente cloud, cronologia locale sì
    assert set(clip.formati) == {"CanUploadToCloudClipboard"}


def test_scrivi_coi_tasti_lascia_il_testo_negli_appunti():
    clip = ClipFinta({13: "vecchio", 8: b"IMG"})
    assert scrivi.scrivi_testo("Ciao", HWND, user32=_U32(), clip_mod=clip, dormi=NIENTE) == "scritto"
    _resta(clip, "Ciao ")


@pytest.mark.parametrize("vecchi", [{13: "vecchio"}, {13: "x", 15: ("C:/a.txt",)}], ids=["rimettibili", "con_file"])
def test_blocco_note_incolla_e_lascia_il_testo_negli_appunti(monkeypatch, vecchi):
    lib = _U32()
    monkeypatch.setattr(scrivi, "_user32", lib)
    monkeypatch.setattr(scrivi, "_classe", lambda h: "Notepad")
    monkeypatch.setattr(scrivi, "_senza_testo", lambda h: False)
    monkeypatch.setattr(scrivi, "finestra_elevata", lambda h: False)
    clip = ClipFinta(vecchi)
    assert scrivi.scrivi_testo("Ciao", HWND, clip_mod=clip, orologio=lambda: 0.0, dormi=NIENTE) == "scritto"
    assert lib.inviati == [4]  # Ctrl+V, anche con file negli appunti (niente più lettere a blocchi piccoli)
    _resta(clip, "Ciao ")


def test_finestra_cambiata_o_senza_windows_lascia_il_testo_negli_appunti(monkeypatch):
    clip = ClipFinta({13: "vecchio"})
    assert scrivi.scrivi_testo("Ciao", HWND + 1, user32=_U32(), clip_mod=clip, dormi=NIENTE) == "appunti"
    _resta(clip, "Ciao ")
    monkeypatch.setattr(scrivi, "_user32", None)
    clip = ClipFinta({13: "vecchio"})
    assert scrivi.scrivi_testo("Ciao", HWND, clip_mod=clip, dormi=NIENTE) == "appunti"
    _resta(clip, "Ciao ")
