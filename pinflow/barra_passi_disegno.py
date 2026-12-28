"""il riquadro dei passi disegnato con GDI+. Lo chiama `barra_disegno.disegna`."""
from pinflow import temi
from pinflow.barra_disegno import _argb, _pillola, _riempi
from pinflow.barra_passi import LARGO, MARCA, PAD_X, ancora_riquadro
from pinflow.barra_scheda_disegno import testo
from pinflow.barra_vetro import disegna_superficie

__all__ = ["disegna_passi"]


def _marca(g, gr, x: float, y: float, ora: bool, a: float, tx: int, verde: int) -> None:
    """✓ (fatto) o ● verde (in corso), centrato sulla riga: forme disegnate, i glifi dipendono dal carattere."""
    d, cx, cy = g.d, x + 5.0, y + 9.5
    if ora:
        d.GdipSetSolidFillColor(g.pennello, _argb(verde, a))
        d.GdipFillEllipse(gr, g.pennello, cx - 3.0, cy - 3.0, 6.0, 6.0)
        return
    d.GdipSetPenWidth(g.penna, 1.5)
    d.GdipSetPenColor(g.penna, _argb(tx, 0.6 * a))
    d.GdipDrawLine(gr, g.penna, cx - 3.6, cy + 0.2, cx - 1.1, cy + 2.8)
    d.GdipDrawLine(gr, g.penna, cx - 1.1, cy + 2.8, cx + 3.6, cy - 2.6)


def disegna_passi(g, gr, dati: dict, h_pillola: float, ancora: float, alfa: float,
                  stile: dict | None = None, tela=None) -> None:
    """Coordinate centrate sulla pillola (come `disegna_chip`). `dati` è l'uscita di `Passi.passo`; disegnalo FUORI dal
    ritaglio della pillola. `alfa` è l'opacità generale (di norma 1)."""
    s = stile or temi.STILE_PREDEFINITO_SOLIDO
    a = dati["alfa"] * alfa
    if a <= 0.01:
        return
    w, h = dati["w"], dati["h"]
    x, y = -w / 2.0, ancora_riquadro(h_pillola, ancora, h) + dati["dy"]  # sale di 6 px, sopra o sotto la pillola
    if s["vetro"]:
        disegna_superficie(g, gr, tela, x, y, w, h, dati["raggio"], a, s, ombra_passi=8, ombra_dy=6.0,
                           ombra_forza=0.022 if s.get("chiaro") else 0.040, clippa=False)
    else:
        for i in range(1, 8):  # ombra morbida come quella della pillola
            c = i * 1.6
            _pillola(g, x - c, y - c + 6.0, w + 2 * c, h + 2 * c, dati["raggio"] + c)
            _riempi(g, gr, _argb(0, (0.022 if s.get("chiaro") else 0.040) * (1.0 - i / 8.0) ** 1.5 * a))
        _pillola(g, x, y, w, h, dati["raggio"])
        _riempi(g, gr, _argb(s["fondo_solido"], a))
        if s.get("chiaro"):
            g.d.GdipSetPenWidth(g.penna, 1.0)
            g.d.GdipSetPenColor(g.penna, _argb(0x000000, 0.10 * a))
            g.d.GdipDrawPath(gr, g.penna, g.percorso)
    tx, verde = s["testo"], s["verde_chiaro"]
    xi = x + PAD_X
    for op in dati["ops"]:
        oy = y + op["y"]
        if op["k"] == "q":
            testo(g, gr, op["t"], xi, oy, _argb(tx, s["tenue"] * a))
        elif op["k"] == "piu":
            testo(g, gr, op["t"], xi + MARCA, oy + 2.0, _argb(tx, s["tenue"] * a))
        elif op["k"] == "p":
            _marca(g, gr, xi, oy, op["ora"], a, tx, verde)
            testo(g, gr, op["nome"], x + op["x"], oy + 2.0, _argb(tx, (1.0 if op["ora"] else 0.8) * a))
            if op["dett"]:
                testo(g, gr, op["dett"], x + op["x_dett"], oy + 2.0, _argb(tx, s["tenue"] * a))
        elif op["k"] == "f":
            testo(g, gr, op["sx"], xi, oy, _argb(tx, s["tenue"] * a))
            testo(g, gr, dati["tempo"], x + LARGO - PAD_X - op["dx"], oy, _argb(tx, s["tenue"] * a))
