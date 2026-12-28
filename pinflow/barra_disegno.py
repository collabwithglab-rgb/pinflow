"""disegno con GDI+: tutto il lavoro sui pixel lo fa Windows, Python dà solo i comandi."""
import ctypes
import ctypes.wintypes as wt
import math
from pathlib import Path

from pinflow import barra_vetro, logo, temi, testo_dw
from pinflow.barra_logica import ALTEZZA_CHIAMATA, LARGO_SI, MARGINE_SI
from pinflow.lingua import t

__all__ = ["ALTEZZA_TELA", "CY_TELA", "LARGHEZZA_TELA", "Tela", "disegna", "disegna_icona", "elemento_a", "gdip", "icona_vassoio",
           "misura_testo", "resa_testo"]

LARGHEZZA_TELA, ALTEZZA_TELA, CY_TELA = 520, 110, 45  # unità logiche: spazio per pillola più lunga e ombra
PARGB = 0x000E200B
FONT_TESTO = ("Segoe UI Variable Text", "Segoe UI")
BIANCO, ROSSO = 0xFFFFFF, 0xFF5A5F  # icona del vassoio: i colori della barra stanno in `temi`
CLSID_PNG = (0x557CF406, 0x1A04, 0x11D3, (0x9A, 0x73, 0x00, 0x00, 0xF8, 0x1E, 0xF3, 0x2E))
_V, _F, _I = ctypes.c_void_p, ctypes.c_float, ctypes.c_int
_PV = ctypes.POINTER(_V)


class _Avvio(ctypes.Structure):
    _fields_ = [("v", wt.UINT), ("cb", _V), ("sf", wt.BOOL), ("sc", wt.BOOL)]


class _Rett(ctypes.Structure):
    _fields_ = [("x", _F), ("y", _F), ("w", _F), ("h", _F)]


class _Punto(ctypes.Structure):
    _fields_ = [("x", _F), ("y", _F)]


class _Guid(ctypes.Structure):
    _fields_ = [("a", wt.DWORD), ("b", wt.WORD), ("c", wt.WORD), ("d", ctypes.c_ubyte * 8)]


_FIRME = {
    "GdipCreateBitmapFromScan0": [_I, _I, _I, _I, _V, _PV],
    "GdipGetImageGraphicsContext": [_V, _PV],
    "GdipDeleteGraphics": [_V],
    "GdipDisposeImage": [_V],
    "GdipGraphicsClear": [_V, wt.DWORD],
    "GdipFlush": [_V, _I],
    "GdipSetSmoothingMode": [_V, _I],
    "GdipSetPixelOffsetMode": [_V, _I],
    "GdipSetTextRenderingHint": [_V, _I],
    "GdipResetWorldTransform": [_V],
    "GdipTranslateWorldTransform": [_V, _F, _F, _I],
    "GdipScaleWorldTransform": [_V, _F, _F, _I],
    "GdipCreatePath": [_I, _PV],
    "GdipDeletePath": [_V],
    "GdipResetPath": [_V],
    "GdipAddPathArc": [_V, _F, _F, _F, _F, _F, _F],
    "GdipAddPathLine": [_V, _F, _F, _F, _F],
    "GdipAddPathBezier": [_V, *[_F] * 8],
    "GdipClosePathFigure": [_V],
    "GdipFillPath": [_V, _V, _V],
    "GdipSetClipPath": [_V, _V, _I],
    "GdipResetClip": [_V],
    "GdipFillEllipse": [_V, _V, _F, _F, _F, _F],
    "GdipCreateSolidFill": [wt.DWORD, _PV],
    "GdipSetSolidFillColor": [_V, wt.DWORD],
    "GdipDeleteBrush": [_V],
    "GdipCreatePen1": [wt.DWORD, _F, _I, _PV],
    "GdipSetPenColor": [_V, wt.DWORD],
    "GdipSetPenWidth": [_V, _F],
    "GdipSetPenStartCap": [_V, _I],
    "GdipSetPenEndCap": [_V, _I],
    "GdipSetPenLineJoin": [_V, _I],
    "GdipDeletePen": [_V],
    "GdipDrawLine": [_V, _V, _F, _F, _F, _F],
    "GdipDrawLines": [_V, _V, ctypes.POINTER(_Punto), _I],
    "GdipCreateFontFamilyFromName": [wt.LPCWSTR, _V, _PV],
    "GdipCreateFont": [_V, _F, _I, _I, _PV],
    "GdipStringFormatGetGenericTypographic": [_PV],
    "GdipDrawString": [_V, wt.LPCWSTR, _I, _V, ctypes.POINTER(_Rett), _V, _V],
    "GdipMeasureString": [_V, wt.LPCWSTR, _I, _V, ctypes.POINTER(_Rett), _V, ctypes.POINTER(_Rett), _V, _V],
    "GdipSaveImageToFile": [_V, wt.LPCWSTR, ctypes.POINTER(_Guid), _V],
    "GdipCreateHICONFromBitmap": [_V, ctypes.POINTER(wt.HICON)],
    "GdipCreateBitmapFromHICON": [wt.HICON, _PV],
    "GdipCreateBitmapFromFile": [wt.LPCWSTR, _PV],
    "GdipDrawImageRect": [_V, _V, _F, _F, _F, _F],
    "GdipSetInterpolationMode": [_V, _I],
}


