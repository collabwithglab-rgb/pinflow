"""snippet vocali. Dici la frase chiave da sola e al suo posto va il testo lungo salvato.

Dentro un discorso la stessa frase resta testo normale: scatta solo se la dettatura intera coincide con la frase.
Whisper sulle frasi corte sbaglia spesso un dettaglio («firma mail» ➜ «firma e-mail»): vale anche una dettatura quasi
uguale (SOGLIA sulla frase intera), mai una frase che ne contiene un'altra. Mai testi nei log.
"""
import difflib
import re

__all__ = ["SOGLIA", "chiave", "trova"]

SOGLIA = 0.9  # somiglianza minima tra la dettatura intera e la frase salvata («firma e mail» / «firma mail» = 0,91)

_APICI = re.compile(r"[\"'«»“”„‘’`´]")
_NON_PAROLA = re.compile(r"[^\w\s]|_", re.UNICODE)


def chiave(testo: str) -> str:
    """Forma confrontabile: minuscolo, senza punteggiatura né virgolette, spazi compattati, accenti tenuti."""
    senza_apici = _APICI.sub("", str(testo or "").lower())
    return " ".join(_NON_PAROLA.sub(" ", senza_apici).split())


def trova(testo: str, voci) -> str | None:
    """Il testo dello snippet se la dettatura intera è una frase salvata (uguale o quasi), altrimenti None."""
    k = chiave(testo)
    if not k:
        return None
    meglio, quanto = None, 0.0
    for v in voci or ():
        if not isinstance(v, dict) or not v.get("testo"):
            continue
        kv = chiave(v.get("dico"))
        if kv == k:
            return str(v["testo"])
        r = difflib.SequenceMatcher(None, kv, k).ratio() if kv else 0.0
        if r > quanto:
            meglio, quanto = str(v["testo"]), r
    return meglio if quanto >= SOGLIA else None
