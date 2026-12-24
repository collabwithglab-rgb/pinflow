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

from pinflow import fantasmi

__all__ = ["Motore", "prova"]

log = logging.getLogger("pinflow")
INVITI = {"it": "Ciao, controlla il documento e scrivi con la punteggiatura corretta.",
          "en": "Hi, please check the document and write it with proper punctuation.",
          "es": "Hola, revisa el documento y escribe con la puntuación correcta.", "fr": "Bonjour, vérifie le document et écris avec la bonne ponctuation.",
          "de": "Hallo, prüfe das Dokument und schreibe mit richtiger Zeichensetzung.", "pt": "Olá, verifique o documento e escreva com a pontuação correta."}
HZ, MASSIMO_S, CERCA_S, FINESTRA = 16000, 120, 8, 800  # 800 campioni = 50 ms
PAUSA_S = 0.8  # Whisper unisce frasi separate da un silenzio: in una chiamata, in mezzo parlava l'altro


def _librerie_cuda() -> None:
    """Windows: le librerie NVIDIA installate con pip (`pip install pinflow[nvidia]`) vanno rese visibili."""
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


def _punto_di_taglio(audio, np) -> int:
    inizio = max(0, len(audio) - CERCA_S * HZ)
    n = (len(audio) - inizio) // FINESTRA
    if n == 0:
        return len(audio)
    energia = np.abs(audio[inizio:inizio + n * FINESTRA]).reshape(n, FINESTRA).sum(axis=1)
    return inizio + int(np.argmin(energia)) * FINESTRA + FINESTRA // 2


def _spezza(segmento, da_s: float) -> list[dict]:
    """Un segmento di Whisper diventa una riga per ogni tratto di voce continua, coi suoi tempi veri."""
    parole = getattr(segmento, "words", None) or []
    if not parole:
        testo = str(getattr(segmento, "text", "")).strip()
        return [{"i": round(da_s + segmento.start, 1), "f": round(da_s + segmento.end, 1), "t": testo}] if testo else []
    tratti: list[list] = [[parole[0]]]
    for w in parole[1:]:
        if w.start - tratti[-1][-1].end > PAUSA_S:
            tratti.append([])
        tratti[-1].append(w)
    return [{"i": round(da_s + r[0].start, 1), "f": round(da_s + r[-1].end, 1), "t": testo}
            for r in tratti if (testo := "".join(w.word for w in r).strip())]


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

    def scalda(self, cartella: Path, dispositivo: str = "auto") -> str:
        """Carica il modello senza trascrivere; da quel momento conta come usato."""
        with self._lock:
            self._carica(cartella, dispositivo, None)
            self._usato = time.monotonic()
            return self.dove

    def pezzo(self, file: Path, da_s: float, cartella: Path, lingua: str = "it", calde=(), dispositivo: str = "auto") -> dict:
        """Fino a 2 minuti di un WAV lungo, da `da_s`: {'segmenti': [{'i','f','t'}], 'fine_s', 'finito'}. Si taglia nel punto più silenzioso."""
        import numpy as np
        with wave.open(str(file), "rb") as w:
            if (w.getnchannels(), w.getframerate(), w.getsampwidth()) != (1, HZ, 2):
                raise ValueError("serve un WAV mono a 16 kHz, 16 bit")
            totale = w.getnframes()
            w.setpos(min(totale, int(da_s * HZ)))
            audio = np.frombuffer(w.readframes(MASSIMO_S * HZ), dtype=np.int16).astype(np.float32) / 32768.0
        finito = int(da_s * HZ) + len(audio) >= totale
        if not finito:
            audio = audio[:_punto_di_taglio(audio, np)]
        if len(audio) == 0:
            return {"segmenti": [], "fine_s": totale / HZ, "finito": True}
        calde, invito = [str(c) for c in calde if str(c).strip()][:60], INVITI.get(lingua, "")
        with self._lock:
            segmenti, _ = self._carica(cartella, dispositivo, None).transcribe(
                audio, language=lingua, word_timestamps=True, vad_filter=True, condition_on_previous_text=False, initial_prompt=invito or None,
                hotwords=" ".join(calde) or None, beam_size=5)
            righe = [r for s in fantasmi.togli(segmenti, calde, invito) for r in _spezza(s, da_s)]
            self._usato = time.monotonic()
        return {"segmenti": righe, "fine_s": da_s + len(audio) / HZ, "finito": finito}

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

    @property
    def caldo(self) -> bool:
        return self._modello is not None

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
