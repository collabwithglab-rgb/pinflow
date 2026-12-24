"""il fumetto delle parole disegnato con GDI+. Lo chiama `barra.py` dopo aver tolto il clip."""
from collections.abc import Callable

from pinflow.barra_disegno import BIANCO, _argb, _pillola, _riempi
from pinflow.barra_fumetto import CORPO, RAGGIO, ancoraggio
from pinflow.barra_scheda_disegno import testo
from pinflow.scheda_ricco_disegno import misura_ricca

__all__ = ["disegna_fumetto", "misura_fumetto"]

ALFA_SFONDO, GRIGIO_FUMETTO = 1.0, 0x1C1C1E  # pieno, così le parole hanno il ClearType (era nero al 58%)

def misura_fumetto() -> Callable[[str], float]:
    """Larghezza di una parola col font da 13 che poi la disegna (stesso nome e corpo di `testo(..., 13.0)`)."""
    m = misura_ricca(CORPO)
    return lambda t: m(t)

def disegna_fumetto(g, gr, fm: dict, h_pillola: float, ancora: float, alfa: float = 1.0) -> None:
    """Coordinate centrate sulla pillola (origine = suo centro). `fm` arriva da `FumettoBarra.passo`."""
    d = g.d
    d.GdipResetClip(gr)
    a = fm["alfa"] * alfa
    if a <= 0.01:
        return
    w, h = fm["w"], fm["h"]
    x0, y0 = -w / 2.0, ancoraggio(h, h_pillola, ancora)
    for i in range(1, 11):  # ombra più leggera di quella della pillola: 0 6px 20px a 18%
        c = i * 1.8
        _pillola(g, x0 - c, y0 - c + 6.0, w + c * 2, h + c * 2, RAGGIO + c)
        _riempi(g, gr, _argb(0, 0.016 * (1.0 - i / 11.0) ** 1.6 * a))
    _pillola(g, x0, y0, w, h, RAGGIO)
    _riempi(g, gr, _argb(GRIGIO_FUMETTO, ALFA_SFONDO * a))
    for riga in fm["righe"]:
        for parola, x, y, pa in riga:
            if pa > 0.01:
                testo(g, gr, parola, round(x0 + x), y0 + y + 0.5, _argb(BIANCO, pa * a), CORPO)

