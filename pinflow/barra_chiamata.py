"""i pezzi della barra per le chiamate: icona dell'app, cornetta, Sì, X, spunta e Apri."""
import ctypes
import ctypes.wintypes as wt
import logging
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from pinflow import temi
from pinflow.barra_disegno import _argb, _pillola, _Rett, _riempi, _scrivi, gdip, misura_testo
from pinflow.barra_logica import ALTEZZA_CHIAMATA, LARGO_SI, MARGINE_SI, TEL_X
from pinflow.lingua import t

__all__ = ["disegna_apri", "disegna_domanda", "disegna_icona_app", "disegna_x", "icona_programma", "logo_pacchetto"]

log = logging.getLogger("pinflow")
GRIGIO_X, LATO_ICONA, FONT_SIMBOLI, CORNETTA, SPUNTA = 0x3A3A3A, 28.0, "Segoe MDL2 Assets", "", ""
_V = ctypes.c_void_p
_icone: dict[str, int] = {}
_simboli: dict[str, _V] = {}


def _voto_logo(f: Path) -> tuple:
    """Più alto è meglio: disegnato per una misura vicina a 64 px, senza riquadro, non la versione per il tema chiaro."""
    nome = f.name.lower()
    misura = re.search(r"targetsize-(\d+)", nome)
    scala = re.search(r"scale-(\d+)", nome)
    if misura:
        n = int(misura.group(1))
        base = 2 if n >= 56 else 1
        vicino = -n if n >= 56 else n
    else:
        base, vicino = 0, int(scala.group(1)) if scala else 0
    return (base, "altform-unplated" in nome, "light" not in nome and "theme" not in nome, vicino)


def logo_pacchetto(exe: str) -> Path | None:
    """Il logo vero di un'app dello Store: il suo manifesto dice dove sta, l'eseguibile spesso non ha icona leggibile."""
    p = Path(exe)
    for cartella in list(p.parents)[:4]:
        manifesto = cartella / "AppxManifest.xml"
        if not manifesto.is_file():
            continue
        try:
            radice = ET.parse(manifesto).getroot()  # ElementTree non segue entità esterne; expat limita quelle annidate
        except (ET.ParseError, OSError):
            return None
        app = [e for e in radice.iter() if e.tag.endswith("}Application")]
        app.sort(key=lambda e: Path(e.get("Executable", "").replace("\\", "/")).name.lower() != p.name.lower())
        for e in (x for a in app for x in a.iter()):
            logo = e.get("Square44x44Logo")
            if logo:
                base = cartella / logo.replace("\\", "/")
                if not base.resolve().is_relative_to(cartella.resolve()):  # il logo sta dentro il pacchetto, mai altrove
                    return None
                varianti = sorted(base.parent.glob(base.stem + ".*" + base.suffix), key=_voto_logo, reverse=True)
                scelto = varianti[0] if varianti else base
                return scelto if scelto.is_file() else None
        return None
    return None


def icona_programma(percorso: str) -> int:
    """Bitmap GDI+ dell'icona del programma, tenuta da parte: logo dello Store o icona dell'eseguibile. 0 se non si legge."""
    if percorso in _icone:
        return _icone[percorso]
    logo, bmp = logo_pacchetto(percorso) if percorso else None, _V()
    if logo is not None and gdip().d.GdipCreateBitmapFromFile(str(logo), ctypes.byref(bmp)) == 0 and bmp.value:
        _icone[percorso] = int(bmp.value)
        return _icone[percorso]
    u = ctypes.WinDLL("user32")
    u.PrivateExtractIconsW.argtypes = [wt.LPCWSTR, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.POINTER(wt.HICON),
                                       ctypes.POINTER(wt.UINT), wt.UINT, wt.UINT]
    u.PrivateExtractIconsW.restype = wt.UINT
    u.DestroyIcon.argtypes = [wt.HICON]
    ic, ident = wt.HICON(), wt.UINT()
    bmp = _V()
    try:
        if percorso and u.PrivateExtractIconsW(percorso, 0, 64, 64, ctypes.byref(ic), ctypes.byref(ident), 1, 0) and ic.value:
            gdip().d.GdipCreateBitmapFromHICON(ic, ctypes.byref(bmp))
            u.DestroyIcon(ic)
    except OSError:
        log.debug("icona non letta", exc_info=True)
    _icone[percorso] = int(bmp.value or 0)
    return _icone[percorso]


