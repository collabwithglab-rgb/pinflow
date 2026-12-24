"""macchina a stati pura per il tasto Push-to-Talk e polling GetAsyncKeyState."""
import ctypes
import ctypes.wintypes as wt
import logging
import sys
import threading
import time
from collections.abc import Callable

__all__ = [
    "ANNULLA",
    "BLOCCA",
    "FERMA",
    "INIZIA",
    "INIZIA_BLOCCA",
    "INTERVALLO_MS",
    "MS_BLOCCO",
    "MS_INIZIA",
    "VK_E8",
    "VK_ESCAPE",
    "VK_LCONTROL",
    "VK_LMENU",
    "VK_LSHIFT",
    "VK_RMENU",
    "Tasto",
    "avvia_ciclo_win32",
    "codici_da_sondare",
    "invia_vk_e8",
    "leggi_premuti_win32",
]

log = logging.getLogger("dettatura")

INIZIA = "INIZIA"
INIZIA_BLOCCA = "INIZIA_BLOCCA"
FERMA = "FERMA"
BLOCCA = "BLOCCA"
ANNULLA = "ANNULLA"

VK_ESCAPE = 0x1B
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_LSHIFT = 0xA0
VK_RSHIFT = 0xA1
VK_LCONTROL = 0xA2
VK_RCONTROL = 0xA3
VK_LMENU = 0xA4
VK_RMENU = 0xA5  # AltGr su tastiera italiana
VK_E8 = 0xE8  # Tasto neutro per impedire l'attivazione dei menu con Alt

MS_INIZIA = 120
MS_BLOCCO = 350
INTERVALLO_MS = 30

