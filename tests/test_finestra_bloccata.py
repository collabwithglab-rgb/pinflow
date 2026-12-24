"""C1: riporta_fuoco con finestre finte (niente Windows vero)."""
from pinflow.finestra_bloccata import riporta_fuoco


class Win:
    def __init__(self, fg, esiste=True, concede=True):
        self.fg, self.esiste, self.concede, self.chiamate = fg, esiste, concede, []

    def IsWindow(self, h): return self.esiste
    def IsIconic(self, h): return False
    def GetForegroundWindow(self): return self.fg
    def ShowWindow(self, h, c): self.chiamate.append("show")
    def GetCurrentThreadId(self): return 1
    def GetWindowThreadProcessId(self, h, p): return 2
    def AttachThreadInput(self, a, b, on):
        self.chiamate.append(("attach", on))
        return True

    def SetForegroundWindow(self, h):
        self.chiamate.append("set")
        if self.concede:
            self.fg = h
        return True


def _prova(w, hwnd=10, elevata=lambda h: False):
    t = [0.0]
    return riporta_fuoco(hwnd, w, elevata, orologio=lambda: t[0], dormi=lambda s: t.__setitem__(0, t[0] + s))


def test_riporta_il_fuoco_con_aggancio_e_sgancio():
    w = Win(fg=20)
    assert _prova(w) and w.fg == 10
    assert w.chiamate == [("attach", True), "set", ("attach", False)]


def test_gia_in_primo_piano_non_tocca_nulla():
    w = Win(fg=10)
    assert _prova(w) and w.chiamate == []


def test_finestra_sparita_o_windows_rifiuta():
    assert not _prova(Win(fg=20, esiste=False))
    assert not _prova(Win(fg=20, concede=False))


def test_mai_su_finestre_elevate():
    w = Win(fg=20)
    assert not _prova(w, elevata=lambda h: h == 10) and w.chiamate == []
    assert not _prova(w, elevata=lambda h: h == 20) and w.chiamate == []
    assert not _prova(w, hwnd=0)
