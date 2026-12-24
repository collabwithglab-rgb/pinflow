"""ascolta l'audio di UN programma, non di tutto il PC: niente Spotify né giochi, e non importa su che uscita suona.

Windows 11 (process loopback): si chiede a Windows un client audio legato al processo e ai suoi figli. Va tutto in ctypes,
compreso il piccolo oggetto COM che Windows richiama quando il client è pronto. Solo audio in memoria, niente su disco.
"""
import ctypes
import ctypes.wintypes as wt
import struct
import threading
from collections.abc import Callable

from pinflow import chiamate_win as cw

__all__ = ["HZ", "apri", "gira"]

HZ, CANALI, BYTE_CORNICE = 48000, 2, 4
_H, _P = cw._H, cw._P
_LOOPBACK, _EVENTI, _CONVERTI, _SILENZIOSO = 0x00020000, 0x00040000, 0x80000000 | 0x08000000, 2
_TIPO_LOOPBACK, _INCLUDI_FIGLI, _VT_BLOB = 1, 0, 65
_PERCORSO = "VAD\\Process_Loopback"
_IID_UNKNOWN = "00000000-0000-0000-C000-000000000046"
_IID_AGILE = "94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90"
_IID_GESTORE = "41D949AB-9862-444A-80F6-C261334DA5EB"
_IID_CLIENT, _IID_CATTURA = "1CB9AD4C-DBFA-4c32-B178-C2F568A703B2", "C8ADBD64-E71E-48a0-A4DE-185C395CD317"
_E_NOINTERFACE = ctypes.c_long(0x80004002 - (1 << 32)).value
_ATTESA_S = 5.0


class _Parametri(ctypes.Structure):
    _fields_ = [("tipo", ctypes.c_int), ("pid", wt.DWORD), ("modo", ctypes.c_int)]


class _Blob(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                ("n", wt.ULONG), ("dati", ctypes.POINTER(_Parametri))]


class _Gestore:
    """Il minimo oggetto COM per sapere quando Windows ha finito: deve dichiararsi «agile», o la chiamata viene rifiutata."""

    def __init__(self) -> None:
        self.pronto = threading.Event()
        self._conosciuti = [bytes(cw._guid(g).b) for g in (_IID_UNKNOWN, _IID_AGILE, _IID_GESTORE)]
        qi = ctypes.WINFUNCTYPE(_H, _P, ctypes.POINTER(cw._Guid), ctypes.POINTER(_P))
        conta = ctypes.WINFUNCTYPE(ctypes.c_ulong, _P)
        fatto = ctypes.WINFUNCTYPE(_H, _P, _P)
        self._funzioni = (qi(self._qi), conta(lambda _: 1), conta(lambda _: 1), fatto(self._fatto))  # vivi quanto l'oggetto
        self._tabella = (_P * 4)(*[ctypes.cast(f, _P) for f in self._funzioni])
        self._oggetto = _P(ctypes.addressof(self._tabella))
        self.puntatore = _P(ctypes.addressof(self._oggetto))

    def _qi(self, _io, iid, uscita) -> int:
        if bytes(iid.contents.b) in self._conosciuti:
            uscita[0] = self.puntatore
            return 0
        uscita[0] = None
        return _E_NOINTERFACE

    def _fatto(self, _io, _op) -> int:
        self.pronto.set()
        return 0


