"""Il verso opposto: un agente fa una domanda, la scheda la mostra, si risponde a voce e il testo torna a lui.

Il microfono non si apre mai da solo: risponde chi tiene premuto il tasto e poi P, o tocca il microfono della scheda. Una domanda alla volta."""
import threading
import time
from collections.abc import Callable

from pinflow.lingua import t

__all__ = ["ATTESA_MAX_S", "Domande", "in_attesa"]

ATTESA_MAX_S = 600
_aperte: set = set()


def in_attesa() -> bool:
    """La scheda non si chiude da sola mentre un agente aspetta la risposta."""
    return bool(_aperte)


class Domande:
    def __init__(self) -> None:
        self.app, self._lock, self._fatto = None, threading.Lock(), threading.Event()
        self._esito: dict | None = None
        self._attiva = False

    def collega(self, app, su_agente: Callable[[dict], None]) -> None:
        self.app, app.domanda_aperta = app, lambda: self._attiva

        def avvisa(dati: dict) -> None:
            su_agente(dati)
            if dati.get("fase") == "chiusa":  # X, Esc, o una dettatura normale: chi ha chiesto non resta appeso
                self._chiudi({"ok": False, "motivo": "chiusa"})
        app.su_agente = avvisa

    def _chiudi(self, esito: dict) -> bool:
        with self._lock:
            if not self._attiva:
                return False
            self._attiva, self._esito = False, esito
            _aperte.discard(self)
        self._fatto.set()
        return True

    def avvolgi(self, fn_agente: Callable[..., dict | None]) -> Callable[..., dict | None]:
        """`fn_agente` dell'app: il cervello «m» è la risposta a una domanda, tutto il resto passa oltre."""
        def chiedi(testo: str, cervello: str, su_evento, **altro):
            if cervello != "m":
                return fn_agente(testo, cervello, su_evento, **altro)
            if self._chiudi({"ok": True, "testo": testo}):
                return {"ok": True, "testo": t("Risposta mandata."), "piede": {}}
            return {"ok": False, "errore": "Non aspettava più"}
        return chiedi

    def _occupata(self) -> bool:
        return self.app._sessione is not None or bool(getattr(self.app, "_in_lavoro", False))

    def chiedi(self, domanda: str, chi: str, attesa_s: float) -> dict:
        """Blocca chi chiama fino alla risposta, alla chiusura della scheda o alla scadenza (mai a metà di una frase)."""
        with self._lock:
            if self._attiva:
                return {"ok": False, "motivo": "occupata"}
            self._attiva, self._esito = True, None
            self._fatto.clear()
            _aperte.add(self)
        self.app.mostra_domanda(domanda, chi)
        fine = time.monotonic() + max(5.0, min(float(attesa_s), ATTESA_MAX_S))
        while not self._fatto.wait(0.25):
            if time.monotonic() >= fine and not self._occupata():
                if self._chiudi({"ok": False, "motivo": "scaduta"}) and self.app.scheda_aperta:
                    self.app.chiudi_scheda()
                break
        return dict(self._esito or {"ok": False, "motivo": "chiusa"})
