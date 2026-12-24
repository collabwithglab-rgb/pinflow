"""audit coda (): domanda all'agente e riscrittura fuori dal lavoratore unico, barra coerente,
lavoro vecchio negli appunti, onda ferma al rilascio, chiusura che non resta appesa.

Mai tastiera, appunti, microfono o rete veri; dati solo in tmp_path. Thread con Event e attese a tempo: nessuno resta vivo.
"""
import threading
import time
from pathlib import Path

from pinflow import app, app_lavoro
from pinflow import cattura_selezione as cs
from pinflow.barra_agente import CHIP_RISCRIVI, VistaAgente
from pinflow.tasto import INIZIA
from pinflow.tasto_agente import AGENTE, RISCRIVI

HWND = 42
LIMITE = 3.0
A, B, C, R = b"RIFF-A", b"RIFF-B", b"RIFF-C", b"RIFF-R"
TESTI = {A: "prima domanda", B: "testo normale", C: "seconda domanda", R: "rendilo formale"}


class _Gancio:
    def __init__(self, su_evento, modificatore):
        self.su_evento, self.modi, self.funzioni = su_evento, [], frozenset()

    def accendi(self, modo):
        self.modi.append(modo)

    def spegni(self):
        self.modi.append("")


class _Microfono:
    """Una registrazione per chiamata, nell'ordine dei piani: (wav o None = annullata, tasto del gancio, Event del rilascio)."""

    def __init__(self, *piani):
        self.piani, self.app = list(piani), None

    def __call__(self, controlla_stato, su_evento, device_id=-1):
        wav, tasto, rilascio = self.piani.pop(0)
        su_evento("rms", 0.8)
        if tasto:
            self.app.gancio.su_evento(tasto, 0)
        if rilascio is not None:
            rilascio.wait(LIMITE)
        return {"esito": "ok", "wav": wav, "secondi": 1.5} if wav else {"esito": "annullato"}


class _Agente:
    """Domande finte: la n-esima aspetta il suo Event (se c'è). Registro di inizio e fine, nell'ordine."""

    def __init__(self, *blocchi):
        self.blocchi, self.registro, self.n = list(blocchi), [], 0

    def __call__(self, testo, cervello, su_evento):
        n, self.n = self.n, self.n + 1
        self.registro.append(("inizio", n, testo))
        if n < len(self.blocchi) and self.blocchi[n] is not None:
            self.blocchi[n].wait(LIMITE)
        self.registro.append(("fine", n, testo))
        return {"ok": True, "testo": f"risposta {n}"}


def _attendi(cond, limite=LIMITE):
    fine = time.monotonic() + limite
    while time.monotonic() < fine:
        if cond():
            return True
        time.sleep(0.005)
    return bool(cond())


def _app(tmp_path: Path, mic, ag=None, scritti=None, copiati=None, **kw):
    scritti, copiati = ([] if scritti is None else scritti), ([] if copiati is None else copiati)
    (tmp_path / "i.json").write_text('{"riscrivi": true}', encoding="utf-8")  # nasce spenta
    a = app.AppDettatura(file_impostazioni=tmp_path / "i.json", file_statistiche=tmp_path / "s.json", fn_finestra=lambda: HWND,
                         fn_registra=mic, fn_trascrivi=lambda wav, *x: TESTI.get(wav, "altro"), fn_scalda=lambda *x: {"caldo": True},
                         fn_stato_motore=lambda: {"caldo": True}, fn_vk_e8=lambda: 2, fn_suono=lambda n: None, fn_agente=ag,
                         fn_gancio=_Gancio, fn_scrivi=lambda t, h: scritti.append(t) or "scritto",
                         fn_copia=lambda t: copiati.append(t) or True, fn_incolla_esatto=lambda t, h: "scritto", **kw)
    a.impostazioni.update(a_pezzi=False, statistiche_parole=False)
    a.fn_selezione = lambda h, continua: None  # mai il Ctrl+C vero
    mic.app = a
    return a


def _chiudi(a) -> None:
    a.chiudi()
    assert a.aspetta_domande(LIMITE) and a.aspetta_riscritture(LIMITE)
    for corsia in (a._corsia_agente, a._corsia_riscrivi):
        assert corsia._ultimo is None or not corsia._ultimo.is_alive()


def _detta(a) -> None:
    assert _attendi(lambda: a._sessione is None)
    a.gestisci_evento_tasto(INIZIA)


