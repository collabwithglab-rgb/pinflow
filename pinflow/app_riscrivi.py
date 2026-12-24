"""metà di AppDettatura che riscrive a voce il testo selezionato.

Selezioni del testo, tieni Ctrl+Alt, premi R e dici cosa fare («rendilo più formale»): al rilascio la selezione viene
catturata (Ctrl+C sicuro, `cattura_selezione`, in parallelo alla trascrizione come C2), il modello la riscrive
(`riscrivi.py`) e il testo nuovo la sostituisce con `scrivi_esatto` (a capo compresi). Ctrl+Alt+Z rimette l'originale
(`comandi_voce.nota_esatta`). Stesso schema della P dell'agente, che resta in `app_agente.py`: qui solo gli agganci.
P e R si escludono: vince la prima. Mai testi nei log: solo numeri.
Audit coda (): la riscrittura gira nella sua corsia, una alla volta: né il lavoratore né una domanda all'agente la fermano.
"""
import logging
import threading
import time
from collections.abc import Callable

from pinflow import cattura_selezione, comandi_voce, riscrivi
from pinflow.barra_agente import CHIP_RISCRIVI
from pinflow.corsia import Corsia
from pinflow.tasto_agente import AGENTE, INVIA, RISCRIVI, VK_R, VK_RETURN

__all__ = ["RiscriviMixin"]

log = logging.getLogger("pinflow")
ATTESA_CATTURA_S = 2.0


