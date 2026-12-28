"""disegno della risposta formattata con GDI+ (font per stile, sfondi, formule).

Nitidezza: qui il testo usa TextRenderingHint 4 (AntiAlias); la misura ha una tela propria con lo stesso hint, così l'a capo
combacia col disegno. Le immagini delle formule sono bitmap PARGB create dai byte (nessuna copia) e liberate subito."""
import ctypes
from collections.abc import Callable

from pinflow import temi
from pinflow.barra_disegno import FONT_TESTO, PARGB, Tela, _argb, _pillola, _Rett, gdip

__all__ = ["HINT", "disegna_risposta", "misura_ricca", "testo_stile"]

HINT = 4
FONT_MONO = ("Cascadia Mono", "Consolas", "Courier New")
CORPO, CORPO_TITOLO, CORPO_MONO = 13.5, 15.5, 12.5
_V, _F, _I = ctypes.c_void_p, ctypes.c_float, ctypes.c_int
_font: dict[tuple, _V] = {}
_pronte: list = []
_tela: list = []


def _prepara(d) -> None:
    if not _pronte:
        d.GdipCreateImageAttributes.argtypes, d.GdipCreateImageAttributes.restype = [ctypes.POINTER(_V)], _I
        d.GdipSetImageAttributesColorMatrix.argtypes = [_V, _I, ctypes.c_int, ctypes.POINTER(_F), _V, _I]
        d.GdipSetImageAttributesColorMatrix.restype = _I
        d.GdipDrawImageRectRect.argtypes = [_V, _V, _F, _F, _F, _F, _F, _F, _F, _F, _I, _V, _V, _V]
        d.GdipDrawImageRectRect.restype = _I
        d.GdipDisposeImageAttributes.argtypes, d.GdipDisposeImageAttributes.restype = [_V], _I
        _pronte.append(True)


def _corpo(stile: str, base: float) -> float:
    if "h" in stile:
        return CORPO_TITOLO * base / CORPO
    return CORPO_MONO * base / CORPO if ("c" in stile or "k" in stile) else base


def _fonte(g, stile: str, base: float) -> _V:
    """Font per stile (b grassetto, i corsivo, c/k spaziatura fissa, h titolo), creato una volta."""
    mono = "c" in stile or "k" in stile
    chiave = (mono, "b" in stile, "i" in stile, round(_corpo(stile, base), 2))
    if chiave not in _font:
        flag = (1 if chiave[1] else 0) | (2 if chiave[2] else 0)
        font = _V()
        for nome in FONT_MONO if mono else FONT_TESTO + ("Segoe UI",):
            fam = _V()
            if g.d.GdipCreateFontFamilyFromName(nome, None, ctypes.byref(fam)) != 0:
                continue
            if g.d.GdipCreateFont(fam, chiave[3], flag, 0, ctypes.byref(font)) == 0 and font:
                break
            font = _V()
        if not font:  # nessuno stile disponibile: il font normale
            g.d.GdipCreateFont(_V(), chiave[3], 0, 0, ctypes.byref(font))
        _font[chiave] = font if font else g.font
    return _font[chiave]


def _tela_misura(g) -> Tela:
    if not _tela:
        t = Tela(4, 4)
        g.d.GdipSetTextRenderingHint(t.gr, HINT)
        _tela.append(t)
    return _tela[0]


def misura_ricca(base: float) -> Callable[..., float]:
    """misura(testo, stile="") in unità logiche, per un corpo base (13,5 la risposta, 11,5 il piè di pagina)."""
    def misura_testo(t: str, stile: str = "") -> float:
        g = gdip()
        fuori = _Rett()
        g.d.GdipMeasureString(_tela_misura(g).gr, t, len(t), _fonte(g, stile, base), ctypes.byref(_Rett(0, 0, 4000, 200)),
                              g.formato, ctypes.byref(fuori), None, None)
        return float(fuori.w)
    return misura_testo


def testo_stile(g, gr, scritta: str, x: float, y: float, colore: int, stile: str = "", base: float = CORPO) -> None:
    """Scrive con il font dello stile. y è la cima della riga (altezza `RIGA`): il testo si centra da solo."""
    if scritta:
        g.d.GdipSetSolidFillColor(g.pennello, colore)
        g.d.GdipDrawString(gr, scritta, len(scritta), _fonte(g, stile, base), ctypes.byref(_Rett(round(x), y, 4000, 40)),
                           g.formato, g.pennello)


