"""istanza unica, suoni morbidi generati al volo e ricerca con Everything."""
import ctypes
import ctypes.wintypes as wt
import logging
import math
import struct
import subprocess
import sys
import wave
from pathlib import Path

from pinflow.impostazioni import CARTELLA_DATI

__all__ = ["EVERYTHING", "NOME_MUTEX", "SUONI", "acquisisci_mutex", "avvisa", "cerca", "suona"]

log = logging.getLogger("pinflow")
NOME_MUTEX = "Local\\PinFlow"
ERROR_ALREADY_EXISTS = 183
EVERYTHING = Path(r"C:\Program Files\Everything\Everything.exe")
# nome: frequenze in Hz. Toni brevi e bassi: dentro un microfono acceso il VAD li ignora
SUONI = {"inizio": (660, 880), "fine": (880, 660), "errore": (392, 330)}

_kernel32 = None
if sys.platform == "win32":
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
    _kernel32.CreateMutexW.restype = wt.HANDLE
    _kernel32.CloseHandle.argtypes = [wt.HANDLE]
    _kernel32.CloseHandle.restype = wt.BOOL


def acquisisci_mutex(nome: str = NOME_MUTEX, kernel32=None) -> tuple[bool, int]:
    """Crea il mutex per istanza unica su Windows. Restituisce (acquisito, handle)."""
    lib = kernel32 if kernel32 is not None else _kernel32
    if lib is None:
        return True, 0
    ctypes.set_last_error(0)
    h = lib.CreateMutexW(None, False, nome)
    if not h:
        return False, 0
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        lib.CloseHandle(h)
        return False, 0
    return True, int(h)


def avvisa(testo: str) -> None:
    """Una finestra di Windows: serve quando l'app non può partire e la barra non c'è ancora."""
    ctypes.windll.user32.MessageBoxW(None, testo, "PinFlow", 0x30)


def _wav_tono(frequenze: tuple[int, ...], durata_s: float = 0.07, volume: float = 0.10, frequenza_c: int = 22050) -> bytes:
    campioni: list[int] = []
    for f in frequenze:
        n = int(durata_s * frequenza_c)
        for i in range(n):
            inviluppo = math.sin(math.pi * i / n)  # entra ed esce senza clic
            campioni.append(int(32767 * volume * inviluppo * math.sin(2 * math.pi * f * i / frequenza_c)))
    return struct.pack(f"<{len(campioni)}h", *campioni)


def _file_suono(nome: str, cartella: Path) -> Path:
    f = cartella / f"suono_{nome}.wav"
    if not f.exists():
        cartella.mkdir(parents=True, exist_ok=True)
        with wave.open(str(f), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(_wav_tono(SUONI[nome]))
    return f


def suona(nome: str, cartella: Path = CARTELLA_DATI) -> None:
    """Suono asincrono: non blocca mai la dettatura, e se fallisce non succede niente."""
    try:
        import winsound

        winsound.PlaySound(str(_file_suono(nome, cartella)),
                           winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except Exception:
        log.debug("suono non riprodotto", exc_info=True)


def cerca(testo: str, popen=subprocess.Popen, eseguibile: Path = EVERYTHING) -> bool:
    """Apre la finestra di ricerca di Everything. Non lancia mai i file trovati e non passa dalla shell."""
    pulito = testo.strip().strip(".,;:!?«»\"'").strip()
    if not pulito:
        return False
    if not eseguibile.exists():
        log.warning("ricerca: Everything non trovato")
        return False
    try:
        popen([str(eseguibile), "-search", pulito], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True
    except OSError:
        log.warning("ricerca: Everything non partito", exc_info=True)
        return False
