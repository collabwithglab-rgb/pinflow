"""finestra della barra: layered, sempre sopra, non prende MAI il fuoco. A barra spenta non gira nulla."""
import ctypes
import ctypes.wintypes as wt
import logging
import math
import threading
import time
from collections.abc import Callable

from pinflow import temi, testo_dw
from pinflow.barra_disegno import ALTEZZA_TELA, CY_TELA, LARGHEZZA_TELA, Tela, disegna, elemento_a, misura_testo
from pinflow.barra_fumetto import ALTEZZA_FUMETTO, FumettoBarra
from pinflow.barra_logica import ALTEZZA, STATI_CHIAMATA, Modello
from pinflow.barra_passi import ALTEZZA_TELA_PASSI
from pinflow.barra_sopra import regola_ritmo, segui_mouse
from pinflow.barra_vetro import SfondoVetro, escludi_dalla_cattura

__all__ = ["Barra", "attiva_dpi"]

log = logging.getLogger("pinflow")

WS_POPUP = 0x80000000
WS_EX_LAYERED, WS_EX_TRANSPARENT, WS_EX_TOPMOST = 0x00080000, 0x00000020, 0x00000008
WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x00000080, 0x08000000
GWL_EXSTYLE = -20
WM_DESTROY, WM_TIMER, WM_MOUSEACTIVATE, WM_LBUTTONUP, WM_APP = 0x0002, 0x0113, 0x0021, 0x0202, 0x8000
WM_SETCURSOR, IDC_ARROW, IDC_HAND = 0x0020, 32512, 32649
MA_NOACTIVATE = 3
SW_HIDE = 0
HWND_TOPMOST = wt.HWND(-1)
SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x0010, 0x0040
ULW_ALPHA, AC_SRC_ALPHA = 0x2, 0x1
MARGINE = 24  # distanza della pillola dal bordo dello schermo, come in anteprima
MS_FOTOGRAMMA, MS_LEGGERO = 16, 33  # 60 al secondo, 30 in modalità leggera
RICONTROLLA_VETRO_S = 0.5  # scheda ferma: ogni quanto si guarda se sotto il vetro è cambiato qualcosa
ALTEZZA_SCHEDA = 520  # tela alta solo a scheda aperta (A3): durante la dettatura resta piccola

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class _WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON), ("hCursor", wt.HANDLE),
                ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR),
                ("hIconSm", wt.HICON)]


class _BLEND(ctypes.Structure):
    _fields_ = [("op", ctypes.c_ubyte), ("flags", ctypes.c_ubyte), ("alpha", ctypes.c_ubyte), ("fmt", ctypes.c_ubyte)]


class _BMI(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("w", wt.LONG), ("h", wt.LONG), ("planes", wt.WORD), ("bits", wt.WORD),
                ("comp", wt.DWORD), ("img", wt.DWORD), ("xp", wt.LONG), ("yp", wt.LONG), ("used", wt.DWORD),
                ("imp", wt.DWORD), ("pad", wt.DWORD)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("mon", wt.RECT), ("work", wt.RECT), ("flags", wt.DWORD)]


