"""la scheda della risposta disegnata con GDI+. La chiama `barra_disegno.disegna`."""
import ctypes
from collections.abc import Callable

from pinflow import temi
from pinflow.barra_comandi import LARGO_SLASH
from pinflow.barra_comandi_disegno import disegna_menu, disegna_slash
from pinflow.barra_disegno import FONT_TESTO, _argb, _pillola, _Rett
from pinflow.barra_scheda import ALTO_TESTA, INTERNO, LARGO_RISPONDI, PAD, RIGA, RIGA_PIEDE, colore_anello
from pinflow.scheda_ricco_disegno import HINT, disegna_risposta, misura_ricca

__all__ = ["disegna_scheda", "misure_scheda", "testo"]

VERDE = 0x34C759
_V, _F = ctypes.c_void_p, ctypes.c_float
_font: dict[float, _V] = {}
_pronte: list = []


def _prepara(d) -> None:
    """Due funzioni di GDI+ che la barra non usava: firme impostate una volta sola."""
    if not _pronte:
        d.GdipDrawArc.argtypes, d.GdipDrawArc.restype = [_V, _V, _F, _F, _F, _F, _F, _F], ctypes.c_int
        d.GdipDrawPath.argtypes, d.GdipDrawPath.restype = [_V, _V, _V], ctypes.c_int
        _pronte.append(True)


def _fonte(g, misura: float) -> _V:
    if misura not in _font:
        famiglia, font = _V(), _V()
        for nome in FONT_TESTO:
            if g.d.GdipCreateFontFamilyFromName(nome, None, ctypes.byref(famiglia)) == 0:
                break
        g.d.GdipCreateFont(famiglia, misura, 0, 0, ctypes.byref(font))
        _font[misura] = font
    return _font[misura]


def misure_scheda() -> tuple[Callable[..., float], Callable[..., float]]:
    """Misure vere per risposta (13,5, con lo stile di ogni pezzo) e piè di pagina (11,5): l'a capo deve combaciare col disegno."""
    return misura_ricca(13.5), misura_ricca(11.5)


def testo(g, gr, scritta: str, x: float, y: float, colore: int, misura: float = 12.5) -> None:
    if scritta:
        g.d.GdipSetSolidFillColor(g.pennello, colore)
        g.d.GdipDrawString(gr, scritta, len(scritta), g.font if misura == 12.5 else _fonte(g, misura),
                           ctypes.byref(_Rett(round(x), y, 4000, 40)), g.formato, g.pennello)


def _anello(g, gr, cx: float, cy: float, valore: float, avanz: float, alfa: float, stile: dict) -> None:
    d = g.d
    colori = {"bianco": stile["testo"], "ambra": stile["ambra"], "rosso": stile["rosso"]}
    d.GdipSetPenWidth(g.penna, 2.0)
    d.GdipSetPenColor(g.penna, _argb(stile["testo"], 0.18 * alfa))
    d.GdipDrawArc(gr, g.penna, cx - 5.5, cy - 5.5, 11.0, 11.0, 0.0, 360.0)
    giro = 3.6 * max(0.0, min(100.0, valore)) * avanz
    if giro > 0.5:
        d.GdipSetPenColor(g.penna, _argb(colori[colore_anello(valore)], alfa))
        d.GdipDrawArc(gr, g.penna, cx - 5.5, cy - 5.5, 11.0, 11.0, -90.0, giro)


def _copia(g, gr, x: float, y: float, s: dict, alfa: float, stile: dict) -> None:
    d, a = g.d, alfa * s["icona"]
    if a <= 0.01:
        return
    if s["verde"]:
        d.GdipSetPenWidth(g.penna, 1.8)
        d.GdipSetPenColor(g.penna, _argb(stile["verde"], a))
        d.GdipDrawLine(gr, g.penna, x + 3.0, y + 8.0, x + 6.2, y + 11.2)
        d.GdipDrawLine(gr, g.penna, x + 6.2, y + 11.2, x + 12.5, y + 4.5)
        return
    d.GdipSetPenWidth(g.penna, 1.5)
    d.GdipSetPenColor(g.penna, _argb(stile["testo"], 0.55 * a))
    _pillola(g, x + 1.5, y + 1.5, 8.5, 8.5, 2.0)  # il foglio dietro, coperto in parte da quello davanti
    d.GdipDrawPath(gr, g.penna, g.percorso)
    _pillola(g, x + 5.0, y + 5.0, 8.5, 8.5, 2.0)
    if not stile["vetro"]:
        g.d.GdipSetSolidFillColor(g.pennello, _argb(stile["fondo_solido"], 1.0))
        d.GdipFillPath(gr, g.pennello, g.percorso)
    else:
        g.d.GdipSetSolidFillColor(g.pennello, _argb(stile["superficie"], 0.65 * a))
        d.GdipFillPath(gr, g.pennello, g.percorso)
    d.GdipDrawPath(gr, g.penna, g.percorso)


