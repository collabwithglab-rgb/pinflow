"""quando il PC è sotto sforzo l'audio va a Groq Whisper. Nessun processo fisso: nvidia-smi solo se si detta.

la misura parte in un thread alla pressione del tasto (`rinfresca`), il lavoratore legge l'ultimo valore senza
aspettare; misura lui solo se non c'è un valore recente, e mai due nvidia-smi insieme (aspetta quello già partito)."""
import io
import logging
import subprocess
import threading
import time
import wave

from pinflow import chiave

__all__ = ["MODELLO_WHISPER", "durata_wav", "nota_locale", "rinfresca", "sotto_sforzo", "trascrivi_groq", "uso_gpu"]

log = logging.getLogger("pinflow")
MODELLO_WHISPER = "whisper-large-v3-turbo"
SOGLIA_GPU = 70
SOGLIA_LENTA_S, AUDIO_CORTO_S, VALIDITA_LENTA_S = 3.0, 15.0, 120.0  # la lentezza vecchia non vale per sempre
CACHE_S = 30.0  # misurato alla pressione del tasto: al rilascio è quasi sempre ancora buono
RINFRESCA_S = 3.0  # pressioni ravvicinate: una misura basta
TIMEOUT_GROQ_S = 20.0
_gpu: dict = {"quando": -1e9, "valore": 0}
_lenta: dict = {"quando": -1e9, "lenta": False}
_misura = threading.Lock()  # mai due nvidia-smi insieme


def _lancia(cmd: list[str]) -> str:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=2, check=False,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout


def _misura_gpu(lancia) -> int:
    try:
        return max(int(x) for x in (lancia or _lancia)(
            ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"]).split())
    except Exception:
        return 0


def uso_gpu(lancia=None, adesso: float | None = None) -> int:
    """% di utilizzo GPU (0 se nvidia-smi manca), in cache per 30 s. Se una misura è già in corso si aspetta quella."""
    t = time.monotonic() if adesso is None else adesso
    if t - _gpu["quando"] < CACHE_S:
        return int(_gpu["valore"])
    with _misura:
        if t - _gpu["quando"] < CACHE_S:  # l'ha appena misurata `rinfresca`
            return int(_gpu["valore"])
        valore = _misura_gpu(lancia)
        _gpu.update(quando=t, valore=valore)
    return valore


def _rinfresca(lancia) -> None:
    try:
        valore = _misura_gpu(lancia)
        _gpu.update(quando=time.monotonic(), valore=valore)
    finally:
        _misura.release()  # preso da `rinfresca` prima di far partire il thread


def rinfresca(lancia=None) -> threading.Thread | None:
    """Alla pressione del tasto: nvidia-smi in un thread (64 ms misurati), mai nel lavoratore. None = niente da fare."""
    if time.monotonic() - _gpu["quando"] < RINFRESCA_S or not _misura.acquire(blocking=False):
        return None
    try:
        t = threading.Thread(target=_rinfresca, args=(lancia,), name="pinflow-gpu", daemon=True)
        t.start()
    except Exception:
        _misura.release()
        raise
    return t


def nota_locale(durata_s: float, audio_s: float, adesso: float | None = None) -> None:
    """Ricorda se l'ultima trascrizione locale è stata lenta (> 3 s per un audio corto)."""
    _lenta.update(quando=time.monotonic() if adesso is None else adesso, lenta=durata_s > SOGLIA_LENTA_S and audio_s < AUDIO_CORTO_S)


def sotto_sforzo(lancia=None, adesso: float | None = None) -> bool:
    t = time.monotonic() if adesso is None else adesso
    if _lenta["lenta"] and t - _lenta["quando"] < VALIDITA_LENTA_S:
        return True
    return uso_gpu(lancia, t) > SOGLIA_GPU


def durata_wav(wav_bytes: bytes) -> float:
    try:
        with wave.open(io.BytesIO(wav_bytes)) as w:
            return w.getnframes() / float(w.getframerate() or 1)
    except Exception:
        return 0.0


def trascrivi_groq(wav_bytes: bytes, lingua: str = "it", privato: bool = False, file_env=None, opener=None,
                   nome: str = "dettatura.wav") -> str | None:
    """Testo da Groq Whisper, None se non disponibile/guasto (si torna al locale). Con privato=True non esce nulla.
    `nome` dice a Groq il formato dell'audio."""
    if privato or not wav_bytes:
        return None
    k = chiave.chiave_groq(file_env)
    if not k:
        return None
    try:
        r = chiave.post_multipart(chiave.GROQ_TRASCRIZIONE, {"model": MODELLO_WHISPER, "language": lingua or "it",
                                                              "response_format": "json", "temperature": "0"},
                                  (nome, wav_bytes), TIMEOUT_GROQ_S, k, opener)
        return str(r.get("text") or "").strip()
    except Exception as e:
        log.info("sforzo: Groq Whisper non riuscito (%s), uso il locale", type(e).__name__)
        return None
