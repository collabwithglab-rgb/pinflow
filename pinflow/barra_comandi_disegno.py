"""disegno GDI+ del menu dei comandi e dell'icona «/». Logica in `barra_comandi.py`."""
from pinflow import temi
from pinflow.barra_comandi import LARGO_MENU, PAD_M, RIGA_M, Comandi
from pinflow.barra_disegno import _argb, _pillola

__all__ = ["disegna_menu", "disegna_slash"]

X_DESCR = 76.0  # le descrizioni partono in colonna


def disegna_slash(g, gr, x: float, y: float, alfa: float, stile: dict | None = None) -> None:
    """Icona «/»: stesso riquadro 13,5, stessa penna da 1,5, al 50% di copia e microfono."""
    s = stile or temi.STILE_PREDEFINITO_SOLIDO
    g.d.GdipSetPenWidth(g.penna, 1.5)
    g.d.GdipSetPenColor(g.penna, _argb(s["testo"], s["tenue"] * alfa))
    g.d.GdipDrawLine(gr, g.penna, x + 4.0, y + 13.0, x + 9.6, y + 0.8)


def disegna_menu(g, gr, c: Comandi, sx: float, top: float, w: float, y_piede: float, alfa: float, testo,
                 stile: dict | None = None) -> None:
    """`testo(g, gr, scritta, x, y, colore, misura)` della scheda; sx/top = angolo della scheda."""
    s = stile or temi.STILE_PREDEFINITO_SOLIDO
    tx, chiaro = s["testo"], bool(s.get("chiaro"))
    x0, y0, mw, mh = c.rett(w, y_piede)
    x0, y0 = sx + x0, top + y0
    g.d.GdipSetSolidFillColor(g.pennello, _argb(s["superficie"], alfa))  # opaco: copre le righe sotto
    _pillola(g, x0, y0, mw, mh, 14.0)
    g.d.GdipFillPath(gr, g.pennello, g.percorso)
    g.d.GdipSetSolidFillColor(g.pennello, _argb(tx, (0.04 if chiaro else 0.08) * alfa))
    _pillola(g, x0, y0, mw, mh, 14.0)
    g.d.GdipFillPath(gr, g.pennello, g.percorso)
    g.d.GdipSetPenWidth(g.penna, 1.0)
    g.d.GdipSetPenColor(g.penna, _argb(tx, 0.12 * alfa))  # un filo di bordo: sul vetro il fondo quasi si confonde
    g.d.GdipDrawPath(gr, g.penna, g.percorso)
    for i, (comando, descr) in enumerate(c.voci):
        y = y0 + PAD_M + i * RIGA_M
        if i == c.sotto:
            g.d.GdipSetSolidFillColor(g.pennello, _argb(tx, (0.08 if chiaro else 0.10) * alfa))
            _pillola(g, x0 + 5.0, y, LARGO_MENU - 10.0, RIGA_M, 9.0)
            g.d.GdipFillPath(gr, g.pennello, g.percorso)
        testo(g, gr, f"/{comando}", x0 + 14.0, y + 5.0, _argb(tx, 0.95 * alfa), 12.5)
        if descr:
            testo(g, gr, descr, x0 + X_DESCR, y + 5.5, _argb(tx, s["tenue"] * alfa), 11.5)