def _librerie():
    u, g, k, s = (ctypes.WinDLL(n, use_last_error=True) for n in ("user32", "gdi32", "kernel32", "shcore"))
    firme = {
        (u, "RegisterClassExW"): ([ctypes.POINTER(_WNDCLASSEXW)], wt.ATOM),
        (u, "CreateWindowExW"): ([wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, ctypes.c_void_p], wt.HWND),
        (u, "DefWindowProcW"): ([wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM], LRESULT),
        (u, "LoadCursorW"): ([wt.HINSTANCE, ctypes.c_void_p], wt.HANDLE),
        (u, "SetCursor"): ([wt.HANDLE], wt.HANDLE),
        (u, "GetMessageW"): ([ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT], ctypes.c_int),
        (u, "DispatchMessageW"): ([ctypes.POINTER(wt.MSG)], LRESULT),
        (u, "PostMessageW"): ([wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM], wt.BOOL),
        (u, "SetTimer"): ([wt.HWND, ctypes.c_size_t, wt.UINT, ctypes.c_void_p], ctypes.c_size_t),
        (u, "KillTimer"): ([wt.HWND, ctypes.c_size_t], wt.BOOL),
        (u, "ShowWindow"): ([wt.HWND, ctypes.c_int], wt.BOOL),
        (u, "SetWindowPos"): ([wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT], wt.BOOL),
        (u, "SetWindowLongPtrW"): ([wt.HWND, ctypes.c_int, ctypes.c_ssize_t], ctypes.c_ssize_t),
        (u, "UpdateLayeredWindow"): ([wt.HWND, wt.HDC, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE), wt.HDC,
                                      ctypes.POINTER(wt.POINT), wt.COLORREF, ctypes.POINTER(_BLEND), wt.DWORD], wt.BOOL),
        (u, "GetForegroundWindow"): ([], wt.HWND),
        (u, "MonitorFromWindow"): ([wt.HWND, wt.DWORD], wt.HMONITOR),
        (u, "MonitorFromPoint"): ([wt.POINT, wt.DWORD], wt.HMONITOR),
        (u, "GetMonitorInfoW"): ([wt.HMONITOR, ctypes.POINTER(_MONITORINFO)], wt.BOOL),
        (u, "GetCursorPos"): ([ctypes.POINTER(wt.POINT)], wt.BOOL),
        (u, "GetDC"): ([wt.HWND], wt.HDC),
        (u, "ReleaseDC"): ([wt.HWND, wt.HDC], ctypes.c_int),
        (g, "CreateCompatibleDC"): ([wt.HDC], wt.HDC),
        (g, "DeleteDC"): ([wt.HDC], wt.BOOL),
        (g, "SelectObject"): ([wt.HDC, wt.HGDIOBJ], wt.HGDIOBJ),
        (g, "DeleteObject"): ([wt.HGDIOBJ], wt.BOOL),
        (g, "CreateDIBSection"): ([wt.HDC, ctypes.POINTER(_BMI), wt.UINT, ctypes.POINTER(ctypes.c_void_p), wt.HANDLE,
                                   wt.DWORD], wt.HBITMAP),
        (k, "GetModuleHandleW"): ([wt.LPCWSTR], wt.HMODULE),
        (s, "GetDpiForMonitor"): ([wt.HMONITOR, ctypes.c_int, ctypes.POINTER(wt.UINT), ctypes.POINTER(wt.UINT)], ctypes.c_long),
    }
    for (lib, nome), (args, ris) in firme.items():
        fn = getattr(lib, nome)
        fn.argtypes, fn.restype = args, ris
    return u, g, k, s


def attiva_dpi() -> None:
    """Va chiamata all'avvio: senza, Windows ingrandisce la barra sfocandola."""
    try:
        u = ctypes.WinDLL("user32", use_last_error=True)
        u.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_ssize_t]
        u.SetProcessDpiAwarenessContext.restype = wt.BOOL
        u.SetProcessDpiAwarenessContext(-4)  # per monitor, versione 2
    except (OSError, AttributeError):
        log.debug("DPI non impostati", exc_info=True)


