"""motore «kokoro» = voce neurale locale (Kokoro-82M), senza internet.

Kokoro vive in un venv a parte (`PYTHON_VOCI`): l'app NON importa kokoro. Il motore avvia su richiesta `kokoro_servizio.py`
(carica il modello una volta, ~14 s a freddo; poi parla in ~1 s) e gli passa richieste JSON su stdin. Il worker si chiude da
solo dopo 10 minuti senza richieste; l'app lo chiude all'uscita (atexit + stdin chiuso). Se il venv manca il motore è «non
disponibile» e `VoceRisposta` ripiega sulla voce Windows. Il testo non finisce mai nei log.
"""
import atexit
import json
import logging
import os
import subprocess
import threading
from collections.abc import Callable
from pathlib import Path

from pinflow.impostazioni import CARTELLA_DATI
from pinflow.voce_risposta import Motore

__all__ = ["ETICHETTE", "MotoreKokoro", "PYTHON_VOCI", "SERVIZIO", "riga_ferma", "riga_parla"]

log = logging.getLogger("pinflow")

PYTHON_VOCI = CARTELLA_DATI / "voci" / "Scripts" / "python.exe"  # lo crea `python -m pinflow voci`
SERVIZIO = Path(__file__).with_name("kokoro_servizio.py")
VOCI = ("if_sara", "im_nicola", "af_heart", "am_michael")
ETICHETTE = {"kokoro:if_sara": "Sara (sul PC)", "kokoro:im_nicola": "Nicola (sul PC)",
             "kokoro:af_heart": "Heart, inglese (sul PC)", "kokoro:am_michael": "Michael, inglese (sul PC)"}


def riga_parla(testo: str, voce: str) -> bytes:
    return (json.dumps({"testo": testo, "voce": voce}, ensure_ascii=False) + "\n").encode("utf-8")


def riga_ferma() -> bytes:
    return b'{"ferma": true}\n'


def _avvia_worker(python: Path) -> subprocess.Popen:
    env = {**os.environ, "HF_HUB_OFFLINE": "1", "HF_HUB_DISABLE_SYMLINKS_WARNING": "1", "PYTHONIOENCODING": "utf-8"}
    return subprocess.Popen([str(python), str(SERVIZIO)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


class MotoreKokoro(Motore):
    sul_pc = True

    def __init__(self, runner: Callable[[Path], object] = _avvia_worker, python: Path = PYTHON_VOCI) -> None:
        self._runner, self._python = runner, python
        self._lock, self._proc, self._parlando = threading.Lock(), None, False
        atexit.register(self.chiudi)

    def voci(self) -> list[str]:
        return list(VOCI)

    def disponibile(self) -> bool:
        return Path(self._python).is_file() and SERVIZIO.is_file()

    def _worker(self):
        """Il worker vivo, o uno nuovo (con il modello da caricare). Chiamare con il lock preso."""
        if self._proc is not None and self._proc.poll() is None:
            return self._proc
        proc = self._runner(self._python)
        self._proc = proc
        threading.Thread(target=self._ascolta, args=(proc,), name="pinflow-kokoro", daemon=True).start()
        return proc

    def _ascolta(self, proc) -> None:
        """Legge le righe di stato del worker (pronto/inizio/fine) per `in_corso`; mai testi."""
        try:
            for riga in proc.stdout:
                stato = riga.decode("utf-8", "replace").strip() if isinstance(riga, bytes) else str(riga).strip()
                if stato in ("inizio", "fine"):
                    with self._lock:
                        if self._proc is proc:
                            self._parlando = stato == "inizio"
        except (OSError, ValueError):
            pass
        with self._lock:
            if self._proc is proc:
                self._proc, self._parlando = None, False

    def parla(self, testo: str, voce: str) -> bool:
        if not self.disponibile():
            return False
        try:
            with self._lock:
                proc = self._worker()
                proc.stdin.write(riga_parla(testo, voce))
                proc.stdin.flush()
        except (OSError, ValueError):
            log.info("voce kokoro: non partita")
            self.chiudi()
            return False
        log.info("voce kokoro: richiesta inviata (%s caratteri)", len(testo))
        return True

    def prepara(self, voce: str) -> None:
        """Nicola voce principale: il worker parte mentre l'agente pensa (~14 s di modello a freddo), poi scade da solo."""
        try:
            with self._lock:
                self._worker()
        except OSError:
            log.info("voce kokoro: preparazione non partita")

    def in_corso(self) -> bool:
        with self._lock:
            return self._parlando

    def ferma(self) -> None:
        with self._lock:
            proc = self._proc
            if proc is None or proc.poll() is not None:
                return
            try:
                proc.stdin.write(riga_ferma())
                proc.stdin.flush()
            except (OSError, ValueError):
                pass

    def chiudi(self) -> None:
        """Chiude il worker (uscita dell'app): stdin chiuso ➜ il worker esce e ferma ffplay; poi kill di sicurezza."""
        with self._lock:
            proc, self._proc, self._parlando = self._proc, None, False
        if proc is None:
            return
        try:
            proc.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            proc.wait(1.0)  # il tempo di chiudersi da solo (e fermare ffplay)
        except (subprocess.TimeoutExpired, OSError):
            try:
                proc.kill()
            except OSError:
                pass

