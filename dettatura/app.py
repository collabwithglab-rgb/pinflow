"""Il cuore: tasto ➜ microfono ➜ Whisper ➜ testo nella finestra dove hai premuto. Una dettatura alla volta in lavorazione."""
import logging
import queue
import threading

from dettatura import cerca, config, microfono, pulizia, scrivi, silenzi, snippet
from dettatura.motore import Motore
from dettatura.tasto import ANNULLA, BLOCCA, FERMA, INIZIA, INIZIA_BLOCCA, Tasto, avvia_ciclo_win32

__all__ = ["App"]

log = logging.getLogger("dettatura")


class App:
    """`su_stato(nome, livello)` arriva da più fili: riposo, ascolto, bloccato, lavoro, scritto, appunti, vuoto, muto, senza_modello, errore."""

    def __init__(self, su_stato=lambda nome, livello=0.0: None, motore=None, registra=None, scrive=None, finestra=None) -> None:
        self.imp = config.carica()
        self.motore = motore or Motore()
        self.su_stato = su_stato
        self.tasto = Tasto(self.imp["tasto"], modo=self.imp["modo"])
        self._registra, self._scrive = registra or microfono.registra_sessione, scrive or scrivi.scrivi_testo
        self._finestra = finestra or scrivi.finestra_attiva
        self._stato, self._coda, self._ferma = "ferma", queue.Queue(), threading.Event()
        self._sessione: threading.Thread | None = None

    # ---------- impostazioni ----------
    def aggiorna(self, dati: dict) -> dict:
        """Un cambio dal pannello: vale dalla prossima dettatura."""
        self.imp = config.salva({**self.imp, **dati})
        self.tasto.imposta(self.imp["tasto"], self.imp["modo"])
        return self.imp

    def modello_pronto(self) -> bool:
        return bool(self.imp["modello"]) and cerca.scaricato(self.imp["modello"], config.MODELLI)

    # ---------- tasto e microfono ----------
    def evento(self, ev: str) -> None:
        if ev in (INIZIA, INIZIA_BLOCCA):
            if not self.modello_pronto():
                self.tasto.ferma_esterno()
                self.su_stato("senza_modello", 0.0)
            elif self._sessione is None or not self._sessione.is_alive():
                self._stato = "bloccato" if ev == INIZIA_BLOCCA else "ascolto"
                self._sessione = threading.Thread(target=self._ascolta, args=(self._finestra(),), name="dettatura-microfono", daemon=True)
                self._sessione.start()
        elif ev == BLOCCA and self._stato == "ascolto":
            self._stato = "bloccato"
        elif ev == FERMA:
            self._stato = "ferma"
        elif ev == ANNULLA:
            self._stato = "annulla"

    def _ascolta(self, finestra: int) -> None:
        self.su_stato(self._stato, 0.0)
        muto = [False]

        def sente(nome, valore):
            if nome in ("muto", "suono"):
                muto[0] = nome == "muto"
                self.su_stato("muto" if muto[0] else self._stato, 0.0)
            elif nome == "rms" and not muto[0] and self._stato in ("ascolto", "bloccato"):
                self.su_stato(self._stato, float(valore))
        try:
            esito = self._registra(lambda: self._stato, sente, self.imp["microfono"])
        except Exception:
            log.warning("microfono non riuscito", exc_info=True)
            esito = {"esito": "errore"}
        if self._stato in ("ascolto", "bloccato"):  # fermata dal silenzio o dal tempo massimo
            self.tasto.ferma_esterno()
        self._stato = "ferma"
        if esito["esito"] == "ok":
            self._coda.put((esito["wav"], finestra))
        else:
            self.su_stato({"annullato": "riposo", "scartato": "riposo", "muto": "muto"}.get(esito["esito"], "errore"), 0.0)

    # ---------- testo ----------
    def _elabora(self, wav: bytes, finestra: int) -> str:
        imp = dict(self.imp)
        self.su_stato("lavoro", 0.0)
        audio = silenzi.taglia(wav) if imp["taglia_silenzi"] else wav
        grezzo = self.motore.trascrivi(audio, cerca.cartella_di(imp["modello"], config.MODELLI), imp["lingua"],
                                       [v["scrivi"] or v["dico"] for v in imp["dizionario"]], imp["dispositivo"])
        testo = snippet.trova(grezzo, imp["snippet"]) or pulizia.pulisci(grezzo, imp["dizionario"], imp["pulizia"])
        esito = self._scrive(testo, finestra)
        return {"fallita": "errore"}.get(esito, esito)

    def _lavora(self) -> None:
        while not self._ferma.is_set():
            try:
                lavoro = self._coda.get(timeout=20)
            except queue.Empty:
                self.motore.riposa(self.imp["spegni_dopo_min"])
                continue
            if lavoro is None:
                return
            try:
                esito = self._elabora(*lavoro)
            except Exception:
                log.warning("dettatura non riuscita", exc_info=True)
                esito = "errore"
            self.su_stato(esito, 0.0)

    def avvia(self) -> None:
        threading.Thread(target=self._lavora, name="dettatura-lavoro", daemon=True).start()
        avvia_ciclo_win32([(self.tasto, self.evento)], self._ferma)

    def chiudi(self) -> None:
        self._stato = "annulla"
        self._ferma.set()
        self._coda.put(None)
