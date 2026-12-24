"""P e frecce del cervello (e R di W10), bloccate prima che arrivino all'app aperta.

Il tasto Ctrl+Alt resta col sondaggio di `tasto.py`: il sondaggio però non può fermare un tasto, quindi qui c'è un
gancio WH_KEYBOARD_LL acceso SOLO mentre registri o la scheda dell'agente è aperta. A riposo: nessun thread, nessun
gancio, zero costo. Dentro il gancio solo controlli da microsecondi; gli eventi partono in un thread a parte (se il
gancio tarda, Windows rallenta la tastiera di tutto il PC). I tasti inviati da programmi (Ctrl+V di scrivi.py, VK_E8)
passano sempre.
riscontro 4): a scheda aperta Shift+P, Shift+frecce ed Esc valgono solo col mouse sopra la barra o nei primi
`SCHEDA_VIVA_S` secondi dalla comparsa (o dall'ultima interazione); altrimenti arrivano all'app dove stai scrivendo.
nella dettatura a mani libere (tocco di Ctrl+Alt) Invio la ferma come il secondo tocco, anche ad agente spento: per
questo il gancio si accende anche lì (`mani_libere`); nella tenuta (Ctrl+Alt giù) resta come prima.
"""
import ctypes
import ctypes.wintypes as wt
import logging
import os
import sys
import threading
import time
from collections.abc import Callable

__all__ = ["AGENTE", "CERVELLI", "CERVELLO", "CHIUDI", "GancioAgente", "INVIA", "MODIFICATORI", "RISCRIVI", "RISPONDI",
           "SCHEDA_VIVA_S", "VK_ESCAPE", "VK_LEFT", "VK_P", "VK_R", "VK_RETURN", "VK_RIGHT", "decidi", "prossimo"]

log = logging.getLogger("pinflow")

AGENTE, CERVELLO, CHIUDI = "AGENTE", "CERVELLO", "CHIUDI"
INVIA, RISPONDI = "INVIA", "RISPONDI"  # Invio manda la domanda; Shift+P a scheda aperta riparla all'agente
RISCRIVI = "RISCRIVI"  # R durante la dettatura = riscrivi il testo selezionato come dici
CERVELLI = ("g", "p", "c")  # 📚 Generale, 💻 Privato, 🤖 Claude: l'ordine delle frecce
VK_P, VK_R, VK_LEFT, VK_RIGHT, VK_ESCAPE, VK_RETURN = 0x50, 0x52, 0x25, 0x27, 0x1B, 0x0D
MODIFICATORI = {"shift": (0xA0, 0xA1), "ctrl": (0xA2, 0xA3), "alt": (0xA4, 0xA5)}
WH_KEYBOARD_LL, HC_ACTION, WM_QUIT = 13, 0, 0x0012
WM_KEYDOWN, WM_SYSKEYDOWN = 0x0100, 0x0104
LLKHF_INJECTED = 0x10
SCHEDA_VIVA_S = 10.0  # scelta dell'utente
TASTI_SCHEDA = frozenset({VK_P, VK_LEFT, VK_RIGHT, VK_ESCAPE})  # quelli che in modo «scheda» chiedono se è viva
CLASSE_BARRA, GA_ROOT = "PinFlowBarra", 2  # la finestra della barra (barra.py)


def prossimo(attuale: str, attivi, verso: int) -> str:
    """Il cervello dopo (verso 1) o prima (verso -1), saltando gli spenti. Nessuno acceso = tutti."""
    validi = [c for c in CERVELLI if c in (attivi or ())] or list(CERVELLI)
    if attuale not in validi:
        return validi[0]
    return validi[(validi.index(attuale) + verso) % len(validi)]


