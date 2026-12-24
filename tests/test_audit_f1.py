"""della dettatura PC: correzioni piccole (tasti globali, esito, cronologia, pannello, avvio). Solo finti."""
import threading
import time

from pinflow import tasti_globali
from pinflow.tasto import INIZIA, INIZIA_BLOCCA

CTRL_ALT_V = [0xA2, 0xA4, 0x56]
CTRL_ALT_Z = [0xA2, 0xA4, 0x5A]


class _Finta(tasti_globali.TastiGlobaliMixin):
    def __init__(self):
        self.impostazioni = {"tasto_ultima": CTRL_ALT_V, "tasto_annulla_ai": CTRL_ALT_Z, "acceso": True}
        self.pausa_tasti, self._sessione = False, None
        self.fatte, self._lock = [], threading.Lock()
        self._init_tasti_globali()

    def reincolla_ultima(self):
        self.fatte.append("u")

    def annulla_correzione_da_tasto(self):
        self.fatte.append("a")


def _tocco(tasto, evento_fn, premuti, t):
    """Una pressione breve: premo, rilascio ➜ INIZIA_BLOCCA ➜ gestore. Restituisce il nuovo tempo."""
    tasto.passo(set(premuti), t)
    ev = tasto.passo(set(), t + 40)
    if ev in (INIZIA, INIZIA_BLOCCA):
        evento_fn(ev)
    tasto.passo(set(), t + 70)  # il sondaggio successivo, a tasti rilasciati
    return t + 400


def _attendi(finta, n):
    fine = time.monotonic() + 2
    while len(finta.fatte) < n and time.monotonic() < fine:
        time.sleep(0.01)


def test_tasti_globali_ogni_pressione_conta_e_torna_a_riposo():
    for nome, combo, gestore in (("u", CTRL_ALT_V, "gestisci_evento_ultima"), ("a", CTRL_ALT_Z, "gestisci_evento_annulla_ai")):
        f = _Finta()
        tasto = f.tasto_ultima if nome == "u" else f.tasto_annulla_ai
        t = 0
        for i in range(4):
            t = _tocco(tasto, getattr(f, gestore), combo, t)
            _attendi(f, i + 1)
        assert f.fatte == [nome] * 4
        assert tasto._stato != "bloccato"  # il Tasto non resta «bloccato» dopo l'evento (sondaggio a 7 tasti, non 247)


# ---- 2 e 3: esito e tempi per fase in app_lavoro ----
import logging  # noqa: E402

from pinflow import app_lavoro  # noqa: E402
from tests.test_app import _app as _app_vera  # noqa: E402


def _lavoro(**extra):
    return {"wav": b"RIFF", "secondi": 2.0, "hwnd": 42, **extra}


def test_statistiche_rotte_non_fanno_fallire_la_dettatura_e_la_spunta_arriva_prima(tmp_path, monkeypatch):
    stati = []
    visti_alla_chiamata = []

    def rotta(**k):
        visti_alla_chiamata.append(list(stati))
        raise OSError("disco pieno")

    monkeypatch.setattr(app_lavoro.statistiche, "registra", rotta)
    a = _app_vera(tmp_path, lambda *x: "ciao a tutti come state", su_stato=lambda s, m: stati.append(s))
    try:
        a._elabora(_lavoro())
    finally:
        a.chiudi()
    assert "fallita" not in stati and stati[-1] == "scritto"
    assert visti_alla_chiamata and visti_alla_chiamata[0][-1] == "scritto"  # già mostrato quando le statistiche partono


def test_riga_di_log_ha_i_tempi_per_fase_e_il_totale_dalla_coda(tmp_path, caplog):
    import time
    a = _app_vera(tmp_path, lambda *x: "ciao a tutti come state")
    try:
        with caplog.at_level(logging.INFO, logger="pinflow"):
            a._elabora(_lavoro(t_coda=time.monotonic() - 1.0))
            a._elabora(_lavoro())
    finally:
        a.chiudi()
    righe = [r.getMessage() for r in caplog.records if r.getMessage().startswith("dettatura:")]
    assert len(righe) == 2
    assert "trascrizione" in righe[0] and "correzione" in righe[0] and "scrittura" in righe[0] and "totale 1" in righe[0]
    assert "totale" not in righe[1]
    assert "ciao a tutti" not in " ".join(righe)  # mai testi nei log


# ---- 4: cronologia per «quando», non solo per posizione ----
from collections import deque  # noqa: E402
from types import SimpleNamespace  # noqa: E402

from pinflow import pannello as pn  # noqa: E402


def _app_storia(monkeypatch):
    monkeypatch.setattr(pn.impara, "aggiungi", lambda *a, **k: None)
    copiati = []
    app = SimpleNamespace(_lock=threading.Lock(), impostazioni={}, copiati=copiati,
                          dettature=deque([{"testo": "nuova", "quando": 200.0}, {"testo": "vecchia", "quando": 100.0}]),
                          copia=lambda i, grezzo=False: copiati.append((i, grezzo)) or True)
    return app