class _Gdip:
    """Avvio pigro e una sola volta: importare il modulo non carica niente."""

    def __init__(self) -> None:
        d = ctypes.WinDLL("gdiplus", use_last_error=True)
        d.GdiplusStartup.argtypes = [ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(_Avvio), _V]
        d.GdiplusStartup.restype = _I
        for nome, args in _FIRME.items():
            fn = getattr(d, nome)
            fn.argtypes, fn.restype = args, _I
        testo_dw.aggancia(d)  # lettere col motore di Windows (DirectWrite + ClearType del monitor)
        self.token = ctypes.c_size_t(0)
        if d.GdiplusStartup(ctypes.byref(self.token), ctypes.byref(_Avvio(1, None, 0, 0)), None) != 0:
            raise OSError("GDI+ non disponibile")
        self.d = d
        self.font, self.formato = _V(), _V()
        famiglia = _V()
        for nome in FONT_TESTO:
            if d.GdipCreateFontFamilyFromName(nome, None, ctypes.byref(famiglia)) == 0:
                break
        d.GdipCreateFont(famiglia, 12.5, 0, 0, ctypes.byref(self.font))
        d.GdipStringFormatGetGenericTypographic(ctypes.byref(self.formato))
        self.pennello, self.penna, self.percorso = _V(), _V(), _V()
        d.GdipCreateSolidFill(0xFFFFFFFF, ctypes.byref(self.pennello))
        d.GdipCreatePen1(0xFFFFFFFF, 3.0, 0, ctypes.byref(self.penna))
        d.GdipSetPenStartCap(self.penna, 2)  # estremi tondi
        d.GdipSetPenEndCap(self.penna, 2)
        d.GdipSetPenLineJoin(self.penna, 2)
        d.GdipCreatePath(0, ctypes.byref(self.percorso))
        self._misura = None


_g: _Gdip | None = None


def gdip() -> _Gdip:
    global _g
    if _g is None:
        _g = _Gdip()
    return _g


def _argb(rgb: int, alfa: float) -> int:
    return (int(max(0.0, min(1.0, alfa)) * 255) << 24) | rgb


