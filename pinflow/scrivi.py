"""scrittura diretta UTF-16 con SendInput e ripiego sugli appunti, visibili in Win+V ma mai nel cloud."""
import contextlib
import ctypes
import ctypes.wintypes as wt
import sys
import time
from collections.abc import Callable

from pinflow import appunti_salvati
from pinflow.finestra_bloccata import riporta_su_windows
from pinflow.tasto import INPUT, INPUT_KEYBOARD, KEYBDINPUT, KEYEVENTF_KEYUP

__all__ = [
    "CLASSI_INCOLLA",
    "CLASSI_SENZA_TESTO",
    "FORMATI_ESCLUSIONE_APPUNTI",
    "KEYEVENTF_UNICODE",
    "MAX_ATTESA_MOD_S",
    "MAX_UNITA_BLOCCO",
    "MODIFICATORI_VK",
    "PAUSA_BLOCCO_PIANO_S",
    "RIPRISTINA_APPUNTI",
    "UNITA_BLOCCO_PIANO",
    "copia_negli_appunti",
    "costruisci_eventi_unicode",
    "finestra_attiva",
    "finestra_elevata",
    "scrivi_testo",
    "testo_in_utf16",
]

KEYEVENTF_UNICODE = 0x0004
MAX_UNITA_BLOCCO = 64  # 64 unità UTF-16 = 128 eventi INPUT per blocco
# riscontro 8): Blocco note e app dello Store con appunti non rimettibili (file, immagini a handle) niente Ctrl+V,
# quindi tasti simulati, ma piano: 4 unità (8 eventi) per blocco e 8 ms tra un blocco e l'altro, ~500 lettere al secondo
UNITA_BLOCCO_PIANO = 4
PAUSA_BLOCCO_PIANO_S = 0.008
MAX_ATTESA_MOD_S = 2.0

MODIFICATORI_VK = (
    0x10,  # VK_SHIFT
    0xA0,  # VK_LSHIFT
    0xA1,  # VK_RSHIFT
    0x11,  # VK_CONTROL
    0xA2,  # VK_LCONTROL
    0xA3,  # VK_RCONTROL
    0x12,  # VK_MENU (Alt)
    0xA4,  # VK_LMENU
    0xA5,  # VK_RMENU (AltGr)
    0x5B,  # VK_LWIN
    0x5C,  # VK_RWIN
)

FORMATI_ESCLUSIONE_APPUNTI = ("CanUploadToCloudClipboard",)  # scelta utente la dettatura si ritrova in Win+V
# scelta dell'utente: torna il 04/11, il testo dettato RESTA negli appunti (Ctrl+V lo reincolla, Win+V lo ritrova).
# W4 (`appunti_salvati`: gli appunti di prima rimessi dopo 0,15-0,25 s) resta qui sotto, spento da questa costante
RIPRISTINA_APPUNTI = False
CLASSI_SENZA_TESTO = ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd")  # desktop e barra delle applicazioni
# il Blocco note di Windows 11 e le app dello Store perdono i tasti simulati a raffica (di ogni blocco da 64
# arrivavano solo le prime lettere, provato dall'utente): lì il testo si incolla in un colpo solo con Ctrl+V
CLASSI_INCOLLA = ("Notepad", "ApplicationFrameWindow", "Windows.UI.Core.CoreWindow")
VK_CONTROL_SX, VK_V = 0xA2, 0x56

_user32 = _kernel32 = _advapi32 = None
if sys.platform == "win32":
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.GetForegroundWindow.argtypes = []
    _user32.GetForegroundWindow.restype = wt.HWND
    _user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    _user32.GetAsyncKeyState.restype = wt.SHORT
    _user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    _user32.SendInput.restype = wt.UINT
    _user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    _user32.GetWindowThreadProcessId.restype = wt.DWORD
    _user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    _user32.GetClassNameW.restype = ctypes.c_int
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    _kernel32.OpenProcess.restype = wt.HANDLE
    _kernel32.CloseHandle.argtypes = [wt.HANDLE]
    _kernel32.CloseHandle.restype = wt.BOOL
    _advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    _advapi32.OpenProcessToken.argtypes = [wt.HANDLE, wt.DWORD, ctypes.POINTER(wt.HANDLE)]
    _advapi32.OpenProcessToken.restype = wt.BOOL
    _advapi32.GetTokenInformation.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD)]
    _advapi32.GetTokenInformation.restype = wt.BOOL


def finestra_attiva(user32=None) -> int:
    """Restituisce l'HWND della finestra attualmente in primo piano."""
    lib = user32 if user32 is not None else _user32
    if lib is None:
        return 0
    return int(lib.GetForegroundWindow() or 0)


def testo_in_utf16(testo: str) -> list[int]:
    """Converte il testo in unità UTF-16LE a 16 bit (coppie surrogate comprese)."""
    raw = testo.encode("utf-16-le")
    return [int.from_bytes(raw[i : i + 2], "little") for i in range(0, len(raw), 2)]


