"""coordinatore: tasto, microfono, coda FIFO a un lavoratore, motore, scrittura, stati, Riprova."""
import collections
import inspect
import logging
import queue
import threading
import time
from collections.abc import Callable
from pathlib import Path

from pinflow import chiamata_audio, chiamata_nota, impostazioni, microfono, motore, scrivi, scrivi_esatto, sforzo, sistema
from pinflow.app_agente import AgenteMixin
from pinflow.app_chiamate import ChiamateMixin
from pinflow.app_invio import InvioMixin
from pinflow.app_lavoro import LavoroMixin, tieni_secondi
from pinflow.app_riscrivi import RiscriviMixin
from pinflow.pezzi import Pezzi
from pinflow.tasti_globali import TastiGlobaliMixin
from pinflow.tasto import ANNULLA, BLOCCA, FERMA, INIZIA, INIZIA_BLOCCA, Tasto, invia_vk_e8
from pinflow.tasto_agente import AGENTE

__all__ = ["AppDettatura", "MAX_DETTATURE_RAM", "SECONDI_VISIBILE", "STATI_VALIDI", "tieni_secondi"]

log = logging.getLogger("pinflow")

STATI_VALIDI = ("off", "ascolto", "bloccato", "muto", "attesa", "freddo", "gpu", "scritto", "appunti", "vuoto", "fallita", "chiamata", "registro",
                "trascrivo", "salvato")
MAX_DETTATURE_RAM = 20
# Quanto restano visibili gli stati finali prima che la barra sparisca
SECONDI_VISIBILE = {"scritto": 1.0, "appunti": 2.2, "vuoto": 1.6, "fallita": 8.0, "salvato": 6.0}


def _stato_inizio(fn: Callable[..., dict]) -> dict:
    """Lo stato del motore al tasto premuto, col segnale `inizio` () se `fn` lo accetta (i finti vecchi no)."""
    try:
        accetta = "inizio" in inspect.signature(fn).parameters
    except (TypeError, ValueError):
        accetta = False
    return fn(inizio=True) if accetta else fn()


