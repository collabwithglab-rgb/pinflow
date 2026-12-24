"""il testo va nella finestra dove hai premuto Ctrl+Alt, anche se intanto hai cambiato finestra.

L'HWND si memorizza alla pressione (sessione/lavoro «hwnd»). Al rilascio, se il primo piano è un altro, si prova a
riportare il fuoco lì (AttachThreadInput: Windows lo concede solo al thread che ha il primo piano). Se non riesce,
la finestra non esiste più o una delle due è da amministratore, resta il vecchio comportamento: testo negli appunti.
"""
import ctypes
import ctypes.wintypes as wt
import sys
import time
from collections.abc import Callable

__all__ = ["riporta_fuoco", "riporta_su_windows"]

SW_RESTORE = 9


def riporta_fuoco(
    hwnd: int,
    lib,
    elevata: Callable[[int], bool],
    orologio: Callable[[], float] = time.monotonic,
    dormi: Callable[[float], None] = time.sleep,
    attesa_s: float = 0.4,
) -> bool:
    """Vero se alla fine il primo piano è `hwnd`. Mai su finestre da amministratore (né di partenza né di arrivo)."""
    try:
        if not hwnd or not lib.IsWindow(hwnd):
            return False
        ora = int(lib.GetForegroundWindow() or 0)
        if ora == hwnd:
            return True
        if elevata(hwnd) or (ora and elevata(ora)):
            return False
        if lib.IsIconic(hwnd):
            lib.ShowWindow(hwnd, SW_RESTORE)
        miei = int(lib.GetCurrentThreadId())
        altro = int(lib.GetWindowThreadProcessId(ora, None)) if ora else 0
        agganciato = bool(altro) and altro != miei and bool(lib.AttachThreadInput(miei, altro, True))
        try:
            lib.SetForegroundWindow(hwnd)
        finally:
            if agganciato:
                lib.AttachThreadInput(miei, altro, False)
        t0 = orologio()
        while orologio() - t0 < attesa_s:  # il cambio di finestra non è istantaneo
            if int(lib.GetForegroundWindow() or 0) == hwnd:
                return True
            dormi(0.02)
        return int(lib.GetForegroundWindow() or 0) == hwnd
    except Exception:  # noqa: BLE001 - mai rompere la dettatura: si ripiega sugli appunti
        return False


class _Win:
    """Le sole chiamate Windows che servono, con i tipi giusti (HWND a 64 bit)."""

    def __init__(self) -> None:
        u, k = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
        for nome, args, ret in (
            ("IsWindow", [wt.HWND], wt.BOOL), ("IsIconic", [wt.HWND], wt.BOOL), ("GetForegroundWindow", [], wt.HWND),
            ("ShowWindow", [wt.HWND, ctypes.c_int], wt.BOOL), ("SetForegroundWindow", [wt.HWND], wt.BOOL),
            ("AttachThreadInput", [wt.DWORD, wt.DWORD, wt.BOOL], wt.BOOL),
            ("GetWindowThreadProcessId", [wt.HWND, ctypes.c_void_p], wt.DWORD),
        ):
            f = getattr(u, nome)
            f.argtypes, f.restype = args, ret
            setattr(self, nome, f)
        k.GetCurrentThreadId.argtypes, k.GetCurrentThreadId.restype = [], wt.DWORD
        self.GetCurrentThreadId = k.GetCurrentThreadId


_win: _Win | None = None


def riporta_su_windows(hwnd: int, elevata: Callable[[int], bool]) -> bool:
    """riporta_fuoco con le vere chiamate Windows (False altrove)."""
    global _win
    if sys.platform != "win32":
        return False
    if _win is None:
        _win = _Win()
    return riporta_fuoco(hwnd, _win, elevata)