def costruisci_eventi_unicode(unita_utf16: list[int]) -> ctypes.Array:
    """Costruisce l'array di INPUT KEYEVENTF_UNICODE (giù + su per ogni unità UTF-16)."""
    n = len(unita_utf16) * 2
    arr = (INPUT * n)()
    for idx, code_unit in enumerate(unita_utf16):
        j = idx * 2
        arr[j].type = INPUT_KEYBOARD
        arr[j].ki = KEYBDINPUT(wVk=0, wScan=code_unit, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0)
        arr[j + 1].type = INPUT_KEYBOARD
        arr[j + 1].ki = KEYBDINPUT(
            wVk=0,
            wScan=code_unit,
            dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP,
            time=0,
            dwExtraInfo=0,
        )
    return arr


def _modificatori_premuti(lib) -> bool:
    return any(lib.GetAsyncKeyState(vk) & 0x8000 for vk in MODIFICATORI_VK)


def copia_negli_appunti(testo: str, clip_mod=None, dormi: Callable[[float], None] = time.sleep) -> bool:
    """Copia il testo negli appunti: Win+V lo ritrova, gli appunti cloud no."""
    if clip_mod is None:
        import win32clipboard as clip_mod  # type: ignore[no-redef]
    cf_unicode = getattr(clip_mod, "CF_UNICODETEXT", 13)

    for tentativo in range(5):  # un'altra app può tenere aperti gli appunti per un attimo
        aperto = False
        try:
            clip_mod.OpenClipboard()
            aperto = True
            clip_mod.EmptyClipboard()
            clip_mod.SetClipboardData(cf_unicode, testo)
            zero_dword = (0).to_bytes(4, "little")
            for nome_fmt in FORMATI_ESCLUSIONE_APPUNTI:
                clip_mod.SetClipboardData(clip_mod.RegisterClipboardFormat(nome_fmt), zero_dword)
            return True
        except Exception:
            if tentativo == 4:
                return False
        finally:
            if aperto:
                with contextlib.suppress(Exception):  # voluto: clipboard già chiusa o non aperta
                    clip_mod.CloseClipboard()
        dormi(0.03)
    return False


def _classe(hwnd: int) -> str:
    nome = ctypes.create_unicode_buffer(64)
    _user32.GetClassNameW(hwnd, nome, 64)
    return nome.value


def _incolla(lib) -> bool:
    """Ctrl+V: 4 eventi soli, nessuna app li perde."""
    eventi = (INPUT * 4)()
    for i, (vk, su) in enumerate(((VK_CONTROL_SX, False), (VK_V, False), (VK_V, True), (VK_CONTROL_SX, True))):
        eventi[i].type = INPUT_KEYBOARD
        eventi[i].ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=KEYEVENTF_KEYUP if su else 0, time=0, dwExtraInfo=0)
    return int(lib.SendInput(4, eventi, ctypes.sizeof(INPUT))) == 4


def _senza_testo(hwnd: int) -> bool:
    """Il desktop o la barra delle applicazioni: lì il testo si perderebbe di sicuro, e sul desktop selezionerebbe le icone."""
    nome = ctypes.create_unicode_buffer(64)
    _user32.GetClassNameW(hwnd, nome, 64)
    return nome.value in CLASSI_SENZA_TESTO


def finestra_elevata(hwnd: int) -> bool:
    """Vero se la finestra è da amministratore: lì SendInput fallisce in silenzio e il testo andrebbe perso.

    Se non si riesce a leggere il processo si risponde vero: meglio gli appunti che un testo sparito.
    """
    if _user32 is None or _kernel32 is None or _advapi32 is None:
        return False
    pid = wt.DWORD(0)
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    processo = _kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not processo:
        return True
    token = wt.HANDLE()
    try:
        if not _advapi32.OpenProcessToken(processo, 0x0008, ctypes.byref(token)):  # TOKEN_QUERY
            return True
        try:
            elevato, letti = wt.DWORD(0), wt.DWORD(0)
            ok = _advapi32.GetTokenInformation(token, 20, ctypes.byref(elevato), 4, ctypes.byref(letti))  # TokenElevation
            return not ok or bool(elevato.value)
        finally:
            _kernel32.CloseHandle(token)
    finally:
        _kernel32.CloseHandle(processo)


def _scrivi_piano(lib, unita: list[int], dormi: Callable[[float], None]) -> bool:
    """Tasti simulati a blocchi piccoli con una pausa: per le finestre che perdono la raffica. Una coppia surrogata
    (emoji) non si spezza mai tra due blocchi. Falso se SendInput non li prende tutti."""
    dim_input, inizio = ctypes.sizeof(INPUT), 0
    while inizio < len(unita):
        fine = inizio + UNITA_BLOCCO_PIANO
        if fine < len(unita) and 0xD800 <= unita[fine - 1] <= 0xDBFF:
            fine += 1
        arr = costruisci_eventi_unicode(unita[inizio:fine])
        if int(lib.SendInput(len(arr), arr, dim_input)) != len(arr):
            return False
        inizio = fine
        if inizio < len(unita):
            dormi(PAUSA_BLOCCO_PIANO_S)
    return True


