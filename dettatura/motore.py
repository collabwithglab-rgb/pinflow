"""Whisper (faster-whisper) in questo stesso programma: si carica alla prima dettatura e lascia la scheda video dopo un po' di riposo."""
import gc
import io
import logging
import os
import sys
import threading
import time
import wave
from pathlib import Path

from dettatura import fantasmi

__all__ = ["Motore", "prova"]

log = logging.getLogger("dettatura")
INVITI = {"it": "Ciao, controlla il documento e scrivi con la punteggiatura corretta.",
          "en": "Hi, please check the document and write it with proper punctuation."}


def _librerie_cuda() -> None:
    """Windows: le librerie NVIDIA installate con pip (`pip install dettatura-libera[nvidia]`) vanno rese visibili."""
    if sys.platform != "win32":
        return
    import site
    for base in {*site.getsitepackages(), site.getusersitepackages()}:
        for cartella in (Path(base) / "nvidia").glob("*/bin"):
            os.add_dll_directory(str(cartella))
            os.environ["PATH"] = str(cartella) + os.pathsep + os.environ.get("PATH", "")


def _campioni(wav: bytes):
    import numpy as np
    with wave.open(io.BytesIO(wav), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


class Motore:
    def __init__(self, crea=None) -> None:
        self._crea, self._lock = crea, threading.Lock()
        self._modello, self._chiave, self.dove, self._usato = None, None, "", 0.0

    def _carica(self, cartella: Path, dispositivo: str, tipo: str | None):
        chiave = (str(cartella), dispositivo, tipo)
        if self._modello is not None and self._chiave == chiave:
            return self._modello
        self._libera()
        crea = self._crea
        if crea is None:
            _librerie_cuda()
            from faster_whisper import WhisperModel as crea
        tentativi = [("cuda", "float16"), ("cuda", "int8_float16"), ("cpu", "int8")]
        if tipo:
            tentativi.sort(key=lambda t: t[1] != tipo)
        if dispositivo != "auto":
            tentativi = [t for t in tentativi if t[0] == dispositivo]
        ultimo = None
        for dove, come in tentativi:
            try:
                self._modello = crea(str(cartella), device=dove, compute_type=come, local_files_only=True)
                self._chiave, self.dove = chiave, f"{dove}/{come}"
                return self._modello
            except Exception as errore:  # noqa: BLE001 — scheda piena o senza librerie: si prova la strada dopo
                log.info("whisper non parte su %s/%s: %s", dove, come, type(errore).__name__)
                ultimo = errore
        raise RuntimeError("Whisper non parte su questo PC") from ultimo

    def trascrivi(self, wav: bytes, cartella: Path, lingua: str = "it", calde=(), dispositivo: str = "auto", tipo: str | None = None) -> str:
        with self._lock:
            modello = self._carica(cartella, dispositivo, tipo)
            calde, invito = [str(c) for c in calde if str(c).strip()][:60], INVITI.get(lingua, "")
            segmenti, _ = modello.transcribe(_campioni(wav), language=lingua, beam_size=1, vad_filter=True, condition_on_previous_text=False,
                                             initial_prompt=invito or None, hotwords=" ".join(calde) or None)
            testo = " ".join(s.text.strip() for s in fantasmi.togli(segmenti, calde, invito) if (s.text or "").strip())
            self._usato = time.monotonic()
            return " ".join(testo.split())

    def _libera(self) -> None:
        self._modello, self._chiave, self.dove = None, None, ""
        gc.collect()

    def riposa(self, minuti: float) -> bool:
        """Chiamato ogni tanto: oltre `minuti` senza dettature lascia la memoria. 0 = mai."""
        if minuti <= 0 or not self._lock.acquire(blocking=False):
            return False
        try:
            if self._modello is None or time.monotonic() - self._usato < minuti * 60:
                return False
            self._libera()
            return True
        finally:
            self._lock.release()

    def spegni(self) -> None:
        with self._lock:
            self._libera()


def prova(motore: Motore, wav: bytes, cartella: Path, lingua: str, dispositivo: str = "auto") -> dict:
    """L'attesa vera su questo PC: una trascrizione per scaldare, poi la più veloce di due."""
    testo = motore.trascrivi(wav, cartella, lingua, dispositivo=dispositivo)
    tempi = []
    for _ in range(2):
        t = time.perf_counter()
        motore.trascrivi(wav, cartella, lingua, dispositivo=dispositivo)
        tempi.append(time.perf_counter() - t)
    return {"attesa_s": round(min(tempi), 2), "dove": motore.dove.split("/")[0], "testo": testo}
