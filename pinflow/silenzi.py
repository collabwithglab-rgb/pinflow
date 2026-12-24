"""taglia i silenzi lunghi dall'audio prima di Whisper (meno audio ➜ meno tempo).

Solo WAV PCM 16 bit mono (quello del microfono). Soglia di energia adattiva sul rumore di fondo (percentile basso dei blocchi
da 20 ms), margine attorno alla voce per non mangiare le sillabe; ogni silenzio più lungo di LUNGO_S scende a RESTA_S.
Mai eccezioni: se qualcosa non torna, l'audio resta quello di prima."""
import array
import io
import math
import sys
import wave

__all__ = ["LUNGO_S", "RESTA_S", "taglia"]

BLOCCO_S = 0.02
LUNGO_S = 0.6      # silenzi più lunghi di così vengono ridotti
RESTA_S = 0.25     # a questa durata
MARGINE_S = 0.15   # voce «allargata» prima e dopo: code di parola, consonanti deboli
MIN_RISPARMIO_S = 0.4   # sotto questo guadagno non si tocca niente
RUMORE_MIN = 60.0       # RMS minimo della soglia (16 bit): sotto è silenzio digitale
FATTORE_RUMORE = 3.0
FRAZIONE_PICCO = 0.06   # la soglia non scende sotto il 6% del livello di voce (percentile alto)


def _rms_blocchi(campioni: array.array, n: int) -> list[float]:
    return [math.sqrt(sum(x * x for x in campioni[i:i + n]) / max(1, len(campioni[i:i + n]))) for i in range(0, len(campioni), n)]


def _percentile(valori: list[float], q: float) -> float:
    s = sorted(valori)
    return s[min(len(s) - 1, int(q * len(s)))]


def _voce(rms: list[float]) -> list[bool]:
    """Blocchi con voce, già allargati col margine."""
    soglia = max(RUMORE_MIN, _percentile(rms, 0.10) * FATTORE_RUMORE, _percentile(rms, 0.95) * FRAZIONE_PICCO)
    base = [r > soglia for r in rms]
    m = max(1, round(MARGINE_S / BLOCCO_S))
    out = list(base)
    for i, v in enumerate(base):
        if v:
            for j in range(max(0, i - m), min(len(base), i + m + 1)):
                out[j] = True
    return out


def _intervalli_da_tenere(voce: list[bool]) -> list[tuple[int, int]]:
    """(da, a) in blocchi: ogni silenzio lungo viene accorciato, il resto resta."""
    lungo, resta = round(LUNGO_S / BLOCCO_S), round(RESTA_S / BLOCCO_S)
    out: list[tuple[int, int]] = []
    i, n = 0, len(voce)
    while i < n:
        j = i
        while j < n and voce[j] == voce[i]:
            j += 1
        if voce[i] or (j - i) <= lungo:
            out.append((i, j))
        else:  # silenzio lungo: tieni un pezzetto all'inizio e uno alla fine (la pausa naturale resta)
            meta = resta // 2
            if i > 0:
                out.append((i, i + meta))
            if j < n:
                out.append((j - (resta - meta if i > 0 else resta), j))
            elif i == 0:
                out.append((j - resta, j))
        i = j
    return out


def taglia(wav: bytes) -> bytes:
    """WAV senza i silenzi lunghi, o lo stesso WAV se non c'è niente da tagliare o non è un formato noto."""
    try:
        with wave.open(io.BytesIO(wav), "rb") as w:
            if w.getnchannels() != 1 or w.getsampwidth() != 2 or w.getcomptype() != "NONE":
                return wav
            frequenza, pcm = w.getframerate(), w.readframes(w.getnframes())
        campioni = array.array("h")
        campioni.frombytes(pcm[: len(pcm) - len(pcm) % 2])
        if sys.byteorder == "big":
            campioni.byteswap()
        n = max(1, int(frequenza * BLOCCO_S))
        if len(campioni) < n * round((LUNGO_S + MIN_RISPARMIO_S) / BLOCCO_S):
            return wav
        voce = _voce(_rms_blocchi(campioni, n))
        if not any(voce):
            return wav  # tutto silenzio: ci pensa il controllo «nessuna parola» a valle
        tenuti = _intervalli_da_tenere(voce)
        nuovo = array.array("h")
        for a, b in tenuti:
            nuovo.extend(campioni[a * n:b * n])
        if (len(campioni) - len(nuovo)) / frequenza < MIN_RISPARMIO_S:
            return wav
        if sys.byteorder == "big":
            nuovo.byteswap()
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(frequenza)
            w.writeframes(nuovo.tobytes())
        return buf.getvalue()
    except Exception:  # noqa: BLE001 - un taglio mancato non deve mai fermare la dettatura
        return wav