class Tela:
    """Bitmap premoltiplicata su cui si disegna; può stare su memoria propria o sui bit di una DIB della finestra."""

    def __init__(self, w: int, h: int, bits: int | None = None) -> None:
        self.w, self.h = w, h
        self._buf = None if bits else (ctypes.c_ubyte * (w * h * 4))()
        punt = bits if bits else ctypes.addressof(self._buf)
        d = gdip().d
        self.bmp, self.gr = _V(), _V()
        if d.GdipCreateBitmapFromScan0(w, h, w * 4, PARGB, punt, ctypes.byref(self.bmp)) != 0:
            raise OSError("bitmap GDI+ non creata")
        d.GdipGetImageGraphicsContext(self.bmp, ctypes.byref(self.gr))
        d.GdipSetSmoothingMode(self.gr, 5)  # antialias 8x8
        d.GdipSetPixelOffsetMode(self.gr, 4)
        d.GdipSetTextRenderingHint(self.gr, 4)  # antialias pieno, niente salti sotto la scala animata. Non ClearType: finestra trasparente
        testo_dw.registra(self.gr, punt, w, h)

    def chiudi(self) -> None:
        testo_dw.togli(self.gr)
        d = gdip().d
        d.GdipDeleteGraphics(self.gr)
        d.GdipDisposeImage(self.bmp)

    def salva_png(self, percorso: Path) -> None:
        a, b, c, e = CLSID_PNG
        guid = _Guid(a, b, c, (ctypes.c_ubyte * 8)(*e))
        percorso.parent.mkdir(parents=True, exist_ok=True)
        d = gdip().d
        d.GdipFlush(self.gr, 1)
        if d.GdipSaveImageToFile(self.bmp, str(percorso), ctypes.byref(guid), None) != 0:
            raise OSError("PNG non salvato")


def misura_testo(testo: str) -> float:
    """Larghezza in unità logiche, su una piccola tela di servizio."""
    g = gdip()
    if g._misura is None:
        g._misura = Tela(4, 4)
    fuori = _Rett()
    g.d.GdipMeasureString(g._misura.gr, testo, len(testo), g.font, ctypes.byref(_Rett(0, 0, 2000, 200)), g.formato,
                          ctypes.byref(fuori), None, None)
    return float(fuori.w)


def _pillola(g: _Gdip, x: float, y: float, w: float, h: float, rag: float | None = None) -> None:
    r = min(h, w) if rag is None else rag * 2
    d = g.d
    d.GdipResetPath(g.percorso)
    d.GdipAddPathArc(g.percorso, x, y, r, r, 180, 90)
    d.GdipAddPathArc(g.percorso, x + w - r, y, r, r, 270, 90)
    d.GdipAddPathArc(g.percorso, x + w - r, y + h - r, r, r, 0, 90)
    d.GdipAddPathArc(g.percorso, x, y + h - r, r, r, 90, 90)
    d.GdipClosePathFigure(g.percorso)


def _riempi(g: _Gdip, gr, colore: int) -> None:
    g.d.GdipSetSolidFillColor(g.pennello, colore)
    g.d.GdipFillPath(gr, g.pennello, g.percorso)


def _scrivi(g: _Gdip, gr, testo: str, x: float, colore: int) -> None:
    alto = 17.0  # altezza riga del carattere: centra il testo sulla pillola
    g.d.GdipSetSolidFillColor(g.pennello, colore)
    g.d.GdipDrawString(gr, testo, len(testo), g.font, ctypes.byref(_Rett(round(x), -alto / 2, 400, alto + 4)), g.formato, g.pennello)


def resa_testo(stile: dict, riposo: bool) -> int:
    """Come si scrivono le lettere: mentre qualcosa si muove antialias semplice; ferme, il motore di Windows, col ClearType
    solo sul fondo pieno (sul vetro farebbe aloni colorati) e in grigio sul vetro."""
    return 4 if not riposo else testo_dw.GRIGIO if stile["vetro"] else testo_dw.CLEARTYPE