def test_modifica_cronologia_rifiuta_se_la_riga_non_e_piu_quella(monkeypatch):
    app = _app_storia(monkeypatch)
    # l'utente apriva la riga 0 quando era «vecchia» (quando=100); nel frattempo è arrivata «nuova» in cima
    assert pn._modifica_dettatura(app, {"indice": 0, "testo": "corretta", "quando": 100.0}) is False
    assert app.dettature[0]["testo"] == "nuova"
    assert pn._modifica_dettatura(app, {"indice": 1, "testo": "corretta", "quando": 100.0004}) is True  # tolleranza 1 ms
    assert app.dettature[1]["testo"] == "corretta"
    assert pn._modifica_dettatura(app, {"indice": 0, "testo": "senza quando"}) is True  # come prima


def test_copia_cronologia_rifiuta_se_la_riga_non_e_piu_quella(monkeypatch):
    app = _app_storia(monkeypatch)
    assert pn._copia(app, {"indice": 0, "quando": 100.0}) is False and app.copiati == []
    assert pn._copia(app, {"indice": 1, "quando": 100.0}) is True and app.copiati == [(1, False)]
    assert pn._copia(app, {"indice": 0, "grezzo": True}) is True and app.copiati[-1] == (0, True)


# ---- 7: nvidia-smi e tasklist non a ogni /stato ----
def test_stato_pannello_ricorda_vram_e_locale_per_30_secondi(tmp_path, monkeypatch):
    chiamate = {"vram": 0, "locale": 0}
    monkeypatch.setattr(pn, "vram", lambda *a: chiamate.__setitem__("vram", chiamate["vram"] + 1) or {"ok": False})
    monkeypatch.setattr(pn.locale_ai, "acceso", lambda: chiamate.__setitem__("locale", chiamate["locale"] + 1) or False)
    app = SimpleNamespace(_fn_stato_motore=lambda: {"caldo": True, "dove": "cuda/float16"}, ultimo_audio=None, stato="off",
                          file_statistiche=tmp_path / "s.json")
    pn.voce_stato(app)
    pn.voce_stato(app)
    pn.voce_stato(app)
    assert chiamate == {"vram": 1, "locale": 1}
    for k, (t, v) in list(pn._MEMO.items()):  # passano 31 secondi
        pn._MEMO[k] = (t - 31, v)
    pn.voce_stato(app)
    assert chiamate == {"vram": 2, "locale": 2}


# ---- 8: potatura delle frasi all'avvio ----
def test_avvio_pota_le_frasi_vecchie_anche_con_le_statistiche_spente(tmp_path):
    from datetime import date, timedelta

    from pinflow import avvia
    frasi_dir = tmp_path / "frasi"
    frasi_dir.mkdir()
    vecchio = frasi_dir / f"{(date.today() - timedelta(days=10)).isoformat()}.jsonl"
    recente = frasi_dir / f"{date.today().isoformat()}.jsonl"
    vecchio.write_text("{}\n", encoding="utf-8")
    recente.write_text("{}\n", encoding="utf-8")
    app = SimpleNamespace(file_statistiche=tmp_path / "statistiche.json", impostazioni={"statistiche_parole": False})
    avvia._pota_frasi(app)
    assert not vecchio.exists() and recente.exists()
    avvia._pota_frasi(SimpleNamespace(file_statistiche=tmp_path / "manca" / "s.json"))  # cartella assente: nessun errore


def test_avvio_limita_i_thread_di_numpy_prima_degli_import():
    sorgente = (pn.CARTELLA / "avvia.py").read_text(encoding="utf-8")
    riga = sorgente.index('os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")')
    assert riga < sorgente.index("from pinflow")


# ---- 9: l'icona torna dopo un riavvio di Explorer ----
def test_vassoio_rimette_l_icona_quando_explorer_riparte(monkeypatch):
    import win32gui

    from pinflow import vassoio
    chiamate = []
    monkeypatch.setattr(win32gui, "Shell_NotifyIcon", lambda cmd, dati: chiamate.append(cmd))
    monkeypatch.setattr(win32gui, "DefWindowProc", lambda *a: 0)
    v = vassoio.Vassoio(lambda: None, lambda: None, lambda: True)
    v.hwnd, v._msg_riavvio = 5, 0xC123
    v._dati = lambda: ("dati",)
    v._proc(5, 0xC123, 0, 0)
    assert chiamate == [win32gui.NIM_ADD]
    v._proc(5, 0x0400 + 77, 0, 0)  # un messaggio qualsiasi non fa nulla
    assert chiamate == [win32gui.NIM_ADD]
    assert vassoio.Vassoio(lambda: None, lambda: None, lambda: True)._msg_riavvio == 0  # senza registrazione non scatta mai


def test_pannello_dice_che_il_testo_selezionato_passa_da_groq():
    html = (pn.CARTELLA / "pannello.html").read_text(encoding="utf-8")
    riga = next(r for r in html.splitlines() if 'id="riscrivi"' in r)
    assert "Groq" in riga
