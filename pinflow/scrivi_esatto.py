"""incolla un testo ESATTO, con i suoi a capo: snippet vocali e testo riscritto.

`scrivi.scrivi_testo` toglie gli a capo (in chat un Invio spedirebbe il messaggio a metà) e aggiunge uno spazio: giusto
per la dettatura, sbagliato per un testo salvato dall'utente o una selezione riscritta. Qui il testo passa dagli appunti
con Ctrl+V (un a capo incollato non è un Invio premuto) e poi gli appunti di prima tornano (W4).
Stessi controlli di `scrivi_testo`: modificatori rilasciati, finestra giusta (C1), mai su finestre da amministratore né
sul desktop. Nessun testo nei log.
"""
import time
from collections.abc import Callable

from pinflow import appunti_salvati, scrivi

__all__ = ["incolla_esatto", "normalizza_a_capo"]


def normalizza_a_capo(testo: str) -> str:
    """A capo di Windows (CRLF) e nient'altro: spazi e righe vuote restano, anche in testa e in coda (W10: una selezione
    presa col triplo clic finisce con l'a capo del paragrafo, e senza quello il paragrafo si attaccherebbe al seguente).
    Solo spazi e a capo = testo vuoto."""
    righe = (testo or "").replace("\r\n", "\n").replace("\r", "\n")
    return righe.replace("\n", "\r\n") if righe.strip() else ""


def incolla_esatto(
    testo: str,
    hwnd_atteso: int,
    user32=None,
    clip_mod=None,
    orologio: Callable[[], float] = time.monotonic,
    dormi: Callable[[float], None] = time.sleep,
) -> str:
    """Incolla `testo` così com'è nella finestra `hwnd_atteso`. 'scritto' | 'appunti' | 'fallita' | 'vuoto'.

    'appunti' = il testo non è stato incollato ma è negli appunti (finestra cambiata, da amministratore, desktop).
    """
    pulito = normalizza_a_capo(testo)
    if not pulito:
        return "vuoto"
    lib = user32 if user32 is not None else scrivi._user32

    def _negli_appunti() -> str:
        return "appunti" if scrivi.copia_negli_appunti(pulito, clip_mod=clip_mod) else "fallita"

    if lib is None:
        return _negli_appunti()
    t0 = orologio()
    while scrivi._modificatori_premuti(lib):  # Ctrl o Alt ancora giù: Ctrl+Alt+V non è Incolla
        if orologio() - t0 >= scrivi.MAX_ATTESA_MOD_S:
            return _negli_appunti()
        dormi(0.015)
    reale = lib is scrivi._user32
    ora = int(lib.GetForegroundWindow() or 0)
    if reale and hwnd_atteso and ora != hwnd_atteso and scrivi.riporta_su_windows(hwnd_atteso, scrivi.finestra_elevata):
        ora = int(lib.GetForegroundWindow() or 0)
    if not hwnd_atteso or ora != hwnd_atteso or (reale and (scrivi.finestra_elevata(ora) or scrivi._senza_testo(ora))):
        return _negli_appunti()
    # anche snippet, riscritture e Ctrl+Alt+V lasciano il testo negli appunti (W4 solo con RIPRISTINA_APPUNTI acceso)
    salvato = appunti_salvati.salva(clip_mod, dormi) if scrivi.RIPRISTINA_APPUNTI else None
    if salvato is not None and not salvato.completo:
        if "\n" not in pulito:  # appunti con file o immagini non rimettibili: una riga sola si scrive coi tasti, senza toccarli
            return scrivi.scrivi_testo(pulito, hwnd_atteso, user32, clip_mod, orologio, dormi, ripristina=True)
        salvato = None  # più righe: si incolla lo stesso (coi tasti gli a capo sarebbero Invio), gli appunti di prima si perdono
    return appunti_salvati.incolla_e_ripristina(pulito, salvato, scrivi.copia_negli_appunti, lambda: scrivi._incolla(lib),
                                                clip_mod, dormi)