_VK_GENERICI = {VK_SHIFT, VK_CONTROL, VK_MENU, VK_E8}
_CODICI_SONDATI = tuple(
    k for k in range(0x01, 0xFF) if k not in (0x01, 0x02, 0x04, VK_SHIFT, VK_CONTROL, VK_MENU, VK_E8)
)

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wt.LONG),
        ("dy", wt.LONG),
        ("mouseData", wt.DWORD),
        ("dwFlags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wt.WORD),
        ("wScan", wt.WORD),
        ("dwFlags", wt.DWORD),
        ("time", wt.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wt.DWORD),
        ("wParamL", wt.WORD),
        ("wParamH", wt.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [
        ("type", wt.DWORD),
        ("u", _INPUT_UNION),
    ]


_user32 = None
if sys.platform == "win32":
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    _user32.GetAsyncKeyState.restype = wt.SHORT
    _user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    _user32.SendInput.restype = wt.UINT


def invia_vk_e8() -> int:
    """Invia una pressione e rilascio del tasto neutro 0xE8 per disinnescare il menu Alt di Windows."""
    if _user32 is None:
        return 0
    eventi = (INPUT * 2)()
    eventi[0].type = INPUT_KEYBOARD
    eventi[0].ki = KEYBDINPUT(wVk=VK_E8, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)
    eventi[1].type = INPUT_KEYBOARD
    eventi[1].ki = KEYBDINPUT(wVk=VK_E8, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)
    return int(_user32.SendInput(2, eventi, ctypes.sizeof(INPUT)))


def leggi_premuti_win32(codici: tuple[int, ...] | frozenset[int] = _CODICI_SONDATI) -> set[int]:
    """Restituisce i codici VK premuti tra quelli chiesti, secondo GetAsyncKeyState."""
    if _user32 is None:
        return set()
    return {vk for vk in codici if _user32.GetAsyncKeyState(vk) & 0x8000}


class Tasto:
    """Macchina a stati pura per il tasto di dettatura, indipendente da Windows."""

    def __init__(
        self,
        combinazione: list[int] | tuple[int, ...] = (VK_LCONTROL, VK_LMENU),
        modo: str = "entrambi",
        su_inizia: Callable[[], object] | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self.combinazione: set[int] = set()
        self.modo: str = "entrambi"
        self.su_inizia = su_inizia
        self._stato: str = "riposo"  # riposo | attesa_inizia | ascolto | bloccato | attendi_rilascio
        self._t_premuto: int = 0
        self._t_inizia: int = 0
        self._combo_rilasciata_in_blocco: bool = False
        self.ignora: frozenset[int] = frozenset()  # A1: P e frecce dell'agente non sono «un'altra scorciatoia»
        self.imposta(combinazione, modo)

    def imposta(self, combinazione: list[int] | tuple[int, ...], modo: str | None = None) -> None:
        """Aggiorna a caldo la combinazione di codici VK e/o il modo (tenuto|tocco|entrambi)."""
        with self._lock:
            pulita = {int(k) for k in combinazione if isinstance(k, int) and 1 <= k <= 0xFE and k != VK_RMENU}
            if pulita:
                self.combinazione = pulita
            if modo in ("tenuto", "tocco", "entrambi"):
                self.modo = modo
            self._reset_interno()

    def _reset_interno(self) -> None:
        self._stato = "riposo"
        self._t_premuto = 0
        self._t_inizia = 0
        self._combo_rilasciata_in_blocco = False

    def ferma_esterno(self) -> None:
        """Riporta la macchina a stati a riposo quando la dettatura viene chiusa dalla UI o per timeout."""
        with self._lock:
            self._stato = "attendi_rilascio"

    def blocca_esterno(self, ora_ms: int = 0) -> None:
        """Registrazione partita da fuori (Shift+P o icona della scheda): Ctrl+Alt la ferma come un tocco."""
        with self._lock:
            self._stato, self._t_inizia, self._combo_rilasciata_in_blocco = "bloccato", ora_ms, True

    def a_riposo(self) -> bool:
        """A riposo basta sondare i tasti della combinazione: è ciò che tiene la CPU quasi a zero."""
        with self._lock:
            return self._stato == "riposo"

    def _avvisa_inizio(self) -> None:
        if self.su_inizia is not None:
            try:
                self.su_inizia()
            except Exception as exc:
                logging.getLogger(__name__).debug("voce_pc tasto su_inizia fallito: %s", type(exc).__name__)

    def passo(self, premuti: set[int], ora_ms: int) -> str | None:
        """Avanza di un passo dato l'insieme dei VK premuti e il tempo monotono in ms."""
        with self._lock:
            effettivi = {int(k) for k in premuti if k not in _VK_GENERICI}

            if VK_ESCAPE in effettivi:
                era_attivo = self._stato in ("ascolto", "bloccato")
                self._stato = "attendi_rilascio" if effettivi else "riposo"
                return ANNULLA if era_attivo else None

            altgr = VK_RMENU in effettivi
            combo_completa = bool(self.combinazione) and self.combinazione.issubset(effettivi) and not altgr
            altri_tasti = effettivi - self.combinazione - self.ignora

            if self._stato == "attendi_rilascio":
                if not effettivi or not self.combinazione.intersection(effettivi):
                    self._reset_interno()
                return None

            if self._stato == "riposo":
                if combo_completa and not altri_tasti:
                    self._stato = "attesa_inizia"
                    self._t_premuto = ora_ms
                return None

            if self._stato == "attesa_inizia":
                if altgr or altri_tasti:
                    self._stato = "attendi_rilascio" if effettivi else "riposo"
                    return None
                if not self.combinazione.intersection(effettivi):
                    # Tocco più rapido di MS_INIZIA e senza altri tasti: è un tocco vero, non una scorciatoia
                    if self.modo == "tenuto":
                        self._stato = "riposo"
                        return None
                    self._stato, self._t_inizia = "bloccato", ora_ms
                    self._combo_rilasciata_in_blocco = True
                    self._avvisa_inizio()
                    return INIZIA_BLOCCA
                if combo_completa and ora_ms - self._t_premuto >= MS_INIZIA:
                    self._stato = "ascolto"
                    self._t_inizia = ora_ms
                    self._avvisa_inizio()
                    return INIZIA
                return None

            if self._stato == "ascolto":
                if altgr or altri_tasti:
                    if (ora_ms - self._t_premuto <= MS_BLOCCO) or (ora_ms - self._t_inizia <= MS_BLOCCO):
                        self._stato = "attendi_rilascio"
                        return ANNULLA
                if not combo_completa:
                    durata = ora_ms - self._t_premuto
                    if self.modo == "tocco":
                        self._stato = "bloccato"
                        self._combo_rilasciata_in_blocco = not bool(self.combinazione.intersection(effettivi))
                        return BLOCCA
                    if durata < MS_BLOCCO:
                        if self.modo == "entrambi":
                            self._stato = "bloccato"
                            self._combo_rilasciata_in_blocco = not bool(self.combinazione.intersection(effettivi))
                            return BLOCCA
                        self._stato = "attendi_rilascio" if effettivi else "riposo"
                        return ANNULLA
                    self._stato = "attendi_rilascio" if effettivi else "riposo"
                    return FERMA
                return None

            if self._stato == "bloccato":
                if not self.combinazione.intersection(effettivi):
                    self._combo_rilasciata_in_blocco = True
                    return None
                if self._combo_rilasciata_in_blocco and combo_completa and not altri_tasti:
                    self._stato = "attendi_rilascio"
                    return FERMA
                return None

            return None


def codici_da_sondare(tasti: list[Tasto]) -> tuple[int, ...] | frozenset[int]:
    """A riposo solo i tasti delle combinazioni; appena una parte, tutti (serve a capire se è una scorciatoia)."""
    if all(t.a_riposo() for t in tasti):
        return frozenset().union(*(t.combinazione for t in tasti))
    return _CODICI_SONDATI


def avvia_ciclo_win32(
    coppie: list[tuple[Tasto, Callable[[str], None]]],
    ferma: threading.Event,
    intervallo_ms: int = INTERVALLO_MS,
) -> threading.Thread:
    """Avvia un thread daemon che campiona GetAsyncKeyState ogni 30 ms per uno o più tasti."""
    tasti = [t for t, _ in coppie]

    def _loop() -> None:
        pausa = max(0.005, intervallo_ms / 1000.0)
        while not ferma.is_set():
            ora_ms = int(time.monotonic() * 1000)
            premuti = leggi_premuti_win32(codici_da_sondare(tasti))
            for tasto, su_evento in coppie:
                ev = tasto.passo(premuti, ora_ms)
                if ev is not None:
                    try:
                        su_evento(ev)
                    except Exception:
                        log.warning("tasto: evento %s fallito", ev, exc_info=True)
            ferma.wait(pausa)

    th = threading.Thread(target=_loop, name="dettatura-tasto", daemon=True)
    th.start()
    return th