# ---- (a) la dettatura non aspetta la risposta ----
def test_a_dettatura_scritta_subito_mentre_l_agente_pensa(tmp_path: Path):
    via, scritti, viste = threading.Event(), [], []
    ag = _Agente(via)
    a = _app(tmp_path, _Microfono((A, AGENTE, None), (B, None, None)), ag, scritti)
    a.su_agente = viste.append
    try:
        _detta(a)
        assert _attendi(lambda: ag.registro)  # la domanda è partita e resta ferma
        _detta(a)
        assert _attendi(lambda: scritti), "la dettatura aspettava la risposta dell'agente"
        assert len(scritti) == 1 and ag.registro == [("inizio", 0, ag.registro[0][2])]
        assert not [v for v in viste if v["fase"] == "risposta"]
        via.set()
        a.aspetta_coda()
        assert viste[-1]["fase"] == "risposta" and viste[-1]["testo"] == "risposta 0" and a.scheda_aperta
    finally:
        via.set()
        _chiudi(a)


# ---- (b) due domande: una alla volta, in ordine ----
def test_b_due_domande_una_alla_volta_e_in_ordine(tmp_path: Path):
    via, viste = threading.Event(), []
    ag = _Agente(via)
    a = _app(tmp_path, _Microfono((A, AGENTE, None), (C, AGENTE, None)), ag)
    a.su_agente = viste.append
    try:
        _detta(a)
        assert _attendi(lambda: ag.registro)
        _detta(a)
        assert _attendi(lambda: len(a._corsia_agente._lavori) == 1)  # la seconda aspetta il suo turno in fila
        assert [r[:2] for r in ag.registro] == [("inizio", 0)]
        via.set()
        a.aspetta_coda()
        assert [r[:2] for r in ag.registro] == [("inizio", 0), ("fine", 0), ("inizio", 1), ("fine", 1)]
        assert "rima" in ag.registro[0][2] and "econda" in ag.registro[2][2]
        assert [v["testo"] for v in viste if v["fase"] == "risposta"] == ["risposta 0", "risposta 1"]
    finally:
        via.set()
        _chiudi(a)


# ---- (c) la riscrittura non aspetta la domanda ----
def test_c_riscrittura_non_bloccata_da_una_domanda(tmp_path: Path):
    via, incollati = threading.Event(), []
    ag = _Agente(via)
    a = _app(tmp_path, _Microfono((A, AGENTE, None), (R, RISCRIVI, None)), ag, fn_riscrivi=lambda t, i: "Testo Nuovo")
    a._fn_incolla_esatto = lambda t, h: incollati.append((t, h)) or "scritto"
    a.fn_selezione = lambda h, continua: cs.Selezione("testo vecchio", False, 30)
    try:
        _detta(a)
        assert _attendi(lambda: ag.registro)
        _detta(a)
        assert _attendi(lambda: incollati), "la riscrittura aspettava la risposta dell'agente"
        assert incollati == [("Testo Nuovo", HWND)] and len(ag.registro) == 1
        assert a.dettature[0]["tipo"] == "riscrivi"
        via.set()
        a.aspetta_coda()
        assert a.scheda_aperta
    finally:
        via.set()
        _chiudi(a)


# ---- (d) barra coerente ----
def _compatta(visti):
    return [v for i, v in enumerate(visti) if i == 0 or visti[i - 1] != v]


def _app_con_barra(tmp_path, mic, ag, scritti, monkeypatch):
    monkeypatch.setitem(app.SECONDI_VISIBILE, "scritto", 0.05)  # lo «off» dopo «scritto» senza aspettare un secondo
    visti = []
    vista = VistaAgente(lambda *x: visti.append(x[0]))
    a = _app(tmp_path, mic, ag, scritti, su_stato=lambda s, m: vista.su_stato(s, m))
    a.su_agente = vista.su_agente
    return a, visti


def test_d_barra_dettatura_poi_di_nuovo_penso_poi_scheda(tmp_path: Path, monkeypatch):
    via, scritti = threading.Event(), []
    ag = _Agente(via)
    a, visti = _app_con_barra(tmp_path, _Microfono((A, AGENTE, None), (B, None, None)), ag, scritti, monkeypatch)
    try:
        _detta(a)
        assert _attendi(lambda: ag.registro and visti[-1] == "pensa")
        _detta(a)
        assert _attendi(lambda: scritti and visti[-1] == "pensa")  # dopo «scritto» torna «Penso»
        via.set()
        a.aspetta_coda()
        assert _compatta(visti) == ["ascolto", "agente", "pensa", "ascolto", "attesa", "scritto", "pensa", "scheda"]
    finally:
        via.set()
        _chiudi(a)


