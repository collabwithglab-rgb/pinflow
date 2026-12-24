"""formule a blocco come immagine, con matplotlib.mathtext.

Import PIGRO: matplotlib si carica solo alla prima formula a blocco, mai all'avvio. Tutto in memoria (niente file), bianco su
trasparente, a doppia risoluzione; la scheda la ridimensiona. Se matplotlib manca o il render fallisce `immagine` dà None e
la scheda ripiega sul testo Unicode. Piccola cache (32 formule).
"""
import ctypes
from collections import OrderedDict

__all__ = ["CORPO", "immagine", "svuota"]

CORPO = 17.0  # corpo logico del testo della formula (px della scheda, come l'anteprima)
SUPER = 2  # il render è a doppia risoluzione: più nitido anche a DPI alto
CACHE_MAX = 32
MAX_CARATTERI = 400
_cache: OrderedDict[str, dict | None] = OrderedDict()
_parser: list = []


def _carica():
    """L'unico punto dove si importa matplotlib (i test lo sostituiscono per simulare l'assenza)."""
    from matplotlib.mathtext import MathTextParser

    return MathTextParser


def _normalizza(latex: str) -> str:
    t = latex.strip().replace("\\dfrac", "\\frac").replace("\\tfrac", "\\frac").replace("\\displaystyle", "")
    return t.replace("\\left.", "").replace("\\right.", "").replace("\\neq", "\\ne").strip()


def _render(latex: str) -> dict | None:
    import numpy as np

    if not _parser:
        _parser.append(_carica()("agg"))
    from matplotlib.font_manager import FontProperties

    r = _parser[0].parse("$" + _normalizza(latex) + "$", dpi=72, prop=FontProperties(size=CORPO * SUPER))
    alfa = np.pad(np.asarray(r.image, dtype=np.uint8), 2)  # un filo di margine: niente bordo mangiato
    h, w = alfa.shape
    px = np.empty((h, w, 4), dtype=np.uint8)
    px[..., :3] = alfa[..., None]  # bianco premoltiplicato: B = G = R = alfa
    px[..., 3] = alfa
    buf = (ctypes.c_ubyte * px.size).from_buffer_copy(px.tobytes())
    return {"w": w / SUPER, "h": h / SUPER, "pw": w, "ph": h, "buf": buf}


def immagine(latex: str) -> dict | None:
    """{w, h (logici), pw, ph (pixel), buf (BGRA premoltiplicato)} oppure None se non si può disegnare."""
    chiave = (latex or "").strip()
    if not chiave or len(chiave) > MAX_CARATTERI:
        return None
    if chiave in _cache:
        _cache.move_to_end(chiave)
        return _cache[chiave]
    try:
        img = _render(chiave)
    except Exception:  # import o formula non supportata da mathtext: ripiego Unicode
        img = None
    _cache[chiave] = img
    while len(_cache) > CACHE_MAX:
        _cache.popitem(last=False)
    return img


def svuota() -> None:
    _cache.clear()
