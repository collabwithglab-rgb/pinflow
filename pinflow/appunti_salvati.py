"""gli appunti tornano com'erano dopo che la dettatura è stata incollata.

`salva` legge TUTTI i formati in memoria (testo, immagini DIB, HTML, RTF, formati registrati). Se ce n'è uno che non si può
rimettere identico (lista di file CF_HDROP, bitmap/metafile a handle senza DIB, formati a rendering ritardato illeggibili)
il salvataggio è «incompleto»: chi chiama NON deve toccare gli appunti. Si ripristina solo se nel frattempo nessuno ha
copiato altro (numero di sequenza degli appunti), così una copia dell'utente non viene mai sovrascritta.
08/12 (scelta dell'utente): dettatura, snippet, riscritture e Ctrl+Alt+V non lo usano più, il testo scritto resta negli
appunti (`scrivi.RIPRISTINA_APPUNTI` spento). Lo usa ancora la cattura della selezione (P, R).
"""
import contextlib
import logging
import time
from collections.abc import Callable

__all__ = ["ATTESA_INCOLLA_S", "ATTESA_STORICO_S", "Salvataggio", "copia_e_ripristina", "incolla_e_ripristina", "ripristina", "salva"]

log = logging.getLogger("pinflow")

ATTESA_INCOLLA_S = 0.25  # l'app che riceve Ctrl+V legge gli appunti in ritardo (Blocco note, app dello Store)
ATTESA_STORICO_S = 0.15  # testo già scritto: basta che Win+V lo registri prima di rimettere il resto
# Formati che Windows ricostruisce da soli quando c'è l'originale: si saltano (CF_TEXT, CF_OEMTEXT, CF_BITMAP, CF_PALETTE)
_DERIVATI = {1: {13}, 7: {13}, 2: {8, 17}, 9: {8, 17}}


class Salvataggio:
    """Contenuto degli appunti: [(formato, dati)] e se è completo (rimettibile identico)."""

    def __init__(self, formati: list[tuple[int, object]], completo: bool) -> None:
        self.formati, self.completo = formati, completo


def _apri(clip_mod, dormi: Callable[[float], None]) -> bool:
    """Apre gli appunti (5 tentativi); True se aperti."""
    for _ in range(5):
        try:
            clip_mod.OpenClipboard()
            return True
        except Exception:
            dormi(0.03)
    return False


def _chiudi(clip_mod) -> None:
    with contextlib.suppress(Exception):  # voluto: già chiusa o mai aperta
        clip_mod.CloseClipboard()


def _sequenza(clip_mod) -> int | None:
    f = getattr(clip_mod, "GetClipboardSequenceNumber", None)
    try:
        return int(f()) if f else None
    except Exception:
        return None


def _modulo(clip_mod):
    if clip_mod is not None:
        return clip_mod
    import win32clipboard

    return win32clipboard


def salva(clip_mod=None, dormi: Callable[[float], None] = time.sleep) -> Salvataggio | None:
    """None = modulo appunti non disponibile (si lavora come prima, senza ripristino). Altrimenti il salvataggio."""
    try:
        clip_mod = _modulo(clip_mod)
    except ImportError:
        return None
    if not (hasattr(clip_mod, "EnumClipboardFormats") and hasattr(clip_mod, "GetClipboardData")):
        return None
    if not _apri(clip_mod, dormi):
        return Salvataggio([], False)  # appunti tenuti da un'altra app: meglio non toccarli
    try:
        formati, f = [], 0
        while True:
            f = clip_mod.EnumClipboardFormats(f)
            if not f:
                break
            formati.append(f)
        presenti, dati, completo = set(formati), [], True
        for f in formati:
            if f in _DERIVATI and _DERIVATI[f] & presenti:
                continue
            try:
                v = clip_mod.GetClipboardData(f)
            except Exception:
                completo = False
                continue
            if isinstance(v, (bytes, bytearray, str)):
                dati.append((f, bytes(v) if isinstance(v, bytearray) else v))
            else:
                completo = False  # tupla di file, handle GDI: non si rimette identico
        return Salvataggio(dati, completo)
    except Exception:
        log.info("appunti: lettura non riuscita, resteranno intatti")
        return Salvataggio([], False)
    finally:
        _chiudi(clip_mod)


def ripristina(salvato: Salvataggio, clip_mod, seq_atteso: int | None = None, dormi: Callable[[float], None] = time.sleep) -> bool:
    """Rimette il contenuto salvato. Non lo fa se dopo la nostra copia qualcun altro ha copiato (sequenza diversa)."""
    if seq_atteso is not None:
        ora = _sequenza(clip_mod)
        if ora is not None and ora != seq_atteso:
            return False
    if not _apri(clip_mod, dormi):
        return False
    try:
        clip_mod.EmptyClipboard()
        for fmt, val in salvato.formati:
            with contextlib.suppress(Exception):  # un formato che non torna non deve far perdere gli altri
                clip_mod.SetClipboardData(fmt, val)
        return True
    except Exception:
        return False
    finally:
        _chiudi(clip_mod)


def incolla_e_ripristina(testo: str, salvato: Salvataggio | None, copia: Callable[..., bool], incolla: Callable[[], bool],
                         clip_mod=None, dormi: Callable[[float], None] = time.sleep, attesa_s: float = ATTESA_INCOLLA_S) -> str:
    """Copia, incolla (Ctrl+V), poi rimette gli appunti di prima. Restituisce 'scritto' o 'appunti'.

    Se la copia o l'incolla falliscono il testo resta negli appunti apposta (stato 'appunti'): niente ripristino,
    l'utente deve poterlo incollare a mano. Eccezione: copia fallita con un salvataggio completo, si rimette il vecchio.
    """
    if not copia(testo, clip_mod=clip_mod):
        if salvato is not None and salvato.completo:
            ripristina(salvato, _modulo(clip_mod), None, dormi)
        return "appunti"
    if not incolla():
        return "appunti"
    if salvato is not None and salvato.completo:
        m = _modulo(clip_mod)
        seq = _sequenza(m)
        dormi(attesa_s)
        ripristina(salvato, m, seq, dormi)
    return "scritto"


def copia_e_ripristina(testo: str, copia: Callable[..., bool], clip_mod=None, dormi: Callable[[float], None] = time.sleep,
                       attesa_s: float = ATTESA_STORICO_S) -> None:
    """Testo già scritto: lo lascia un attimo negli appunti (Win+V lo ritrova) e rimette quelli di prima.

    Appunti con formati non rimettibili (file, immagini a handle) o illeggibili: restano intatti, nessuna copia.
    Modulo senza API di lettura (test): come prima, il testo resta negli appunti.
    """
    salvato = salva(clip_mod, dormi)
    if salvato is None:
        copia(testo, clip_mod=clip_mod)
        return
    if not salvato.completo:
        log.info("appunti: formati non ripristinabili, lasciati intatti (la dettatura non è in Win+V)")
        return
    m = _modulo(clip_mod)
    if not copia(testo, clip_mod=clip_mod):
        ripristina(salvato, m, None, dormi)
        return
    seq = _sequenza(m)
    dormi(attesa_s)
    ripristina(salvato, m, seq, dormi)
