"""A chi va la domanda dettata con la P: motore locale (g), Pi (p) o Claude Code (c). Tutti rispondono con la stessa forma:
{"ok": True, "testo", "piede"} oppure {"ok": False, "errore"}; durante il lavoro `su_evento` riceve i passi per la barra."""
from pinflow import agente_cli, locale_ai
from pinflow.lingua import t

__all__ = ["chiedi", "chiudi", "comando"]


def chiedi(testo: str, cervello: str, su_evento, pronto=None) -> dict:
    return locale_ai.chiedi(testo, su_evento) if cervello == "g" else agente_cli.chiedi(testo, cervello, su_evento)


def comando(nome: str, cervello: str) -> dict:
    """Il menu «/» della scheda: `new` comincia una conversazione nuova."""
    if nome != "new":
        return {"ok": False, "errore": "Comando sconosciuto"}
    if cervello == "g":
        locale_ai.dimentica()
    else:
        agente_cli.dimentica(cervello)
    return {"ok": True, "testo": t("Conversazione nuova.")}


def chiudi() -> None:
    agente_cli.chiudi()