def decidi(vk: int, giu: bool, modo: str, mod_premuto: bool, funzioni=("agente",),
           scheda_viva: bool = True, mani_libere: bool = False) -> tuple[str | None, int, bool]:
    """(evento, verso, blocca) per un tasto. modo: 'registra', 'agente' (dopo la P), 'riscrivi' (dopo la R) o 'scheda'.

    `funzioni`: quelle accese tra «agente» e «riscrivi»; il tasto di una funzione spenta arriva all'app. `scheda_viva` (G1):
    False = in modo «scheda» nessun tasto si ferma (mouse altrove e scheda vecchia). `mani_libere` (): in modo
    «registra» Invio ferma la dettatura (INVIA) e non arriva all'app. Pura, provata senza Windows."""
    if modo == "scheda" and not scheda_viva:
        return None, 0, False
    a, r = "agente" in funzioni, "riscrivi" in funzioni
    if vk == VK_P and (modo == "agente" or (modo == "registra" and a)):
        return (AGENTE if giu else None), 0, True
    if vk == VK_R and modo == "registra" and r:
        return (RISCRIVI if giu else None), 0, True
    if (modo == "agente" and vk == VK_R and r) or (modo == "riscrivi" and (vk == VK_R or (vk == VK_P and a))):
        return None, 0, True  # P e R si escludono, vince la prima; la seconda non arriva all'app
    if vk == VK_RETURN and (modo in ("agente", "riscrivi") or (modo == "registra" and mani_libere)):
        return (INVIA if giu else None), 0, True
    if modo == "scheda" and vk == VK_P and mod_premuto:
        return (RISPONDI if giu else None), 0, True
    if vk in (VK_LEFT, VK_RIGHT) and mod_premuto and (modo in ("agente", "scheda") or (modo == "registra" and a)):
        return (CERVELLO if giu else None), (1 if vk == VK_RIGHT else -1), True
    if modo == "scheda" and vk == VK_ESCAPE:
        return (CHIUDI if giu else None), 0, True
    return None, 0, False


ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32
LRESULT = ctypes.c_ssize_t


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)
_u = _k = None
if sys.platform == "win32":
    _u, _k = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    _u.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
    _u.SetWindowsHookExW.restype = ctypes.c_void_p
    _u.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wt.WPARAM, wt.LPARAM]
    _u.CallNextHookEx.restype = LRESULT
    _u.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
    _u.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
    _u.GetMessageW.restype = wt.BOOL
    _u.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
    _u.GetAsyncKeyState.argtypes = [ctypes.c_int]
    _u.GetAsyncKeyState.restype = wt.SHORT
    _k.GetModuleHandleW.argtypes = [wt.LPCWSTR]
    _k.GetModuleHandleW.restype = wt.HMODULE
    _u.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
    _u.WindowFromPoint.argtypes = [wt.POINT]
    _u.WindowFromPoint.restype = wt.HWND
    _u.GetAncestor.argtypes = [wt.HWND, wt.UINT]
    _u.GetAncestor.restype = wt.HWND
    _u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    _u.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
_PID = os.getpid()


def _premuto_win32(vks: tuple[int, ...]) -> bool:
    return _u is not None and any(_u.GetAsyncKeyState(v) & 0x8000 for v in vks)


def _sopra_win32() -> bool:
    """G1: il cursore è sopra la barra di questo processo? Solo letture, nessun messaggio a finestre (il gancio non aspetta):
    la barra a scheda aperta è cliccabile e le sue parti trasparenti non contano (finestra a strati)."""
    if _u is None:
        return False
    p = wt.POINT()
    if not _u.GetCursorPos(ctypes.byref(p)):
        return False
    h = _u.WindowFromPoint(p)
    h = (_u.GetAncestor(h, GA_ROOT) or h) if h else None
    if not h:
        return False
    pid = wt.DWORD()
    _u.GetWindowThreadProcessId(h, ctypes.byref(pid))
    if pid.value != _PID:
        return False
    nome = ctypes.create_unicode_buffer(64)
    return bool(_u.GetClassNameW(h, nome, 64)) and nome.value == CLASSE_BARRA


