"""le lettere della barra col motore di Windows (DirectWrite + ClearType del monitor).

GDI+ sul 1080p sgrana il testo piccolo. Qui `GdipDrawString` viene intercettato: quando chi disegna ha scelto il
ClearType (suggerimento 5 = sfondo pieno, barra ferma) la scritta va in coda e viene disegnata da Direct2D con le
impostazioni ClearType del monitor dove sta la barra; in tutti gli altri casi (animazioni, fondi trasparenti) resta GDI+.
La coda si svuota prima di ogni forma disegnata dopo (l'ordine dei livelli resta quello di prima) e a ogni `GdipFlush`.
Se Direct2D non parte o sbaglia, si torna a GDI+ per sempre: mai una barra senza testo.
"""
import ctypes
import ctypes.wintypes as wt
import logging
import uuid

import numpy as np

__all__ = ["aggancia", "attivo", "monitor", "registra", "togli"]

log = logging.getLogger(__name__)
_V, _F, _I, _L = ctypes.c_void_p, ctypes.c_float, ctypes.c_int, ctypes.c_long
GRIGIO = 3  # TextRenderingHintAntiAliasGridFit: DirectWrite senza colori, per il vetro (aloni) ma più nitido di GDI+
CLEARTYPE = 5  # TextRenderingHintClearTypeGridFit: per chi disegna vuol dire «sotto c'è un fondo pieno»
_FORME = ("GdipFillPath", "GdipFillEllipse", "GdipDrawLine", "GdipDrawLines", "GdipDrawImageRect")
_MAX_CACHE = 600


class _PF(ctypes.Structure):
    _fields_ = [("fmt", _I), ("alpha", _I)]


class _RTP(ctypes.Structure):
    _fields_ = [("tipo", _I), ("pf", _PF), ("dx", _F), ("dy", _F), ("uso", _I), ("livello", _I)]


class _Col(ctypes.Structure):
    _fields_ = [("r", _F), ("g", _F), ("b", _F), ("a", _F)]


class _RF(ctypes.Structure):
    _fields_ = [("l", _F), ("t", _F), ("r", _F), ("b", _F)]


class _P2(ctypes.Structure):
    _fields_ = [("x", _F), ("y", _F)]


class _Metriche(ctypes.Structure):
    _fields_ = [("l", _F), ("t", _F), ("w", _F), ("w_spazi", _F), ("h", _F), ("lw", _F), ("lh", _F), ("bidi", wt.UINT), ("righe", wt.UINT)]


class _BMI(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("w", ctypes.c_int32), ("h", ctypes.c_int32), ("planes", ctypes.c_uint16),
                ("bits", ctypes.c_uint16), ("resto", ctypes.c_uint32 * 6)]


class _RettG(ctypes.Structure):  # RectF di GDI+
    _fields_ = [("x", _F), ("y", _F), ("w", _F), ("h", _F)]


_proto: dict = {}


def _m(obj, idx: int, res, *args):
    """Metodo COM numero `idx` della vtable di `obj`."""
    p = _proto.get((res, args))
    if p is None:
        p = _proto[(res, args)] = ctypes.WINFUNCTYPE(res, _V, *args)
    return p(ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(_V))).contents[idx])


def _rilascia(obj) -> None:
    if obj:
        _m(obj, 2, ctypes.c_ulong)(obj)


def _iid(s: str):
    return (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(s).bytes_le)


class _Stato:
    def __init__(self) -> None:
        self.d = None  # gdiplus WinDLL
        self.orig: dict = {}
        self.tele: dict[int, tuple[int, int, int]] = {}
        self.code: dict[int, list] = {}
        self.font: dict[int, tuple | None] = {}
        self.formati: dict = {}
        self.layout: dict = {}
        self.attivo, self.guasto = True, False
        self.mon, self.mon_param = None, None
        self.fab = self.dw = self.rt = self.pennello = self.par = self.matrice = None
        self.dc, self.hbm, self.vista, self.lato = None, None, None, (0, 0)


_s = _Stato()


def attivo(si: bool) -> None:
    """Spegne o riaccende DirectWrite (confronti e prove)."""
    _s.attivo = bool(si)


def monitor(hmon) -> None:
    """Il monitor dove sta la barra: il ClearType segue le sue impostazioni (sintonia di Windows)."""
    v = int(hmon or 0)
    if v != _s.mon:
        _s.mon = v
        _rilascia(_s.par)
        _s.par = None


def registra(gr, punt: int, w: int, h: int) -> None:
    _s.tele[_k(gr)] = (int(punt), int(w), int(h))


def togli(gr) -> None:
    _s.tele.pop(_k(gr), None)
    _s.code.pop(_k(gr), None)


def _k(gr) -> int:
    return int(gr.value or 0) if isinstance(gr, _V) else int(gr or 0)


