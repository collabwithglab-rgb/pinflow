"""L'icona accanto all'orologio: clic per il pannello, tasto destro per uscire. Serve pywin32."""
import math
import struct
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

__all__ = ["CLASSE", "Vassoio", "disegna_ico", "sveglia_l_altra"]

CLASSE = "DettaturaLiberaVassoio"
WM_ICONA, WM_APRI = 0x0400 + 20, 0x0400 + 22
ID_PANNELLO, ID_ESCI = 1001, 1002


def disegna_ico(lato: int = 32) -> bytes:
    """Un'icona disegnata qui, senza file da portarsi dietro: un microfono bianco su un tondo arancio."""
    punti = bytearray()
    for y in range(lato - 1, -1, -1):  # le righe di un ICO vanno dal basso
        for x in range(lato):
            u, v = (x + 0.5) / lato * 2 - 1, (y + 0.5) / lato * 2 - 1
            dentro = math.hypot(u, v) <= 0.96
            capsula = math.hypot(u, max(abs(v + 0.2) - 0.22, 0)) <= 0.22
            arco = v > -0.05 and abs(math.hypot(u, v + 0.02) - 0.42) <= 0.07
            asta = abs(u) <= 0.07 and 0.4 <= v <= 0.66
            punti += bytes((255, 255, 255, 255) if dentro and (capsula or arco or asta) else (31, 138, 255, 255) if dentro else (0, 0, 0, 0))
    maschera = bytes(((lato + 31) // 32) * 4 * lato)
    testa = struct.pack("<IiiHHIIiiII", 40, lato, lato * 2, 1, 32, 0, len(punti) + len(maschera), 0, 0, 0, 0)
    immagine = testa + bytes(punti) + maschera
    return struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", lato, lato, 0, 0, 1, 32, len(immagine), 22) + immagine


def sveglia_l_altra() -> bool:
    """Il programma è già acceso? Allora si apre il suo pannello, senza una seconda copia."""
    import win32gui
    finestra = win32gui.FindWindow(CLASSE, None)
    if finestra:
        win32gui.PostMessage(finestra, WM_APRI, 0, 0)
    return bool(finestra)


class Vassoio:
    def __init__(self, su_pannello: Callable[[], None], su_esci: Callable[[], None], testi: dict) -> None:
        self.su_pannello, self.su_esci, self.testi = su_pannello, su_esci, testi
        self.hwnd = self._icona = self._rinato = 0

    def _dati(self) -> tuple:
        import win32gui
        return self.hwnd, 1, win32gui.NIF_ICON | win32gui.NIF_MESSAGE | win32gui.NIF_TIP, WM_ICONA, self._icona, "Dettatura Libera"

    def _proc(self, hwnd, msg, wp, lp):
        import win32gui
        if self._rinato and msg == self._rinato:  # Esplora risorse è ripartito e ha perso l'icona
            win32gui.Shell_NotifyIcon(win32gui.NIM_ADD, self._dati())
        elif msg == WM_APRI or (msg == WM_ICONA and lp == 0x0202):
            self.su_pannello()
        elif msg == WM_ICONA and lp == 0x0205:
            self._menu()
        elif msg == 0x0002:  # WM_DESTROY
            win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, (self.hwnd, 1))
            win32gui.PostQuitMessage(0)
        return win32gui.DefWindowProc(hwnd, msg, wp, lp)

    def _menu(self) -> None:
        import win32gui
        menu = win32gui.CreatePopupMenu()
        win32gui.AppendMenu(menu, 0, ID_PANNELLO, self.testi["pannello"])
        win32gui.AppendMenu(menu, 0, ID_ESCI, self.testi["esci"])
        x, y = win32gui.GetCursorPos()
        win32gui.SetForegroundWindow(self.hwnd)  # senza, il menu non si chiude cliccando fuori
        scelta = win32gui.TrackPopupMenu(menu, 0x0180, x, y, 0, self.hwnd, None)
        win32gui.DestroyMenu(menu)
        if scelta == ID_PANNELLO:
            self.su_pannello()
        elif scelta == ID_ESCI:
            win32gui.DestroyWindow(self.hwnd)
            self.su_esci()

    def _gira(self) -> None:
        import win32api
        import win32gui
        classe = win32gui.WNDCLASS()
        classe.hInstance, classe.lpszClassName, classe.lpfnWndProc = win32api.GetModuleHandle(None), CLASSE, self._proc
        self._rinato = win32gui.RegisterWindowMessage("TaskbarCreated")
        self.hwnd = win32gui.CreateWindow(win32gui.RegisterClass(classe), CLASSE, 0, 0, 0, 0, 0, 0, 0, classe.hInstance, None)
        file = Path(tempfile.gettempdir()) / "dettatura-libera.ico"
        file.write_bytes(disegna_ico())
        self._icona = win32gui.LoadImage(0, str(file), 1, 0, 0, 0x50)  # IMAGE_ICON, LR_LOADFROMFILE | LR_DEFAULTSIZE
        win32gui.Shell_NotifyIcon(win32gui.NIM_ADD, self._dati())
        win32gui.PumpMessages()

    def avvia(self) -> None:
        threading.Thread(target=self._gira, name="dettatura-vassoio", daemon=True).start()