class GancioAgente:
    """Gancio tastiera a richiesta. `accendi(modo)` e `spegni()` si chiamano da qualsiasi thread."""

    def __init__(self, su_evento: Callable[[str, int], None], modificatore: Callable[[], str] = lambda: "shift",
                 fn_premuto: Callable[[tuple[int, ...]], bool] = _premuto_win32, fn_sopra: Callable[[], bool] = _sopra_win32,
                 adesso: Callable[[], float] = time.monotonic) -> None:
        self.su_evento, self.modificatore, self._fn_premuto = su_evento, modificatore, fn_premuto
        self._fn_sopra, self._adesso = fn_sopra, adesso
        self._t_scheda = 0.0  # comparsa della scheda o ultima interazione
        self.modo = ""  # "" = spento, "registra", "agente", "riscrivi", "scheda"
        self.funzioni: frozenset[str] = frozenset({"agente"})  # le scrive l'app a ogni dettatura («agente», «riscrivi»)
        self.mani_libere = False  # dettatura a mani libere, Invio la ferma (lo scrive l'app)
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._tid = 0
        self._bloccati: set[int] = set()  # tasti fermati giù: si ferma anche il loro rilascio, e solo quello
        self._proc = None

    def accendi(self, modo: str) -> None:
        with self._lock:
            self.modo = modo
            if modo == "scheda":
                self._t_scheda = self._adesso()  # risposta nuova: altri 10 s
            if _u is None or (self._thread is not None and self._thread.is_alive()):
                return
            pronto = threading.Event()
            self._thread = threading.Thread(target=self._gira, args=(pronto,), name="pinflow-gancio", daemon=True)
            self._thread.start()
        pronto.wait(1.0)

    def spegni(self) -> None:
        with self._lock:
            self.modo, self.mani_libere = "", False
            tid = self._tid
        if tid and _u is not None:
            _u.PostThreadMessageW(tid, WM_QUIT, 0, 0)

    def tocca(self) -> None:
        """G1: un clic sulla scheda (avvia.py) conta come interazione: altri `SCHEDA_VIVA_S` secondi."""
        self._t_scheda = self._adesso()

    def scheda_viva(self) -> bool:
        """Nei primi 10 s o col mouse sopra la barra. Prima l'orologio (gratis), poi Windows (microsecondi)."""
        if self._adesso() - self._t_scheda < SCHEDA_VIVA_S:
            return True
        try:
            return bool(self._fn_sopra())
        except Exception:  # noqa: BLE001  nel dubbio il tasto arriva all'app
            return False

    def gestisci(self, vk: int, giu: bool, iniettato: bool = False) -> bool:
        """True = il tasto non arriva all'app. Chiamata dal gancio: deve restare velocissima."""
        if not self.modo or iniettato:
            return False
        if not giu:
            if vk in self._bloccati:
                self._bloccati.discard(vk)
                return True
            return False
        if vk in self._bloccati:  # ripetizione automatica di un tasto già fermato
            return True
        mod = MODIFICATORI.get(self.modificatore(), MODIFICATORI["shift"])
        modo = self.modo
        viva = modo != "scheda" or vk not in TASTI_SCHEDA or self.scheda_viva()
        evento, verso, blocca = decidi(vk, True, modo, self._fn_premuto(mod), self.funzioni, viva, self.mani_libere)
        if blocca:
            self._bloccati.add(vk)
            if modo == "scheda":
                self._t_scheda = self._adesso()  # un tasto usato sulla scheda è un'interazione
        if evento:
            threading.Thread(target=self._avvisa, args=(evento, verso), name="pinflow-gancio-ev", daemon=True).start()
        return blocca

    def _avvisa(self, evento: str, verso: int) -> None:
        try:
            self.su_evento(evento, verso)
        except Exception:
            log.warning("gancio: evento %s fallito", evento, exc_info=True)

    def _richiamo(self, n, wparam, lparam):
        if n == HC_ACTION:
            try:
                k = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                if self.gestisci(int(k.vkCode), wparam in (WM_KEYDOWN, WM_SYSKEYDOWN), bool(k.flags & LLKHF_INJECTED)):
                    return 1
            except Exception:
                log.debug("gancio: tasto non letto", exc_info=True)
        return _u.CallNextHookEx(None, n, wparam, lparam)

    def _gira(self, pronto: threading.Event) -> None:
        self._proc = HOOKPROC(self._richiamo)  # tenuto vivo: se il GC lo libera, Windows chiama nel vuoto
        h = _u.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, _k.GetModuleHandleW(None), 0)
        with self._lock:
            self._tid = _k.GetCurrentThreadId()
        pronto.set()
        if not h:
            log.warning("gancio tastiera non installato (errore %s)", ctypes.get_last_error())
            with self._lock:
                self._thread, self._tid = None, 0
            return
        msg = wt.MSG()
        try:
            while True:
                r = _u.GetMessageW(ctypes.byref(msg), None, 0, 0)
                with self._lock:  # WM_QUIT arrivato dopo una riaccensione veloce: si resta accesi
                    if r == -1 or (r == 0 and not self.modo):
                        self._thread, self._tid = None, 0
                        break
        finally:
            _u.UnhookWindowsHookEx(h)
            self._bloccati.clear()