def aggancia(d) -> None:
    """Da `_Gdip.__init__`, dopo le firme: avvolge testo, forme e flush della DLL di GDI+."""
    if _s.d is not None:
        return
    _s.d = d
    for nome, args in {"GdipGetFamily": [_V, ctypes.POINTER(_V)], "GdipGetFamilyName": [_V, ctypes.c_wchar_p, ctypes.c_ushort],
                       "GdipDeleteFontFamily": [_V], "GdipGetFontSize": [_V, ctypes.POINTER(_F)],
                       "GdipGetFontStyle": [_V, ctypes.POINTER(_I)], "GdipGetFontUnit": [_V, ctypes.POINTER(_I)],
                       "GdipGetCellAscent": [_V, _I, ctypes.POINTER(ctypes.c_ushort)],
                       "GdipGetEmHeight": [_V, _I, ctypes.POINTER(ctypes.c_ushort)],
                       "GdipCreateMatrix": [ctypes.POINTER(_V)], "GdipGetWorldTransform": [_V, _V],
                       "GdipGetMatrixElements": [_V, ctypes.POINTER(_F * 6)], "GdipGetClipBounds": [_V, ctypes.POINTER(_RettG)],
                       "GdipGetSolidFillColor": [_V, ctypes.POINTER(wt.DWORD)], "GdipGetTextRenderingHint": [_V, ctypes.POINTER(_I)]}.items():
        fn = getattr(d, nome)
        fn.argtypes, fn.restype = args, _I
    for nome in ("GdipDrawString", "GdipFlush", "GdipGraphicsClear", *_FORME):
        _s.orig[nome] = getattr(d, nome)
    d.GdipDrawString = _scrivi
    d.GdipFlush = lambda gr, modo: (_svuota(gr), _s.orig["GdipFlush"](gr, modo))[1]
    d.GdipGraphicsClear = lambda gr, col: (_s.code.pop(_k(gr), None), _s.orig["GdipGraphicsClear"](gr, col))[1]
    for nome in _FORME:
        setattr(d, nome, _forma(_s.orig[nome]))


def _forma(orig):
    def f(gr, *a):
        if _s.code.get(_k(gr)):
            _svuota(gr)
        return orig(gr, *a)
    return f


def _info_font(font: int):
    """(famiglia, corpo, peso, corsivo, ascesa/em) dal font GDI+; None se l'unità non è in pixel."""
    if font in _s.font:
        return _s.font[font]
    d, fam, info = _s.d, _V(), None
    corpo, stile, unita = _F(), _I(), _I()
    if d.GdipGetFamily(font, ctypes.byref(fam)) == 0:
        nome = ctypes.create_unicode_buffer(32)
        asc, em = ctypes.c_ushort(), ctypes.c_ushort()
        d.GdipGetFamilyName(fam, nome, 0)
        d.GdipGetFontSize(font, ctypes.byref(corpo))
        d.GdipGetFontStyle(font, ctypes.byref(stile))
        d.GdipGetFontUnit(font, ctypes.byref(unita))
        d.GdipGetCellAscent(fam, stile.value & 3, ctypes.byref(asc))
        d.GdipGetEmHeight(fam, stile.value & 3, ctypes.byref(em))
        d.GdipDeleteFontFamily(fam)
        if unita.value in (0, 2) and em.value and nome.value:
            info = (nome.value, corpo.value, 700 if stile.value & 1 else 400, 1 if stile.value & 2 else 0, asc.value / em.value)
    _s.font[font] = info
    return info


def _scrivi(gr, testo, n, font, rett, formato, pennello):
    orig = _s.orig["GdipDrawString"]
    k = _k(gr)
    if not _s.attivo or _s.guasto or k not in _s.tele or not testo:
        return orig(gr, testo, n, font, rett, formato, pennello)
    d, hint = _s.d, _I()
    d.GdipGetTextRenderingHint(gr, ctypes.byref(hint))
    info = _info_font(_k(font)) if hint.value in (CLEARTYPE, GRIGIO) else None
    if info is None or not _pronto():
        return orig(gr, testo, n, font, rett, formato, pennello)
    el = _F * 6
    m = el()
    d.GdipGetWorldTransform(gr, _s.matrice)
    d.GdipGetMatrixElements(_s.matrice, ctypes.byref(m))
    s = m[0]
    if s <= 0.0 or abs(m[1]) > 1e-5 or abs(m[2]) > 1e-5 or abs(m[3] - s) > 1e-4:
        return orig(gr, testo, n, font, rett, formato, pennello)
    r = rett._obj if hasattr(rett, "_obj") else rett.contents
    col, clip = wt.DWORD(), _RettG()
    d.GdipGetSolidFillColor(pennello, ctypes.byref(col))
    d.GdipGetClipBounds(gr, ctypes.byref(clip))
    fam, corpo, peso, corsivo, asc = info
    px = corpo * s
    base = round(s * r.y + m[5] + asc * px)  # linea di base sul pixel intero: aste orizzontali nitide
    x = round(s * r.x + m[4])
    lay, larg = _layout(str(testo)[: int(n)], fam, px, peso, corsivo, asc)
    if not lay:
        return orig(gr, testo, n, font, rett, formato, pennello)
    margine = px * 0.35 + 2.0
    cx0, cy0 = s * clip.x + m[4], s * clip.y + m[5]
    cx1, cy1 = cx0 + s * clip.w, cy0 + s * clip.h
    _s.code.setdefault(k, []).append((x, base - asc * px, lay, col.value, (max(cx0, x - margine), max(cy0, base - px * 1.3),
                                       min(cx1, x + larg + margine), min(cy1, base + px * 0.6)),
                                      (gr, testo, n, font, r, formato, pennello), 1 if hint.value == CLEARTYPE else 2))
    return 0


