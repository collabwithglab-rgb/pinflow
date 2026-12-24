"""motore e app con pezzi finti: ordine, silenzio, Riprova, zero testi nei log."""
import logging
import threading
import time
from pathlib import Path

from pinflow import app, app_lavoro, sistema
from pinflow.tasto import BLOCCA, FERMA, INIZIA, INIZIA_BLOCCA


def _app(tmp_path: Path, trascrivi, **kw):
    base = {
        "file_impostazioni": tmp_path / "i.json",
        "file_statistiche": tmp_path / "s.json",
        "fn_finestra": lambda: 42,
        "fn_registra": lambda **k: {"esito": "ok", "wav": b"RIFF", "secondi": 2.5},
        "fn_trascrivi": trascrivi,
        "fn_scalda": lambda *a: {"caldo": True},
        "fn_stato_motore": lambda: {"caldo": True, "dove": "cuda/float16"},
        "fn_scrivi": lambda testo, hwnd: "scritto",
        "fn_vk_e8": lambda: 2,
        "fn_suono": lambda nome: None,
    }
    base.update(kw)
    return app.AppDettatura(**base)


def _attendi(condizione, secondi=2.0):
    fine = time.monotonic() + secondi
    while time.monotonic() < fine and not condizione():
        time.sleep(0.01)
    assert condizione()


def _detta(a):
    a.gestisci_evento_tasto(INIZIA)
    _attendi(lambda: a._sessione is None)
    a.aspetta_coda()


def test_frasi_in_ordine_niente_testi_nei_log(tmp_path: Path, caplog):
    risposte = iter(["prima frase segreta", "seconda frase segreta"])
    scritti: list[tuple[str, int]] = []
    a = _app(tmp_path, lambda *x: next(risposte), fn_scrivi=lambda t, h: scritti.append((t, h)) or "scritto")
    with caplog.at_level(logging.INFO, logger="voce_pc"):
        _detta(a)
        _detta(a)
    a.chiudi()
    assert scritti == [("Prima frase segreta", 42), ("Seconda frase segreta", 42)]
    assert "segreta" not in caplog.text
    assert "segreta" not in (tmp_path / "s.json").read_text(encoding="utf-8")
    assert [d["testo"] for d in a.dettature] == ["Seconda frase segreta", "Prima frase segreta"]


def test_il_microfono_parte_anche_se_il_controllo_del_motore_e_lento(tmp_path: Path):
    partito = threading.Event()
    sblocca = threading.Event()

    def registra(**k):
        partito.set()
        return {"esito": "annullato"}

    a = _app(tmp_path, lambda *x: "", fn_registra=registra, fn_stato_motore=lambda: sblocca.wait(2) and {"caldo": True})
    a.gestisci_evento_tasto(INIZIA)
    assert partito.wait(0.5)  # il tasto non aspetta il motore: la voce non si perde
    sblocca.set()
    a.chiudi()


def test_guasto_conserva_audio_riprova_e_silenzio_no(tmp_path: Path):
    risposte = iter([None, "recuperata", ""])
    stati: list[str] = []
    a = _app(tmp_path, lambda *x: next(risposte), su_stato=lambda s, m: stati.append(s))
    _detta(a)
    assert "fallita" in stati and a.ultimo_audio is not None
    assert a.riprova() is True
    a.aspetta_coda()
    assert a.ultimo_audio is None and a.dettature[0]["testo"] == "Recuperata"
    assert a.riprova() is False
    _detta(a)
    assert stati[-1] == "vuoto" and a.ultimo_audio is None
    a.chiudi()


def test_riprova_dal_pannello_non_scrive_nel_pannello(tmp_path: Path):
    risposte = iter([None, "ok"])
    hwnd: list[int] = []
    a = _app(tmp_path, lambda *x: next(risposte), fn_scrivi=lambda t, h: hwnd.append(h) or "appunti")
    _detta(a)
    a.riprova(da_pannello=True)
    a.aspetta_coda()
    a.chiudi()
    assert hwnd == [0]


def test_tocco_blocca_e_registrazione_finita_da_sola_libera_il_tasto(tmp_path: Path):
    a = _app(tmp_path, lambda *x: "ok", fn_registra=lambda **k: {"esito": "ok", "wav": b"R", "secondi": 240.0})
    a.tasto._stato = "bloccato"
    a.gestisci_evento_tasto(INIZIA_BLOCCA)
    _attendi(lambda: a._sessione is None)
    a.aspetta_coda()
    a.chiudi()
    assert a.tasto._stato == "attendi_rilascio"


