"""La finestra di PinFlow, in un processo suo: WebView2 (già in Windows 11), nessun browser aperto e nessun profilo di Edge.

La cornice resta quella di Windows (bordi, ombra, ridimensionamento, affianca), ma senza la sua barra del titolo: quella sottile la disegna la
pagina. Se manca pywebview o WebView2 si ripiega su una finestra di Edge o Chrome, come una volta."""
import ctypes
import importlib.util
import logging
import os
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path

from pinflow import collegamenti, impostazioni

__all__ = ["comando", "comando_browser", "main"]

log = logging.getLogger("pinflow")
BROWSER = next((p for p in (Path(os.environ.get(v, "")) / c for c in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe")
                            for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")) if p.is_file()), Path("msedge.exe"))
LARGA, ALTA = 760, 860
SFONDI = {True: "#141312", False: "#faf9f6"}  # gli stessi di pannello.css: niente lampo bianco all'apertura
WM_NCCALCSIZE, WM_NCLBUTTONDOWN, HTTOP, GWLP_WNDPROC = 0x83, 0xA1, 12, -4
WM_WINDOWPOSCHANGING, WM_WINDOWPOSCHANGED, SWP_NOSIZE = 0x46, 0x47, 1
SM_CYSIZEFRAME, SM_CXPADDEDBORDER = 33, 92


def comando_browser(url: str, browser: Path = BROWSER) -> list[str]:
    return [str(browser), f"--app={url}", f"--user-data-dir={impostazioni.CARTELLA_DATI / 'edge'}", f"--window-size={LARGA},{ALTA}",
            "--no-first-run", "--no-default-browser-check", "--disable-features=Translate"]


def comando(url: str) -> list[str]:
    """Come si apre la finestra su questo PC."""
    if sys.platform != "win32" or importlib.util.find_spec("webview") is None:
        return comando_browser(url)
    senza_terminale = Path(sys.executable).with_name("pythonw.exe")
    return [str(senza_terminale if senza_terminale.is_file() else sys.executable), "-m", "pinflow.finestra", f"--app={url}"]


def _scuro(tema: str) -> bool:
    if tema != "auto":
        return tema == "scuro"
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


class _Posto(ctypes.Structure):
    _fields_ = [("h", wintypes.HWND), ("dopo", wintypes.HWND), ("x", ctypes.c_int), ("y", ctypes.c_int), ("cx", ctypes.c_int),
                ("cy", ctypes.c_int), ("flags", wintypes.UINT)]


class Cornice:
    """Toglie la barra del titolo di Windows e lascia tutto il resto della cornice."""

    def __init__(self, hwnd: int) -> None:
        self.hwnd, u = hwnd, ctypes.WinDLL("user32", use_last_error=True)
        self.u, risultato = u, ctypes.c_ssize_t
        tipo = ctypes.WINFUNCTYPE(risultato, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        u.SetWindowLongPtrW.argtypes, u.SetWindowLongPtrW.restype = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p], ctypes.c_void_p
        u.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u.CallWindowProcW.restype = risultato
        u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]
        self._normale, self._torna = True, False
        self._nostra = tipo(self._messaggio)  # il riferimento resta vivo quanto la finestra
        self._sua = u.SetWindowLongPtrW(hwnd, GWLP_WNDPROC, ctypes.cast(self._nostra, ctypes.c_void_p))
        u.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x37)  # ricalcola la cornice, senza muovere né attivare

    def _messaggio(self, h, msg, w, p):
        if msg == WM_WINDOWPOSCHANGING and self._torna:
            ctypes.cast(p, ctypes.POINTER(_Posto)).contents.flags |= SWP_NOSIZE
        if msg == WM_WINDOWPOSCHANGED:
            normale = not (self.u.IsZoomed(h) or self.u.IsIconic(h))
            # tornando normale, Windows Forms riaggiunge l'altezza della barra che non c'è più: la finestra crescerebbe ogni volta
            self._torna, self._normale = normale and not self._normale, normale
            try:
                return self.u.CallWindowProcW(self._sua, h, msg, w, p)
            finally:
                self._torna = False
        if msg != WM_NCCALCSIZE or not w:
            return self.u.CallWindowProcW(self._sua, h, msg, w, p)
        area = ctypes.cast(p, ctypes.POINTER(wintypes.RECT)).contents
        cima = area.top
        esito = self.u.CallWindowProcW(self._sua, h, msg, w, p)
        if area.top > cima:  # a schermo intero la cornice non c'è: niente da togliere
            area.top = cima + (self._bordo() if self.u.IsZoomed(h) else 0)  # ingrandita, Windows la fa sporgere oltre lo schermo
        return esito

    def _bordo(self) -> int:
        dpi = self.u.GetDpiForWindow(self.hwnd)
        return self.u.GetSystemMetricsForDpi(SM_CYSIZEFRAME, dpi) + self.u.GetSystemMetricsForDpi(SM_CXPADDEDBORDER, dpi)


class Comandi:
    """Quello che la barra disegnata dalla pagina può chiedere alla finestra."""

    def __init__(self) -> None:
        self._w, self._intero = None, False

    def _nel_suo_thread(self, fn) -> None:
        from System import Action

        self._w.native.BeginInvoke(Action(fn))

    def riduci(self) -> None:
        self._w.minimize()

    def ingrandisci(self) -> None:
        if self._intero:
            self.intero()
            return

        def _cambia() -> None:
            import System.Windows.Forms as Forms

            s = Forms.FormWindowState
            self._w.native.WindowState = s.Normal if self._w.native.WindowState == s.Maximized else s.Maximized

        self._nel_suo_thread(_cambia)

    def intero(self) -> bool:
        self._intero = not self._intero
        self._w.toggle_fullscreen()
        return self._intero

    def bordo_alto(self) -> None:
        """Il bordo di sopra lo copre la pagina: da lì si ridimensiona passando il clic a Windows."""
        h = self._w.native.Handle.ToInt64()

        def _tira() -> None:
            ctypes.windll.user32.ReleaseCapture()
            ctypes.windll.user32.PostMessageW(wintypes.HWND(h), WM_NCLBUTTONDOWN, HTTOP, 0)

        self._nel_suo_thread(_tira)

    def chiudi(self) -> None:
        self._w.destroy()


def _apri(url: str) -> bool:
    """False se su questo PC manca WebView2."""
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # nitida e della misura giusta su ogni monitor, prima di pywebview
    import webview
    from webview.platforms import winforms

    if winforms.renderer != "edgechromium":
        return False
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PinFlow")  # icona sua nella barra delle applicazioni, non quella di Python
    collegamenti.crea_ico()  # sempre: chi aggiorna l'app vede subito il logo nuovo
    sfondo, comandi, cornici = SFONDI[_scuro(impostazioni.carica()["tema"])], Comandi(), []
    w = webview.create_window("PinFlow", html=f"<body style='background:{sfondo}'>", js_api=comandi, width=LARGA, height=ALTA, min_size=(420, 420),
                              background_color=sfondo, text_select=True)
    comandi._w = w

    def _prima_pagina() -> None:
        w.events.loaded -= _prima_pagina

        def _prepara() -> None:
            nativa = w.native.webview.CoreWebView2.Settings
            nativa.IsNonClientRegionSupportEnabled = True  # `app-region: drag` nella pagina: trascina, affianca, doppio clic
            nativa.IsStatusBarEnabled = False
            cornici.append(Cornice(w.native.Handle.ToInt64()))
            w.native.webview.CoreWebView2.Navigate(url)

        comandi._nel_suo_thread(_prepara)

    w.events.loaded += _prima_pagina
    webview.start(gui="edgechromium", private_mode=False, storage_path=str(impostazioni.CARTELLA_DATI / "finestra"), icon=str(collegamenti.ICONA))
    return True


def main() -> int:
    url = next((a.removeprefix("--app=") for a in sys.argv[1:] if a.startswith("--app=")), "")
    if not url.startswith("http://127.0.0.1:"):
        return 2
    try:
        aperta = _apri(url)
    except Exception:  # noqa: BLE001  una finestra ci vuole comunque
        log.warning("finestra: non partita, uso il browser", exc_info=True)
        aperta = False
    if not aperta:
        subprocess.Popen(comando_browser(url))
    return 0


if __name__ == "__main__":
    sys.exit(main())