def _rettangolo(g, gr, x: float, y: float, w: float, h: float, raggio: float, colore: int) -> None:
    _pillola(g, x, y, w, h, raggio)
    g.d.GdipSetSolidFillColor(g.pennello, colore)
    g.d.GdipFillPath(gr, g.pennello, g.percorso)


def _immagine(g, gr, img: dict, x: float, y: float, w: float, h: float, alfa: float, colore: int = 0xFFFFFF) -> None:
    """Formula: bitmap dai byte RGBA premoltiplicati; con colore scuro (tema chiaro) o dissolvenza applica una matrice colore."""
    d, bmp = g.d, _V()
    if d.GdipCreateBitmapFromScan0(img["pw"], img["ph"], img["pw"] * 4, PARGB, ctypes.addressof(img["buf"]), ctypes.byref(bmp)) != 0:
        return
    try:
        d.GdipSetInterpolationMode(gr, 7)  # bicubica di qualità: la formula è a doppia risoluzione
        attr = _V()
        tinta = (colore & 0xFFFFFF) != 0xFFFFFF
        if (alfa < 0.99 or tinta) and d.GdipCreateImageAttributes(ctypes.byref(attr)) == 0:
            m = (_F * 25)(0.0)
            m[0] = ((colore >> 16) & 255) / 255.0
            m[6] = ((colore >> 8) & 255) / 255.0
            m[12] = (colore & 255) / 255.0
            m[18] = max(0.0, alfa)
            m[24] = 1.0
            d.GdipSetImageAttributesColorMatrix(attr, 1, 1, m, None, 0)
            d.GdipDrawImageRectRect(gr, bmp, x, y, w, h, 0.0, 0.0, float(img["pw"]), float(img["ph"]), 2, attr, None, None)
            d.GdipDisposeImageAttributes(attr)
        else:
            d.GdipDrawImageRect(gr, bmp, x, y, w, h)
    finally:
        d.GdipDisposeImage(bmp)


def disegna_risposta(g, gr, lay, avanz: list[float], x0: float, y_r: float, larghezza: float, alfa: float, riga: float,
                     stile: dict | None = None) -> None:
    """Sfondi dei blocchi, poi gli elementi che entrano uno alla volta (`avanz` = opacità per elemento di `lay.parole`)."""
    s_tema = stile or temi.STILE_PREDEFINITO_SOLIDO
    tx = s_tema["testo"]
    chiaro = bool(s_tema.get("chiaro"))
    _prepara(g.d)
    for tipo, y0, y1, idx in lay.sfondi_t:
        a = avanz[idx] if idx < len(avanz) else 1.0
        if a > 0.01:
            op = (0.05 if chiaro else 0.06) if tipo == "f" else (0.06 if chiaro else 0.08)
            _rettangolo(g, gr, x0, y_r + y0, larghezza, y1 - y0, 12.0 if tipo == "f" else 10.0, _argb(tx, op * a * alfa))
    for (parola, x, i), (stile_el, w, extra), a in zip(lay.parole, lay.elem, avanz):
        if a <= 0.01:
            break  # entrano in ordine: dopo la prima invisibile lo sono tutte
        y, h = lay.meta[i]
        if stile_el == "@":
            img, ih = extra
            _immagine(g, gr, img, x0 + x, y_r + y + (h - ih) / 2.0, w, ih, a * alfa, tx)
            continue
        if extra:  # codice in riga: sfondo arrotondato
            _rettangolo(g, gr, x0 + extra[0], y_r + y + 1.8, extra[1] - extra[0], h - 3.6, 5.0,
                        _argb(tx, (0.09 if chiaro else 0.12) * a * alfa))
        corpo = _corpo(stile_el, CORPO)
        top = y + h / 2.0 - 0.665 * corpo + (0.6 if "c" in stile_el or "k" in stile_el else 0.0) - 0.4
        testo_stile(g, gr, parola, x0 + x, y_r + top, _argb(tx, a * alfa * (0.86 if "k" in stile_el else 1.0)), stile_el)