def apri(pid: int) -> _P:
    """Il client audio del processo, già pronto a partire. OSError se Windows rifiuta o non risponde."""
    mm = ctypes.WinDLL("mmdevapi")
    mm.ActivateAudioInterfaceAsync.argtypes = [wt.LPCWSTR, _P, _P, _P, _P]
    mm.ActivateAudioInterfaceAsync.restype = _H
    ctypes.WinDLL("ole32").CoInitializeEx(None, 0)
    par = _Parametri(_TIPO_LOOPBACK, pid, _INCLUDI_FIGLI)
    blob = _Blob(vt=_VT_BLOB, n=ctypes.sizeof(par), dati=ctypes.pointer(par))
    gestore, op = _Gestore(), _P()
    iid = cw._guid(_IID_CLIENT)
    esito = mm.ActivateAudioInterfaceAsync(_PERCORSO, ctypes.byref(iid), ctypes.byref(blob), gestore.puntatore, ctypes.byref(op))
    if esito:
        raise OSError(f"ascolto del programma rifiutato: {esito & 0xFFFFFFFF:#x}")
    if not gestore.pronto.wait(_ATTESA_S):
        raise OSError("ascolto del programma: Windows non risponde")
    hr, client = _H(), _P()
    cw._metodo(op, 3, _H, _P, _P)(op, ctypes.byref(hr), ctypes.byref(client))
    cw._rilascia(op)
    if hr.value or not client:
        raise OSError(f"ascolto del programma non attivato: {hr.value & 0xFFFFFFFF:#x}")
    return client


def gira(client: _P, su_audio: Callable[[bytes], None], ferma: threading.Event, trascorsi: Callable[[], float],
         buco: Callable[[float, int, int], int]) -> None:
    """Consegna PCM 48 kHz stereo 16 bit finché `ferma` non scatta; riempie di silenzio i tratti in cui il programma tace."""
    k = ctypes.WinDLL("kernel32")
    k.CreateEventW.restype = wt.HANDLE
    k.CreateEventW.argtypes = [_P, wt.BOOL, wt.BOOL, wt.LPCWSTR]
    k.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
    k.CloseHandle.argtypes = [wt.HANDLE]
    formato = struct.pack("<HHIIHHH", 1, CANALI, HZ, HZ * BYTE_CORNICE, BYTE_CORNICE, 16, 0)
    m = cw._metodo
    esito = m(client, 3, _H, ctypes.c_int, wt.DWORD, ctypes.c_longlong, ctypes.c_longlong, ctypes.c_char_p, _P)(
        client, 0, _LOOPBACK | _EVENTI | _CONVERTI, 2_000_000, 0, formato, None)
    if esito:
        raise OSError(f"ascolto del programma, formato rifiutato: {esito & 0xFFFFFFFF:#x}")
    evento = k.CreateEventW(None, False, False, None)
    cattura = _P()
    try:
        m(client, 13, _H, wt.HANDLE)(client, evento)
        if m(client, 14, _H, _P, _P)(client, ctypes.byref(cw._guid(_IID_CATTURA)), ctypes.byref(cattura)):
            raise OSError("ascolto del programma: niente servizio di cattura")
        m(client, 10, _H)(client)
        scritti = 0
        while not ferma.is_set():
            k.WaitForSingleObject(evento, 100)
            pacchetto = ctypes.c_uint32()
            m(cattura, 5, _H, _P)(cattura, ctypes.byref(pacchetto))
            manca = buco(trascorsi(), scritti, HZ)
            if manca and not pacchetto.value:
                su_audio(bytes(manca * BYTE_CORNICE))
                scritti += manca
            while pacchetto.value:
                dati, cornici, stato = _P(), ctypes.c_uint32(), wt.DWORD()
                m(cattura, 3, _H, _P, _P, _P, _P, _P)(cattura, ctypes.byref(dati), ctypes.byref(cornici), ctypes.byref(stato), None, None)
                n = cornici.value * BYTE_CORNICE
                su_audio(bytes(n) if stato.value & _SILENZIOSO else ctypes.string_at(dati.value, n))
                scritti += cornici.value
                m(cattura, 4, _H, ctypes.c_uint32)(cattura, cornici.value)
                m(cattura, 5, _H, _P)(cattura, ctypes.byref(pacchetto))
        m(client, 11, _H)(client)
    finally:
        cw._rilascia(cattura, client)
        k.CloseHandle(evento)
