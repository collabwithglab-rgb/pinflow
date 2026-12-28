"""il pannellino dei token disegnato con GDI+. Lo chiama `barra_scheda_disegno`."""
from pinflow import temi
from pinflow.barra_disegno import _argb, _pillola, _riempi
from pinflow.barra_scheda import colore_anello
from pinflow.barra_scheda_disegno import testo
from pinflow.barra_token import MARGINE, PAD_X

__all__ = ["disegna_token"]

FONDO, GIALLO = 0x1B1B1B, 0xFFB340


def _linea(g, gr, x0: float, x1: float, y: float, colore: int) -> None:
    g.d.GdipSetPenWidth(g.penna, 1.0)
    g.d.GdipSetPenColor(g.penna, colore)
    g.d.GdipDrawLine(gr, g.penna, x0, y, x1, y)


def _evidenza(g, gr, lay, a: float, sx: float, top: float, tx: int) -> None:
    """Il fondo chiaro dietro l'anellino (come `.tk:hover` dell'anteprima)."""
    x, y, w, h = lay.tk.rett
    _pillola(g, sx + x, top + y, w, h, 8.0)
    _riempi(g, gr, _argb(tx, 0.10 * a))


def _barra(g, gr, x: float, y: float, w: float, frazione: float, a: float, stile: dict) -> None:
    tx = stile["testo"]
    colori = {"bianco": tx, "ambra": stile["ambra"], "rosso": stile["rosso"]}
    _pillola(g, x, y, w, 6.0, 3.0)
    _riempi(g, gr, _argb(tx, 0.12 * a))
    if frazione > 0.0:
        _pillola(g, x, y, max(6.0, w * frazione), 6.0, 3.0)
        _riempi(g, gr, _argb(colori[colore_anello(frazione * 100.0)], 0.92 * a))


def disegna_token(g, gr, lay, a: float, sx: float, top: float, w: float, alfa: float, stile: dict | None = None) -> None:
    """Evidenzia l'anellino e disegna il pannello: `a` 0..1 è l'apertura, `alfa` l'opacità del piè di pagina."""
    if lay.pannello is None or a <= 0.01 or alfa <= 0.01:
        return
    s_tema = stile or temi.STILE_PREDEFINITO_SOLIDO
    tx, ambra = s_tema["testo"], s_tema["ambra"]
    _evidenza(g, gr, lay, a * alfa, sx, top, tx)
    p = lay.pannello
    k, d = a * alfa, g.d
    x, ph = sx + MARGINE, p["h"]
    pw = w - 2 * MARGINE
    y = top + lay.tk.y_fondo - ph + 6.0 * (1.0 - a)
    for i in range(1, 7):  # ombra morbida, dentro la scheda
        c = i * 1.4
        _pillola(g, x - c, y - c + 5.0, pw + 2 * c, ph + 2 * c, 16.0 + c)
        _riempi(g, gr, _argb(0, (0.03 if s_tema.get("chiaro") else 0.06) * (1.0 - i / 7.0) ** 1.5 * k))
    _pillola(g, x, y, pw, ph, 16.0)
    _riempi(g, gr, _argb(s_tema["superficie"], min(1.0, k * (0.95 if s_tema["vetro"] else 1.6))))
    d.GdipSetPenWidth(g.penna, 1.0)
    d.GdipSetPenColor(g.penna, _argb(tx, 0.12 * k))
    d.GdipDrawPath(gr, g.penna, g.percorso)
    xi = x + PAD_X
    for op in p["ops"]:
        oy = y + op["y"]
        if op["k"] == "titolo":
            testo(g, gr, op["t"], xi, oy, _argb(tx, 0.95 * k), 12.5)
        elif op["k"] == "meta":
            testo(g, gr, op["t"], xi, oy, _argb(tx, 0.55 * k), 11.5)
        elif op["k"] == "ctx1":
            testo(g, gr, op["etichetta"], xi, oy, _argb(tx, 0.8 * k), 11.5)
            testo(g, gr, op["valore"], xi + op["x"], oy, _argb(tx, 0.95 * k), 11.5)
        elif op["k"] == "ctx":
            testo(g, gr, op["etichetta"], xi, oy, _argb(tx, 0.8 * k), 11.5)
            testo(g, gr, op["valore"], xi + op["x"], oy, _argb(tx, 0.95 * k), 11.5)
            _barra(g, gr, xi, oy + 19.0, pw - 2 * PAD_X, op["frazione"], k, s_tema)
        elif op["k"] == "riga":
            _linea(g, gr, xi, xi + pw - 2 * PAD_X, oy, _argb(tx, 0.10 * k))
            testo(g, gr, op["etichetta"], xi, oy + 4.0, _argb(tx, 0.55 * k), 11.5)
            testo(g, gr, op["valore"], xi + op["x"], oy + 4.0, _argb(tx, 0.9 * k), 11.5)
        elif op["k"] == "avviso":
            testo(g, gr, op["t"], xi, oy, _argb(ambra, 0.95 * k), 11.5)