def scrivi_testo(
    testo: str,
    hwnd_atteso: int,
    user32=None,
    clip_mod=None,
    orologio: Callable[[], float] = time.monotonic,
    dormi: Callable[[float], None] = time.sleep,
    ripristina: bool | None = None,
) -> str:
    """Scrive il testo con spazio finale via SendInput UNICODE e lo lascia negli appunti.

    Da fuori non si può sapere se la finestra aveva davvero un campo di testo: così c'è sempre Ctrl+V, e Win+V lo ritrova.
    Scelta dell'utente 04/11, tornata l'08/12 (`RIPRISTINA_APPUNTI` spento): in ogni via il testo dettato resta negli
    appunti; quello che c'era prima si ritrova in Win+V, non torna da solo. `ripristina` (None = `RIPRISTINA_APPUNTI`):
    True = W4, appunti di prima rimessi (lo chiede `scrivi_esatto`, che non è una dettatura).
    Restituisce 'scritto', 'appunti' oppure 'vuoto'.
    """
    pulito = (testo or "").replace("\r", " ").replace("\n", " ").strip()
    if not pulito:
        return "vuoto"
    da_scrivere = pulito + " "
    lib = user32 if user32 is not None else _user32
    if lib is None:
        return "appunti" if copia_negli_appunti(da_scrivere, clip_mod=clip_mod) else "fallita"
    w4 = RIPRISTINA_APPUNTI if ripristina is None else ripristina

    # 1. Attende fino a 2 s che Ctrl, Shift, Alt, Win siano rilasciati
    t0 = orologio()
    while _modificatori_premuti(lib):
        if orologio() - t0 >= MAX_ATTESA_MOD_S:
            return "appunti" if copia_negli_appunti(da_scrivere, clip_mod=clip_mod) else "fallita"
        dormi(0.015)

    # 2. Controlla che la finestra in primo piano sia ancora quella salvata alla pressione
    hwnd_ora = int(lib.GetForegroundWindow() or 0)
    if lib is _user32 and hwnd_atteso and hwnd_ora != hwnd_atteso and riporta_su_windows(hwnd_atteso, finestra_elevata):
        hwnd_ora = int(lib.GetForegroundWindow() or 0)  # il fuoco è tornato dov'era alla pressione di Ctrl+Alt
    if not hwnd_atteso or hwnd_ora != hwnd_atteso or (lib is _user32 and (finestra_elevata(hwnd_ora) or _senza_testo(hwnd_ora))):
        return "appunti" if copia_negli_appunti(da_scrivere, clip_mod=clip_mod) else "fallita"

    # 3a. Finestre che perdono i tasti a raffica: appunti + Ctrl+V
    if lib is _user32 and _classe(hwnd_ora) in CLASSI_INCOLLA:
        # appunti col testo dettato e Ctrl+V, niente da rimettere (salvato None), anche con file negli appunti.
        # Solo con W4 acceso: gli appunti di prima tornano dopo l'incolla; se non si possono rimettere identici (file,
        # immagini a handle) non si toccano e si scrive coi tasti simulati, a blocchi piccoli (G2)
        salvato = appunti_salvati.salva(clip_mod, dormi) if w4 else None
        if salvato is None or salvato.completo:
            return appunti_salvati.incolla_e_ripristina(da_scrivere, salvato, copia_negli_appunti, lambda: _incolla(lib), clip_mod, dormi)
        if not _scrivi_piano(lib, testo_in_utf16(da_scrivere), dormi):  # G2: a raffica perderebbe le lettere
            return "appunti" if copia_negli_appunti(da_scrivere, clip_mod=clip_mod) else "fallita"
        appunti_salvati.copia_e_ripristina(da_scrivere, copia_negli_appunti, clip_mod, dormi)  # appunti non rimettibili: intatti
        return "scritto"

    # 3. Invia le unità UTF-16 a blocchi con SendInput
    unita = testo_in_utf16(da_scrivere)
    dim_input = ctypes.sizeof(INPUT)
    for inizio in range(0, len(unita), MAX_UNITA_BLOCCO):
        blocco = unita[inizio : inizio + MAX_UNITA_BLOCCO]
        arr = costruisci_eventi_unicode(blocco)
        attesi = len(arr)
        inviati = int(lib.SendInput(attesi, arr, dim_input))
        if inviati != attesi:
            return "appunti" if copia_negli_appunti(da_scrivere, clip_mod=clip_mod) else "fallita"
        if inizio + MAX_UNITA_BLOCCO < len(unita):
            dormi(0.002)  # lascia respirare l'app che riceve
    if lib is _user32 or clip_mod is not None:
        # il testo è già scritto: se qui non riesce, non è un guasto. resta negli appunti (Ctrl+V, Win+V)
        if w4:  # W4, spento per la dettatura: Win+V lo ritrova, poi tornano gli appunti di prima
            appunti_salvati.copia_e_ripristina(da_scrivere, copia_negli_appunti, clip_mod, dormi)
        else:
            copia_negli_appunti(da_scrivere, clip_mod=clip_mod, dormi=dormi)
    return "scritto"
