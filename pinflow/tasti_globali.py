"""tasti globali «incolla l'ultima dettatura» e «annulla correzione AI», metà di AppDettatura.

Stesso meccanismo di Ctrl+Alt (sondaggio GetAsyncKeyState in `tasto.py`): nessun gancio, nessun thread in più, a riposo
costo zero. Le combinazioni stanno in impostazioni.json (`tasto_ultima`, `tasto_annulla_ai`) e si cambiano a caldo con
`aggiorna_impostazioni`. «Annulla registrazione» (Esc solo mentre registri) esiste già in `Tasto.passo`.
Il tasto raggiunge comunque l'app in primo piano (il sondaggio non può fermarlo): per questo le predefinite sono Ctrl+Alt+lettera.
"""
import logging
import threading
import time
from collections.abc import Callable

from pinflow import scrivi_esatto
from pinflow.scrivi import MODIFICATORI_VK
from pinflow.tasto import INIZIA, INIZIA_BLOCCA, Tasto, leggi_premuti_win32

__all__ = ["TastiGlobaliMixin"]

log = logging.getLogger("pinflow")


class TastiGlobaliMixin:
    def _init_tasti_globali(self) -> None:
        self.tasto_ultima = Tasto(self.impostazioni["tasto_ultima"], "tocco")
        self.tasto_annulla_ai = Tasto(self.impostazioni["tasto_annulla_ai"], "tocco")

    def _riapplica_tasti_globali(self) -> None:
        self.tasto_ultima.imposta(self.impostazioni["tasto_ultima"], "tocco")
        self.tasto_annulla_ai.imposta(self.impostazioni["tasto_annulla_ai"], "tocco")

    def coppie_tasti_globali(self) -> list[tuple[Tasto, Callable[[str], None]]]:
        """Da aggiungere al ciclo di sondaggio di avvia.py."""
        return [(self.tasto_ultima, self.gestisci_evento_ultima), (self.tasto_annulla_ai, self.gestisci_evento_annulla_ai)]

    def _tasto_globale_ok(self, evento: str) -> bool:
        """Un tocco (o una pressione lunga) vale una volta sola; fermo se spenta o il pannello cattura una combinazione."""
        if evento not in (INIZIA, INIZIA_BLOCCA) or self.pausa_tasti or not self.impostazioni.get("acceso", True):
            return False
        if self._sessione is not None:  # il prefisso Ctrl+Alt ha fatto partire una registrazione per sbaglio
            self.annulla_registrazione()
        return True

    def gestisci_evento_ultima(self, evento: str) -> None:
        if self._tasto_globale_ok(evento):
            self.tasto_ultima.ferma_esterno()  # un tocco vale una volta: niente «bloccato», la pressione dopo conta
            threading.Thread(target=self.reincolla_ultima, name="pinflow-reincolla", daemon=True).start()

    def gestisci_evento_annulla_ai(self, evento: str) -> None:
        if self._tasto_globale_ok(evento):
            self.tasto_annulla_ai.ferma_esterno()
            threading.Thread(target=self.annulla_correzione_da_tasto, name="pinflow-annulla-ai", daemon=True).start()

    def reincolla_ultima(self) -> str:
        """Riscrive l'ultimo testo finale nella finestra attiva ora. Restituisce l'esito di scrivi_testo o 'vuoto'."""
        u = getattr(self, "ultima_dettatura", None) or {}  # corsia A: il testo finale, anche dopo «annulla correzione»
        with self._lock:
            ultimo = str(u.get("finale") or (self.dettature[0].get("testo") if self.dettature else "") or "")
        if not ultimo:
            self._stato_lavoro("vuoto", "Niente da incollare")
            return "vuoto"
        try:
            hwnd = int(self._fn_finestra() or 0)
            if "\n" in ultimo:  # uno snippet con gli a capo non va appiattito
                esito = getattr(self, "_fn_incolla_esatto", scrivi_esatto.incolla_esatto)(ultimo, hwnd)
            else:
                esito = self._fn_scrivi(ultimo, hwnd)
        except Exception:
            log.warning("reincolla: errore imprevisto", exc_info=True)
            esito = "fallita"
        if esito == "scritto":
            self._stato_lavoro("scritto")
        elif esito == "appunti":
            self._stato_lavoro("appunti", "Testo negli appunti")
        else:
            self._suona("errore")
            self._stato_lavoro("fallita", "Non riuscita")
        return str(esito)

    def _attendi_rilascio(self, max_s: float = 2.0) -> None:
        """Shift+Freccia sinistra dell'annulla si rovina coi modificatori ancora premuti: si aspetta che siano rilasciati."""
        leggi = getattr(self, "_fn_premuti", None) or leggi_premuti_win32
        t0 = time.monotonic()
        while leggi(MODIFICATORI_VK) and time.monotonic() - t0 < max_s:
            time.sleep(0.02)

    def annulla_correzione_da_tasto(self) -> str:
        """Chiama `annulla_correzione()` (corsia A, sincrona) a tasti rilasciati. Restituisce 'sostituito'|'appunti'|'niente'."""
        metodo = getattr(self, "annulla_correzione", None)
        if not callable(metodo):
            return "niente"
        try:
            self._attendi_rilascio()
            esito = str(metodo())
        except Exception:
            log.warning("annulla correzione: errore imprevisto", exc_info=True)
            self._suona("errore")
            return "niente"
        if esito == "sostituito":
            self._stato_lavoro("scritto")
        elif esito == "appunti":
            self._stato_lavoro("appunti", "Testo grezzo negli appunti")
        else:
            self._suona("errore")
        return esito
