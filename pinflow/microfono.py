"""acquisizione microfono PCM 16kHz mono 16-bit via winmm (CALLBACK_NULL)."""
import ctypes
import ctypes.wintypes as wt
import io
import math
import struct
import sys
import time
import wave
from collections.abc import Callable

__all__ = [
    "AVVISO_SECONDI", "CAMPIONI_SEC", "CANALI", "CODA_RILASCIO_S", "MAX_SECONDI", "MIN_SECONDI",
    "SOGLIA_MUTO_RMS", "SOGLIA_MUTO_S", "SOGLIA_SILENZIO_BLOCCATO_S", "WAVEFORMATEX", "WAVEHDR",
    "WAVEINCAPSW", "calcola_rms", "costruisci_wav", "elenco_microfoni", "registra_sessione",
]

CAMPIONI_SEC = 16000
CANALI = 1
BIT_CAMPIONE = 16
BYTE_SEC = CAMPIONI_SEC * CANALI * (BIT_CAMPIONE // 8)  # 32000 byte/s
BYTES_BLOCCO = 1600  # 50 ms a 16kHz mono 16-bit
NUM_BUFFER = 8

WAVE_MAPPER = wt.UINT(0xFFFFFFFF).value
WAVE_FORMAT_PCM = 1
CALLBACK_NULL = 0x00000000
WHDR_DONE = 0x00000001
MMSYSERR_NOERROR = 0

MIN_SECONDI = 0.3
CODA_RILASCIO_S = 0.15
SOGLIA_MUTO_S = 1.5
SOGLIA_SILENZIO_BLOCCATO_S = 60.0
AVVISO_SECONDI = 210.0
MAX_SECONDI = 240.0
SOGLIA_MUTO_RMS = 0.004

ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32
HWAVEIN = wt.HANDLE


class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [
        ("wFormatTag", wt.WORD),
        ("nChannels", wt.WORD),
        ("nSamplesPerSec", wt.DWORD),
        ("nAvgBytesPerSec", wt.DWORD),
        ("nBlockAlign", wt.WORD),
        ("wBitsPerSample", wt.WORD),
        ("cbSize", wt.WORD),
    ]


class WAVEHDR(ctypes.Structure):
    pass


WAVEHDR._fields_ = [
    ("lpData", ctypes.c_void_p),
    ("dwBufferLength", wt.DWORD),
    ("dwBytesRecorded", wt.DWORD),
    ("dwUser", ULONG_PTR),
    ("dwFlags", wt.DWORD),
    ("dwLoops", wt.DWORD),
    ("lpNext", ctypes.POINTER(WAVEHDR)),
    ("reserved", ULONG_PTR),
]


class WAVEINCAPSW(ctypes.Structure):
    _fields_ = [
        ("wMid", wt.WORD),
        ("wPid", wt.WORD),
        ("vDriverVersion", wt.UINT),
        ("szPname", wt.WCHAR * 32),
        ("dwFormats", wt.DWORD),
        ("wChannels", wt.WORD),
        ("wReserved1", wt.WORD),
    ]


_winmm = None
if sys.platform == "win32":
    _winmm = ctypes.WinDLL("winmm", use_last_error=True)
    _winmm.waveInGetNumDevs.argtypes = []
    _winmm.waveInGetNumDevs.restype = wt.UINT
    _winmm.waveInGetDevCapsW.argtypes = [ULONG_PTR, ctypes.POINTER(WAVEINCAPSW), wt.UINT]
    _winmm.waveInGetDevCapsW.restype = wt.UINT
    _winmm.waveInOpen.argtypes = [
        ctypes.POINTER(HWAVEIN),
        wt.UINT,
        ctypes.POINTER(WAVEFORMATEX),
        ULONG_PTR,
        ULONG_PTR,
        wt.DWORD,
    ]
    _winmm.waveInOpen.restype = wt.UINT
    _winmm.waveInPrepareHeader.argtypes = [HWAVEIN, ctypes.POINTER(WAVEHDR), wt.UINT]
    _winmm.waveInPrepareHeader.restype = wt.UINT
    _winmm.waveInUnprepareHeader.argtypes = [HWAVEIN, ctypes.POINTER(WAVEHDR), wt.UINT]
    _winmm.waveInUnprepareHeader.restype = wt.UINT
    _winmm.waveInAddBuffer.argtypes = [HWAVEIN, ctypes.POINTER(WAVEHDR), wt.UINT]
    _winmm.waveInAddBuffer.restype = wt.UINT
    _winmm.waveInStart.argtypes = [HWAVEIN]
    _winmm.waveInStart.restype = wt.UINT
    _winmm.waveInReset.argtypes = [HWAVEIN]
    _winmm.waveInReset.restype = wt.UINT
    _winmm.waveInClose.argtypes = [HWAVEIN]
    _winmm.waveInClose.restype = wt.UINT


def calcola_rms(pcm: bytes) -> float:
    """Restituisce il livello RMS normalizzato [0.0, 1.0] di un blocco PCM 16-bit signed."""
    n = len(pcm) // 2
    if n <= 0:
        return 0.0
    campioni = struct.unpack(f"<{n}h", pcm[: n * 2])
    somma_q = sum(s * s for s in campioni)
    rms = math.sqrt(somma_q / n) / 32768.0
    return min(1.0, max(0.0, rms))


def costruisci_wav(pcm: bytes) -> bytes:
    """Incapsula i byte PCM 16kHz mono 16-bit in un file WAV RIFF in memoria."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(CANALI)
        w.setsampwidth(BIT_CAMPIONE // 8)
        w.setframerate(CAMPIONI_SEC)
        w.writeframes(pcm)
    return buf.getvalue()


def elenco_microfoni(winmm=None) -> list[dict]:
    """Elenca i dispositivi di input audio tramite waveInGetDevCapsW."""
    lib = winmm if winmm is not None else _winmm
    out: list[dict] = [{"id": -1, "nome": "Predefinito di Windows"}]
    if lib is None:
        return out
    try:
        n = int(lib.waveInGetNumDevs())
    except Exception:
        return out
    for idx in range(n):
        caps = WAVEINCAPSW()
        if lib.waveInGetDevCapsW(idx, ctypes.byref(caps), ctypes.sizeof(WAVEINCAPSW)) == MMSYSERR_NOERROR:
            nome = (caps.szPname or "").strip() or f"Microfono {idx + 1}"
            out.append({"id": idx, "nome": nome})
    return out


def registra_sessione(
    controlla_stato: Callable[[], str],
    su_evento: Callable[[str, float], None] | None = None,
    device_id: int = -1,
    winmm=None,
    orologio: Callable[[], float] = time.monotonic,
    dormi: Callable[[float], None] = time.sleep,
) -> dict:
    """Registra audio PCM 16kHz mono 16-bit con CALLBACK_NULL controllando WHDR_DONE.

    controlla_stato() restituisce: 'ascolto' | 'bloccato' | 'ferma' | 'annulla'.
    Restituisce: {'esito': 'ok'|'scartato'|'annullato'|'muto'|'errore', 'wav': bytes, 'secondi': float}.
    """
    lib = winmm if winmm is not None else _winmm
    if lib is None:
        return {"esito": "errore", "wav": b"", "secondi": 0.0}

    wfx = WAVEFORMATEX(
        wFormatTag=WAVE_FORMAT_PCM,
        nChannels=CANALI,
        nSamplesPerSec=CAMPIONI_SEC,
        nAvgBytesPerSec=BYTE_SEC,
        nBlockAlign=CANALI * (BIT_CAMPIONE // 8),
        wBitsPerSample=BIT_CAMPIONE,
        cbSize=0,
    )
    hwave = HWAVEIN()
    dev = WAVE_MAPPER if device_id < 0 else int(device_id)
    if lib.waveInOpen(ctypes.byref(hwave), dev, ctypes.byref(wfx), 0, 0, CALLBACK_NULL) != MMSYSERR_NOERROR:
        return {"esito": "errore", "wav": b"", "secondi": 0.0}

    # I buffer e gli header restano vivi in queste liste fino a waveInUnprepareHeader e waveInClose nel finally
    buffers = [ctypes.create_string_buffer(BYTES_BLOCCO) for _ in range(NUM_BUFFER)]
    headers = [WAVEHDR() for _ in range(NUM_BUFFER)]
    preparati: list[int] = []
    frammenti: list[bytes] = []
    prossimo = 0
    byte_totali = 0
    t_inizio = orologio()
    t_ultimo_suono = t_inizio
    t_rilascio: float | None = None
    avvisato_210 = False
    segnalato_muto = False
    ha_parlato = False
    esito = "ok"

    try:
        for i in range(NUM_BUFFER):
            hdr = headers[i]
            hdr.lpData = ctypes.addressof(buffers[i])
            hdr.dwBufferLength = BYTES_BLOCCO
            hdr.dwBytesRecorded = 0
            hdr.dwFlags = 0
            if lib.waveInPrepareHeader(hwave, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR)) == MMSYSERR_NOERROR:
                preparati.append(i)
                lib.waveInAddBuffer(hwave, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))

        if lib.waveInStart(hwave) != MMSYSERR_NOERROR:
            return {"esito": "errore", "wav": b"", "secondi": 0.0}

        while True:
            ora = orologio()
            stato = controlla_stato()
            if stato == "annulla":
                esito = "annullato"
                break
            if stato == "ferma" and t_rilascio is None:
                t_rilascio = ora

            # I buffer tornano nell'ordine in cui sono stati accodati: leggerli per indice scambierebbe i pezzi
            for _ in range(len(preparati)):
                if not preparati:
                    break
                i = preparati[prossimo % len(preparati)]
                hdr = headers[i]
                if not hdr.dwFlags & WHDR_DONE:
                    break
                prossimo += 1
                n_bytes = int(hdr.dwBytesRecorded)
                if n_bytes > 0:
                    blocco = buffers[i].raw[:n_bytes]
                    frammenti.append(blocco)
                    if su_evento is not None:
                        su_evento("pcm", blocco)  # bytes: per la trascrizione a pezzi (pezzi.py)
                    byte_totali += n_bytes
                    rms = calcola_rms(blocco)
                    if rms >= SOGLIA_MUTO_RMS:
                        t_ultimo_suono = ora
                        if segnalato_muto and not ha_parlato and su_evento is not None:
                            su_evento("suono", rms)
                        ha_parlato = True
                    if su_evento is not None:
                        su_evento("rms", rms)
                hdr.dwBytesRecorded = 0
                hdr.dwFlags &= ~WHDR_DONE
                if t_rilascio is None:
                    lib.waveInAddBuffer(hwave, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))

            durata = byte_totali / float(BYTE_SEC)
            if su_evento is not None:
                su_evento("durata", durata)
            silenzio = ora - t_ultimo_suono

            if not ha_parlato and not segnalato_muto and silenzio >= SOGLIA_MUTO_S:
                segnalato_muto = True
                if su_evento is not None:
                    su_evento("muto", silenzio)

            if stato == "bloccato" and silenzio >= SOGLIA_SILENZIO_BLOCCATO_S:
                break

            if durata >= AVVISO_SECONDI and not avvisato_210:
                avvisato_210 = True
                if su_evento is not None:
                    su_evento("limite", durata)

            if durata >= MAX_SECONDI:
                break

            if t_rilascio is not None and (ora - t_rilascio) >= CODA_RILASCIO_S:
                break

            dormi(0.015)
    finally:
        lib.waveInReset(hwave)
        for i in preparati:
            lib.waveInUnprepareHeader(hwave, ctypes.byref(headers[i]), ctypes.sizeof(WAVEHDR))
        lib.waveInClose(hwave)

    if esito == "annullato":
        return {"esito": "annullato", "wav": b"", "secondi": 0.0}

    pcm_totale = b"".join(frammenti)
    secondi_reali = len(pcm_totale) / float(BYTE_SEC)
    if secondi_reali < MIN_SECONDI:
        return {"esito": "scartato", "wav": b"", "secondi": round(secondi_reali, 3)}
    if not ha_parlato:
        return {"esito": "muto", "wav": b"", "secondi": round(secondi_reali, 3)}
    return {"esito": "ok", "wav": costruisci_wav(pcm_totale), "secondi": round(secondi_reali, 3)}
