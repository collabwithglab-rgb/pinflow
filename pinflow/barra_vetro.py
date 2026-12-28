"""effetto Apple Liquid Glass per la barra: sfocatura reale dello sfondo e superfici rifrangenti GDI+."""
import ctypes
import ctypes.wintypes as wt
import sys

import numpy as np

__all__ = ["SfondoVetro", "disegna_superficie", "sfoca"]

_V, _F, _I = ctypes.c_void_p, ctypes.c_float, ctypes.c_int
_PV = ctypes.POINTER(_V)
_SRCCOPY = 0x00CC0020  # senza CAPTUREBLT: Windows esclude da solo le finestre WS_EX_LAYERED come la nostra barra
_PARGB = 0x000E200B
_WRAP_FLIP_XY = 3
_PERIODO_S = 0.06  # ~16 Hz: fluido dietro la pillola, carico CPU minimo
_pronte: set[int] = set()


class _Punto(ctypes.Structure):
    _fields_ = [("x", _F), ("y", _F)]


class _BMI(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("w", wt.LONG), ("h", wt.LONG), ("planes", wt.WORD), ("bits", wt.WORD),
                ("comp", wt.DWORD), ("img", wt.DWORD), ("xp", wt.LONG), ("yp", wt.LONG), ("used", wt.DWORD),
                ("imp", wt.DWORD), ("pad", wt.DWORD)]


def _prepara(d) -> None:
    ident = id(d)
    if ident in _pronte:
        return
    firme = {
        "GdipCreateLineBrush": [ctypes.POINTER(_Punto), ctypes.POINTER(_Punto), wt.DWORD, wt.DWORD, _I, _PV],
        "GdipSetLinePresetBlend": [_V, ctypes.POINTER(wt.DWORD), ctypes.POINTER(_F), _I],
        "GdipCreatePen2": [_V, _F, _I, _PV],
        "GdipDrawPath": [_V, _V, _V],
        "GdipSaveGraphics": [_V, ctypes.POINTER(wt.UINT)],
        "GdipRestoreGraphics": [_V, wt.UINT],
        "GdipCreateImageAttributes": [_PV],
        "GdipSetImageAttributesColorMatrix": [_V, _I, ctypes.c_int, ctypes.POINTER(_F), _V, _I],
        "GdipDrawImageRectRect": [_V, _V, _F, _F, _F, _F, _F, _F, _F, _F, _I, _V, _V, _V],
        "GdipDisposeImageAttributes": [_V],
        "GdipGetImageWidth": [_V, ctypes.POINTER(wt.UINT)],
        "GdipGetImageHeight": [_V, ctypes.POINTER(wt.UINT)],
    }
    for nome, args in firme.items():
        fn = getattr(d, nome)
        fn.argtypes, fn.restype = args, _I
    _pronte.add(ident)


def _argb(rgb: int, alfa: float) -> int:
    return (int(max(0.0, min(1.0, alfa)) * 255) << 24) | (rgb & 0xFFFFFF)


def _box_1d(arr: np.ndarray, r: int, axis: int) -> np.ndarray:
    """Media mobile con bordi replicati lungo `axis`, usando cumsum in float32."""
    if r <= 0 or arr.shape[axis] <= 1:
        return arr
    pad_spec = [(0, 0)] * arr.ndim
    pad_spec[axis] = (r, r)
    p = np.pad(arr, pad_spec, mode="edge")
    cs = np.cumsum(p, axis=axis, dtype=np.float32)
    zero_shape = list(p.shape)
    zero_shape[axis] = 1
    cs = np.concatenate([np.zeros(zero_shape, dtype=np.float32), cs], axis=axis)
    win = 2 * r + 1
    if axis == 0:
        return (cs[win:, ...] - cs[:-win, ...]) / float(win)
    return (cs[:, win:, ...] - cs[:, :-win, ...]) / float(win)


