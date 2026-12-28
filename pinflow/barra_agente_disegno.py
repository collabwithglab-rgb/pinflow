"""il chip del cervello disegnato con GDI+. Lo chiama `barra_disegno.disegna`."""
import ctypes

from pinflow import temi
from pinflow.barra_agente import CHIP_ALTO, CHIP_SX, CHIP_X, GLIFO_W, SPAZIO
from pinflow.barra_disegno import _argb, _pillola, _Rett, _riempi

__all__ = ["disegna_chip"]

FONT_SIMBOLI = "Segoe MDL2 Assets"
_font: list = []  # creato una volta, al primo chip: importare il modulo non carica niente


def _glifo(g, gr, carattere: str, x: float, y: float, alfa: float, colore: int) -> None:
    if not _font:
        famiglia, font = ctypes.c_void_p(), ctypes.c_void_p()
        if g.d.GdipCreateFontFamilyFromName(FONT_SIMBOLI, None, ctypes.byref(famiglia)) == 0:
            g.d.GdipCreateFont(famiglia, 13.0, 0, 0, ctypes.byref(font))
        _font.append(font)
    if _font[0] and carattere:
        g.d.GdipSetSolidFillColor(g.pennello, _argb(colore, alfa))
        g.d.GdipDrawString(gr, carattere, 1, _font[0], ctypes.byref(_Rett(x, y, GLIFO_W + 4.0, 18.0)), g.formato, g.pennello)


def disegna_chip(g, gr, chip: dict, sx: float, alfa: float, stile: dict | None = None) -> None:
    """Fondo traslucido (scuro o chiaro), glifo e nome che scivolano insieme quando il cervello cambia.

    Nella pillola sta a 6 px dal bordo, nella scheda a 14 (`x`, `top` dal modello, con la molla)."""
    s = stile or temi.STILE_PREDEFINITO_SOLIDO
    tx, fondo_op = s["testo"], 0.11 if s.get("chiaro") else 0.14
    x, top = sx + chip.get("x", CHIP_X), chip.get("top", -CHIP_ALTO / 2.0)
    _pillola(g, x, top, chip["w"], CHIP_ALTO)
    _riempi(g, gr, _argb(tx, fondo_op * alfa))
    a = alfa * chip["alfa"]
    if a <= 0.01:
        return
    x0 = x + CHIP_SX + chip["dx"]
    _glifo(g, gr, chip["glifo"], x0, top + 5.0, a, tx)
    if chip["nome"]:
        g.d.GdipSetSolidFillColor(g.pennello, _argb(tx, a))
        g.d.GdipDrawString(gr, chip["nome"], len(chip["nome"]), g.font, ctypes.byref(_Rett(round(x0 + GLIFO_W + SPAZIO), top + 4.5, 400, 21)),
                           g.formato, g.pennello)


if __name__ == "__main__":  # anteprima a mano: py -m pinflow.barra_agente_disegno <cartella> [cervelli, es. «r»]
    import sys
    from pathlib import Path

    from pinflow import barra_disegno as bd
    from pinflow import barra_logica as bl
    from pinflow.barra_scheda_disegno import misure_scheda

    cartella = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    solo = sys.argv[2] if len(sys.argv) > 2 else ""
    piede = {"g": {"conv": 22, "token": 2340, "modello": "Gemini 3.5 Flash", "oggi": 7},
             "p": {"conv": 74, "token": 1180, "modello": "Locale", "toks": 38},
             "c": {"conv": 30, "token": 3910, "limiti": [["5 h", 34], ["sett.", 92]]}}
    risposta = {"g": "Il prossimo è Analisi 2, giovedì 27 novembre alle 9:00: mancano 11 giorni. Ti restano 3 capitoli su 7, "
                     "quindi circa 2 ore al giorno bastano per arrivarci con calma.",
                "p": "Nota di ieri, 23:40: «Idea reel: ripartenze al rallentatore con il conteggio dei passi.» Vuoi che la sposti in Contenuti?",
                "c": "Oggi Codex ha chiuso lo streaming di X1: il testo resta dopo /stop e il turno dopo riparte pulito. " * 6}
    for stato, cervello, msg in (("agente", "g", "bloccato"), ("agente", "c", "bloccato"), ("agente", "g", ""), ("agente", "p", ""), ("agente", "c", ""), ("pensa", "g", ""),
                                 ("pensa", "p", "Cerco nel vault"), ("scheda", "g", ""), ("scheda", "p", ""), ("scheda", "c", ""),
                                 ("agente", "r", ""), ("agente", "r", "bloccato"), ("pensa", "r", "")):  # chip «Riscrivi»
        if solo and cervello not in solo:
            continue
        alta = stato == "scheda"
        tela = bd.Tela(bd.LARGHEZZA_TELA * 2, (520 if alta else bd.ALTEZZA_TELA) * 2)
        tela.cy = 455 if alta else bd.CY_TELA
        m = bl.Modello(bd.misura_testo)
        m.misure = misure_scheda()
        dati = {"domanda": "Quando ho il prossimo esame e quanto mi manca da studiare?", "testo": risposta.get(cervello, ""),
                "piede": piede.get(cervello, {})}
        m.imposta(stato, msg, "", cervello, 0, dati if alta else None)
        for i in range(400 if alta else 80):
            f = m.passo(0.016, i * 16.0, 0.08, 12.0)
        bd.disegna(tela, f, 2.0)
        tela.salva_png(cartella / f"{stato}_{cervello}{'_b' if msg == 'bloccato' else '_m' if msg else ''}.png")
        tela.chiudi()