def _simbolo(g, gr, carattere: str, x: float, alfa: float, colore: int) -> None:
    if "f" not in _simboli:
        famiglia, font = _V(), _V()
        if g.d.GdipCreateFontFamilyFromName(FONT_SIMBOLI, None, ctypes.byref(famiglia)) == 0:
            g.d.GdipCreateFont(famiglia, 15.0, 0, 0, ctypes.byref(font))
        _simboli["f"] = font
    if _simboli["f"]:
        g.d.GdipSetSolidFillColor(g.pennello, _argb(colore, alfa))
        g.d.GdipDrawString(gr, carattere, 1, _simboli["f"], ctypes.byref(_Rett(x, -9.5, 22.0, 20.0)), g.formato, g.pennello)


def disegna_icona_app(g, gr, f: dict, sx: float, alfa: float, stile: dict | None = None) -> None:
    s = stile or temi.STILE_PREDEFINITO_SOLIDO
    x, y = sx + 10.0, -LATO_ICONA / 2.0
    bmp = icona_programma(f["icona"])
    if bmp:
        g.d.GdipSetInterpolationMode(gr, 7)
        g.d.GdipDrawImageRect(gr, _V(bmp), x, y, LATO_ICONA, LATO_ICONA)
    else:
        _pillola(g, x, y, LATO_ICONA, LATO_ICONA, 8.0)
        _riempi(g, gr, _argb(0xD8DCE3 if s.get("chiaro") else GRIGIO_X, alfa))
        iniziale = Path(f["icona"]).stem[:1].upper()
        if iniziale:  # proprio non c'è un'icona: almeno la lettera dell'app
            _scrivi(g, gr, iniziale, x + (LATO_ICONA - misura_testo(iniziale)) / 2.0, _argb(s["testo"], alfa))


def disegna_domanda(g, gr, sx: float, w: float, alfa: float, stile: dict | None = None) -> None:
    s = stile or temi.STILE_PREDEFINITO_SOLIDO
    _simbolo(g, gr, CORNETTA, sx + TEL_X, alfa, s["testo"])
    x_si = sx + w - LARGO_SI - MARGINE_SI
    _pillola(g, x_si, -15.0, LARGO_SI, 30.0)
    _riempi(g, gr, _argb(s["testo"], alfa))
    _scrivi(g, gr, t("Sì"), x_si + (LARGO_SI - misura_testo(t("Sì"))) / 2.0, _argb(s["testo_inv"], alfa))


def disegna_apri(g, gr, sx: float, w: float, alfa: float, stile: dict | None = None) -> None:
    s = stile or temi.STILE_PREDEFINITO_SOLIDO
    _simbolo(g, gr, SPUNTA, sx + 46.0, alfa, s["testo"])
    _scrivi(g, gr, t("Apri"), sx + w - 16.0 - misura_testo(t("Apri")), _argb(s["testo"], 0.65 * alfa))


def disegna_x(g, gr, sx: float, alfa: float, stile: dict | None = None) -> None:
    """Fuori dal ritaglio della pillola: sporge dall'angolo."""
    s = stile or temi.STILE_PREDEFINITO_SOLIDO
    d = g.d
    cx, cy = sx + 5.0, -ALTEZZA_CHIAMATA / 2.0 + 5.0
    d.GdipSetSolidFillColor(g.pennello, _argb(s["fondo_solido"], alfa))
    d.GdipFillEllipse(gr, g.pennello, cx - 11.0, cy - 11.0, 22.0, 22.0)
    d.GdipSetSolidFillColor(g.pennello, _argb(0xDFE3EA if s.get("chiaro") else GRIGIO_X, alfa))
    d.GdipFillEllipse(gr, g.pennello, cx - 9.5, cy - 9.5, 19.0, 19.0)
    d.GdipSetPenWidth(g.penna, 1.6)
    d.GdipSetPenColor(g.penna, _argb(s["testo"], alfa))
    d.GdipDrawLine(gr, g.penna, cx - 3.0, cy - 3.0, cx + 3.0, cy + 3.0)
    d.GdipDrawLine(gr, g.penna, cx + 3.0, cy - 3.0, cx - 3.0, cy + 3.0)
