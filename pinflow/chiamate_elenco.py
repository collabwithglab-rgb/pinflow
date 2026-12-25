"""l'elenco dei trascritti per la dashboard: quando, con che app, quanto è durata, quante parole per voce.

Il testo delle chiamate non esce mai di qui: si contano le parole e basta. Niente va nei log.
"""
import re
from pathlib import Path

from pinflow import chiamata_nota, vault

__all__ = ["apri", "elenco", "scheda"]

MASSIMO = 20
_CAMPO = re.compile(r'^(app|data|ora|durata): "?([^"\n]*)"?$', re.M)
_RIGA = re.compile(r"^\*\*\[[\d:]+\] (Tu|Altri|You|Others):\*\* (.*)$", re.M)


def scheda(nota: Path) -> dict | None:
    """Solo i dati di testa e i conteggi. None se il file non è un trascritto leggibile."""
    try:
        testo = nota.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    if not testo.startswith("---\ntipo: trascritto chiamata"):
        return None
    testa = testo.split("\n---\n", 1)[0]
    campi = dict(_CAMPO.findall(testa))
    parole = {"Tu": 0, "Altri": 0}
    for chi, frase in _RIGA.findall(testo):
        parole["Tu" if chi in ("Tu", "You") else "Altri"] += len(frase.split())
    return {"nome": nota.name, "app": campi.get("app", ""), "data": campi.get("data", ""), "ora": campi.get("ora", ""),
            "durata": campi.get("durata", ""), "tu": parole["Tu"], "altri": parole["Altri"]}


def elenco(cartella: Path | None = None) -> list[dict]:
    """I trascritti più recenti prima."""
    c = cartella or vault.cartella_note("Chiamate")
    try:
        note = sorted(c.glob("*.md"), key=lambda n: n.name, reverse=True)
    except OSError:
        return []
    return [s for s in (scheda(n) for n in note[:MASSIMO]) if s is not None]


def apri(nome: str, cartella: Path | None = None, fn_apri=chiamata_nota.apri) -> bool:
    """Apre un trascritto di questa cartella: il nome arriva dalla pagina, altro non si apre."""
    c = cartella or vault.cartella_note("Chiamate")
    if not isinstance(nome, str) or not nome.endswith(".md") or Path(nome).name != nome:
        return False
    nota = c / nome
    return nota.is_file() and bool(fn_apri(nota))
