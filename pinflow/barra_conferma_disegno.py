"""disegno GDI+ dei ✅/❌ nella scheda. Logica in `barra_conferma.py`.

Col colore del testo del tema: riquadro 8%, «No» 12%, «Conferma» 22% che si riempie da sinistra (lì la scritta si
inverte), esito verde o ambra se il telefono dice di no.
"""
import ctypes

from pinflow import temi
from pinflow.barra_conferma import ALTO_BOT, PAD_IN, RIGA_C, Conferme
from pinflow.barra_disegno import _argb, _pillola
from pinflow.barra_scheda import taglia
from pinflow.lingua import t

__all__ = ["disegna_conferme"]

_V, _F = ctypes.c_void_p, ctypes.c_float
_pronte: list = []


def _prepara(d) -> None:
    """Il ritaglio non lo usava nessuno: firme impostate una volta (handle a 64 bit, mai troncati)."""
    if not _pronte:
        d.GdipSetClipRect.argtypes, d.GdipSetClipRect.restype = [_V, _F, _F, _F, _F, ctypes.c_int], ctypes.c_int
        d.GdipSaveGraphics.argtypes, d.GdipSaveGraphics.restype = [_V, ctypes.POINTER(ctypes.c_uint)], ctypes.c_int
        d.GdipRestoreGraphics.argtypes, d.GdipRestoreGraphics.restype = [_V, ctypes.c_uint], ctypes.c_int
        _pronte.append(True)


def _bottone(g, gr, x: float, y: float, w: float, fondo: float, alfa: float, colore: int) -> None:
    g.d.GdipSetSolidFillColor(g.pennello, _argb(colore, fondo * alfa))
    _pillola(g, x, y, w, ALTO_BOT, ALTO_BOT / 2.0)
    g.d.GdipFillPath(gr, g.pennello, g.percorso)


def _spunta(g, gr, x: float, y: float, colore: int) -> None:
    g.d.GdipSetPenWidth(g.penna, 1.8)
    g.d.GdipSetPenColor(g.penna, colore)
    g.d.GdipDrawLine(gr, g.penna, x, y + 4.0, x + 3.2, y + 7.2)
    g.d.GdipDrawLine(gr, g.penna, x + 3.2, y + 7.2, x + 9.5, y + 0.5)


def disegna_conferme(g, gr, conf: Conferme, stati: list[dict], x0: float, y0: float, alfa: float, testo, misura,
                     stile: dict | None = None) -> None:
    """`testo(g, gr, scritta, x, y, colore, misura)` e `misura(scritta)` della scheda (12,5 px)."""
    s_tema = stile or temi.STILE_PREDEFINITO_SOLIDO
    tx, tx_inv, ambra, verde_ok = s_tema["testo"], s_tema["testo_inv"], s_tema["ambra"], s_tema["verde_chiaro"]
    _prepara(g.d)
    largo = conf.larghezza - 2 * PAD_IN - 16.0
    for v, s in zip(conf.voci, stati):
        y = y0 + v["y"]
        g.d.GdipSetSolidFillColor(g.pennello, _argb(tx, 0.08 * alfa))
        _pillola(g, x0, y, conf.larghezza, v["h"], 14.0)
        g.d.GdipFillPath(gr, g.pennello, g.percorso)
        for k, riga in enumerate(v["righe"]):
            testo(g, gr, riga, x0 + PAD_IN, y + PAD_IN + k * RIGA_C, _argb(tx, 0.9 * alfa))
        (xn, yb, wn), (xs, _, ws) = conf.bottoni(v)
        yb += y0
        yt = yb + (ALTO_BOT - 15.0) / 2.0
        if s["stato"] == "attesa":
            _bottone(g, gr, x0 + xn, yb, wn, 0.12, alfa, tx)
            testo(g, gr, t("No"), x0 + xn + (wn - misura(t("No"))) / 2.0, yt, _argb(tx, alfa))
            _bottone(g, gr, x0 + xs, yb, ws, 0.22, alfa, tx)
            c, scritta = s["carica"], t("Conferma")
            xt = x0 + xs + (ws - misura(scritta) - 15.0) / 2.0
            chiara = _argb(tx, (0.6 + 0.35 * c) * alfa)
            _spunta(g, gr, xt, yt + 3.0, chiara)
            testo(g, gr, scritta, xt + 15.0, yt, chiara)
            if c > 0.0:  # il pieno entra da sinistra in 1 s (ritaglio sul rettangolo che cresce)
                stato = ctypes.c_uint(0)
                g.d.GdipSaveGraphics(gr, ctypes.byref(stato))  # 1 = dentro al ritaglio della scheda, che poi torna com'era
                g.d.GdipSetClipRect(gr, x0 + xs, yb, ws * c, ALTO_BOT, 1)
                _bottone(g, gr, x0 + xs, yb, ws, 1.0, alfa, tx)
                _spunta(g, gr, xt, yt + 3.0, _argb(tx_inv, 0.95 * alfa))  # sul pieno la scritta si inverte, fuori resta leggibile
                testo(g, gr, scritta, xt + 15.0, yt, _argb(tx_inv, 0.95 * alfa))
                g.d.GdipRestoreGraphics(gr, stato)
            continue
        a = (s["fade"] if s["stato"] == "fatto" else 1.0) * alfa
        if s["stato"] == "faccio":
            testo(g, gr, t("Lo faccio…"), x0 + PAD_IN, yt, _argb(tx, 0.6 * alfa))
        elif v["ok"]:
            _spunta(g, gr, x0 + PAD_IN, yt + 3.0, _argb(verde_ok, a))
            testo(g, gr, taglia(t(v["esito"] or "Fatto"), largo, misura), x0 + PAD_IN + 16.0, yt, _argb(verde_ok, a))
        else:
            testo(g, gr, taglia(t(v["esito"] or "Non riuscita"), largo, misura), x0 + PAD_IN, yt, _argb(ambra, a))