class Barra:
    """La pillola sullo schermo. Gira nel suo thread; `aggiorna` si può chiamare da qualsiasi thread."""

    _cy = CY_TELA  # centro della pillola nella tela: cambia solo con la tela alta della scheda

    def __init__(self, leggi_voce: Callable[[], tuple[float, float]] = lambda: (0.0, 0.0),
                 su_clic: Callable[[str], None] | None = None, posizione: Callable[[], str] = lambda: "basso",
                 dimensione: Callable[[int, float], tuple[float, float]] = lambda righe, scala: (1.0, 1.0),  # barra e risposta: 1,15 = 115%
                 stile: Callable[[], dict] = temi.stile_barra) -> None:
        self.leggi_voce, self.su_clic, self.posizione, self.dimensione = leggi_voce, su_clic, posizione, dimensione
        self.stile = stile
        self.modello: Modello | None = None
        self._richiesta: tuple | None = None
        self._alta = ALTEZZA_TELA  # altezza logica della tela: cresce per fumetto (V4) e scheda (A3)
        self._eventi: list[dict] = []
        self._t_sopra, self._ms = 0.0, MS_FOTOGRAMMA  # _ms: periodo attuale del timer (F2: 50 ms negli stati quasi fermi)
        self._fermo_disegnato = False
        self._chiave_stile: tuple | None = None
        self._sfondo: SfondoVetro | None = None
        self._esclusa = False  # col vetro sfocato la barra esce dalle catture dello schermo
        self._ms_base, self._t_vetro = MS_FOTOGRAMMA, 0.0
        self._segue_monitor = False
        self._monitor = None
        self._t_monitor = 0.0
        self._lock = threading.Lock()
        self._pronta = threading.Event()
        self.hwnd = None
        self._tela: Tela | None = None
        self._hbm = self._dc = None
        self._dpi = 0.0  # scala di questo istante: scivola fra quella della barra e quella della risposta
        self._scale, self._cy_px, self._misura_tela = (1.0, 1.0), 0.0, (0, 0)
        self._animata = False
        self._t = 0.0
        self._x = self._y = 0
        self._w_finestra = self._h_finestra = 0
        self._cliccabile = None
        self._thread = threading.Thread(target=self._gira, name="pinflow-barra", daemon=True)

    def avvia(self, attesa: float = 5.0) -> bool:
        self._thread.start()
        return self._pronta.wait(attesa) and self.hwnd is not None

    def aggiorna(self, stato: str, messaggio: str = "", icona: str = "", cervello: str = "", verso: int = 0,
                 dati: dict | None = None) -> None:
        with self._lock:
            self._richiesta = (stato, messaggio, icona, cervello, verso, dati)
        if self.hwnd:
            self._u.PostMessageW(self.hwnd, WM_APP + 1, 0, 0)

    def ridisegna(self) -> None:
        """Chiede un fotogramma nuovo subito (es. dopo cambio tema o effetto vetro dalle impostazioni)."""
        if self.hwnd:
            self._u.PostMessageW(self.hwnd, WM_APP + 2, 0, 0)

    def evento(self, dati: dict) -> None:
        """Da qualsiasi thread: parole del fumetto (V4), domanda e passi del pensiero (V3). Li prende il fotogramma dopo."""
        with self._lock:
            self._eventi = self._eventi[-40:] + [dict(dati)]

    # ---- Da qui in poi tutto nel thread della finestra ----
    def _gira(self) -> None:
        try:
            self._u, self._g, self._k, self._s = _librerie()
            self.modello = Modello(misura_testo)
            from pinflow.barra_scheda_disegno import misure_scheda

            self.modello.misure = misure_scheda()  # i caratteri si creano solo alla prima scheda
            from pinflow.barra_fumetto_disegno import misura_fumetto

            self.modello.fumetto = FumettoBarra(misura_fumetto())
            self._sfondo = SfondoVetro()
            self._proc = WNDPROC(self._wndproc)  # il riferimento deve restare vivo finché vive la finestra
            ist = self._k.GetModuleHandleW(None)
            classe = _WNDCLASSEXW(cbSize=ctypes.sizeof(_WNDCLASSEXW), lpfnWndProc=self._proc, hInstance=ist,
                                  hCursor=self._u.LoadCursorW(None, IDC_ARROW), lpszClassName="PinFlowBarra")
            self._u.RegisterClassExW(ctypes.byref(classe))
            ex = WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT
            self.hwnd = self._u.CreateWindowExW(ex, "PinFlowBarra", "", WS_POPUP, 0, 0, 1, 1, None, None, ist, None)
            if not self.hwnd:
                raise ctypes.WinError(ctypes.get_last_error())
        except Exception:
            log.warning("barra: finestra non creata", exc_info=True)
            self._pronta.set()
            return
        self._pronta.set()
        msg = wt.MSG()
        while self._u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:  # a barra spenta resta fermo qui: CPU zero
            self._u.DispatchMessageW(ctypes.byref(msg))

    def _wndproc(self, hwnd, msg, wp, lp) -> int:
        try:
            if msg == WM_MOUSEACTIVATE:
                return MA_NOACTIVATE
            if msg == WM_APP + 1:
                self._applica_richiesta()
                return 0
            if msg == WM_APP + 2:
                self._fermo_disegnato = False
                self._chiave_stile = None
                if self._animata:
                    self._mostra()  # anche la grandezza e la posizione possono essere cambiate
                    self._fotogramma()
                return 0
            if msg == WM_TIMER:
                self._fotogramma()
                return 0
            if msg == WM_LBUTTONUP:
                self._clic(lp)
                return 0
            if msg == WM_SETCURSOR:  # senza, sulla barra resta il cursore di chi c'era prima: anche la clessidra
                self._u.SetCursor(self._u.LoadCursorW(None, self._cursore()))
                return 1
            if msg == WM_DESTROY:
                if self._sfondo is not None:
                    self._sfondo.chiudi()
                    self._sfondo = None
                return 0
        except Exception:
            log.warning("barra: errore nella finestra", exc_info=True)
        return self._u.DefWindowProcW(hwnd, msg, wp, lp)

    def _applica_richiesta(self) -> None:
        with self._lock:
            r, self._richiesta = self._richiesta, None
        if r is None or self.modello is None:
            return
        self.modello.imposta(*r)
        self._segue_monitor = r[0] in STATI_CHIAMATA
        self._fermo_disegnato = False
        if r[0] == "scheda":
            self._t_sopra = time.monotonic()
        alta = {"scheda": ALTEZZA_SCHEDA, "pensa": ALTEZZA_TELA_PASSI, "agente": ALTEZZA_FUMETTO}.get(r[0], 0)
        if alta > self._alta:  # cresce soltanto: torna piccola quando la barra si spegne
            self._alta = alta
            if self._animata:
                self._mostra()
        if r[0] != "off" and not self._animata:
            self._mostra()
            self._animata = True
            self._t, self._ms = time.monotonic(), self._ms_base
            self._u.SetTimer(self.hwnd, 1, self._ms_base, None)
        elif self._animata:
            regola_ritmo(self, self._ms_base, veloce=True)  # stato nuovo: la molla riparte a 60 fotogrammi

    def _mostra(self) -> None:
        """Sceglie il monitor della finestra attiva, adatta i DPI e posiziona. Niente attivazione."""
        attiva = self._u.GetForegroundWindow()
        mon = self._monitor = self._u.MonitorFromWindow(attiva, 2)
        info = _MONITORINFO(cb=ctypes.sizeof(_MONITORINFO))
        self._u.GetMonitorInfoW(mon, ctypes.byref(info))
        dx, dy = wt.UINT(96), wt.UINT(96)
        self._s.GetDpiForMonitor(mon, 0, ctypes.byref(dx), ctypes.byref(dy))
        scala = dx.value / 96.0
        largo, alto_px = info.work.right - info.work.left, info.work.bottom - info.work.top
        barra, risposta = self.dimensione(info.mon.bottom - info.mon.top, scala)
        tetto = max(0.5, min(largo / LARGHEZZA_TELA, alto_px / ALTEZZA_SCHEDA))  # non esce mai dallo schermo
        self._scale = (min(tetto, scala * barra), min(tetto, scala * risposta))
        s, grande = self._scale[0], max(self._scale) if self._alta >= ALTEZZA_SCHEDA else self._scale[0]
        testo_dw.monitor(mon)  # ClearType con la sintonia di questo monitor
        alto = self.posizione() == "alto"
        self.modello.ancora = 1.0 if alto else -1.0  # la scheda cresce verso il centro dello schermo
        self._crea_tela(round(LARGHEZZA_TELA * grande), round(self._alta * grande))
        # il centro della pillola è un punto fisso dello schermo: tela piccola o alta, barra e risposta di grandezze diverse
        self._cy_px = CY_TELA * grande if alto else self._h_finestra - (ALTEZZA_TELA - CY_TELA) * grande
        if not self._animata:
            self._dpi = self._scala_giusta()
        self._x = (info.work.left + info.work.right) // 2 - self._w_finestra // 2
        margine = round((MARGINE + ALTEZZA / 2) * s)
        self._y = round((info.work.top + margine if alto else info.work.bottom - margine) - self._cy_px)
        self._u.SetWindowPos(self.hwnd, HWND_TOPMOST, self._x, self._y, self._w_finestra, self._h_finestra,
                             SWP_NOACTIVATE | SWP_SHOWWINDOW)

    def _scala_giusta(self) -> float:
        if self.modello.stato == "off" and self._dpi:
            return self._dpi  # mentre svanisce non cambia misura
        return self._scale[1 if self.modello.stato == "scheda" else 0]

    def _scivola(self, dt: float) -> bool:
        """Porta la scala verso quella dello stato (barra o risposta) in un paio di decimi. True mentre si muove."""
        meta = self._scala_giusta()
        if abs(meta - self._dpi) > 0.002:
            self._dpi += (meta - self._dpi) * (1.0 - math.exp(-14.0 * min(0.1, max(0.0, dt))))
            return True
        self._dpi = meta
        return False

    def _crea_tela(self, w: int, h: int) -> None:
        if (w, h) == self._misura_tela:
            return
        vecchia, prima = self._tela, self._hbm
        if self._dc is None:
            schermo = self._u.GetDC(None)
            self._dc = self._g.CreateCompatibleDC(schermo)
            self._u.ReleaseDC(None, schermo)
        bmi = _BMI(size=40, w=w, h=-h, planes=1, bits=32)
        bits = ctypes.c_void_p()
        nuova = self._g.CreateDIBSection(self._dc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        if not nuova:
            if vecchia is None:
                raise MemoryError("bitmap della barra non creata")
            return  # memoria finita: si resta sulla tela di prima
        self._w_finestra, self._h_finestra, self._hbm = w, h, nuova
        self._g.SelectObject(self._dc, nuova)
        self._tela, self._misura_tela = Tela(w, h, bits.value), (w, h)
        if vecchia is not None:  # dopo: una bitmap ancora scelta in un DC non si può cancellare
            vecchia.chiudi()
            self._g.DeleteObject(prima)

    def _fotogramma(self) -> None:
        ora = time.monotonic()
        dt, self._t = ora - self._t, ora
        if self._segue_monitor and ora - self._t_monitor >= 1.0:  # una chiamata dura: la barra segue il monitor su cui lavori
            self._t_monitor = ora
            if self._u.MonitorFromWindow(self._u.GetForegroundWindow(), 2) != self._monitor:
                self._mostra()
        with self._lock:
            eventi, self._eventi = self._eventi, []
        for dati in eventi:
            self.modello.evento(dati)
        rms, secondi = self.leggi_voce()
        f = self.modello.passo(dt, ora * 1000.0, rms, secondi)
        scivola = self._scivola(dt)
        self._cy = self._tela.cy = self._cy_px / self._dpi
        if scivola:
            f["scala"] = min(f["scala"], 0.998)  # per chi scrive il testo: si sta ancora muovendo
        cliccabile = self.modello.cliccabile()
        if cliccabile != self._cliccabile:
            self._cliccabile = cliccabile
            ex = WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
            self._u.SetWindowLongPtrW(self.hwnd, GWL_EXSTYLE, ex if cliccabile else ex | WS_EX_TRANSPARENT)
        segui_mouse(self, ora, f)  # scheda (chiusura, token V7) e «Penso» (passi V3)
        s = self.stile()
        self._ms_base = MS_LEGGERO if s["leggero"] else MS_FOTOGRAMMA
        regola_ritmo(self, self._ms_base)
        chiave = (s["vetro"], s["chiaro"], s["palette"], s["intensita"], s["leggero"])
        stile_cambiato = chiave != self._chiave_stile
        if stile_cambiato:
            self._chiave_stile = chiave
            self._fermo_disegnato = False
            self._regola_esclusione(s["vetro"] and not s["leggero"])
        fermo = self.modello.fermo() and not scivola
        saltabile = fermo and self._fermo_disegnato
        if saltabile and self._esclusa and ora - self._t_vetro >= RICONTROLLA_VETRO_S:  # pagina che scorre sotto la scheda ferma
            self._sfoca_sotto(s, ora)
            saltabile = not self._sfondo.cambiato
        if not saltabile:  # scheda ferma: niente disegno né copia dei pixel, CPU quasi zero
            self._sfoca_sotto(s, ora, stile_cambiato)
            disegna(self._tela, f, self._dpi, stile=s)
            blend = _BLEND(0, 0, int(max(0.0, min(1.0, f["alfa"])) * 255), AC_SRC_ALPHA)
            self._u.UpdateLayeredWindow(self.hwnd, None, ctypes.byref(wt.POINT(self._x, self._y)),
                                        ctypes.byref(wt.SIZE(self._w_finestra, self._h_finestra)), self._dc,
                                        ctypes.byref(wt.POINT(0, 0)), 0, ctypes.byref(blend), ULW_ALPHA)
        self._fermo_disegnato = fermo
        if self.modello.spenta():
            self._u.KillTimer(self.hwnd, 1)
            self._u.ShowWindow(self.hwnd, SW_HIDE)
            self._animata = False
            self._alta = ALTEZZA_TELA  # alla prossima accensione torna la tela piccola
            self._eventi = []

    def _regola_esclusione(self, si: bool) -> None:
        """La barra si nasconde alle catture solo quando serve al vetro sfocato: altrimenti si vede in schermate e video."""
        if si and self._sfondo is None:
            si = False
        if si != self._esclusa:
            self._esclusa = escludi_dalla_cattura(self.hwnd, si)

    def _sfoca_sotto(self, s: dict, ora: float, forza: bool = False) -> None:
        self._t_vetro = ora
        self._tela.sfondo_bmp = self._sfondo.cattura(
            self._x, self._y, self._w_finestra, self._h_finestra, ora, forza=forza, chiaro=s["chiaro"],
            raggio=max(2, round(3.5 * self._scale[0]))) if self._esclusa else None

    def _cy_off(self) -> float:
        return self.modello.ancora * (self.modello.h.x - ALTEZZA) / 2.0

    def _punto(self, lp: int | None = None) -> tuple[float, float]:
        """Dal mouse (o dal clic) alle unità logiche rispetto al centro della pillola."""
        if lp is None:
            p = wt.POINT()
            self._u.GetCursorPos(ctypes.byref(p))
            px, py = p.x - self._x, p.y - self._y
        else:
            px, py = ctypes.c_short(lp & 0xFFFF).value, ctypes.c_short((lp >> 16) & 0xFFFF).value
        return (px - self._w_finestra / 2.0) / self._dpi, py / self._dpi - self._cy

    def _elemento(self, x: float, y: float) -> str:
        m = self.modello
        if m.stato == "scheda" and m.scheda is not None:
            return m.scheda.elemento(x, y - self._cy_off(), m.w.x, m.h.x, m.scheda.finita(m.t_stato))
        return elemento_a(x, y, m.stato_clic(), m.w.x)

    def _cursore(self) -> int:
        """La manina sui pulsanti, la freccia sul resto della barra."""
        return IDC_HAND if self._elemento(*self._punto()) else IDC_ARROW

    def _clic(self, lp: int) -> None:
        nome = self._elemento(*self._punto(lp))
        if self.modello.scheda is not None:  # menu «/»: «sl» lo apre/chiude, ogni altro clic lo chiude; «k:...» va all'app
            nome = self.modello.scheda.clic(nome)
            self._fermo_disegnato = False
        if nome == "tk" and self.modello.scheda is not None:  # il pannellino resta aperto o si chiude, l'app non c'entra
            self.modello.scheda.tocca_token()
            self._fermo_disegnato = False
            return
        if nome == "cp" and self.modello.scheda is not None:  # la spunta verde la mette subito la barra
            self.modello.scheda.copiata(self.modello.t_stato)
            self._fermo_disegnato = False
        if nome and self.su_clic is not None:
            threading.Thread(target=self.su_clic, args=(nome,), daemon=True).start()