def disegna(tela: Tela, f: dict, dpi: float = 1.0, stile: dict | None = None) -> None:
    """Un fotogramma. f arriva da barra_logica.Modello.passo; l'opacità generale la applica la finestra."""
    s = stile or temi.STILE_PREDEFINITO_SOLIDO
    tx, tx_inv, rosso, ambra = s["testo"], s["testo_inv"], s["rosso"], s["ambra"]
    chiaro = bool(s.get("chiaro"))
    g, gr = gdip(), tela.gr
    d = g.d
    d.GdipGraphicsClear(gr, 0)
    d.GdipResetWorldTransform(gr)
    d.GdipSetTextRenderingHint(gr, resa_testo(s, f["scala"] >= 0.999))
    d.GdipTranslateWorldTransform(gr, tela.w / 2.0, getattr(tela, "cy", CY_TELA) * dpi, 1)
    d.GdipScaleWorldTransform(gr, f["scala"] * dpi, f["scala"] * dpi, 0)
    d.GdipTranslateWorldTransform(gr, 0.0, f["dy"] + f["cy_off"], 0)

    w, h = f["w"], f["h"]
    sx = -w / 2.0
    barra_vetro.disegna_superficie(g, gr, tela, sx, -h / 2.0, w, h, f["raggio"], 1.0, s, compatto=(f["scheda"] is None))

    p = f["pezzi"]
    if p["chip"] > 0.01:  # il cervello dell'agente, a sinistra
        from pinflow.barra_agente_disegno import disegna_chip
        disegna_chip(g, gr, f["chip"], sx, p["chip"], stile=s)
    if p["sc"] > 0.01 and f["scheda"] is not None:  # la risposta
        from pinflow.barra_scheda_disegno import disegna_scheda
        disegna_scheda(g, gr, f, sx, p["sc"], stile=s)
    if p["onda"] > 0.01:
        d.GdipSetPenWidth(g.penna, 3.0)
        x0 = sx + f["onda_x"] - 36.0
        for i, (alt, op) in enumerate(f["barre"]):
            a = op * p["onda"]
            if a > 0.02:
                d.GdipSetPenColor(g.penna, _argb(tx, a))
                y = max(0.01, (alt - 3.0) / 2.0)
                d.GdipDrawLine(gr, g.penna, x0 + i * 6.0, -y, x0 + i * 6.0, y)
    if p["x"] > 0.01:
        a = p["x"]
        g.d.GdipSetSolidFillColor(g.pennello, _argb(tx, (0.10 if chiaro else 0.14) * a))
        d.GdipFillEllipse(gr, g.pennello, sx + 6.0, -13.0, 26.0, 26.0)
        d.GdipSetPenWidth(g.penna, 2.0)
        d.GdipSetPenColor(g.penna, _argb(tx, a))
        cx = sx + 19.0
        d.GdipDrawLine(gr, g.penna, cx - 3.5, -3.5, cx + 3.5, 3.5)
        d.GdipDrawLine(gr, g.penna, cx + 3.5, -3.5, cx - 3.5, 3.5)
    if p["s"] > 0.01:
        g.d.GdipSetSolidFillColor(g.pennello, _argb(tx, (0.10 if chiaro else 0.14) * p["s"]))
        d.GdipFillEllipse(gr, g.pennello, sx + w - 32.0, -13.0, 26.0, 26.0)
        _pillola(g, sx + w - 23.5, -4.5, 9.0, 9.0, 2.5)
        _riempi(g, gr, _argb(rosso, p["s"]))
    if p["tm"] > 0.01:
        _scrivi(g, gr, f["timer"], sx + w - f["tm_dx"], _argb(ambra if f["limite"] else tx, p["tm"] * (1.0 if f["limite"] else s["tenue"])))
    if p["m"] > 0.01 and f["testo"]:
        _scrivi(g, gr, f["testo"], sx + f["msg_x"], _argb(tx, p["m"]))
    if p["r"] > 0.01:
        _pillola(g, sx + w - 70.0, -13.0, 64.0, 26.0)
        _riempi(g, gr, _argb(tx, p["r"]))
        _scrivi(g, gr, t("Riprova"), sx + w - 60.0, _argb(tx_inv, p["r"]))
    if p["k"] > 0.01 and f["spunta"] > 0.0:
        _spunta(g, gr, f["spunta"], p["k"], tx)
    if p["d"] > 0.01:  # tre pallini che si accendono uno dopo l'altro, un giro ogni 1,2 s
        for i in range(3):
            acceso = math.sin(math.pi * ((f["ms"] / 1200.0 - i * 0.167) % 1.0)) ** 2
            d.GdipSetSolidFillColor(g.pennello, _argb(tx, (0.25 + 0.75 * acceso) * p["d"]))
            d.GdipFillEllipse(gr, g.pennello, sx + f["punti_x"] + i * 7.0, -2.0, 4.0, 4.0)
    if p["ic"] > 0.01 or p["c"] > 0.01 or p["ap"] > 0.01 or p["xc"] > 0.01:
        from pinflow import barra_chiamata as bc  # qui: quel modulo si serve di questo

        if p["ic"] > 0.01:
            bc.disegna_icona_app(g, gr, f, sx, p["ic"], stile=s)
        if p["c"] > 0.01:
            bc.disegna_domanda(g, gr, sx, w, p["c"], stile=s)
        if p["ap"] > 0.01:
            bc.disegna_apri(g, gr, sx, w, p["ap"], stile=s)
        d.GdipResetClip(gr)
        if p["xc"] > 0.01:
            bc.disegna_x(g, gr, sx, p["xc"], stile=s)
    d.GdipResetClip(gr)
    if f.get("fumetto") is not None or f.get("passi") is not None:  # V4 parole e V3 passi, fuori dalla pillola
        from pinflow.barra_sopra import disegna_sopra
        disegna_sopra(g, gr, f, h, stile=s, tela=tela)
    d.GdipFlush(gr, 1)


