"""una corsia: i suoi lavori uno alla volta e nell'ordine, fuori dal lavoratore della dettatura (audit coda 21/11).

Le domande all'agente (fino a 15 minuti con 🤖) e le riscritture della selezione passano di qui: il lavoratore torna subito
libero e una dettatura normale fatta nel frattempo si scrive subito. Il thread nasce col primo lavoro e finisce da solo
quando la fila è vuota: a riposo nessun thread e nessun timer. Thread daemon: la chiusura dell'app non li aspetta.
Mai testi nei log.
"""
import collections
import logging
import threading
from collections.abc import Callable

__all__ = ["Corsia"]

log = logging.getLogger("pinflow")


class Corsia:
    def __init__(self, nome: str) -> None:
        self.nome = nome
        self._lock = threading.Lock()
        self._lavori: collections.deque[tuple[Callable[..., object], tuple]] = collections.deque()
        self._thread: threading.Thread | None = None  # quello che gira ora (None = corsia ferma)
        self._ultimo: threading.Thread | None = None  # l'ultimo partito, per `aspetta`
        self._vuota = threading.Event()
        self._vuota.set()
        self._chiusa = False

    def metti(self, fn: Callable[..., object], *args: object) -> bool:
        """In fila dopo gli altri. False se la corsia è chiusa (app in chiusura)."""
        with self._lock:
            if self._chiusa:
                return False
            self._lavori.append((fn, args))
            self._vuota.clear()
            if self._thread is None:
                self._thread = self._ultimo = threading.Thread(target=self._gira, name=self.nome, daemon=True)
                self._thread.start()
        return True

    def _gira(self) -> None:
        while True:
            with self._lock:
                if not self._lavori:
                    self._thread = None
                    self._vuota.set()
                    return
                fn, args = self._lavori.popleft()
            try:
                fn(*args)
            except Exception:  # noqa: BLE001  ultima rete: chi mette il lavoro gestisce già i suoi errori
                log.warning("%s: errore imprevisto", self.nome, exc_info=True)

    def occupata(self) -> bool:
        return not self._vuota.is_set()

    def aspetta(self, timeout: float | None = None) -> bool:
        """Fino a fila vuota e thread finito (test). True se è vuota."""
        if not self._vuota.wait(timeout):
            return False
        t = self._ultimo
        if t is not None and t is not threading.current_thread():
            t.join(timeout)
        return True

    def chiudi(self) -> None:
        """Chiusura dell'app: quelli in fila si perdono (come la coda della dettatura), quello in corso finisce da solo."""
        with self._lock:
            self._chiusa = True
            self._lavori.clear()
