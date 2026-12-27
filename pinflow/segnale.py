"""«Sta dettando?» per gli altri programmi del PC: un motore locale può lasciare libera la scheda video mentre Whisper lavora.

Un file piccolo, `segnale.json` nella cartella dati: solo un sì o un no, un orario e il numero del processo. Mai testi, parole, app o chiavi.
Il contratto per chi lo legge è in docs/INTEGRATIONS.md; i campi di oggi non cambiano senza cambiare `V`."""
import json
import logging
import os
import threading
import time
from pathlib import Path

from pinflow import impostazioni

__all__ = ["FILE", "V", "Segnale"]

log = logging.getLogger("pinflow")
FILE = impostazioni.CARTELLA_DATI / "segnale.json"
V = 1


class Segnale:
    def __init__(self, file: Path | None = None, ora=time.time) -> None:
        self.file, self._ora, self._lock = file or FILE, ora, threading.Lock()
        self._detta, self._da = False, None

    def scrivi(self, detta: bool = False) -> None:
        """Si scrive solo quando cambia (e all'avvio): due volte per dettatura. Mai eccezioni: la dettatura non si rompe per questo."""
        with self._lock:
            if self._da is not None and detta == self._detta:
                return
            if detta or self._detta:
                self._da = self._ora()
            self._detta = detta
            provvisorio = self.file.with_name(self.file.name + ".tmp")
            try:
                self.file.parent.mkdir(parents=True, exist_ok=True)
                provvisorio.write_text(json.dumps({"v": V, "pid": os.getpid(), "detta_adesso": detta, "dettatura_da": self._da}), encoding="utf-8")
                provvisorio.replace(self.file)
            except OSError:  # qualcuno lo sta leggendo: il prossimo cambio lo riscrive
                log.debug("segnale non scritto")

    def chiudi(self) -> None:
        self.file.unlink(missing_ok=True)
