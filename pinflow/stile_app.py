"""stile della correzione scelto dal programma in cui scrivi (chat, mail, appunti, codice).

Il programma si riconosce dal nome del file (`whatsapp.exe`), dal titolo della finestra (per i browser e le app dello Store)
e dalla classe della finestra (terminali). L'utente può cambiare lo stile per ogni app dal pannello. Solo in RAM, mai su disco,
mai testi dettati nei log.
"""
import ctypes
import ctypes.wintypes as wt
import re
import sys
import threading
from collections import OrderedDict

from pinflow import cattura_selezione
from pinflow.impostazioni import STILI_VALIDI

__all__ = ["BROWSER", "STILI_VALIDI", "finestra", "per_lavoro", "rifinisci", "scegli", "viste"]

MAX_APP = 12
PER_EXE = {
    **dict.fromkeys(("whatsapp.exe", "telegram.exe", "discord.exe", "slack.exe", "signal.exe", "ms-teams.exe", "teams.exe"), "chat"),
    **dict.fromkeys(("outlook.exe", "olk.exe", "thunderbird.exe", "hxoutlook.exe"), "mail"),
    **dict.fromkeys(("code.exe", "cursor.exe", "windsurf.exe", "pycharm64.exe", "idea64.exe", "devenv.exe", "sublime_text.exe",
                     "notepad++.exe", "windowsterminal.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "conhost.exe",
                     "wezterm-gui.exe", "alacritty.exe", "mintty.exe"), "codice"),
}
BROWSER = ("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe", "arc.exe")
HOST_STORE = ("applicationframehost.exe",)  # le app dello Store (es. WhatsApp) girano dentro questo: conta il titolo
TITOLI_CHAT = re.compile(r"\b(whatsapp|telegram|discord|messenger)\b")
TITOLI_MAIL = re.compile(r"\b(gmail|outlook|posta|proton mail|yahoo mail|libero mail)\b")  # parola intera: «risposta» non è «posta»
SIGLE_COL_PUNTO = ("ecc.", "etc.", "sig.", "dott.", "prof.")  # in chat il punto di una sigla resta
_viste: "OrderedDict[str, str]" = OrderedDict()
_lock = threading.Lock()


_u = _k = None
if sys.platform == "win32":  # istanze private: i tipi impostati qui non toccano le librerie usate dal resto dell'app
    _u, _k = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    _u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    _u.GetWindowThreadProcessId.restype = wt.DWORD
    _u.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    _u.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    _k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    _k.OpenProcess.restype = wt.HANDLE
    _k.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
    _k.QueryFullProcessImageNameW.restype = wt.BOOL
    _k.CloseHandle.argtypes = [wt.HANDLE]


def finestra(hwnd: int) -> tuple[str, str, str]:
    """(nome exe in minuscolo, titolo, classe) della finestra; ('', '', '') se non si può sapere."""
    if _u is None or _k is None or not hwnd:
        return "", "", ""
    exe = ""
    try:
        pid = wt.DWORD(0)
        _u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        h = _k.OpenProcess(0x1000, False, pid.value) if pid.value else None  # PROCESS_QUERY_LIMITED_INFORMATION
        if h:
            try:
                buf, n = ctypes.create_unicode_buffer(520), wt.DWORD(520)
                if _k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                    exe = buf.value.replace("/", "\\").rsplit("\\", 1)[-1].lower()
            finally:
                _k.CloseHandle(h)
        titolo, classe = ctypes.create_unicode_buffer(300), ctypes.create_unicode_buffer(256)
        _u.GetWindowTextW(hwnd, titolo, 300)
        _u.GetClassNameW(hwnd, classe, 256)
        return exe, titolo.value, classe.value
    except Exception:  # noqa: BLE001
        return "", "", ""


def scegli(exe: str, titolo: str, classe: str, mappa_utente: dict | None) -> str:
    """Stile per questa finestra: scelta dell'utente, terminali, tabella interna, titolo (browser/Store), poi «appunti»."""
    exe = (exe or "").lower()
    scelto = (mappa_utente or {}).get(exe)
    if scelto in STILI_VALIDI:
        return scelto
    if classe in cattura_selezione.CLASSI_TERMINALE:
        return "codice"
    if exe in PER_EXE:
        return PER_EXE[exe]
    if exe in BROWSER or exe in HOST_STORE:
        t = (titolo or "").lower()
        if TITOLI_CHAT.search(t):
            return "chat"
        if TITOLI_MAIL.search(t):
            return "mail"
    return "appunti"


def _ricorda(exe: str, stile: str) -> None:
    if not exe:
        return
    with _lock:
        _viste.pop(exe, None)
        _viste[exe] = stile
        while len(_viste) > MAX_APP:
            _viste.popitem(last=False)


def per_lavoro(hwnd: int, imp: dict) -> tuple[str, str]:
    """(stile, exe) per la finestra della dettatura; sempre «appunti» se gli stili per app sono spenti o la finestra è ignota."""
    if not hwnd:
        return "appunti", ""
    exe, titolo, classe = finestra(int(hwnd))
    if not imp.get("stili_app", True):
        return "appunti", exe
    _ricorda(exe, scegli(exe, titolo, classe, None))  # in RAM resta lo stile automatico: la scelta dell'utente si somma dopo
    return scegli(exe, titolo, classe, imp.get("stili_per_app")), exe


def rifinisci(testo: str, stile: str) -> str:
    """Regola fissa, anche con la correzione AI spenta: in chat niente punto finale (mai «...», «…», «?», «!»)."""
    if stile == "chat":
        fine = testo.rstrip()
        if fine.endswith(".") and not fine.endswith("..") and not fine.lower().endswith(SIGLE_COL_PUNTO):
            return fine[:-1].rstrip() if fine[:-1].strip() else testo
    return testo


def viste(mappa_utente: dict | None) -> list[dict]:
    """Per il pannello: le app viste in questa sessione e quelle scelte dall'utente, con lo stile in uso e quello automatico."""
    mappa = {k: v for k, v in (mappa_utente or {}).items() if v in STILI_VALIDI}
    with _lock:
        visto = dict(_viste)
    recenti = list(reversed(visto))
    nomi = list(dict.fromkeys(recenti + [k for k in mappa if k not in recenti]))
    out = []
    for n in nomi:
        auto = visto.get(n) or scegli(n, "", "", None)
        out.append({"app": n, "stile": mappa.get(n, auto), "automatico": auto, "scelto": n in mappa})
    return out