def test_d_risposta_durante_una_registrazione_non_la_copre(tmp_path: Path, monkeypatch):
    via, rilascio, scritti = threading.Event(), threading.Event(), []
    ag = _Agente(via)
    a, visti = _app_con_barra(tmp_path, _Microfono((A, AGENTE, None), (B, None, rilascio)), ag, scritti, monkeypatch)
    try:
        _detta(a)
        assert _attendi(lambda: ag.registro and visti[-1] == "pensa")
        a.gestisci_evento_tasto(INIZIA)
        assert _attendi(lambda: visti[-1] == "ascolto")
        via.set()
        assert a.aspetta_domande(LIMITE) and a.scheda_aperta
        assert visti[-1] == "ascolto" and a.stato == "ascolto"  # la risposta aspetta: la registrazione resta in vista
        rilascio.set()
        assert _attendi(lambda: visti[-1] == "scheda")
        a.aspetta_coda()
        assert _compatta(visti)[-5:] == ["pensa", "ascolto", "attesa", "scritto", "scheda"] and len(scritti) == 1
        assert a.gancio.modi[-1] == "scheda"  # a dettatura finita i tasti della scheda funzionano
    finally:
        via.set()
        rilascio.set()
        _chiudi(a)


def test_d_vista_riscrittura_e_seconda_domanda_mai_ferme_su_penso():
    visti = []
    v = VistaAgente(lambda *x: visti.append(x))
    v.su_stato("ascolto")
    v.su_agente({"fase": "agente", "cervello": CHIP_RISCRIVI})
    for s in ("attesa", "ascolto", "attesa", "scritto", "off"):  # dettatura normale mentre riscrive: poi niente «Penso»
        v.su_stato(s)
    assert [x[0] for x in visti][-5:] == ["pensa", "ascolto", "attesa", "scritto", "off"]
    visti.clear()  # domanda in volo, P per la seconda: la risposta della prima aspetta la fine della registrazione
    v.su_agente({"fase": "pensa", "cervello": "g", "domanda": "uno"})
    v.su_stato("ascolto")
    v.su_agente({"fase": "agente", "cervello": "p"})
    v.su_agente({"fase": "pensa", "cervello": "g", "etichetta": "Cerco"})  # etichetta della prima: non copre il chip
    v.su_agente({"fase": "risposta", "cervello": "g", "testo": "uno"})
    assert [x[0] for x in visti] == ["pensa", "ascolto", "agente"]
    v.su_stato("off")  # seconda annullata: esce la risposta della prima
    assert visti[-1][0] == "scheda" and visti[-1][5]["testo"] == "uno"


# ---- (f) lavoro vecchio in coda ➜ appunti ----
def test_f_lavoro_rimasto_in_coda_va_negli_appunti(tmp_path: Path):
    scritti, copiati, stati = [], [], []
    a = _app(tmp_path, _Microfono(), None, scritti, copiati, su_stato=lambda s, m: stati.append((s, m)))
    lavoro = {"wav": B, "secondi": 1.0, "hwnd": HWND, "cerca": False, "agente": None, "riscrivi": False}
    try:
        a._coda.put(lavoro | {"t_coda": time.monotonic() - app_lavoro.ATTESA_MAX_S - 5})
        a.aspetta_coda()
        assert scritti == [] and len(copiati) == 1 and ("appunti", "Testo negli appunti") in stati
        a._coda.put(lavoro | {"t_coda": time.monotonic()})
        a.aspetta_coda()
        assert len(scritti) == 1 and len(copiati) == 1  # appena messo in coda: si scrive come sempre
    finally:
        _chiudi(a)


# ---- (g) onda ferma al rilascio ----
def test_g_rms_a_zero_a_fine_registrazione(tmp_path: Path):
    rilascio = threading.Event()
    a = _app(tmp_path, _Microfono((B, None, rilascio), (None, None, None)), None)
    try:
        _detta(a)
        assert _attendi(lambda: a.rms == 0.8)
        rilascio.set()
        assert _attendi(lambda: a._sessione is None) and a.rms == 0.0
        _detta(a)  # anche annullata
        assert _attendi(lambda: a._sessione is None) and a.rms == 0.0
        a.aspetta_coda()
    finally:
        rilascio.set()
        _chiudi(a)


# ---- (h) chiusura con una domanda in corso ----
def test_h_chiudi_non_resta_appesa_con_una_domanda_in_corso(tmp_path: Path):
    via = threading.Event()
    ag = _Agente(via)
    a = _app(tmp_path, _Microfono((A, AGENTE, None)), ag)
    try:
        _detta(a)
        assert _attendi(lambda: ag.registro)
        t0 = time.monotonic()
        a.chiudi()
        assert time.monotonic() - t0 < 1.0
        corsia = a._corsia_agente._ultimo
        assert corsia is not None and corsia.daemon and corsia.is_alive()
        assert not a._corsia_agente.metti(lambda: None)  # chiusa: niente di nuovo
    finally:
        via.set()
        _chiudi(a)
    assert not a._corsia_agente._ultimo.is_alive()
