"""quali programmi stanno usando il microfono, chiedendolo a Windows (Core Audio, solo ctypes).

Misure microfono aperto visto in 0,11 s, 0,55 ms di processore a controllo. Va chiamato dal thread dell'osservatore,
che inizializza COM una volta con `avvia_com`. Nessun audio passa di qui: solo nomi di programmi e titoli di finestre.
"""
import ctypes
import ctypes.wintypes as wt
import uuid

__all__ = ["avvia_com", "percorso_pid", "pid_audio", "programmi_attivi", "titoli_di"]

_H, _P = ctypes.c_long, ctypes.c_void_p
_RENDER, _CAPTURE, _ATTIVI, _CTX_TUTTI, _QUERY_LIMITATA = 0, 1, 1, 23, 0x1000
_SESSIONE_ATTIVA = 1


class _Guid(ctypes.Structure):
    _fields_ = [("b", ctypes.c_ubyte * 16)]


def _guid(testo: str) -> _Guid:
    g = _Guid()
    ctypes.memmove(ctypes.byref(g), uuid.UUID(testo).bytes_le, 16)
    return g


_CLSID_ENUM = _guid("BCDE0395-E52F-467C-8E3D-C4579291692E")
_IID_ENUM = _guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
_IID_GESTORE = _guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F")
_IID_CONTROLLO2 = _guid("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D")


def _metodo(oggetto, indice: int, risultato, *firma):
    tabella = ctypes.cast(oggetto, ctypes.POINTER(ctypes.POINTER(_P))).contents
    return ctypes.WINFUNCTYPE(risultato, _P, *firma)(tabella[indice])


def _rilascia(*oggetti) -> None:
    for o in oggetti:
        if o:
            _metodo(o, 2, ctypes.c_ulong)(o)


def avvia_com() -> _P:
    """Una sola volta per thread. Restituisce l'enumeratore dei dispositivi da riusare a ogni controllo."""
    ole = ctypes.WinDLL("ole32")
    ole.CoInitializeEx(None, 0)
    enum = _P()
    esito = ole.CoCreateInstance(ctypes.byref(_CLSID_ENUM), None, _CTX_TUTTI, ctypes.byref(_IID_ENUM), ctypes.byref(enum))
    if esito != 0:
        raise OSError(f"Core Audio non disponibile: {esito}")
    return enum


def percorso_pid(pid: int) -> str:
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = wt.HANDLE
    k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    k.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
    k.CloseHandle.argtypes = [wt.HANDLE]
    h = k.OpenProcess(_QUERY_LIMITATA, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wt.DWORD(1024)
        return buf.value if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ""
    finally:
        k.CloseHandle(h)


def _sessioni_dispositivo(disp, attivi: set[int]) -> None:
    gestore, elenco = _P(), _P()
    try:
        if _metodo(disp, 3, _H, _P, wt.DWORD, _P, _P)(disp, ctypes.byref(_IID_GESTORE), _CTX_TUTTI, None, ctypes.byref(gestore)):
            return
        if _metodo(gestore, 5, _H, _P)(gestore, ctypes.byref(elenco)):
            return
        n = ctypes.c_int()
        _metodo(elenco, 3, _H, _P)(elenco, ctypes.byref(n))
        for i in range(n.value):
            ctrl, ctrl2 = _P(), _P()
            try:
                _metodo(elenco, 4, _H, ctypes.c_int, _P)(elenco, i, ctypes.byref(ctrl))
                stato = ctypes.c_int()
                _metodo(ctrl, 3, _H, _P)(ctrl, ctypes.byref(stato))
                if stato.value != _SESSIONE_ATTIVA:
                    continue
                _metodo(ctrl, 0, _H, _P, _P)(ctrl, ctypes.byref(_IID_CONTROLLO2), ctypes.byref(ctrl2))
                pid = wt.DWORD()
                _metodo(ctrl2, 14, _H, _P)(ctrl2, ctypes.byref(pid))
                if pid.value:
                    attivi.add(pid.value)
            finally:
                _rilascia(ctrl2, ctrl)
    finally:
        _rilascia(elenco, gestore)


def _pid_attivi(enum, verso: int) -> set[int]:
    """I processi con una sessione attiva, su tutti i dispositivi di un verso."""
    lista = _P()
    attivi: set[int] = set()
    if _metodo(enum, 3, _H, ctypes.c_int, wt.DWORD, _P)(enum, verso, _ATTIVI, ctypes.byref(lista)):
        return attivi
    try:
        n = wt.UINT()
        _metodo(lista, 3, _H, _P)(lista, ctypes.byref(n))
        for i in range(n.value):
            disp = _P()
            if _metodo(lista, 4, _H, wt.UINT, _P)(lista, i, ctypes.byref(disp)) == 0:
                try:
                    _sessioni_dispositivo(disp, attivi)
                finally:
                    _rilascia(disp)
    finally:
        _rilascia(lista)
    return attivi


def programmi_attivi(enum) -> list[str]:
    """Percorsi dei programmi con una sessione attiva su un microfono qualsiasi: Discord può non usare quello predefinito."""
    return [p for p in (percorso_pid(pid) for pid in _pid_attivi(enum, _CAPTURE)) if p]


def pid_audio(enum, percorso: str) -> int:
    """Il processo di quel programma che sta suonando; se non suona ancora, quello che ha il microfono. 0 se nessuno."""
    voluto = percorso.lower()
    for verso in (_RENDER, _CAPTURE):
        for pid in _pid_attivi(enum, verso):
            if percorso_pid(pid).lower() == voluto:
                return pid
    return 0


def titoli_di(nome_exe: str) -> list[str]:
    """Titoli delle finestre visibili di un programma: nel browser il titolo dice se è una chiamata. Non finiscono nei log."""
    u = ctypes.WinDLL("user32")
    u.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    u.IsWindowVisible.argtypes = [wt.HWND]
    voluto, out, gia = nome_exe.lower(), [], {}

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def visita(hwnd, _):
        if u.IsWindowVisible(hwnd):
            pid = wt.DWORD()
            u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value not in gia:
                gia[pid.value] = percorso_pid(pid.value).rsplit("\\", 1)[-1].lower()
            if gia[pid.value] == voluto:
                buf = ctypes.create_unicode_buffer(300)
                if u.GetWindowTextW(hwnd, buf, 300):
                    out.append(buf.value)
        return True

    u.EnumWindows(visita, 0)
    return out
