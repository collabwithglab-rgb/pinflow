"""punto di avvio: `python -m pinflow`. Con `--demo-barra` mostra gli stati senza microfono."""
import logging
import logging.handlers
import os
import sys
import threading
import time
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # numpy (testo_dw, audio) apriva 19 thread e impegnava 650 MB: ne basta uno (misurato 24 ➜ 5 thread, 660 ➜ 19 MB); prima degli import
RADICE = Path(__file__).resolve().parents[1]
if str(RADICE) not in sys.path:
    sys.path.insert(0, str(RADICE))

from pinflow import (  # noqa: E402
    agente,
    barra_agente,
    chiamate,
    collegamenti,
    collegamento,
    domande_agenti,
    estensione,
    frasi,
    impostazioni,
    lingua,
    motore,
    nuvola,
    parole_vista,
    riscrivi,
    segnale,
    sistema,
    temi,
    uscite,
)
from pinflow.app import AppDettatura  # noqa: E402
from pinflow.barra import Barra, attiva_dpi  # noqa: E402
from pinflow.barra_agente import VistaAgente  # noqa: E402
from pinflow.pannello import Pannello  # noqa: E402
from pinflow.tasto import avvia_ciclo_win32  # noqa: E402
from pinflow.vassoio import Vassoio, chiedi_pannello  # noqa: E402

__all__ = ["main"]

log = logging.getLogger("pinflow")
STATI_REGISTRA = ("ascolto", "bloccato", "muto")


def _prepara_log() -> None:
    impostazioni.CARTELLA_DATI.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(impostazioni.CARTELLA_DATI / "dettatura.log", maxBytes=200_000, backupCount=1,
                                             encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[h], format="%(asctime)s %(levelname)s %(message)s")
    sys.excepthook = lambda t, e, tb: log.error("errore non gestito", exc_info=(t, e, tb))
    threading.excepthook = lambda a: log.error("errore nel thread %s", a.thread.name if a.thread else "?",
                                               exc_info=(a.exc_type, a.exc_value, a.exc_traceback))


def _pota_frasi(app) -> None:
    """Le frasi oltre i 7 giorni se ne vanno anche con le statistiche spente (la potatura in `registra` non gira allora)."""
    try:
        frasi.pota(parole_vista.base(app) / "frasi")
    except Exception:  # noqa: BLE001
        log.warning("frasi vecchie non potate")


def _demo_barra() -> None:
    """Fa vedere gli stati veri sullo schermo per controllarne l'aspetto: niente microfono, tasti o Whisper."""
    attiva_dpi()
    voce, imp = {"rms": 0.0, "sec": 0.0}, impostazioni.carica()
    barra = Barra(leggi_voce=lambda: (voce["rms"], voce["sec"]), stile=lambda: temi.stile_barra(imp),
                  dimensione=lambda righe, scala: impostazioni.grandezze(imp, righe, scala))
    if not barra.avvia():
        raise SystemExit("finestra non creata")
    t0 = time.monotonic()
    for stato, messaggio, durata in (("ascolto", "", 3.0), ("attesa", "", 1.0), ("scritto", "", 1.2), ("off", "", 1.0),
                                     ("bloccato", "", 3.0), ("freddo", "", 2.5), ("gpu", "", 2.0), ("appunti", "", 2.0),
                                     ("fallita", "", 2.0), ("muto", "", 2.0), ("chiamata", "", 3.0), ("registro", "", 3.0), ("trascrivo", "", 2.0),
                                     ("salvato", "", 2.0), ("off", "", 1.0), ("agente:g", "", 1.5), ("agente:p:1", "", 1.2),
                                     ("agente:c:1", "", 1.2), ("agente:p:-1", "", 1.2), ("pensa:p", "", 1.2),
                                     ("pensa:p", "Cerco nelle note", 2.0), ("scheda:p", "", 4.0), ("scheda:c:1", "", 3.0),
                                     ("off", "", 1.0)):
        stato, _, resto = stato.partition(":")
        cervello, _, verso = resto.partition(":")
        dati = {"domanda": "Leggimi la nota di ieri sera", "testo": "Nota di ieri, 23:40: «Chiamare il dentista, comprare il pane.» "
                "Vuoi che ne faccia un elenco?", "piede": {"conv": 74, "token": 1180, "modello": "Locale", "toks": 38}}
        barra.aggiorna(stato, messaggio, "", cervello, int(verso or 0), dati if stato == "scheda" and not verso else None)
        fine = time.monotonic() + durata
        while time.monotonic() < fine:
            t = time.monotonic() - t0
            voce["rms"] = 0.02 + 0.1 * abs(__import__("math").sin(t * 7)) * abs(__import__("math").sin(t * 1.3))
            voce["sec"] = t
            time.sleep(0.03)