def _spunta(g: _Gdip, gr, avanz: float, alfa: float, colore: int = BIANCO) -> None:
    """La spunta si disegna da sinistra a destra, come in anteprima."""
    punti = [(-5.5, 0.5), (-1.9, 4.1), (5.5, -3.9)]
    lung = [5.09, 10.89]
    resto = avanz * sum(lung)
    usati = [punti[0]]
    for i, tratto in enumerate(lung):
        a, b = punti[i], punti[i + 1]
        q = min(1.0, resto / tratto)
        usati.append((a[0] + (b[0] - a[0]) * q, a[1] + (b[1] - a[1]) * q))
        resto -= tratto
        if resto <= 0:
            break
    arr = (_Punto * len(usati))(*[_Punto(x, y) for x, y in usati])
    g.d.GdipSetPenWidth(g.penna, 2.0)
    g.d.GdipSetPenColor(g.penna, _argb(colore, alfa))
    g.d.GdipDrawLines(gr, g.penna, arr, len(usati))


def elemento_a(x: float, y: float, stato: str, w: float) -> str:
    """Quale pulsante sta sotto il mouse. x, y in unità logiche, rispetto al centro della pillola."""
    sx = -w / 2.0
    if stato == "chiamata":
        if (x - (sx + 5.0)) ** 2 + (y + ALTEZZA_CHIAMATA / 2.0 - 5.0) ** 2 <= 13.0**2:
            return "no"
        if sx + w - LARGO_SI - MARGINE_SI - 2.0 <= x <= sx + w - MARGINE_SI + 2.0 and abs(y) <= 17.0:
            return "si"
    elif stato == "registro":
        if (x - (sx + 5.0)) ** 2 + (y + ALTEZZA_CHIAMATA / 2.0 - 5.0) ** 2 <= 13.0**2:
            return "xc"
        if (x - (sx + w - 19.0)) ** 2 + y**2 <= 15.0**2:
            return "sc"
    elif stato == "salvato":
        if x >= sx + w - 56.0 and abs(y) <= ALTEZZA_CHIAMATA / 2.0:
            return "ap"
    elif stato == "bloccato":
        if (x - (sx + 19.0)) ** 2 + y**2 <= 15.0**2:
            return "x"
        if (x - (sx + w - 19.0)) ** 2 + y**2 <= 15.0**2:
            return "s"
    elif stato == "fallita" and sx + w - 72.0 <= x <= sx + w - 4.0 and abs(y) <= 15.0:
        return "r"
    return ""


