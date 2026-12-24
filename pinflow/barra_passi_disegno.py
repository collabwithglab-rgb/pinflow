"""il riquadro dei passi disegnato con GDI+. Lo chiama `barra_disegno.disegna`."""
from pinflow.barra_disegno import BIANCO, NERO_PILLOLA, _argb, _pillola, _riempi
from pinflow.barra_passi import LARGO, MARCA, PAD_X, ancora_riquadro
from pinflow.barra_scheda_disegno import testo

__all__ = ["disegna_passi"]

VERDE = 0x7EE2A0


def _marca(g, gr, x: float, y: float, ora: bool, a: float) -> None:
    """✓ (fatto) o ● verde (in corso), centrato sulla riga: forme disegnate, i glifi dipendono dal carattere."""
    d, cx, cy = g.d, x + 5.0, y + 9.5
    if ora:
        d.GdipSetSolidFillColor(g.pennello, _argb(VERDE, a))
        d.GdipFillEllipse(gr, g.pennello, cx - 3.0, cy - 3.0, 6.0, 6.0)
        return
    d.GdipSetPenWidth(g.penna, 1.5)
    d.GdipSetPenColor(g.penna, _argb(BIANCO, 0.6 * a))
    d.GdipDrawLine(gr, g.penna, cx - 3.6, cy + 0.2, cx - 1.1, cy + 2.8)
    d.GdipDrawLine(gr, g.penna, cx - 1.1, cy + 2.8, cx + 3.6, cy - 2.6)


def disegna_passi(g, gr, dati: dict, h_pillola: float, ancora: float, alfa: float) -> None:
    """Coordinate centrate sulla pillola (come `disegna_chip`). `dati` è l'uscita di `Passi.passo`; disegnalo FUORI dal
    ritaglio della pillola. `alfa` è l'opacità generale (di norma 1)."""
    a = dati["alfa"] * alfa
    if a <= 0.01:
        return
    w, h = dati["w"], dati["h"]
    x, y = -w / 2.0, ancora_riquadro(h_pillola, ancora, h) + dati["dy"]  # sale di 6 px, sopra o sotto la pillola
    for i in range(1, 8):  # ombra morbida come quella della pillola
        c = i * 1.6
        _pillola(g, x - c, y - c + 6.0, w + 2 * c, h + 2 * c, dati["raggio"] + c)
        _riempi(g, gr, _argb(0, 0.04 * (1.0 - i / 8.0) ** 1.5 * a))
    _pillola(g, x, y, w, h, dati["raggio"])
    _riempi(g, gr, _argb(NERO_PILLOLA, a))
    xi = x + PAD_X
    for op in dati["ops"]:
        oy = y + op["y"]
        if op["k"] == "q":
            testo(g, gr, op["t"], xi, oy, _argb(BIANCO, 0.55 * a))
        elif op["k"] == "piu":
            testo(g, gr, op["t"], xi + MARCA, oy + 2.0, _argb(BIANCO, 0.4 * a))
        elif op["k"] == "p":
            _marca(g, gr, xi, oy, op["ora"], a)
            testo(g, gr, op["nome"], x + op["x"], oy + 2.0, _argb(BIANCO, (1.0 if op["ora"] else 0.8) * a))
            if op["dett"]:
                testo(g, gr, op["dett"], x + op["x_dett"], oy + 2.0, _argb(BIANCO, 0.5 * a))
        elif op["k"] == "f":
            testo(g, gr, op["sx"], xi, oy, _argb(BIANCO, 0.5 * a))
            testo(g, gr, dati["tempo"], x + LARGO - PAD_X - op["dx"], oy, _argb(BIANCO, 0.5 * a))