def main() -> None:
    if "--demo-barra" in sys.argv:
        return _demo_barra()
    if "--installa" in sys.argv:
        return collegamenti.installa()
    if "--disinstalla" in sys.argv:
        return collegamenti.disinstalla()
    _prepara_log()
    attiva_dpi()
    ok, _maniglia = sistema.acquisisci_mutex()  # il riferimento resta vivo finché vive il processo
    if not ok:
        log.info("già in esecuzione: apro la dashboard della copia accesa")
        chiedi_pannello()
        return None
    lingua.imposta(impostazioni.carica()["lingua_app"])
    try:
        if estensione.carica():
            barra_agente.rinomina(estensione.attiva().cervelli)
    except estensione.NonParte as e:
        log.error("non parto: %s", e)
        sistema.avvisa(lingua.t(str(e)))
        return None

    barra: list[Barra] = []
    vassoio: list[Vassoio] = []

    vista = VistaAgente(lambda *a: barra[0].aggiorna(*a) if barra else None,  # chip del cervello e «Penso»
                        lambda d: barra[0].evento(d) if barra else None)  # V4 parole mentre parli, V3 passi

    detta = segnale.Segnale()
    detta.scrivi()

    def su_stato(stato: str, messaggio: str) -> None:
        detta.scrivi(stato in STATI_REGISTRA)
        vista.su_stato(stato, messaggio, app.app_chiamata.percorso if app.app_chiamata else "")
        if vassoio:
            vassoio[0].aggiorna("registra" if stato in STATI_REGISTRA else "pronta" if app.impostazioni["acceso"] else "spenta")

    domande = domande_agenti.Domande()
    app = AppDettatura(su_stato=su_stato, fn_agente=domande.avvolgi(agente.chiedi), nuvola=nuvola.Nuvola(),
                       fn_riscrivi=lambda testo, come: riscrivi.riscrivi(testo, come, privato=not uscite.testo(app.impostazioni)),
                       fn_prepara_agente=getattr(estensione.attiva().agente, "prepara", None))
    _pota_frasi(app)
    app.dal_pannello = True  # P segue l'interruttore del pannello
    app.fn_comando = agente.comando  # menu «/» della scheda
    app.fn_conferma = getattr(estensione.attiva().agente, "conferma", None)  # ✅/❌ della scheda, se l'agente li manda
    domande.collega(app, vista.su_agente)
    app._riapplica_agente()
    pannello = Pannello(app)
    servizio = collegamento.Collegamento(app, domande)

    def su_impostazioni() -> None:
        lingua.imposta(app.impostazioni["lingua_app"])
        servizio.regola()
        if vassoio:
            vassoio[0].aggiorna(vassoio[0].stato)
        if barra:
            barra[0].ridisegna()

    pannello.su_impostazioni = su_impostazioni
    su_impostazioni()
    vero = collegamenti.avvio_attivo()  # conta il collegamento: l'utente può averlo tolto dalle impostazioni di Windows
    if vero != app.impostazioni["avvio"]:
        app.aggiorna_impostazioni({"avvio": vero})

    def su_clic(nome: str) -> None:
        app.gancio.tocca()  # un clic sulla scheda tiene vivi Shift+P, Shift+frecce ed Esc per altri 10 s
        {"x": app.annulla_registrazione, "s": app.ferma_da_barra, "r": app.riprova, "no": app.chiamata_no,
         "si": app.chiamata_si, "xc": app.chiamata_annulla, "sc": app.chiamata_stop, "ap": app.chiamata_apri, "xa": app.chiudi_scheda,
         "cp": app.copia_risposta, "rs": app.rispondi_scheda}.get(nome, lambda: app.tocca_conferma(nome) if nome[:2] in ("cs", "cn")
                                                     else app.comando_scheda(nome) if nome.startswith("k:") else None)()

    b = Barra(leggi_voce=app.voce_barra, su_clic=su_clic,
              posizione=lambda: app.impostazioni.get("posizione", "basso"),
              dimensione=lambda righe, scala: impostazioni.grandezze(app.impostazioni, righe, scala),
              stile=lambda: temi.stile_barra(app.impostazioni))
    if b.avvia():
        barra.append(b)
    else:
        log.warning("barra non disponibile: la dettatura funziona lo stesso")

    ferma = threading.Event()
    avvia_ciclo_win32([(app.tasto, app.gestisci_evento_tasto), (app.tasto_cerca, app.gestisci_evento_cerca),
                       *app.coppie_tasti_globali()], ferma)
    log.info("dettatura pronta")
    threading.Thread(target=app.prepara_motore, name="pinflow-prepara", daemon=True).start()
    threading.Thread(target=app.riprendi_trascritti, name="pinflow-riprendi", daemon=True).start()
    osservatore = chiamate.Osservatore(app.chiamata_iniziata, app.chiamata_finita)
    osservatore.avvia()

    def interruttore() -> None:
        app.aggiorna_impostazioni({"acceso": not app.impostazioni["acceso"]})
        if vassoio:
            vassoio[0].aggiorna("pronta" if app.impostazioni["acceso"] else "spenta")

    v = Vassoio(su_pannello=pannello.apri, su_interruttore=interruttore, acceso=lambda: app.impostazioni["acceso"])
    vassoio.append(v)
    v.stato = "pronta" if app.impostazioni["acceso"] else "spenta"
    if "--apri" in sys.argv or not (app.impostazioni["modello"] or motore.esterno()):  # aperta dal desktop, o primo avvio: si parte dal consiglio
        threading.Timer(0.8, pannello.apri).start()
    try:
        v.gira()
    finally:
        ferma.set()
        osservatore.ferma()
        servizio.chiudi()
        detta.chiudi()
        pannello.chiudi()
        app.chiudi()
        agente.chiudi()
    return None


if __name__ == "__main__":
    main()