def test_ogni_registrazione_ha_il_suo_stato(tmp_path: Path):
    viste: list = []
    fine = threading.Event()

    def registra(controlla_stato, su_evento, device_id):
        viste.append(controlla_stato)
        fine.wait(1)
        return {"esito": "annullato"}

    a = _app(tmp_path, lambda *x: "", fn_registra=registra)
    a.gestisci_evento_tasto(INIZIA)
    _attendi(lambda: len(viste) == 1)
    a.gestisci_evento_tasto(BLOCCA)
    assert viste[0]() == "bloccato"
    a.gestisci_evento_tasto(INIZIA)  # la vecchia si ferma, la nuova parte per conto suo
    _attendi(lambda: len(viste) == 2)
    assert viste[0]() == "ferma" and viste[1]() == "ascolto"
    a.gestisci_evento_tasto(FERMA)
    assert viste[1]() == "ferma"
    fine.set()
    a.chiudi()


def test_impostazioni_parziali_non_cancellano_il_resto(tmp_path: Path):
    a = _app(tmp_path, lambda *x: "")
    a.aggiorna_impostazioni({"lingua": "en"})
    a.aggiorna_impostazioni({"suoni": False})
    assert a.impostazioni["lingua"] == "en" and a.impostazioni["suoni"] is False
    a.aggiorna_impostazioni({"modo": "tenuto"})
    assert a.tasto.modo == "tenuto"
    a.chiudi()


def test_spenta_e_in_pausa_il_tasto_non_fa_nulla(tmp_path: Path):
    partite: list[int] = []
    a = _app(tmp_path, lambda *x: "", fn_registra=lambda **k: partite.append(1) or {"esito": "annullato"})
    a.pausa_tasti = True
    a.gestisci_evento_tasto(INIZIA)
    a.pausa_tasti = False
    a.aggiorna_impostazioni({"acceso": False})
    a.gestisci_evento_tasto(INIZIA)
    time.sleep(0.05)
    a.chiudi()
    assert partite == []


def test_ricerca_non_scrive_e_non_lancia_file(tmp_path: Path):
    cercati: list[str] = []
    scritti: list[str] = []
    a = _app(tmp_path, lambda *x: "relazione finale.", fn_cerca=lambda t: cercati.append(t) or True,
             fn_scrivi=lambda t, h: scritti.append(t) or "scritto")
    a.gestisci_evento_cerca(INIZIA)
    _attendi(lambda: a._sessione is None)
    a.aspetta_coda()
    a.chiudi()
    assert cercati == ["Relazione finale."] and scritti == []

    argomenti: list = []
    finto = tmp_path / "Everything.exe"
    finto.write_text("x")
    assert sistema.cerca('a "b" & c.', popen=lambda a, **k: argomenti.append(a), eseguibile=finto) is True
    assert argomenti == [[str(finto), "-search", 'a "b" & c']]
    assert sistema.cerca("  . ", popen=lambda a, **k: argomenti.append(a), eseguibile=finto) is False
    assert sistema.cerca("x", popen=lambda a, **k: argomenti.append(a), eseguibile=tmp_path / "manca.exe") is False


def test_suoni_sono_wav_veri(tmp_path: Path):
    import wave

    f = sistema._file_suono("inizio", tmp_path)
    with wave.open(str(f)) as w:
        assert w.getframerate() == 22050 and w.getnframes() > 1000
    assert app_lavoro.tieni_secondi({"tieni_pronto": "sempre"}) == 86_400
    assert app_lavoro.tieni_secondi({"tieni_pronto": 10}) == 600


def test_chi_dorme_non_mostra_avvio_a_freddo(tmp_path: Path):
    a = _app(tmp_path, lambda *x: "ok", fn_stato_motore=lambda: {"caldo": False, "dorme": True})
    stati: list[str] = []
    a.su_stato = lambda s, m: stati.append(s)
    a._motore_caldo = False
    a._stato_attesa()
    assert stati == ["attesa"]
    a._fn_stato_motore = lambda: {"caldo": False, "dorme": False}
    a._stato_attesa()
    assert stati == ["attesa", "freddo"]
    a.chiudi()


def test_prepara_motore_aspetta_il_motore_e_poi_smette(tmp_path: Path):
    risposte = ["spento", "spento", "fatto", "fatto"]
    visti: list[int] = []
    a = _app(tmp_path, lambda *x: "ok", fn_prepara=lambda t: visti.append(t) or risposte.pop(0))
    a.prepara_motore(tentativi=5, attesa_s=0.0)
    assert len(visti) == 3 and visti[0] == app.tieni_secondi(a.impostazioni)
    visti.clear()
    a.aggiorna_impostazioni({"acceso": False})
    a.prepara_motore(tentativi=5, attesa_s=0.0)
    assert visti == []
    a.chiudi()