class RiscriviMixin:
    def _init_riscrivi(self, fn_riscrivi: Callable[[str, str], str | None] | None, fn_incolla_esatto: Callable[[str, int], str]) -> None:
        self._fn_riscrivi = fn_riscrivi  # None = funzione spenta (test): niente gancio in più, R resta un tasto qualsiasi
        self._fn_incolla_esatto = fn_incolla_esatto  # nome concordato: lo legge anche l'altra corsia (snippet)
        self._lock_gancio = threading.RLock()  # P e R premute quasi insieme: una sola vince (RLock: Shift+P rientra da _inizia)
        self._corsia_riscrivi = Corsia("pinflow-riscrivi")

    def riscrivi_attivo(self) -> bool:
        return getattr(self, "_fn_riscrivi", None) is not None and bool(self.impostazioni.get("riscrivi", True))

    # ---- Agganci al modo agente (super() = AgenteMixin) ----
    def _riapplica_agente(self) -> None:
        super()._riapplica_agente()
        if self.riscrivi_attivo():  # R subito dopo Ctrl+Alt non annulla la dettatura come «un'altra scorciatoia»
            self.tasto.ignora = frozenset(self.tasto.ignora | {VK_R, VK_RETURN})

    def _agente_inizio(self, sessione: dict) -> None:
        agente, r = self.agente_attivo(), self.riscrivi_attivo()
        with self._lock_gancio:  # dopo la risposta che arriva ora dalla corsia dell'agente, mai prima: vince «registra»
            self.gancio.funzioni = frozenset(n for n, acceso in (("agente", agente), ("riscrivi", r)) if acceso)
            super()._agente_inizio(sessione)
            if r and not agente and not sessione.get("cerca"):
                self.gancio.accendi("registra")  # con l'agente acceso lo ha già fatto lui

    def _agente_selezione(self, sessione: dict) -> None:
        if not sessione.get("riscrivi"):
            return super()._agente_selezione(sessione)
        if sessione.get("stato") != "annulla" and "cattura" not in sessione:  # come C2: dopo il rilascio, in parallelo
            hwnd, fn = int(sessione.get("hwnd") or 0), self.fn_selezione  # nella sessione, non in self._selezione: un
            sessione["cattura"] = cattura_selezione.Cattura(lambda: fn(hwnd, lambda: self._sessione is None))  # lavoro in coda resta suo

    def _evento_gancio(self, evento: str, verso: int) -> None:
        with self._lock_gancio:
            s = self._sessione
            if evento == RISCRIVI:
                if s is not None and self.riscrivi_attivo() and not (s.get("cerca") or s.get("agente") or s.get("riscrivi")):
                    self._riapplica_agente()
                    s["riscrivi"] = True
                    log.info("riscrivi: istruzione per la selezione")
                    self._notifica_agente({"fase": "agente", "cervello": CHIP_RISCRIVI})  # la pillola dell'agente, chip «Riscrivi»
                    self.gancio.accendi("riscrivi")  # da qui Invio ferma e P/R non arrivano all'app
                    self._fumetto.avvia(s)
                return
            if s is not None and s.get("riscrivi"):
                if evento == INVIA:
                    log.info("riscrivi: invio da tastiera")
                    self.ferma_da_barra()
                if evento in (AGENTE, INVIA):
                    return  # la R è arrivata prima: la P non vale
            super()._evento_gancio(evento, verso)

    # ---- Dal lavoratore alla corsia della riscrittura ----
    def _passa_riscrittura(self, istruzione: str, lavoro: dict) -> None:
        """Nel lavoratore, con l'istruzione già trascritta: il resto (cattura, modello, sostituzione) nella corsia."""
        self._dimentica_audio(lavoro.get("wav"))  # un «Riprova» non avrebbe più la selezione (app._registra non la salva)
        self._corsia_riscrivi.metti(self._riscrivi_in_corsia, istruzione, lavoro)

    def _riscrivi_in_corsia(self, istruzione: str, lavoro: dict) -> None:
        try:
            self._riscrivi_selezione(istruzione, lavoro)
        except Exception:  # noqa: BLE001
            log.warning("riscrivi: errore imprevisto", exc_info=True)
            self._riscrivi_errore("Non riuscita")

    def aspetta_riscritture(self, timeout: float | None = None) -> bool:
        return self._corsia_riscrivi.aspetta(timeout)

    # ---- Nella corsia della riscrittura ----
    def _riscrivi_errore(self, messaggio: str) -> None:
        self._suona("errore")
        self._stato_lavoro("fallita", messaggio)

    def _riscrivi_selezione(self, istruzione: str, lavoro: dict) -> None:
        """Con l'istruzione già trascritta. Selezione assente = niente toccato."""
        t0, sec, hwnd = time.monotonic(), float(lavoro.get("secondi") or 0.0), int(lavoro.get("hwnd") or 0)
        sessione, t_fine = lavoro.get("sessione") or {}, t0 + ATTESA_CATTURA_S
        while sessione and "cattura" not in sessione and time.monotonic() < t_fine:
            time.sleep(0.01)  # la cattura parte subito dopo la messa in coda: di solito c'è già
        cattura = sessione.get("cattura")
        sel = cattura.risultato() if cattura is not None else None
        if sel is None or not sel.testo:
            log.info("riscrivi: nessuna selezione")
            return self._riscrivi_errore("Seleziona prima il testo")
        if sel.troncato or len(sel.testo) > riscrivi.MAX_TESTO:
            log.info("riscrivi: selezione troppo lunga (%s caratteri)", len(sel.testo))
            return self._riscrivi_errore("Selezione troppo lunga")
        try:
            nuovo = self._fn_riscrivi(sel.testo, istruzione) if self._fn_riscrivi else None
        except Exception:
            log.warning("riscrivi: errore imprevisto del modello", exc_info=True)
            nuovo = None
        if not nuovo:
            return self._riscrivi_errore("Non riuscita")
        originale, scritto = sel.testa + sel.testo + sel.coda, sel.testa + nuovo + sel.coda
        with self._lock_scrivi:  # ricontrollo e incolla senza una dettatura che scrive a metà (app_lavoro)
            esito = self._sostituisci(scritto, sel.testo, hwnd)
        ms = int((time.monotonic() - t0) * 1000)
        log.info("riscrivi: %s → %s caratteri, %sms, esito=%s", len(sel.testo), len(nuovo), ms, esito)
        if esito not in ("scritto", "appunti"):
            return self._riscrivi_errore("Non riuscita")
        comandi_voce.nota_esatta(self, originale, scritto, esito, hwnd)
        with self._lock:
            self.dettature.appendleft({"testo": nuovo, "quando": time.time(), "secondi": round(sec, 1), "esito": esito,
                                       "grezzo": sel.testo, "tipo": "riscrivi"})
        self._stato_lavoro("appunti" if esito == "appunti" else "scritto", "Testo negli appunti" if esito == "appunti" else "")

    def _sostituisci(self, scritto: str, prima: str, hwnd: int) -> str:
        """Incolla solo se la stessa selezione è ancora selezionata (ricontrollo con Ctrl+C): se l'utente ha cliccato
        altrove nel frattempo, il testo nuovo va negli appunti invece di finire nel posto sbagliato."""
        try:
            ancora = self.fn_selezione(hwnd, lambda: self._sessione is None)
        except Exception:
            log.warning("riscrivi: ricontrollo della selezione fallito", exc_info=True)
            ancora = None
        if ancora is None or ancora.testo != prima:
            log.info("riscrivi: selezione cambiata, testo negli appunti")
            return "appunti" if self._fn_copia(scritto.strip()) else "fallita"
        return str(self._fn_incolla_esatto(scritto, hwnd))