def _pronto() -> bool:
    if _s.rt is not None:
        return True
    try:
        d2, dwl = ctypes.WinDLL("d2d1"), ctypes.WinDLL("dwrite")
        fab, dw, rt, pen, mat = _V(), _V(), _V(), _V(), _V()
        if d2.D2D1CreateFactory(0, _iid("06152247-6f50-465a-9245-118bfd3b6007"), None, ctypes.byref(fab)) != 0:
            raise OSError("D2D1CreateFactory")
        if dwl.DWriteCreateFactory(0, _iid("b859ee5a-d838-4b5b-a2e8-1adc7d93db48"), ctypes.byref(dw)) != 0:
            raise OSError("DWriteCreateFactory")
        props = _RTP(1, _PF(87, 3), 96.0, 96.0, 0, 0)  # software, BGRA, alfa ignorata: serve al ClearType
        if _m(fab, 16, _L, ctypes.POINTER(_RTP), ctypes.POINTER(_V))(fab, ctypes.byref(props), ctypes.byref(rt)) != 0:
            raise OSError("CreateDCRenderTarget")
        if _m(rt, 8, _L, ctypes.POINTER(_Col), _V, ctypes.POINTER(_V))(rt, ctypes.byref(_Col(1, 1, 1, 1)), None, ctypes.byref(pen)) != 0:
            raise OSError("CreateSolidColorBrush")
        _s.d.GdipCreateMatrix(ctypes.byref(mat))
        _s.fab, _s.dw, _s.rt, _s.pennello, _s.matrice = fab, dw, rt, pen, mat
        return True
    except (OSError, AttributeError):
        log.warning("DirectWrite non disponibile: testo con GDI+", exc_info=True)
        _s.guasto = True
        return False


def _layout(testo: str, fam: str, px: float, peso: int, corsivo: int, asc: float):
    chiave = (testo, fam, round(px, 3), peso, corsivo)
    if chiave in _s.layout:
        return _s.layout[chiave]
    if len(_s.layout) > _MAX_CACHE:
        for lay, _w in _s.layout.values():
            _rilascia(lay)
        _s.layout.clear()
    fk = chiave[1:]
    fmt = _s.formati.get(fk)
    if fmt is None:
        fmt = _V()
        if _m(_s.dw, 15, _L, ctypes.c_wchar_p, _V, _I, _I, _I, _F, ctypes.c_wchar_p, ctypes.POINTER(_V))(
                _s.dw, fam, None, peso, 2 if corsivo else 0, 5, px, "it-it", ctypes.byref(fmt)) != 0:
            return None, 0.0
        _m(fmt, 5, _L, _I)(fmt, 1)  # niente a capo: le righe le decide già chi disegna
        _m(fmt, 10, _L, _I, _F, _F)(fmt, 1, px * 1.5, asc * px)  # linea di base alla stessa altezza di GDI+
        _s.formati[fk] = fmt
    lay = _V()
    if _m(_s.dw, 18, _L, ctypes.c_wchar_p, wt.UINT, _V, _F, _F, ctypes.POINTER(_V))(
            _s.dw, testo, len(testo), fmt, 8000.0, px * 2.0, ctypes.byref(lay)) != 0:
        return None, 0.0
    met = _Metriche()
    _m(lay, 60, _L, ctypes.POINTER(_Metriche))(lay, ctypes.byref(met))
    _s.layout[chiave] = (lay, met.w_spazi)
    return _s.layout[chiave]


