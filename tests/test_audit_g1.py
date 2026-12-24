"""agente preparato già alla P e tasti della scheda che non inghiottono
più Shift+P, Shift+frecce ed Esc mentre scrivi altrove.

Mai tastiera, appunti o microfono veri: processi e ganci finti, dati solo in tmp_path. Nessun thread resta vivo.
"""
import json
import threading
import time
from pathlib import Path

from pinflow import agente, tasto_agente
from pinflow.tasto_agente import CERVELLO, CHIUDI, RISPONDI, VK_ESCAPE, VK_LEFT, VK_P, VK_RIGHT, decidi
from tests.test_audit_coda import AGENTE, HWND, LIMITE, A, C, _Agente, _app, _attendi, _chiudi, _detta, _Microfono


# ---- Lavoro 1 · agente.py: la maniglia «Pronto» ----
class _Stdin:
    def __init__(self, proc, rotto=False):
        self.proc, self.rotto, self.buf = proc, rotto, b""

    def write(self, b):
        if self.rotto:
            raise BrokenPipeError("canale caduto")
        self.buf += b
        self.proc.t_riga = time.monotonic()

    def flush(self):
        pass

    close = flush


class _Proc:
    def __init__(self, righe=(), morto=False, rotto=False):
        self.stdin, self.righe, self.morto = _Stdin(self, rotto), list(righe), morto
        self.ucciso, self.t_riga = threading.Event(), None
        self.stdout = iter([(json.dumps(r) + "\n").encode() for r in self.righe])

    def poll(self):
        return 255 if self.morto or self.ucciso.is_set() else None

    def kill(self):
        self.ucciso.set()

    def wait(self, timeout=None):
        return 0


class _Runner:
    """Ogni chiamata dà il prossimo processo; `lento` = secondi per «aprire» ."""

    def __init__(self, *procs, lento=0.0):
        self.procs, self.lento, self.chiamate = list(procs), lento, 0

    def __call__(self, comando):
        assert comando == agente.COMANDO
        self.chiamate += 1
        time.sleep(self.lento)
        return self.procs.pop(0)


RISPOSTA = [{"fase": "ricevuta"}, {"fase": "risposta", "ok": True, "testo": "Ciao", "piede": {}}]


# ---- Lavoro 1 · l'app: la maniglia viaggia con la sua dettatura e non resta mai orfana ----
class _Maniglia:
    annullata = 0

    def annulla(self):
        self.annullata += 1


class _Prepara:
    def __init__(self):
        self.fatte = []

    def __call__(self):
        self.fatte.append(_Maniglia())
        return self.fatte[-1]


class _AgenteConPronto(_Agente):
    def __call__(self, testo, cervello, su_evento, pronto=None):
        self.pronti = getattr(self, "pronti", []) + [pronto]
        return super().__call__(testo, cervello, su_evento)


def _app_ssh(tmp_path, mic, ag=None, **kw):
    prep = _Prepara()
    return _app(tmp_path, mic, ag or _AgenteConPronto(), fn_prepara_agente=prep, **kw), prep


def test_app_la_p_prepara_e_la_maniglia_arriva_alla_sua_domanda(tmp_path: Path):
    ag = _AgenteConPronto()
    a, prep = _app_ssh(tmp_path, _Microfono((A, AGENTE, None)), ag)
    try:
        _detta(a)
        a.aspetta_coda()
        assert len(prep.fatte) == 1 and ag.pronti == [prep.fatte[0]]
        assert prep.fatte[0].annullata >= 1 and not a._anticipi  # dopo la domanda: chiusa comunque (idempotente)
    finally:
        _chiudi(a)


def test_app_senza_p_nessun_ssh_e_senza_funzione_niente(tmp_path: Path):
    a, prep = _app_ssh(tmp_path, _Microfono((A, None, None)))
    try:
        _detta(a)
        a.aspetta_coda()
        assert prep.fatte == []
    finally:
        _chiudi(a)
    b = _app(tmp_path, _Microfono((A, AGENTE, None)), _Agente())  # predefinito: spento, chiedi con tre argomenti
    try:
        _detta(b)
        b.aspetta_coda()
        assert b._fn_prepara_agente is None and b.scheda_aperta
    finally:
        _chiudi(b)


def test_app_annullata_vuota_o_microfono_rotto_chiudono_la_maniglia(tmp_path: Path):
    def rotto(controlla_stato, su_evento, device_id=-1):
        rotto.app.gancio.su_evento(AGENTE, 0)
        raise RuntimeError("microfono sparito")
    for mic, trascritto in ((_Microfono((None, AGENTE, None)), None), (_Microfono((A, AGENTE, None)), ""), (rotto, None)):
        ag = _AgenteConPronto()
        a, prep = _app_ssh(tmp_path, mic, ag)
        mic.app = a
        if trascritto is not None:
            a._fn_trascrivi = lambda *x, t=trascritto: t
        finita = threading.Event()
        registra = a._registra_protetto

        def registra_e_segnala(sessione, registra=registra, finita=finita):
            try:
                registra(sessione)
            finally:
                finita.set()

        a._registra_protetto = registra_e_segnala
        try:
            _detta(a)
            assert finita.wait(LIMITE)  # _sessione torna None prima dell'accodamento o della chiusura dell'anticipo
            assert a._sessione is None
            a.aspetta_coda()
            assert len(prep.fatte) == 1 and prep.fatte[0].annullata >= 1 and not a._anticipi
            assert getattr(ag, "pronti", []) == []
        finally:
            _chiudi(a)


