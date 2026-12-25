"""disegno GDI+ dei ✅/❌ nella scheda. Logica in `barra_conferma.py`.

Colori dell'anteprima approvata: riquadro bianco 8%, «No» bianco 12%, «Conferma» bianco 22% che si riempie di bianco
pieno da sinistra (testo scuro), esito verde chiaro (#7EE2A0) o ambra se il telefono dice di no.
"""
import ctypes

from pinflow.barra_conferma import ALTO_BOT, PAD_IN, RIGA_C, Conferme
from pinflow.barra_disegno import AMBRA, BIANCO, _argb, _pillola
from pinflow.barra_scheda import taglia
from pinflow.lingua import t

__all__ = ["disegna_conferme"]

VERDE_CHIARO, SCURO = 0x7EE2A0, 0x0A0A0A
_V, _F = ctypes.c_void_p, ctypes.c_float
_pronte: list = []


def _prepara(d) -> None:
    """Il ritaglio non lo usava nessuno: firme impostate una volta (handle a 64 bit, mai troncati)."""
    if not _pronte:
        d.GdipSetClipRect.argtypes, d.GdipSetClipRect.restype = [_V, _F, _F, _F, _F, ctypes.c_int], ctypes.c_int
        d.GdipResetClip.argtypes, d.GdipResetClip.restype = [_V], ctypes.c_int
        _pronte.append(True)


def _bottone(g, gr, x: float, y: float, w: float, fondo: float, alfa: float) -> None:
    g.d.GdipSetSolidFillColor(g.pennello, _argb(BIANCO, fondo * alfa))
    _pillola(g, x, y, w, ALTO_BOT, ALTO_BOT / 2.0)
    g.d.GdipFillPath(gr, g.pennello, g.percorso)


def _spunta(g, gr, x: float, y: float, colore: int) -> None:
    g.d.GdipSetPenWidth(g.penna, 1.8)
    g.d.GdipSetPenColor(g.penna, colore)
    g.d.GdipDrawLine(gr, g.penna, x, y + 4.0, x + 3.2, y + 7.2)
    g.d.GdipDrawLine(gr, g.penna, x + 3.2, y + 7.2, x + 9.5, y + 0.5)


def disegna_conferme(g, gr, conf: Conferme, stati: list[dict], x0: float, y0: float, alfa: float, testo, misura) -> None:
    """`testo(g, gr, scritta, x, y, colore, misura)` e `misura(scritta)` della scheda (12,5 px)."""
    _prepara(g.d)
    largo = conf.larghezza - 2 * PAD_IN - 16.0
    for v, s in zip(conf.voci, stati):
        y = y0 + v["y"]
        g.d.GdipSetSolidFillColor(g.pennello, _argb(BIANCO, 0.08 * alfa))
        _pillola(g, x0, y, conf.larghezza, v["h"], 14.0)
        g.d.GdipFillPath(gr, g.pennello, g.percorso)
        for k, riga in enumerate(v["righe"]):
            testo(g, gr, riga, x0 + PAD_IN, y + PAD_IN + k * RIGA_C, _argb(BIANCO, 0.9 * alfa))
        (xn, yb, wn), (xs, _, ws) = conf.bottoni(v)
        yb += y0
        yt = yb + (ALTO_BOT - 15.0) / 2.0
        if s["stato"] == "attesa":
            _bottone(g, gr, x0 + xn, yb, wn, 0.12, alfa)
            testo(g, gr, t("No"), x0 + xn + (wn - misura(t("No"))) / 2.0, yt, _argb(BIANCO, alfa))
            _bottone(g, gr, x0 + xs, yb, ws, 0.22, alfa)
            c = s["carica"]
            if c > 0.0:  # il bianco entra da sinistra in 1 s (ritaglio sul rettangolo che cresce)
                g.d.GdipSetClipRect(gr, x0 + xs, yb, ws * c, ALTO_BOT, 0)
                _bottone(g, gr, x0 + xs, yb, ws, 1.0, alfa)
                g.d.GdipResetClip(gr)
            scritta = t("Conferma")
            xt = x0 + xs + (ws - misura(scritta) - 15.0) / 2.0
            colore = _argb(SCURO, (0.35 + 0.6 * c) * alfa)
            _spunta(g, gr, xt, yt + 3.0, colore)
            testo(g, gr, scritta, xt + 15.0, yt, colore)
            continue
        a = (s["fade"] if s["stato"] == "fatto" else 1.0) * alfa
        if s["stato"] == "faccio":
            testo(g, gr, t("Lo faccio…"), x0 + PAD_IN, yt, _argb(BIANCO, 0.6 * alfa))
        elif v["ok"]:
            _spunta(g, gr, x0 + PAD_IN, yt + 3.0, _argb(VERDE_CHIARO, a))
            testo(g, gr, taglia(t(v["esito"] or "Fatto"), largo, misura), x0 + PAD_IN + 16.0, yt, _argb(VERDE_CHIARO, a))
        else:
            testo(g, gr, taglia(t(v["esito"] or "Non riuscita"), largo, misura), x0 + PAD_IN, yt, _argb(AMBRA, a))