def sfoca(bgra: np.ndarray, raggio: int = 4, saturazione: float = 1.25) -> np.ndarray:
    """Riduce, sfoca (2 passaggi separabili) e vivifica un buffer BGRA uint8 (H, W, 4). Restituisce BGRA opaco contiguo."""
    if bgra.ndim != 3 or bgra.shape[2] < 3 or bgra.shape[0] == 0 or bgra.shape[1] == 0:
        return np.zeros((1, 1, 4), dtype=np.uint8)
    h, w = bgra.shape[0], bgra.shape[1]
    minimo = min(h, w)
    step = 4 if minimo >= 16 else (2 if minimo >= 8 else 1)
    hs, ws = max(1, h // step), max(1, w // step)
    rgb = bgra[:hs * step, :ws * step, :3].astype(np.float32)
    if step > 1:
        rgb = rgb.reshape(hs, step, ws, step, 3).mean(axis=(1, 3))
    r = max(1, min(int(raggio), min(hs, ws))) if min(hs, ws) >= 2 else 0
    if r > 0:
        for _ in range(2):
            rgb = _box_1d(rgb, r, axis=1)
            rgb = _box_1d(rgb, r, axis=0)
    if saturazione != 1.0:
        # BGRA: ordine canali B, G, R
        luma = (0.0722 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.2126 * rgb[..., 2])[..., None]
        rgb = luma + (rgb - luma) * float(saturazione)
    out = np.empty((hs, ws, 4), dtype=np.uint8)
    out[..., :3] = np.clip(rgb + 0.5, 0.0, 255.0).astype(np.uint8)
    out[..., 3] = 255
    return np.ascontiguousarray(out)


class SfondoVetro:
    """Cattura e sfoca lo schermo sotto la finestra della barra, senza mai includere la barra stessa."""

    def __init__(self) -> None:
        self.bmp = None
        self._buf: np.ndarray | None = None
        self._u = self._g = None
        self._dc = self._hbm = self._bits = None
        self._dim = (0, 0)
        self._rett: tuple[int, int, int, int] | None = None
        self._t_ultimo = -1.0
        if sys.platform == "win32":
            self._prepara_win32()

    def _prepara_win32(self) -> None:
        u = ctypes.WinDLL("user32", use_last_error=True)
        g = ctypes.WinDLL("gdi32", use_last_error=True)
        u.GetDC.argtypes, u.GetDC.restype = [wt.HWND], wt.HDC
        u.ReleaseDC.argtypes, u.ReleaseDC.restype = [wt.HWND, wt.HDC], ctypes.c_int
        g.CreateCompatibleDC.argtypes, g.CreateCompatibleDC.restype = [wt.HDC], wt.HDC
        g.DeleteDC.argtypes, g.DeleteDC.restype = [wt.HDC], wt.BOOL
        g.SelectObject.argtypes, g.SelectObject.restype = [wt.HDC, wt.HGDIOBJ], wt.HGDIOBJ
        g.DeleteObject.argtypes, g.DeleteObject.restype = [wt.HGDIOBJ], wt.BOOL
        g.CreateDIBSection.argtypes = [wt.HDC, ctypes.POINTER(_BMI), wt.UINT, _PV, wt.HANDLE, wt.DWORD]
        g.CreateDIBSection.restype = wt.HBITMAP
        g.BitBlt.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                             wt.HDC, ctypes.c_int, ctypes.c_int, wt.DWORD]
        g.BitBlt.restype = wt.BOOL
        self._u, self._g = u, g

    def _alloca(self, w: int, h: int) -> None:
        if self._hbm is not None:
            self._g.DeleteObject(self._hbm)
            self._hbm = None
        if self._dc is None:
            schermo = self._u.GetDC(None)
            try:
                self._dc = self._g.CreateCompatibleDC(schermo)
            finally:
                self._u.ReleaseDC(None, schermo)
        bmi = _BMI(size=40, w=w, h=-h, planes=1, bits=32)
        bits = _V()
        self._hbm = self._g.CreateDIBSection(self._dc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        self._g.SelectObject(self._dc, self._hbm)
        self._bits = bits.value
        self._dim = (w, h)

    def _svuota_bmp(self) -> None:
        if self.bmp is not None:
            from pinflow.barra_disegno import gdip

            gdip().d.GdipDisposeImage(self.bmp)
            self.bmp = None
        self._buf = None

    def cattura(self, x: int, y: int, w: int, h: int, ora: float, forza: bool = False):
        """Aggiorna e restituisce il handle GDI+ della bitmap sfocata, oppure None se non disponibile."""
        if self._u is None or w <= 0 or h <= 0:
            return None
        rett = (int(x), int(y), int(w), int(h))
        if not forza and rett == self._rett and self.bmp is not None and ora - self._t_ultimo < _PERIODO_S:
            return self.bmp
        schermo = None
        try:
            if (w, h) != self._dim:
                self._alloca(w, h)
            if not self._dc or not self._bits:
                return None
            schermo = self._u.GetDC(None)
            if not schermo:
                return None
            ok = self._g.BitBlt(self._dc, 0, 0, w, h, schermo, int(x), int(y), _SRCCOPY)
            if not ok:
                return self.bmp
            grezzo = np.ctypeslib.as_array((ctypes.c_ubyte * (w * h * 4)).from_address(self._bits)).reshape(h, w, 4)
            sfocato = sfoca(grezzo)
            self._svuota_bmp()
            from pinflow.barra_disegno import gdip

            sh, sw = sfocato.shape[:2]
            bmp = _V()
            if gdip().d.GdipCreateBitmapFromScan0(sw, sh, sw * 4, _PARGB, sfocato.ctypes.data, ctypes.byref(bmp)) == 0 and bmp.value:
                self._buf = sfocato  # tiene vivi i pixel finché esiste la bitmap GDI+
                self.bmp = bmp
                self._rett = rett
                self._t_ultimo = ora
        except Exception:  # noqa: BLE001  desktop bloccato o sessione remota: degrada al vetro senza blur
            return self.bmp
        finally:
            if schermo:
                self._u.ReleaseDC(None, schermo)
        return self.bmp

    def chiudi(self) -> None:
        self._svuota_bmp()
        if self._hbm is not None and self._g is not None:
            self._g.DeleteObject(self._hbm)
            self._hbm = None
        if self._dc is not None and self._g is not None:
            self._g.DeleteDC(self._dc)
            self._dc = None
        self._bits = None
        self._dim = (0, 0)
        self._rett = None


def _sfuma_linea(g, gr, p0: _Punto, p1: _Punto, c0: int, c1: int) -> None:
    d = g.d
    pennello = _V()
    if d.GdipCreateLineBrush(ctypes.byref(p0), ctypes.byref(p1), c0, c1, _WRAP_FLIP_XY, ctypes.byref(pennello)) != 0:
        return
    try:
        d.GdipFillPath(gr, pennello, g.percorso)
    finally:
        d.GdipDeleteBrush(pennello)


def _sfuma_lente(g, gr, p0: _Punto, p1: _Punto, c_alto: int, c_zero: int, stop: float = 0.46) -> None:
    """Sfuma da `c_alto` a `c_zero` entro `stop` dell'altezza e resta trasparente sotto (niente riflesso indesiderato)."""
    d = g.d
    pennello = _V()
    if d.GdipCreateLineBrush(ctypes.byref(p0), ctypes.byref(p1), c_alto, c_zero, _WRAP_FLIP_XY, ctypes.byref(pennello)) != 0:
        return
    try:
        colori = (wt.DWORD * 3)(c_alto, c_zero, c_zero)
        pos = (_F * 3)(0.0, stop, 1.0)
        d.GdipSetLinePresetBlend(pennello, colori, pos, 3)
        d.GdipFillPath(gr, pennello, g.percorso)
    finally:
        d.GdipDeleteBrush(pennello)


def _disegna_sfondo_bmp(d, gr, bmp, tw: float, th: float, alfa: float) -> None:
    if alfa >= 0.99:
        d.GdipDrawImageRect(gr, bmp, 0.0, 0.0, tw, th)
        return
    iw, ih, attr = wt.UINT(0), wt.UINT(0), _V()
    d.GdipGetImageWidth(bmp, ctypes.byref(iw))
    d.GdipGetImageHeight(bmp, ctypes.byref(ih))
    if iw.value and ih.value and d.GdipCreateImageAttributes(ctypes.byref(attr)) == 0:
        try:
            m = (_F * 25)(*[1.0 if i % 6 == 0 else 0.0 for i in range(25)])
            m[18] = max(0.0, min(1.0, alfa))
            d.GdipSetImageAttributesColorMatrix(attr, 1, 1, m, None, 0)
            d.GdipDrawImageRectRect(gr, bmp, 0.0, 0.0, tw, th, 0.0, 0.0, float(iw.value), float(ih.value), 2, attr, None, None)
        finally:
            d.GdipDisposeImageAttributes(attr)


def _bordo_rifrangente(g, gr, x: float, y: float, w: float, h: float, raggio: float | None,
                       c0: int, c1: int, c2: int, spessore: float = 1.15) -> None:
    from pinflow.barra_disegno import _pillola

    d = g.d
    _pillola(g, x, y, w, h, raggio)
    p0, p1 = _Punto(x, y), _Punto(x + w, y + h)
    brush, penna = _V(), _V()
    if d.GdipCreateLineBrush(ctypes.byref(p0), ctypes.byref(p1), c0, c2, _WRAP_FLIP_XY, ctypes.byref(brush)) != 0:
        return
    try:
        colori = (wt.DWORD * 3)(c0, c1, c2)
        pos = (_F * 3)(0.0, 0.5, 1.0)
        d.GdipSetLinePresetBlend(brush, colori, pos, 3)
        if d.GdipCreatePen2(brush, spessore, 0, ctypes.byref(penna)) == 0:
            try:
                d.GdipDrawPath(gr, penna, g.percorso)
            finally:
                d.GdipDeletePen(penna)
    finally:
        d.GdipDeleteBrush(brush)


def disegna_superficie(g, gr, tela, x: float, y: float, w: float, h: float, raggio: float | None,
                       alfa: float, stile: dict, *, compatto: bool = True, ombra_passi: int = 15,
                       ombra_dy: float = 7.0, ombra_forza: float | None = None, clippa: bool = True) -> None:
    """Ombra morbida + superficie opaca o Apple Liquid Glass (sfondo sfocato, tinta, lente speculare, bordo rifrangente)."""
    from pinflow.barra_disegno import _pillola, _riempi

    d = g.d
    _prepara(d)
    chiaro = bool(stile.get("chiaro"))
    forza = ombra_forza if ombra_forza is not None else (0.017 if chiaro else 0.030)
    for i in range(1, ombra_passi):
        c = i * 1.6
        _pillola(g, x - c, y - c + ombra_dy, w + c * 2, h + c * 2, None if raggio is None else raggio + c)
        _riempi(g, gr, _argb(0, forza * alfa * (1.0 - i / float(ombra_passi)) ** 1.6))

    _pillola(g, x, y, w, h, raggio)
    if not stile.get("vetro", True):
        _riempi(g, gr, _argb(stile["fondo_solido"], alfa))
        if chiaro:
            d.GdipSetPenWidth(g.penna, 1.0)
            d.GdipSetPenColor(g.penna, _argb(0x000000, 0.10 * alfa))
            d.GdipDrawPath(gr, g.penna, g.percorso)
        if clippa:
            d.GdipSetClipPath(gr, g.percorso, 0)
        return

    stato = wt.UINT(0)
    d.GdipSaveGraphics(gr, ctypes.byref(stato))
    try:
        d.GdipSetClipPath(gr, g.percorso, 0)
        sfondo_bmp = getattr(tela, "sfondo_bmp", None) if tela is not None else None
        if sfondo_bmp is not None:
            stato_sf = wt.UINT(0)
            d.GdipSaveGraphics(gr, ctypes.byref(stato_sf))
            try:
                d.GdipResetWorldTransform(gr)
                d.GdipSetInterpolationMode(gr, 7)
                _disegna_sfondo_bmp(d, gr, sfondo_bmp, float(tela.w), float(tela.h), alfa)
            finally:
                d.GdipRestoreGraphics(gr, stato_sf)

        # Gradiente vetro traslucido: leggermente più coprente sulla scheda risposta e quando manca il blur reale
        extra = 0.0 if compatto else 0.14
        if sfondo_bmp is not None:
            a_alto = min(0.92, (0.60 if chiaro else 0.58) + extra) * alfa
            a_basso = min(0.92, 0.44 + extra) * alfa
        else:
            a_alto = min(0.95, 0.78 + (0.0 if compatto else 0.08)) * alfa
            a_basso = min(0.95, (0.66 if chiaro else 0.64) + (0.0 if compatto else 0.08)) * alfa

        _sfuma_linea(g, gr, _Punto(x, y), _Punto(x, y + h),
                     _argb(stile["vetro_alto"], a_alto), _argb(stile["vetro_basso"], a_basso))

        # Lente speculare superiore morbida (riflesso curvo di vetro fisico)
        a_lente = (0.50 if chiaro else 0.18) * alfa
        _sfuma_lente(g, gr, _Punto(x, y), _Punto(x, y + max(1.0, h)),
                     _argb(0xFFFFFF, a_lente), _argb(0xFFFFFF, 0.0), stop=0.46)

        # Bordo rifrangente diagonale da 1px
        r_in = None if raggio is None else max(0.0, raggio - 0.5)
        if chiaro:
            d.GdipSetPenWidth(g.penna, 1.0)
            d.GdipSetPenColor(g.penna, _argb(0x000000, 0.09 * alfa))
            d.GdipDrawPath(gr, g.penna, g.percorso)
            _bordo_rifrangente(g, gr, x + 0.5, y + 0.5, max(1.0, w - 1.0), max(1.0, h - 1.0), r_in,
                               _argb(0xFFFFFF, 0.95 * alfa), _argb(0xFFFFFF, 0.28 * alfa), _argb(0xFFFFFF, 0.72 * alfa))
        else:
            _bordo_rifrangente(g, gr, x + 0.5, y + 0.5, max(1.0, w - 1.0), max(1.0, h - 1.0), r_in,
                               _argb(0xFFFFFF, 0.42 * alfa), _argb(0xFFFFFF, 0.07 * alfa), _argb(0xFFFFFF, 0.24 * alfa))
    finally:
        d.GdipRestoreGraphics(gr, stato)

    if clippa:
        _pillola(g, x, y, w, h, raggio)
        d.GdipSetClipPath(gr, g.percorso, 0)
