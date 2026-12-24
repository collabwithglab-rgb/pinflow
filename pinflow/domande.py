"""il punto interrogativo che Whisper a volte non mette.

Nelle domande all'agente la correzione AI non passa (lo decide app_lavoro), quindi qui c'è una regola fissa, senza modelli
né rete: una frase che finisce col punto (o senza niente) diventa domanda se comincia come una domanda («chi», «cosa»,
«quando», «puoi», «mi dici»…) o finisce con «no», «vero», «giusto». Prudente: «come», «quando», «dove», «perché» e «se»
con una virgola dentro di solito aprono una frase che afferma o chiede di fare («Quando arrivo, chiamami.»): restano così.
"""
import re

__all__ = ["INIZI", "metti_punti"]

INIZI = ("chi", "che cosa", "cosa", "cos'è", "come mai", "perché", "perchè", "quanto", "quanti", "quante", "quanta", "quale",
         "quali", "qual", "dove", "quando", "come", "puoi", "potresti", "riesci", "sai", "mi sai", "mi dici", "mi puoi",
         "mi potresti", "c'è", "ci sono", "secondo te", "è vero", "vuoi", "ti va", "che ne pensi", "che dici", "è possibile",
         "posso", "conviene", "hai visto", "hai sentito", "ti ricordi", "ricordi")
CON_VIRGOLA_NO = ("come", "quando", "dove", "perché", "perchè", "se")
FINALI = ("no", "vero", "giusto", "o no", "oppure no")
_FRASE = re.compile(r"[^.!?…]+[.!?…]*")


def _domanda(frase: str) -> bool:
    f = frase.strip().lower().replace("’", "'")
    parole = re.sub(r"[^\w' ]+", " ", f).split()
    if not parole:
        return False
    inizio = " ".join(parole)
    for p in INIZI:
        if inizio == p or inizio.startswith(p + " ") or (p.endswith("'è") and inizio.startswith(p)):
            primo = p.split()[0]
            return not ("," in f and primo in CON_VIRGOLA_NO)
    return any(inizio.endswith(" " + fine) for fine in FINALI) and "," in f


def metti_punti(testo: str) -> str:
    """Testo con «?» al posto del punto finale delle frasi che sono domande. Il resto non cambia."""
    pezzi = []
    for frase in _FRASE.findall(testo or ""):
        corpo = frase.rstrip()
        spazio = frase[len(corpo):]
        nudo = corpo.rstrip(".")
        if corpo.endswith(("?", "!", "…")) or corpo.endswith("..") or not _domanda(nudo):
            pezzi.append(frase)
        else:
            pezzi.append(nudo + "?" + spazio)
    return "".join(pezzi) if pezzi else testo