def test_app_domanda_fallita_negli_appunti_chiude_la_maniglia(tmp_path: Path):
    copiati = []
    a, prep = _app_ssh(tmp_path, _Microfono((A, AGENTE, None)), lambda t, c, s, pronto=None: {"ok": False}, copiati=copiati)
    try:
        _detta(a)
        a.aspetta_coda()
        assert copiati and prep.fatte[0].annullata >= 1 and not a._anticipi
    finally:
        _chiudi(a)


def test_app_chiusa_con_una_domanda_in_fila_che_non_parte_mai(tmp_path: Path):
    via = threading.Event()
    ag = _AgenteConPronto(via)
    a, prep = _app_ssh(tmp_path, _Microfono((A, AGENTE, None), (C, AGENTE, None)), ag)
    try:
        _detta(a)
        assert _attendi(lambda: ag.registro)
        _detta(a)
        assert _attendi(lambda: len(a._corsia_agente._lavori) == 1)
        a.chiudi()
        assert prep.fatte[1].annullata >= 1  # la seconda era in fila: chiusa con l'app
    finally:
        via.set()
        _chiudi(a)


def test_app_p_arrivata_a_registrazione_finita_non_lascia_orfani(tmp_path: Path):
    a, prep = _app_ssh(tmp_path, _Microfono())
    try:
        vecchia = {"stato": "ferma", "hwnd": HWND, "cerca": False}
        a._prepara_agente(vecchia)  # la P e la fine della registrazione nello stesso istante
        assert prep.fatte[0].annullata == 1 and "ssh" not in vecchia and not a._anticipi
    finally:
        _chiudi(a)


# ---- Lavoro 2 · scheda aperta: i tre tasti valgono solo col mouse sopra o nei primi 10 s ----
def test_decidi_scheda_spenta_lascia_passare_i_tre_tasti():
    for vk, mod, evento in ((VK_P, True, RISPONDI), (VK_LEFT, True, CERVELLO), (VK_RIGHT, True, CERVELLO), (VK_ESCAPE, False, CHIUDI)):
        assert decidi(vk, True, "scheda", mod)[0] == evento and decidi(vk, True, "scheda", mod, scheda_viva=True)[2]
        assert decidi(vk, True, "scheda", mod, scheda_viva=False) == (None, 0, False)
    # gli altri modi non cambiano (anche la parte «mani libere» del riscontro 4 resta com'è)
    for modo in ("registra", "agente"):
        assert decidi(VK_P, True, modo, False, scheda_viva=False)[2]
        assert decidi(VK_LEFT, True, modo, True, scheda_viva=False)[0] == CERVELLO


def test_gancio_scheda_dieci_secondi_mouse_sopra_e_interazioni(monkeypatch):
    monkeypatch.setattr(tasto_agente, "_u", None)  # niente gancio vero: accendi segna solo il modo
    ora, sopra, eventi = [100.0], [False], []
    g = tasto_agente.GancioAgente(lambda e, v: eventi.append(e), fn_premuto=lambda vks: True,
                                  fn_sopra=lambda: sopra[0], adesso=lambda: ora[0])
    g.accendi("scheda")
    assert g.gestisci(VK_P, True) and g.gestisci(VK_P, False)  # appena comparsa: Shift+P = Rispondi
    ora[0] += 9.0
    assert g.gestisci(VK_RIGHT, True) and g.gestisci(VK_RIGHT, False)  # un'interazione: altri 10 s da qui
    ora[0] += 9.5
    assert g.gestisci(VK_ESCAPE, True) and g.gestisci(VK_ESCAPE, False)
    ora[0] += 10.5
    for vk in (VK_P, VK_LEFT, VK_RIGHT, VK_ESCAPE):  # sei tornato a scrivere altrove: arrivano all'app
        assert not g.gestisci(vk, True) and not g.gestisci(vk, False)
    assert not g.gestisci(0x41, True)  # una lettera qualsiasi non chiede mai il mouse
    sopra[0] = True
    assert g.gestisci(VK_ESCAPE, True) and g.gestisci(VK_ESCAPE, False)  # mouse sopra la scheda: vale sempre
    sopra[0] = False
    ora[0] += 30.0
    g.tocca()  # un clic sulla scheda conta come interazione
    assert g.gestisci(VK_P, True)
    ora[0] += 30.0
    g.accendi("scheda")  # una risposta nuova: altri 10 s
    assert g.gestisci(VK_LEFT, True)
    assert _attendi(lambda: len(eventi) == 6)
    assert eventi.count(RISPONDI) == 2 and eventi.count(CERVELLO) == 2 and eventi.count(CHIUDI) == 2


def test_gancio_mouse_che_si_rompe_non_blocca_la_tastiera(monkeypatch):
    monkeypatch.setattr(tasto_agente, "_u", None)
    ora = [0.0]  # il controllo del mouse che si rompe (qui una divisione per zero): nel dubbio il tasto arriva all'app
    g = tasto_agente.GancioAgente(lambda e, v: None, fn_premuto=lambda vks: True, fn_sopra=lambda: 1 / 0, adesso=lambda: ora[0])
    g.accendi("scheda")
    ora[0] = 60.0
    assert not g.gestisci(VK_P, True)
    g.modo = "registra"
    assert g.gestisci(VK_P, True)  # la P della dettatura non chiede mai il mouse
    assert tasto_agente._sopra_win32() is False  # senza Windows: mai sopra
