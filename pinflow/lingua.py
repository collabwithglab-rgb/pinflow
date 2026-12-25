"""la lingua dei testi dell'app: nel codice restano in italiano, `en.json` li porta in inglese quando escono.

`t("Non ti sento")` ➜ "I can't hear you". Una voce della tabella può avere dei buchi: {1} passa com'è, {t1} si traduce a sua
volta. Le frasi unite da « · » si traducono un pezzo alla volta (un buco non lo scavalca mai); quello che non è in tabella resta com'è. La pagina usa la
stessa tabella e le stesse regole (lingua.js). Non c'entra con la lingua in cui si detta (`lingua` nelle impostazioni).
"""
import functools
import json
import re
import sys
from pathlib import Path

__all__ = ["DISPONIBILI", "corrente", "decimale", "del_sistema", "imposta", "mille", "t", "tabella"]

DISPONIBILI = ("it", "en")
_PRIMARIE = {0x10: "it", 0x09: "en", 0x0A: "es", 0x0C: "fr", 0x07: "de", 0x16: "pt"}  # LANGID di Windows, i 10 bit bassi
_BUCO = re.compile(r"\{(t?)(\d)\}")
_scelta = "it"


def del_sistema() -> str:
    """La lingua di Windows tra quelle in cui si può dettare; inglese se non la riconosco."""
    if sys.platform != "win32":
        return "en"
    import ctypes

    try:
        return _PRIMARIE.get(int(ctypes.windll.kernel32.GetUserDefaultUILanguage()) & 0x3FF, "en")
    except (AttributeError, OSError):
        return "en"


def imposta(codice: str) -> str:
    """«it», «en» o «auto» (quella di Windows, se c'è; altrimenti inglese)."""
    global _scelta
    vera = del_sistema() if codice not in DISPONIBILI else codice
    _scelta = vera if vera in DISPONIBILI else "en"
    return _scelta


def corrente() -> str:
    return _scelta


@functools.cache
def tabella() -> dict[str, str]:
    return json.loads(Path(__file__).with_name("en.json").read_text(encoding="utf-8"))


@functools.cache
def _modelli() -> list[tuple[re.Pattern, str]]:
    """Le voci coi buchi, dalla più lunga: vince quella che dice di più."""
    out = []
    for it, en in sorted(tabella().items(), key=lambda kv: -len(_BUCO.sub("", kv[0]))):
        if _BUCO.search(it):
            pezzi, da = [], 0
            for m in _BUCO.finditer(it):
                pezzi += [re.escape(it[da:m.start()]), f"(?P<b{m.group(2)}>(?:(?! · ).)+?)"]
                da = m.end()
            out.append((re.compile("".join([*pezzi, re.escape(it[da:])]), re.DOTALL), en))
    return out


def t(testo: str) -> str:
    if _scelta == "it" or not testo:
        return testo
    nudo = testo.strip()
    prima, dopo = testo[: len(testo) - len(testo.lstrip())], testo[len(testo.rstrip()):]
    if not nudo:
        return testo
    return prima + _traduci(nudo) + dopo


def _traduci(nudo: str) -> str:
    if nudo in tabella():
        return tabella()[nudo]
    for forma, en in _modelli():
        if m := forma.fullmatch(nudo):
            return _BUCO.sub(lambda b, m=m: _traduci(m[f"b{b.group(2)}"]) if b.group(1) else m[f"b{b.group(2)}"], en)
    if " · " in nudo:
        return " · ".join(_traduci(p) for p in nudo.split(" · "))
    return nudo


def mille(n) -> str:
    """1180 ➜ «1.180», in inglese «1,180»."""
    s = f"{int(n):,}"
    return s if _scelta == "en" else s.replace(",", ".")


def decimale(testo) -> str:
    """«0.4» ➜ «0,4»; in inglese resta col punto."""
    return str(testo) if _scelta == "en" else str(testo).replace(".", ",")