def _microfono(g, gr, x: float, y: float, alfa: float, stile: dict) -> None:
    """Icona «Rispondi» (rs): stesso riquadro 13,5 e stessa penna da 1,5 della copia, al 50%."""
    d = g.d
    d.GdipSetPenWidth(g.penna, 1.5)
    d.GdipSetPenColor(g.penna, _argb(stile["testo"], 0.5 * alfa))
    _pillola(g, x + 4.2, y + 0.3, 5.2, 8.2, 2.6)  # capsula
    d.GdipDrawPath(gr, g.penna, g.percorso)
    d.GdipDrawArc(gr, g.penna, x + 1.6, y + 3.4, 10.4, 7.6, 0.0, 180.0)  # culla
    d.GdipDrawLine(gr, g.penna, x + 6.8, y + 11.0, x + 6.8, y + 13.3)  # asta
    d.GdipDrawLine(gr, g.penna, x + 4.4, y + 13.3, x + 9.2, y + 13.3)  # base


def disegna_scheda(g, gr, f: dict, sx: float, alfa: float, stile: dict | None = None) -> None:
    """X, domanda, risposta formattata (parole che entrano una alla volta), piè di pagina con anellini e copia."""
    s_tema = stile or temi.STILE_PREDEFINITO_SOLIDO
    hint = HINT if s_tema["vetro"] else (5 if f["scala"] >= 0.999 else HINT)  # mai ClearType sul vetro traslucido
    g.d.GdipSetTextRenderingHint(gr, hint)
    try:
        _disegna(g, gr, f, sx, alfa, s_tema)
    finally:
        g.d.GdipSetTextRenderingHint(gr, hint)


def _disegna(g, gr, f: dict, sx: float, alfa: float, stile: dict) -> None:
    _prepara(g.d)
    tx, ambra, chiaro = stile["testo"], stile["ambra"], bool(stile.get("chiaro"))
    s, lay, w, top = f["scheda"], f["layout"], f["w"], -f["h"] / 2.0
    d, x0 = g.d, sx + PAD
    cx, cy = sx + w - 27.0, top + 27.0
    d.GdipSetSolidFillColor(g.pennello, _argb(tx, (0.09 if chiaro else 0.12) * alfa))
    d.GdipFillEllipse(gr, g.pennello, cx - 13.0, cy - 13.0, 26.0, 26.0)
    d.GdipSetPenWidth(g.penna, 2.0)
    d.GdipSetPenColor(g.penna, _argb(tx, alfa))
    d.GdipDrawLine(gr, g.penna, cx - 3.5, cy - 3.5, cx + 3.5, cy + 3.5)
    d.GdipDrawLine(gr, g.penna, cx + 3.5, cy - 3.5, cx - 3.5, cy + 3.5)
    if lay.domanda and s["q"] > 0.01:
        testo(g, gr, lay.domanda, x0, top + ALTO_TESTA + 6.0 * (1.0 - s["q"]), _argb(tx, 0.55 * s["q"] * alfa))
    y_r = top + lay.y_risposta + 1.3
    disegna_risposta(g, gr, lay, s["parole"], x0, y_r, INTERNO, alfa, RIGA, stile=stile)
    ap = s["piede"] * alfa
    if ap <= 0.01:
        return
    yb = top + lay.y_piede + 4.0 * (1.0 - s["piede"])
    for v in lay.voci:
        vy = yb + v["riga"] * (RIGA_PIEDE + 6.0)
        if v["anello"] is not None:
            _anello(g, gr, x0 + v["x"] + 7.0, vy + 8.0, v["anello"], s["anelli"], ap, stile)
        for (pezzo, forte), xs in zip(v["seg"], v["xs"]):
            colore = _argb(ambra, 0.9 * ap) if v.get("avviso") else _argb(tx, (0.78 if forte else 0.55) * ap)
            testo(g, gr, pezzo, x0 + xs, vy, colore, 11.5)
    if lay.conf:  # ✅/❌ tra la risposta e il piè di pagina
        from pinflow.barra_conferma_disegno import disegna_conferme

        disegna_conferme(g, gr, lay.conf, s["conf"], x0, top + lay.y_conf, ap, testo, lay.misura, stile=stile)
    _copia(g, gr, sx + w - PAD - 15.0, top + lay.y_piede, s, ap, stile)
    _microfono(g, gr, sx + w - PAD - 15.0 - LARGO_RISPONDI, top + lay.y_piede, ap, stile)
    from pinflow.barra_token_disegno import disegna_token  # importa questo modulo, quindi qui dentro

    disegna_slash(g, gr, sx + w - PAD - 15.0 - LARGO_RISPONDI - LARGO_SLASH, top + lay.y_piede, ap, stile=stile)
    disegna_token(g, gr, lay, s["tk"], sx, top, w, ap, stile=stile)
    if lay.cmd.aperto:  # menu dei comandi: sopra il piè di pagina e sopra il testo
        disegna_menu(g, gr, lay.cmd, sx, top, w, lay.y_piede, ap, testo, stile=stile)

