"""comandi a voce a fine frase («premi invio») e annulla della correzione AI.

W2: la frase di comando si riconosce sul testo grezzo, PRIMA della correzione (che non può mangiarla), si toglie e dopo
l'incolla si preme Invio. W1: dell'ultima dettatura si ricordano grezzo e corretto; `annulla` seleziona all'indietro il
testo appena scritto (Shift+Freccia sinistra) e ci riscrive sopra il grezzo. Ctrl+Z è scartato: le app lo annullano a
pezzi o a parole diverse da come SendInput ha scritto. Se la finestra è cambiata, è passato troppo tempo o è partito
Invio, il grezzo va solo negli appunti. W10: dopo una riscrittura della selezione (`nota_esatta`) l'annulla rimette il
testo originale con `scrivi_esatto` (a capo compresi); si seleziona all'indietro solo un testo riscritto di una riga
sola e senza caratteri che il cursore salta a gruppi (emoji, accenti combinati), se no l'originale va negli appunti.
Nessun testo nei log."""
import ctypes
import logging
import re
import time
import unicodedata

from pinflow import scrivi, scrivi_esatto
from pinflow.tasto import INPUT, INPUT_KEYBOARD, KEYBDINPUT, KEYEVENTF_KEYUP

__all__ = ["FINESTRA_ANNULLA_S", "INVIO_A_VOCE", "MAX_CARATTERI", "annulla", "estrai_invio", "nota_esatta", "nota_ultima",
           "passi_cursore", "premi_invio", "seleziona_indietro"]

log = logging.getLogger("pinflow")
INVIO_A_VOCE = True  # default; l'app legge imp.get("invio_a_voce", INVIO_A_VOCE) (serve la chiave in impostazioni.py)
FINESTRA_ANNULLA_S = 90.0  # oltre, il cursore può essere altrove: solo appunti
MAX_CARATTERI = 3000
VK_RETURN, VK_SHIFT_SX, VK_LEFT = 0x0D, 0xA0, 0x25

_PUNTI = ".,;:!?…"
_CODA = " \t" + _PUNTI + "\"'«»“”‘’-–—"
_TASTO = r"(?:il\s+tasto\s+|l['’]\s*)?[\"'«“]?(?:invio|enter)"
_FORTE = rf"(?:e\s+(?:poi\s+)?)?(?:premi|premere|pigia|schiaccia|manda|mandare|dai|fai|dà)[\s,]+{_TASTO}"
_FORTE_EN = r"(?:and\s+(?:then\s+)?)?(?:press|hit)[\s,]+(?:the\s+)?[\"'“]?(?:enter|return)(?:[\"'”]?\s+key)?"
_DEBOLE = r"(?:e\s+)?(?:invia|invio|enter)"  # ambigue nel discorso: valgono solo dopo un confine di frase
_RE_FORTE = re.compile(rf"(?:^|(?<=[\s{re.escape(_PUNTI)}]))(?P<c>{_FORTE}|{_FORTE_EN})$", re.IGNORECASE)
_RE_DEBOLE = re.compile(rf"(?:^|(?<=[{re.escape(_PUNTI)}])\s*)(?P<c>{_DEBOLE})$", re.IGNORECASE)


def estrai_invio(grezzo: str) -> tuple[str, bool]:
    """(testo_senza_comando, c_era). Solo a fine frase: «premi invio per…» a metà non scatta mai."""
    s = (grezzo or "").strip().rstrip(_CODA)
    for rx in (_RE_FORTE, _RE_DEBOLE):
        m = rx.search(s)
        if m:
            return s[: m.start("c")].rstrip(" \t,;:-–—").strip(), True
    return (grezzo or "").strip(), False


def _tasti(lib, sequenza: list[tuple[int, bool]]) -> bool:
    eventi = (INPUT * len(sequenza))()
    for i, (vk, su) in enumerate(sequenza):
        eventi[i].type = INPUT_KEYBOARD
        eventi[i].ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=KEYEVENTF_KEYUP if su else 0, time=0, dwExtraInfo=0)
    return int(lib.SendInput(len(sequenza), eventi, ctypes.sizeof(INPUT))) == len(sequenza)


def premi_invio(hwnd: int = 0, user32=None, dormi=time.sleep) -> bool:
    """Invio nella finestra attiva, solo se è ancora quella della dettatura (hwnd=0: nessun controllo)."""
    lib = user32 if user32 is not None else scrivi._user32
    if lib is None:
        return False
    if hwnd and int(lib.GetForegroundWindow() or 0) != hwnd:
        return False
    dormi(0.12)  # lascia all'app il tempo di elaborare il testo appena scritto
    return _tasti(lib, [(VK_RETURN, False), (VK_RETURN, True)])


