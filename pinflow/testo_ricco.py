"""il Markdown della risposta in blocchi con pezzi stilizzati. Puro, niente GDI+.

Blocchi (dict con "t"): p paragrafo, h titolo, li elemento d'elenco (marca, liv), cod blocco di codice (righe), f formula
a blocco (latex), vuoto. I pezzi sono (testo, stile, id): lo stile è una stringa di lettere, b grassetto, i corsivo,
c codice in riga (id uguale = stesso tratto), h titolo. Niente asterischi né cancelletti nel testo dei pezzi; ciò che
non si riconosce (un asterisco spaiato) resta com'è. Le formule in riga diventano Unicode (formule_unicode).
"""
import itertools
import re

from pinflow.formule_unicode import unicode_math

__all__ = ["analizza", "inline"]

_TIT = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)(?:\s+#+)?\s*$")
_PUNTO = re.compile(r"^(\s*)[-*+•]\s+(.*)$")
_NUM = re.compile(r"^(\s*)(\d{1,3})[.)]\s+(.*)$")
_HR = re.compile(r"^\s*([-*_])(?:\s*\1){2,}\s*$")
_CITA = re.compile(r"^\s{0,3}>\s?(.*)$")
_PAT = [  # in ordine di priorità a parità di posizione
    ("esc", re.compile(r"\\([*_`#])")),
    ("cod", re.compile(r"`([^`\n]+)`")),
    ("f1", re.compile(r"\\\((.+?)\\\)")),
    ("f2", re.compile(r"(?<![\\$])\$(?=[^\s$])([^$\n]*?[^\s$])\$(?![\d$])")),
    ("lnk", re.compile(r"\[([^\]\n]+)\]\(([^)\s]+)\)")),
    ("b1", re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")),
    ("b2", re.compile(r"(?<!\w)__(?=\S)(.+?)(?<=\S)__(?!\w)")),
    ("i1", re.compile(r"(?<![*\w])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?!\*)")),
    ("i2", re.compile(r"(?<![_\w])_(?=[^\s_])(.+?)(?<=[^\s_])_(?![_\w])")),
]


def _con(stile: str, f: str) -> str:
    return stile if f in stile else stile + f


def inline(s: str, stile: str = "", _c=None) -> list[tuple[str, str, int]]:
    """Un pezzo di riga in pezzi (testo, stile, id). Lo stile di partenza si somma a quello trovato."""
    cont = _c if _c is not None else itertools.count(1)
    out: list[tuple[str, str, int]] = []
    pos = 0
    while pos < len(s):
        meglio = None
        for nome, rx in _PAT:
            m = rx.search(s, pos)
            if m and (meglio is None or m.start() < meglio[1].start()):
                meglio = (nome, m)
        if meglio is None:
            break
        nome, m = meglio
        if m.start() > pos:
            out.append((s[pos:m.start()], stile, 0))
        if nome == "cod":
            out.append((m.group(1), _con(stile, "c"), next(cont)))
        elif nome in ("f1", "f2"):
            out.append((unicode_math(m.group(1)), stile, 0))
        elif nome == "esc":
            out.append((m.group(1), stile, 0))
        elif nome == "lnk":
            out.extend(inline(m.group(1), stile, cont))  # solo il testo del link
        elif nome in ("b1", "b2"):
            out.extend(inline(m.group(1), _con(stile, "b"), cont))
        else:
            out.extend(inline(m.group(1), _con(stile, "i"), cont))
        pos = m.end()
    if pos < len(s):
        out.append((s[pos:], stile, 0))
    return out


def _formula(righe: list[str], i: int) -> tuple[str, int] | None:
    """Formula a blocco $$...$$ o \\[...\\] da righe[i]: (latex, riga dopo). None se non si chiude entro 40 righe."""
    r = righe[i].strip()
    for apre, chiude in (("$$", "$$"), ("\\[", "\\]")):
        if not r.startswith(apre):
            continue
        resto = r[len(apre):]
        if chiude in resto:
            return resto[:resto.index(chiude)].strip(), i + 1
        acc = [resto]
        for k in range(i + 1, min(len(righe), i + 40)):
            if chiude in righe[k]:
                acc.append(righe[k][:righe[k].index(chiude)])
                return " ".join(a.strip() for a in acc).strip(), k + 1
            acc.append(righe[k])
    return None


def analizza(testo: str) -> list[dict]:
    """Il Markdown della risposta in blocchi. Non lancia mai eccezioni: il testo storto resta paragrafo."""
    righe = (testo or "").replace("\r", "").replace("\t", "    ").split("\n")
    cont = itertools.count(1)
    blocchi: list[dict] = []
    i = 0
    while i < len(righe):
        r = righe[i]
        s = r.strip()
        if not s:
            blocchi.append({"t": "vuoto"})
        elif s.startswith(("```", "~~~")):
            fine = next((k for k in range(i + 1, len(righe)) if righe[k].strip().startswith(("```", "~~~"))), len(righe))
            blocchi.append({"t": "cod", "righe": righe[i + 1:fine]})
            i = fine
        elif (f := _formula(righe, i)) is not None:
            blocchi.append({"t": "f", "latex": f[0]})
            i = f[1] - 1
        elif _HR.match(r):
            blocchi.append({"t": "vuoto"})
        elif (m := _TIT.match(r)):
            blocchi.append({"t": "h", "pezzi": inline(m.group(1), "bh", cont)})
        elif (m := _PUNTO.match(r)):
            blocchi.append({"t": "li", "marca": "•", "liv": min(2, len(m.group(1)) // 2), "pezzi": inline(m.group(2), "", cont)})
        elif (m := _NUM.match(r)):
            blocchi.append({"t": "li", "marca": m.group(2) + ".", "liv": min(2, len(m.group(1)) // 2),
                            "pezzi": inline(m.group(3), "", cont)})
        elif (m := _CITA.match(r)):
            blocchi.append({"t": "p", "pezzi": inline(m.group(1), "i", cont)})
        else:
            blocchi.append({"t": "p", "pezzi": inline(s, "", cont)})
        i += 1
    return blocchi
