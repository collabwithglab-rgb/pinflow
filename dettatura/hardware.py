"""Che PC è questo: scheda video, memoria, processore, spazio. Solo letture; niente esce dal PC."""
import ctypes
import os
import platform
import shutil
import subprocess
from pathlib import Path

__all__ = ["guarda"]

_NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _scheda() -> dict | None:
    """La scheda NVIDIA con più memoria, o None. Le schede AMD e Intel non bastano: il motore usa CUDA."""
    try:
        righe = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=8, creationflags=_NOWIN).stdout.splitlines()
        schede = [(n.strip(), int(t), int(f)) for n, t, f in (r.rsplit(",", 2) for r in righe if r.count(",") >= 2)]
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if not schede:
        return None
    nome, totale, libera = max(schede, key=lambda s: s[1])
    return {"nome": nome, "mb": totale, "libera_mb": libera}


def _ram() -> tuple[int, int]:
    """(totale, libera) in MB; (0, 0) se non si riesce a leggere."""
    if hasattr(ctypes, "windll"):
        class Stato(ctypes.Structure):
            _fields_ = [("lungo", ctypes.c_ulong), ("carico", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in
                        ("totale", "libera", "pag_tot", "pag_lib", "virt_tot", "virt_lib", "estesa")]
        s = Stato()
        s.lungo = ctypes.sizeof(Stato)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):
            return s.totale >> 20, s.libera >> 20
        return 0, 0
    try:
        pagina = os.sysconf("SC_PAGE_SIZE")
        return os.sysconf("SC_PHYS_PAGES") * pagina >> 20, os.sysconf("SC_AVPHYS_PAGES") * pagina >> 20
    except (AttributeError, OSError, ValueError):
        return 0, 0


def guarda(cartella: Path | None = None) -> dict:
    totale, libera = _ram()
    posto = Path(cartella or Path.home())
    while not posto.exists() and posto != posto.parent:
        posto = posto.parent
    return {"sistema": f"{platform.system()} {platform.release()}", "processore": platform.processor(), "fili": os.cpu_count() or 1,
            "ram_mb": totale, "ram_libera_mb": libera, "scheda": _scheda(), "disco_mb": shutil.disk_usage(posto).free >> 20}