def icona_vassoio(stato: str) -> int:
    """HICON per l'area di notifica: pronta (bianca su nero), registra (rossa), spenta (grigia)."""
    t = Tela(32, 32)
    disegna_icona(t, 32, {"registra": ROSSO, "spenta": 0x8A8A8A}.get(stato, BIANCO))
    ic = wt.HICON()
    gdip().d.GdipCreateHICONFromBitmap(t.bmp, ctypes.byref(ic))
    t.chiudi()
    return int(ic.value or 0)


def _tracciato(g: _Gdip, disegno: str) -> None:
    d, qui = g.d, [0.0, 0.0]
    d.GdipResetPath(g.percorso)
    for comando, n in logo.tratti(disegno):
        if comando == "Z":
            d.GdipClosePathFigure(g.percorso)
            continue
        if comando == "L":
            d.GdipAddPathLine(g.percorso, *qui, *n)
        elif comando == "C":
            d.GdipAddPathBezier(g.percorso, *qui, *n)
        qui = n[-2:]


def disegna_icona(t: Tela, lato: int, colore: int = BIANCO) -> None:
    """Il logo sul suo quadrato di vetro: lo stesso sul desktop, nella finestra e accanto all'orologio, dove il colore dice lo stato."""
    g, d, gr = gdip(), gdip().d, t.gr
    piccola, minima, normale = lato < 64, lato < 32, colore == BIANCO
    cx, cy = logo.CENTRO
    largo = 1130.0 if piccola else logo.LATO + 30.0  # sotto i 64 pixel il segno riempie il quadrato, o diventa una macchia
    if piccola:
        cx, cy = 1034.0, 1000.0
    d.GdipScaleWorldTransform(gr, lato / largo, lato / largo, 0)
    d.GdipTranslateWorldTransform(gr, largo / 2.0 - cx, largo / 2.0 - cy, 0)

    def quadrato(meta: float) -> tuple[float, float, float, float]:
        _pillola(g, cx - meta, cy - meta, meta * 2, meta * 2, meta * 0.5)
        return cx - meta, cy - meta, cx + meta, cy + meta

    def stendi(colore: int, ripassa: bool = piccola) -> None:
        _riempi(g, gr, _argb(colore, 1.0))
        if ripassa:  # il segno è sottile: in piccolo si ripassa il contorno, o sparisce
            d.GdipSetPenWidth(g.penna, largo / lato * 0.95)
            d.GdipSetPenColor(g.penna, _argb(colore, 1.0))
            d.GdipDrawPath(gr, g.penna, g.percorso)

    if piccola:
        quadrato(largo / 2.0)
        _riempi(g, gr, _argb(logo.FONDO, 1.0))
    else:
        barra_vetro.sfuma(g, gr, *quadrato(logo.LATO / 2.0), _argb(logo.ALONE, 1.0), _argb(logo.ALONE, 0.55))
        barra_vetro.sfuma(g, gr, *quadrato(logo.LATO / 2.0 - 10.0), _argb(logo.VETRO[0], 1.0), _argb(logo.VETRO[1], 1.0))
        barra_vetro.sfuma(g, gr, *quadrato(logo.LATO / 2.0 - 52.0), _argb(logo.ALONE, 0.5), _argb(logo.ALONE, 0.3))
        barra_vetro.sfuma(g, gr, *quadrato(logo.LATO / 2.0 - 61.0), _argb(logo.VETRO[2], 1.0), _argb(logo.VETRO[3], 1.0))
    if not minima:  # sotto i 32 pixel l'arco di mezzo toccherebbe l'occhio e la P
        _tracciato(g, logo.SEGNO_GRIGIO)
        stendi(logo.GRIGIO if normale else colore)
    for x, y, w, h, tinta in logo.BARRE:
        _pillola(g, x, y, w, h)
        stendi(tinta if normale else colore, piccola and not minima)  # ripassate, a 16 pixel sarebbero una macchia sola
    chiaro = BIANCO if normale or colore == ROSSO else colore
    _tracciato(g, logo.SEGNO)
    stendi(chiaro)
    _pillola(g, *logo.OCCHIO)
    stendi(chiaro)
    d.GdipFlush(t.gr, 1)