def seleziona_indietro(n: int, user32=None) -> bool:
    """Shift+Freccia sinistra n volte, a blocchi: il testo appena scritto resta selezionato."""
    lib = user32 if user32 is not None else scrivi._user32
    if lib is None or n <= 0:
        return False
    while n > 0:
        k, n = min(200, n), n - min(200, n)
        seq = [(VK_SHIFT_SX, False)] + [(VK_LEFT, s) for _ in range(k) for s in (False, True)] + [(VK_SHIFT_SX, True)]
        if not _tasti(lib, seq):
            return False
        time.sleep(0.002)
    return True


def nota_ultima(app, grezzo: str | None, finale: str, esito: str, hwnd: int, invio: bool = False) -> None:
    """Ricorda l'ultima dettatura scritta: serve a `annulla`. grezzo=None se la correzione non ha cambiato niente."""
    app.ultima_dettatura = {"grezzo": grezzo, "finale": finale, "esito": esito, "hwnd": int(hwnd or 0), "invio": bool(invio),
                            "quando": time.monotonic()}


def nota_esatta(app, originale: str, scritto: str, esito: str, hwnd: int) -> None:
    """W10: ricorda la selezione sostituita. Chiavi diverse da grezzo/finale: l'annulla di una riscrittura non insegna
    niente al dizionario (W7) e «incolla l'ultima» prende il testo dalla cronologia."""
    app.ultima_dettatura = {"esatto": True, "originale": originale, "scritto": scrivi_esatto.normalizza_a_capo(scritto),
                            "esito": esito, "hwnd": int(hwnd or 0), "quando": time.monotonic()}


def passi_cursore(testo: str) -> int:
    """Quante Shift+Freccia sinistra coprono `testo` appena incollato; 0 = non si può sapere con certezza."""
    if not testo or "\n" in testo or "\r" in testo:
        return 0  # più righe: alcune app contano l'a capo come due passi, altre come uno
    for c in testo:
        if ord(c) > 0xFFFF or c in "\u200d\ufe0e\ufe0f" or unicodedata.combining(c):
            return 0  # emoji e accenti combinati: il cursore li salta a gruppi
    return len(testo)


def _annulla_esatto(app, u: dict) -> str:
    originale, scritto = u.get("originale"), u.get("scritto")
    if not originale or not scritto:
        return "niente"
    recente = time.monotonic() - float(u["quando"]) <= FINESTRA_ANNULLA_S
    hwnd, passi = int(app._fn_finestra() or 0), passi_cursore(scritto)
    if u["esito"] == "scritto" and recente and hwnd and hwnd == u["hwnd"] and 0 < passi <= MAX_CARATTERI:
        fn_sel = getattr(app, "_fn_seleziona", seleziona_indietro)
        fn_inc = getattr(app, "_fn_incolla_esatto", None) or scrivi_esatto.incolla_esatto
        if fn_sel(passi) and fn_inc(originale, hwnd) == "scritto":
            u["scritto"], u["originale"] = originale, None  # un secondo annulla non fa nulla
            log.info("riscrivi: annullato, testo originale rimesso")
            return "sostituito"
    if app._fn_copia(originale):  # caso dubbio: l'originale solo negli appunti, la finestra non si tocca
        log.info("riscrivi: testo originale negli appunti")
        return "appunti"
    return "niente"


def annulla(app) -> str:
    """W1. 'sostituito' (grezzo al posto del corretto), 'appunti' (grezzo solo negli appunti), 'niente' (nulla da fare)."""
    u = getattr(app, "ultima_dettatura", None)
    if u and u.get("esatto"):
        return _annulla_esatto(app, u)
    if not u or not u.get("grezzo") or not u.get("finale"):
        return "niente"
    grezzo = u["grezzo"]
    scritto = u["esito"] == "scritto" and not u.get("invio")
    recente = time.monotonic() - float(u["quando"]) <= FINESTRA_ANNULLA_S
    hwnd = int(app._fn_finestra() or 0)
    lungo = len(u["finale"]) + 1  # scrivi_testo aggiunge lo spazio finale
    if scritto and recente and hwnd and hwnd == u["hwnd"] and lungo <= MAX_CARATTERI:
        fn_sel = getattr(app, "_fn_seleziona", seleziona_indietro)
        if fn_sel(lungo) and app._fn_scrivi(grezzo, hwnd) == "scritto":
            u["finale"], u["grezzo"] = grezzo, None  # un secondo annulla non fa nulla
            log.info("dettatura: correzione annullata, testo grezzo rimesso")
            return "sostituito"
    if app._fn_copia(grezzo):
        log.info("dettatura: testo grezzo negli appunti")
        return "appunti"
    return "niente"