def _vista(w: int, h: int):
    """DIB di lavoro (cresce e basta) e la sua vista numpy."""
    if w > _s.lato[0] or h > _s.lato[1]:
        g32 = ctypes.WinDLL("gdi32")
        g32.CreateCompatibleDC.restype, g32.CreateCompatibleDC.argtypes = _V, [_V]
        g32.CreateDIBSection.restype = _V
        g32.CreateDIBSection.argtypes = [_V, _V, ctypes.c_uint, ctypes.POINTER(_V), _V, ctypes.c_uint]
        g32.SelectObject.restype, g32.SelectObject.argtypes = _V, [_V, _V]
        g32.DeleteObject.argtypes = [_V]
        if _s.dc is None:
            _s.dc = g32.CreateCompatibleDC(None)
        w, h = max(w, _s.lato[0], 256), max(h, _s.lato[1], 64)
        bits = _V()
        hbm = g32.CreateDIBSection(_s.dc, ctypes.byref(_BMI(40, w, -h, 1, 32)), 0, ctypes.byref(bits), None, 0)
        if not hbm:
            raise OSError("DIB di lavoro non creata")
        g32.SelectObject(_s.dc, hbm)
        if _s.hbm:
            g32.DeleteObject(_s.hbm)
        _s.hbm, _s.lato = hbm, (w, h)
        _s.vista = np.ctypeslib.as_array((ctypes.c_ubyte * (w * h * 4)).from_address(bits.value)).reshape(h, w, 4)
    return _s.vista


def _parametri():
    if _s.par is None:
        par = _V()
        if _s.mon:
            _m(_s.dw, 11, _L, _V, ctypes.POINTER(_V))(_s.dw, _s.mon, ctypes.byref(par))
        else:
            _m(_s.dw, 10, _L, ctypes.POINTER(_V))(_s.dw, ctypes.byref(par))
        _s.par = par
    return _s.par


def _svuota(gr) -> None:
    coda = _s.code.pop(_k(gr), None)
    tela = _s.tele.get(_k(gr))
    if not coda or tela is None:
        return
    punt, W, H = tela
    x0 = max(0, int(min(c[4][0] for c in coda)))
    y0 = max(0, int(min(c[4][1] for c in coda)))
    x1 = min(W, int(max(c[4][2] for c in coda)) + 1)
    y1 = min(H, int(max(c[4][3] for c in coda)) + 1)
    if x1 <= x0 or y1 <= y0:
        return
    try:
        _disegna(coda, punt, W, H, x0, y0, x1, y1)
    except Exception:  # noqa: BLE001 - qualunque guasto: da qui in poi GDI+, e il testo di questo giro non si perde
        log.warning("DirectWrite in errore: torno a GDI+", exc_info=True)
        _s.guasto = True
        for *_x, (g, t, n, f, r, fo, p), _modo in coda:
            _s.orig["GdipDrawString"](g, t, n, f, ctypes.byref(r), fo, p)


def _disegna(coda, punt, W, H, x0, y0, x1, y1) -> None:
    _s.orig["GdipFlush"](coda[0][5][0], 1)
    rw, rh = x1 - x0, y1 - y0
    lav = _vista(rw, rh)
    tela = np.ctypeslib.as_array((ctypes.c_ubyte * (W * H * 4)).from_address(punt)).reshape(H, W, 4)
    zona = tela[y0:y1, x0:x1]
    alfa = zona[..., 3].copy()
    lav[:rh, :rw] = zona
    lav[:rh, :rw, 3] = 255
    rt, pen = _s.rt, _s.pennello
    if _m(rt, 57, _L, _V, ctypes.POINTER(wt.RECT))(rt, _s.dc, ctypes.byref(wt.RECT(0, 0, rw, rh))) != 0:
        raise OSError("BindDC")
    _m(rt, 48, None)(rt)
    _m(rt, 36, None, _V)(rt, _parametri())
    for x, y, lay, argb, (cl, ct, cr, cb), _orig, modo in coda:
        _m(rt, 34, None, _I)(rt, modo)  # 1 ClearType, 2 grigio
        _m(pen, 8, None, ctypes.POINTER(_Col))(pen, ctypes.byref(_Col(((argb >> 16) & 255) / 255.0, ((argb >> 8) & 255) / 255.0,
                                                                      (argb & 255) / 255.0, ((argb >> 24) & 255) / 255.0)))
        _m(rt, 45, None, ctypes.POINTER(_RF), _I)(rt, ctypes.byref(_RF(cl - x0, ct - y0, cr - x0, cb - y0)), 1)
        _m(rt, 28, None, _P2, _V, _V, _I)(rt, _P2(x - x0, y - y0), lay, pen, 0)
        _m(rt, 46, None)(rt)
    esito = _m(rt, 49, _L, _V, _V)(rt, None, None)
    ctypes.WinDLL("gdi32").GdiFlush()
    if esito != 0:
        raise OSError(f"EndDraw {esito & 0xFFFFFFFF:#x}")
    nuovo = lav[:rh, :rw]
    zona[..., :3] = np.minimum(nuovo[..., :3], alfa[..., None])  # premoltiplicata sempre valida, anche su un fondo non pieno
    zona[..., 3] = alfa
