"""A chi va la domanda dettata con la P: motore locale (g), Pi (p) o Claude Code (c). Tutti rispondono con la stessa forma:
{"ok": True, "testo", "piede"} oppure {"ok": False, "errore"}; durante il lavoro `su_evento` riceve i passi per la barra."""
from pinflow import agente_cli, estensione, locale_ai, uscite
from pinflow.lingua import t

__all__ = ["chiedi", "chiudi", "comando"]


def chiedi(testo: str, cervello: str, su_evento, pronto=None) -> dict:
    if not uscite.agente(cervello):
        return {"ok": False, "errore": uscite.NON_ORA}
    if a := estensione.attiva().agente:
        return a.chiedi(testo, cervello, su_evento, **({"pronto": pronto} if pronto is not None else {}))
    return locale_ai.chiedi(testo, su_evento) if cervello == "g" else agente_cli.chiedi(testo, cervello, su_evento)


def comando(nome: str, cervello: str) -> dict:
    """Il menu «/» della scheda: `new` comincia una conversazione nuova."""
    if a := estensione.attiva().agente:
        return a.comando(nome, cervello)
    if nome != "new":
        return {"ok": False, "errore": "Comando sconosciuto"}
    if cervello == "g":
        locale_ai.dimentica()
    else:
        agente_cli.dimentica(cervello)
    return {"ok": True, "testo": t("Conversazione nuova.")}


def chiudi() -> None:
    if fine := getattr(estensione.attiva().agente, "chiudi", None):
        fine()
    agente_cli.chiudi()
