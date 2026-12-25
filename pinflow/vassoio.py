"""icona accanto all'orologio: stato a colpo d'occhio, clic per il pannello, destro per il menu."""
import logging
from collections.abc import Callable

from pinflow.barra_disegno import icona_vassoio
from pinflow.lingua import t

__all__ = ["CLASSE", "Vassoio", "chiedi_pannello", "voci_menu"]

log = logging.getLogger("pinflow")
WM_ICONA = 0x0400 + 20
WM_AGGIORNA = 0x0400 + 21
WM_APRI = 0x0400 + 22
CLASSE = "PinFlowVassoio"
WM_LBUTTONUP, WM_RBUTTONUP, WM_DESTROY, WM_COMMAND = 0x0202, 0x0205, 0x0002, 0x0111
ID_PANNELLO, ID_INTERRUTTORE, ID_ESCI = 1001, 1002, 1003
TF_NONOTIFY, TF_RETURNCMD = 0x0080, 0x0100
SUGGERIMENTI = {"pronta": "PinFlow pronto", "registra": "PinFlow: sto ascoltando", "spenta": "PinFlow spento"}


def chiedi_pannello() -> bool:
    """Doppio clic sull'icona ad app già accesa: non parte una seconda copia, si apre la dashboard della prima."""
    import win32gui

    finestra = win32gui.FindWindow(CLASSE, None)
    if finestra:
        win32gui.PostMessage(finestra, WM_APRI, 0, 0)
    return bool(finestra)


def voci_menu(acceso: bool) -> list[tuple[int, str]]:
    return [(ID_PANNELLO, t("Apri la dashboard")), (ID_INTERRUTTORE, t("Spegni la dettatura" if acceso else "Accendi la dettatura")),
            (ID_ESCI, t("Esci"))]


class Vassoio:
    """Gira nel thread principale: `gira()` resta nel ciclo dei messaggi finché non si sceglie Esci."""

    def __init__(self, su_pannello: Callable[[], None], su_interruttore: Callable[[], None],
                 acceso: Callable[[], bool]) -> None:
        self.su_pannello, self.su_interruttore, self.acceso = su_pannello, su_interruttore, acceso
        self.hwnd = 0
        self._msg_riavvio = 0  # «TaskbarCreated»: Explorer è ripartito e ha perso l'icona
        self.stato = "pronta"
        self._icone: dict[str, int] = {}

    def aggiorna(self, stato: str) -> None:
        """Da qualsiasi thread."""
        self.stato = stato
        if self.hwnd:
            import win32gui

            win32gui.PostMessage(self.hwnd, WM_AGGIORNA, 0, 0)

    def _dati(self) -> tuple:
        import win32gui

        if self.stato not in self._icone:
            self._icone[self.stato] = icona_vassoio(self.stato)
        icona = self._icone[self.stato]
        flag = win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP
        return (self.hwnd, 1, flag, WM_ICONA, icona, t(SUGGERIMENTI.get(self.stato, "PinFlow")))

    def _proc(self, hwnd, msg, wp, lp):
        import win32gui

        if self._msg_riavvio and msg == self._msg_riavvio:
            win32gui.Shell_NotifyIcon(win32gui.NIM_ADD, self._dati())
        elif msg == WM_AGGIORNA:
            win32gui.Shell_NotifyIcon(win32gui.NIM_MODIFY, self._dati())
        elif msg == WM_APRI or msg == WM_ICONA and lp == WM_LBUTTONUP:
            self.su_pannello()
        elif msg == WM_ICONA and lp == WM_RBUTTONUP:
            self._menu()
        elif msg == WM_DESTROY:
            win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, (self.hwnd, 1))
            win32gui.PostQuitMessage(0)
        return win32gui.DefWindowProc(hwnd, msg, wp, lp)

    def _menu(self) -> None:
        import win32api
        import win32gui

        menu = win32gui.CreatePopupMenu()
        for ident, testo in voci_menu(self.acceso()):
            win32gui.AppendMenu(menu, 0, ident, testo)
        x, y = win32api.GetCursorPos()
        win32gui.SetForegroundWindow(self.hwnd)  # senza, il menu non si chiude cliccando fuori
        scelta = win32gui.TrackPopupMenu(menu, TF_NONOTIFY | TF_RETURNCMD, x, y, 0, self.hwnd, None)
        win32gui.PostMessage(self.hwnd, 0, 0, 0)
        win32gui.DestroyMenu(menu)
        if scelta == ID_PANNELLO:
            self.su_pannello()
        elif scelta == ID_INTERRUTTORE:
            self.su_interruttore()
        elif scelta == ID_ESCI:
            win32gui.DestroyWindow(self.hwnd)

    def gira(self) -> None:
        import win32api
        import win32gui

        classe = win32gui.WNDCLASS()
        classe.hInstance = win32api.GetModuleHandle(None)
        classe.lpszClassName = CLASSE
        classe.lpfnWndProc = self._proc
        atomo = win32gui.RegisterClass(classe)
        self._msg_riavvio = win32gui.RegisterWindowMessage("TaskbarCreated")
        self.hwnd = win32gui.CreateWindow(atomo, "Dettatura vassoio", 0, 0, 0, 0, 0, 0, 0, classe.hInstance, None)
        win32gui.Shell_NotifyIcon(win32gui.NIM_ADD, self._dati())
        win32gui.PumpMessages()
