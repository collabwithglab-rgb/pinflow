"""Che cosa può uscire dal PC. L'unico posto dove si decide: chi manda qualcosa online chiede qui.

`solo_pc` («Tutto sul PC») vince su tutto. Se è spento valgono le scelte una per una:
`groq` la voce quando il PC è sotto sforzo, `audio_privato` la stessa cosa anche per le domande riservate,
`groq_testo` le frasi da correggere e riscrivere, `voce_privato` chi legge le risposte riservate (voce_risposta.py)."""
from urllib.parse import urlsplit

from pinflow import estensione, impostazioni

__all__ = ["NON_ORA", "agente", "audio", "motore_ammesso", "pezzi", "solo_pc", "testo"]

NON_ORA = "«Tutto sul PC» è acceso: questo agente lavora online"


def solo_pc(imp: dict | None = None) -> bool:
    return bool((impostazioni.carica() if imp is None else imp).get("solo_pc", False))


def audio(imp: dict, riservata: bool) -> bool:
    """La registrazione può andare a Groq? L'interruttore generale (`groq`) lo guarda anche nuvola.py."""
    return not solo_pc(imp) and (not riservata or bool(imp.get("audio_privato", False)))


def pezzi(imp: dict, agente_acceso: bool) -> bool:
    """Quel che si trascrive MENTRE parli parte prima di sapere per chi è: se può essere per un cervello riservato, vale la sua regola."""
    attivi = (imp.get("agente") or {}).get("attivi") or ()
    return audio(imp, agente_acceso and any(estensione.riservato(c) for c in attivi))


def testo(imp: dict, riservata: bool = False) -> bool:
    """Le frasi da correggere o riscrivere possono andare a Groq?"""
    return not solo_pc(imp) and not riservata and bool(imp.get("groq_testo", True))


def agente(cervello: object, imp: dict | None = None) -> bool:
    """Con «Tutto sul PC» rispondono solo i cervelli che tengono le domande in casa."""
    return estensione.riservato(cervello) or not solo_pc(imp)


def motore_ammesso(url: str, imp: dict | None = None) -> bool:
    """Il «motore locale» è un indirizzo scritto a mano: con «Tutto sul PC» deve essere davvero questo computer."""
    try:
        casa = urlsplit(url).hostname in ("localhost", "127.0.0.1", "::1")
    except ValueError:
        casa = False
    return casa or not solo_pc(imp)