class AppDettatura(LavoroMixin, ChiamateMixin, InvioMixin, RiscriviMixin, AgenteMixin, TastiGlobaliMixin):
    """Orchestrazione della dettatura. Niente testi nei log e nelle statistiche, ultime frasi solo in RAM."""

    def __init__(
        self,
        file_impostazioni: Path | None = None,
        file_statistiche: Path | None = None,
        fn_finestra: Callable[[], int] = scrivi.finestra_attiva,
        fn_registra: Callable[..., dict] = microfono.registra_sessione,
        fn_trascrivi: Callable[..., str | None] = motore.trascrivi,
        fn_scalda: Callable[..., dict] = motore.scalda,
        fn_stato_motore: Callable[[], dict] = motore.stato,
        fn_prepara: Callable[[int], str] = motore.prepara,
        fn_registrazione: Callable[..., object] = chiamata_audio.Registrazione,
        fn_trascritto: Callable[..., object] = chiamata_nota.trascrivi_e_salva,
        fn_apri_nota: Callable[[Path], bool] = chiamata_nota.apri,
        fn_scrivi: Callable[[str, int], str] = scrivi.scrivi_testo,
        fn_copia: Callable[[str], bool] = scrivi.copia_negli_appunti,
        fn_vk_e8: Callable[[], int] = invia_vk_e8,
        fn_suono: Callable[[str], None] = sistema.suona,
        fn_cerca: Callable[[str], bool] = sistema.cerca,
        su_stato: Callable[[str, str], None] | None = None,
        fn_agente: Callable[..., dict | None] | None = None,
        fn_gancio: Callable[..., object] | None = None,
        nuvola: object | None = None,  # nuvola.Nuvola() in produzione; None = niente cloud né correzione (test)
        fn_riscrivi: Callable[[str, str], str | None] | None = None,  # riscrivi.riscrivi in produzione; None = R spenta
        fn_incolla_esatto: Callable[[str, int], str] = scrivi_esatto.incolla_esatto,
        fn_prepara_agente: Callable[[], object] | None = None,  # agente.prepara in produzione; None = niente collegamento alla P
    ) -> None:
        self.file_impostazioni, self.file_statistiche = file_impostazioni, file_statistiche
        self._fn_finestra, self._fn_registra, self._fn_trascrivi = fn_finestra, fn_registra, fn_trascrivi
        self._fn_scalda, self._fn_stato_motore, self._fn_scrivi = fn_scalda, fn_stato_motore, fn_scrivi
        self._fn_copia, self._fn_suono, self._fn_cerca, self._fn_prepara = fn_copia, fn_suono, fn_cerca, fn_prepara
        self._fn_registrazione, self._fn_trascritto, self._fn_apri_nota = fn_registrazione, fn_trascritto, fn_apri_nota
        self.su_stato, self._nuvola = su_stato, nuvola
        self.ultima_correzione: tuple[str, str] | None = None  # (prima, dopo) dell'ultima correzione, per lo storico (V6)

        self._lock = threading.Lock()
        self._lock_impostazioni = threading.Lock()  # due salvataggi insieme: il secondo parte da quello che ha scritto il primo
        self._lock_scrivi = threading.Lock()  # appunti e tastiera: lavoratore e corsie (agente, riscrittura) uno alla volta
        self._in_lavoro = False  # il lavoratore ha una dettatura in mano (app_lavoro._loop_coda)
        self.impostazioni = impostazioni.carica(file_impostazioni)
        self.stato, self.messaggio = "off", ""
        self.rms, self.secondi = 0.0, 0.0
        self._sessione: dict | None = None  # la registrazione in corso: ognuna ha il suo stato
        self._motore_caldo = False
        self._motivo_cpu = ""
        self.pausa_tasti = False  # mentre il pannello cattura una combinazione nuova
        self._gen_stato = 0
        self._prova_mic: dict | None = None
        self.ultimo_audio: dict | None = None  # conservato finché il testo non è scritto, per «Riprova»
        self.dettature: collections.deque[dict] = collections.deque(maxlen=MAX_DETTATURE_RAM)

        self.tasto = Tasto(self.impostazioni["tasto"], self.impostazioni["modo"], su_inizia=fn_vk_e8)
        self.tasto_cerca = Tasto(self.impostazioni["tasto_cerca"], "tenuto")
        self._init_riscrivi(fn_riscrivi, fn_incolla_esatto)  # prima dell'agente, che riapplica anche la R
        self._init_agente(fn_agente, fn_gancio, fn_prepara_agente)
        self._init_tasti_globali()  # reincolla l'ultima, annulla correzione AI

        self._coda: queue.Queue[dict | None] = queue.Queue()
        self._ferma_worker = threading.Event()
        self._worker = threading.Thread(target=self._loop_coda, name="pinflow-fifo", daemon=True)
        self._worker.start()

    def chiudi(self) -> None:
        self.gancio.spegni()
        self._ferma_worker.set()
        self._coda.put(None)
        self._worker.join(timeout=2.0)
        self._corsia_agente.chiudi()  # una domanda in volo non si aspetta (thread daemon), quelle in fila si perdono
        self._corsia_riscrivi.chiudi()
        self.chiudi_anticipi()  # le domande in fila non partono più: i loro collegamento si chiudono ora

    # ---- Stati ----
    def _imposta_stato(self, nuovo: str, messaggio: str = "") -> None:
        if nuovo not in STATI_VALIDI:
            return
        if nuovo == "off" and self.registrazione is not None:  # finita una dettatura durante la chiamata, si torna qui
            nuovo = "registro"
        elif nuovo == "off" and self.app_chiamata is not None:  # e la domanda non si perde
            nuovo, messaggio = "chiamata", "Registro?"
        with self._lock:
            self.stato, self.messaggio = nuovo, messaggio
            self._gen_stato += 1
            gen = self._gen_stato
        if self.su_stato is not None:  # alla barra «» = «Non riuscita» con Riprova, solo se c'è un audio da rifare
            alla_barra = ("" if messaggio in ("", "Non riuscita") and (self.ultimo_audio or {}).get("wav") else messaggio or "Non riuscita") if nuovo == "fallita" else messaggio
            try:
                self.su_stato(nuovo, alla_barra)
            except Exception:
                log.warning("barra: aggiornamento fallito", exc_info=True)
        durata = SECONDI_VISIBILE.get(nuovo)
        if durata:
            t = threading.Timer(durata, self._chiudi_se_fermo, args=(gen,))
            t.daemon = True
            t.start()

    def _chiudi_se_fermo(self, gen: int) -> None:
        if gen == self._gen_stato:
            self._imposta_stato("off")

    def _stato_lavoro(self, nuovo: str, messaggio: str = "") -> None:
        """Il lavoratore non copre mai la barra di una registrazione nuova già in corso."""
        if self._sessione is None:
            self._imposta_stato(nuovo, messaggio)

    def _suona(self, nome: str) -> None:
        if self.impostazioni.get("suoni", True):
            self._fn_suono(nome)

    # ---- Impostazioni ----
    def aggiorna_impostazioni(self, nuovi_dati: dict) -> dict:
        """Unisce, salva e applica subito senza riavvio: il pannello può mandare anche un solo campo."""
        with self._lock_impostazioni:
            with self._lock:
                unite = {**self.impostazioni, **nuovi_dati}
            salvate = impostazioni.salva(unite, self.file_impostazioni)
            with self._lock:
                self.impostazioni = salvate
        self.tasto.imposta(salvate["tasto"], salvate["modo"])
        self.tasto_cerca.imposta(salvate["tasto_cerca"], "tenuto")
        self._riapplica_agente()
        self._riapplica_tasti_globali()
        if not salvate["acceso"] and self._sessione is not None:
            self.annulla_registrazione()
        self.riapplica_chiamate()
        return salvate

    # ---- Tasto ----
    def gestisci_evento_tasto(self, evento: str) -> None:
        if self.pausa_tasti or not self.impostazioni.get("acceso", True):
            return
        if evento in (INIZIA, INIZIA_BLOCCA):
            self._inizia("bloccato" if evento == INIZIA_BLOCCA else "ascolto", cerca=False)
        elif evento == BLOCCA:
            if self._sessione is not None:
                self._sessione["stato"] = "bloccato"
                self._imposta_stato("bloccato")
                self._mani_libere(self._sessione)  # da qui Invio la ferma (app_invio)
        elif evento == FERMA:
            self.ferma_da_barra()
        elif evento == ANNULLA:
            self.annulla_registrazione()

    def gestisci_evento_cerca(self, evento: str) -> None:
        if self.pausa_tasti or not self.impostazioni.get("acceso", True):
            return
        if evento == INIZIA:
            self._inizia("ascolto", cerca=True)
        elif evento == FERMA:
            self.ferma_da_barra()
        elif evento == ANNULLA:
            self.annulla_registrazione()

    def ferma_da_barra(self) -> None:
        """Pulsante stop, o rilascio del tasto."""
        self.tasto.ferma_esterno()
        self.tasto_cerca.ferma_esterno()
        if self._sessione is not None:
            self._sessione["stato"] = "ferma"

    def annulla_registrazione(self) -> None:
        """Pulsante X o Esc."""
        self.tasto.ferma_esterno()
        self.tasto_cerca.ferma_esterno()
        if self._sessione is not None:
            self._sessione["stato"] = "annulla"
        self._imposta_stato("off")

    def _inizia(self, stato: str, cerca: bool, agente: bool = False) -> None:
        # Il microfono parte per primo: il controllo del motore può metterci, e la voce non aspetta
        sessione = {"stato": stato, "hwnd": int(self._fn_finestra() or 0), "cerca": cerca}
        if self.impostazioni.get("a_pezzi", True):
            sessione["pezzi"] = Pezzi(self._trascrivi_pezzo)
        if self._sessione is not None:
            self._sessione["stato"] = "ferma"
        self._sessione = sessione
        self.rms, self.secondi = 0.0, 0.0
        self._imposta_stato(stato)
        self._suona("inizio")
        self._agente_inizio(sessione)
        if agente:  # Shift+P / icona della scheda: agganciata all'agente prima che parta il microfono
            self._evento_gancio(AGENTE, 0)
        threading.Thread(target=self._registra_protetto, args=(sessione,), name="pinflow-mic", daemon=True).start()
        threading.Thread(target=self._controlla_motore, name="pinflow-stato", daemon=True).start()

    def _controlla_motore(self) -> None:
        if self._nuvola is not None and self.impostazioni.get("groq", True):
            sforzo.rinfresca()  # nvidia-smi in un thread ora, così al rilascio il lavoratore legge l'ultimo valore senza aspettare
        st = _stato_inizio(self._fn_stato_motore)
        self._motore_caldo = bool(st.get("caldo"))
        self._motivo_cpu = str(st.get("cpu") or "")
        if not self._motore_caldo and (self._fn_scalda(tieni_secondi(self.impostazioni)) or {}).get("caldo"):
            self._motore_caldo = True  # Whisper svegliato ora: al rilascio non serve Groq

    # ---- Registrazione ----
    def _evento_mic(self, sessione: dict, tipo: str, valore: float) -> None:
        if sessione is not self._sessione:
            return
        if tipo == "pcm":
            if sessione.get("pezzi") is not None:
                sessione["pezzi"].aggiungi(valore)
        elif tipo == "rms":
            self.rms = float(valore)
        elif tipo == "durata":
            self.secondi = float(valore)
        elif tipo == "muto" and self.stato == "ascolto":
            self._imposta_stato("muto", "Non ti sento")
        elif tipo == "suono" and self.stato == "muto":
            self._imposta_stato(sessione["stato"] if sessione["stato"] == "bloccato" else "ascolto")

    def _registra(self, sessione: dict) -> None:
        mic = self.impostazioni.get("microfono", -1)
        esito = self._fn_registra(
            controlla_stato=lambda: sessione["stato"],
            su_evento=lambda tipo, valore: self._evento_mic(sessione, tipo, valore),
            device_id=mic if isinstance(mic, int) else -1,
        )
        tipo = esito.get("esito")
        attuale = sessione is self._sessione
        if attuale:
            self.rms = 0.0  # l'onda della barra non si muove più dopo il rilascio
            self._sessione = None
            # Se la registrazione si chiude da sola (tetto, silenzio) il tasto non deve restare «bloccato»
            self.tasto.ferma_esterno()
            self.tasto_cerca.ferma_esterno()
            self._agente_fine_registrazione()
        pezzi = sessione.get("pezzi")
        if pezzi is not None and (tipo != "ok" or not esito.get("wav")):
            pezzi.scarta()
            pezzi = None
        if tipo in ("annullato", "scartato", "muto"):
            if attuale:
                self._imposta_stato("off")
            return
        if tipo != "ok" or not esito.get("wav"):
            log.warning("microfono non disponibile")
            if attuale:
                self._suona("errore")
                self._imposta_stato("fallita", "Niente microfono")
            return
        lavoro = {"wav": esito["wav"], "secondi": float(esito.get("secondi") or 0.0), "hwnd": sessione["hwnd"],
                  "cerca": sessione["cerca"], "agente": sessione.get("agente"), "riscrivi": bool(sessione.get("riscrivi"))}
        with self._lock:  # «Riprova» rifà tutto l'audio, senza pezzi; mai una riscrittura (la selezione non ci sarebbe più)
            self.ultimo_audio = None if lavoro["riscrivi"] else dict(lavoro)
        lavoro["anticipo"] = sessione.pop("anticipo", None)  # il collegamento aperto alla P va con la sua dettatura (mai in «Riprova»)
        if lavoro["riscrivi"]:  # la selezione catturata resta legata a questa dettatura, anche se ne parte un'altra
            lavoro["sessione"] = sessione
        if pezzi is not None:
            lavoro["pezzi"] = pezzi
        self._coda.put(lavoro | {"t_coda": time.monotonic()})  # t_coda: il log dei tempi (app_lavoro)
        self._agente_selezione(sessione)  # dopo la coda, così il lavoro non aspetta la cattura

    def _elabora(self, lavoro: dict) -> None:  # ogni uscita che non va all'agente (vuota, fallita, errore) chiude il collegamento
        try:
            super()._elabora(lavoro)
        finally:
            self._lascia_anticipo(lavoro.pop("anticipo", None))

    def aspetta_coda(self) -> None:  # attende i lavori in coda e le domande e riscritture nate da loro (nei test)
        self._coda.join()
        self.aspetta_domande()
        self.aspetta_riscritture()

    # ---- Prova del microfono dal pannello ----
    def prova_microfono(self, accendi: bool) -> None:
        if not accendi:
            if self._prova_mic is not None:
                self._prova_mic["stato"] = "annulla"
            self._prova_mic = None
            self.rms = 0.0
            return
        if self._prova_mic is not None or self._sessione is not None:
            return
        sessione = {"stato": "bloccato"}
        self._prova_mic = sessione

        def _su_evento(tipo: str, valore: float) -> None:
            if tipo == "rms":
                self.rms = float(valore)

        def _gira() -> None:
            mic = self.impostazioni.get("microfono", -1)
            self._fn_registra(controlla_stato=lambda: sessione["stato"], su_evento=_su_evento,
                              device_id=mic if isinstance(mic, int) else -1)
            if self._prova_mic is sessione:  # si è chiusa da sola dopo il silenzio: si può riprovare
                self._prova_mic = None

        threading.Thread(target=_gira, name="pinflow-prova", daemon=True).start()
