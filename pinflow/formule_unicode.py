"""formule LaTeX in Unicode leggibile (greco, apici, frazioni, radici, matrici). Puro."""
import re

__all__ = ["testo_matrici", "unicode_math"]

_GRECO = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ", "eta": "η",
    "theta": "θ", "vartheta": "ϑ", "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ", "pi":
    "π", "varpi": "ϖ", "rho": "ρ", "sigma": "σ", "varsigma": "ς", "tau": "τ", "upsilon": "υ", "phi": "φ", "varphi":
    "φ", "chi": "χ", "psi": "ψ", "omega": "ω", "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ",
    "Pi": "Π", "Sigma": "Σ", "Upsilon": "Υ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω"
}
_SIMBOLI = {
    "cdot": "·", "times": "×", "pm": "±", "mp": "∓", "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥", "ne": "≠", "neq": "≠",
    "approx": "≈", "infty": "∞", "sum": "∑", "prod": "∏", "int": "∫", "oint": "∮", "to": "→", "rightarrow": "→",
    "leftarrow": "←", "Rightarrow": "⇒", "Leftarrow": "⇐", "leftrightarrow": "↔", "Leftrightarrow": "⇔", "implies": "⇒",
    "iff": "⇔", "in": "∈", "notin": "∉", "subset": "⊂", "subseteq": "⊆", "cup": "∪", "cap": "∩", "forall": "∀",
    "exists": "∃", "partial": "∂", "nabla": "∇", "div": "÷", "equiv": "≡", "sim": "∼", "propto": "∝", "angle": "∠",
    "perp": "⊥", "parallel": "∥", "emptyset": "∅", "ldots": "…", "cdots": "⋯", "dots": "…", "degree": "°", "circ": "∘",
    "ell": "ℓ", "hbar": "ħ", "langle": "⟨", "rangle": "⟩", "lbrace": "{", "rbrace": "}", "mid": "|", "neg": "¬",
    "land": "∧", "lor": "∨", "cong": "≅", "ll": "≪", "gg": "≫", "setminus": "∖", "bullet": "•", "prime": "′",
    "vert": "|", "Vert": "‖", "|": "‖", "quad": " ", "qquad": "  ", ",": " ", ";": " ", ":": " ", "!": "", " ": " ",
    "\\": " ", "{": "{", "}": "}", "%": "%", "&": "&", "#": "#", "_": "_", "$": "$",
}
_APICI = dict(zip("0123456789+-=()niabcdefghjklmoprstuvwxyz", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱᵃᵇᶜᵈᵉᶠᵍʰʲᵏˡᵐᵒᵖʳˢᵗᵘᵛʷˣʸᶻ"))
_PEDICI = dict(zip("0123456789+-=()aehijklmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ"))
_COMBINA = {"vec": "\u20d7", "hat": "\u0302", "bar": "\u0304", "overline": "\u0304", "dot": "\u0307", "tilde": "\u0303"}
_TESTO = {"text", "mathrm", "mathbf", "mathit", "mathbb", "mathcal", "mathsf", "textbf", "textit", "operatorname",
          "boldsymbol", "bm", "mbox", "textrm"}
_MUTI = {"displaystyle", "textstyle", "limits", "nolimits", "big", "Big", "bigg", "Bigg", "left", "right"}
_SEMPLICE = re.compile(r"\d+(?:[.,]\d+)?|\w[\u2070-\u209f\u00b2\u00b3\u00b9\u2032]*|√\w")
_MATRICE = re.compile(r"\\begin\{([pbBvV]?)matrix\}(.*?)\\end\{\1matrix\}", re.S)
_PARENTESI = {"p": ("(", ")"), "b": ("[", "]"), "B": ("{", "}"), "v": ("|", "|"), "V": ("‖", "‖"), "": ("[", "]")}


def _arg(s: str, i: int) -> tuple[str, int]:
    """Un argomento: {gruppo}, un comando (\\alpha) o un solo carattere. Ritorna (testo grezzo, posizione dopo)."""
    n = len(s)
    while i < n and s[i] == " ":
        i += 1
    if i >= n:
        return "", i
    if s[i] == "{":
        liv, j = 1, i + 1
        while j < n and liv:
            liv += (s[j] == "{") - (s[j] == "}")
            j += 1
        return (s[i + 1:j - 1] if liv == 0 else s[i + 1:j]), j
    if s[i] == "\\":
        j = i + 1
        while j < n and s[j].isalpha():
            j += 1
        return s[i:max(j, i + 2)], max(j, i + 2)
    return s[i], i + 1


def _par(t: str) -> str:
    return t if _SEMPLICE.fullmatch(t) else f"({t})"


def _apice(t: str, tavola: dict, segno: str) -> str:
    t = t.strip()
    if t and all(c in tavola or c in tavola.values() for c in t):
        return "".join(tavola.get(c, c) for c in t)
    return segno + (f"({t})" if len(t) > 1 else t)


def _comando(nome: str, s: str, i: int, out: list[str]) -> int:
    if nome in ("frac", "dfrac", "tfrac"):
        a, i = _arg(s, i)
        b, i = _arg(s, i)
        out.append(_par(_conv(a).strip()) + "/" + _par(_conv(b).strip()))
    elif nome == "sqrt":
        indice = ""
        if i < len(s) and s[i] == "[" and "]" in s[i:]:
            fine = s.index("]", i)
            indice, i = s[i + 1:fine], fine + 1
        a, i = _arg(s, i)
        radice = _conv(a).strip()
        segno = {"3": "∛", "4": "∜", "": "√"}.get(indice) or (_apice(_conv(indice), _APICI, "^") + "√")
        out.append(segno + (radice if _SEMPLICE.fullmatch(radice) else f"({radice})"))
    elif nome in _TESTO:
        a, i = _arg(s, i)
        out.append(_conv(a))
    elif nome in _COMBINA:
        a, i = _arg(s, i)
        t = _conv(a)
        out.append("".join(c + _COMBINA[nome] for c in t) if len(t) <= 2 else t)
    elif nome in ("begin", "end"):
        _, i = _arg(s, i)
    elif nome in _MUTI:
        if nome in ("left", "right") and i < len(s) and s[i] == ".":
            i += 1
    else:
        out.append(_GRECO.get(nome) or _SIMBOLI.get(nome) or nome)  # sconosciuto: via il backslash (\det → det)
    return i


def _conv(s: str) -> str:
    out: list[str] = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            j = i + 1
            if j < n and s[j].isalpha():
                while j < n and s[j].isalpha():
                    j += 1
                i = _comando(s[i + 1:j], s, j, out)
            elif j < n:
                out.append(_SIMBOLI.get(s[j], s[j]))
                i = j + 1
            else:
                i = j
        elif c in "^_":
            a, i = _arg(s, i + 1)
            out.append(_apice(_conv(a), _APICI if c == "^" else _PEDICI, c))
        elif c in "{}":
            i += 1
        elif c == "~":
            out.append(" ")
            i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _celle(corpo: str) -> list[list[str]]:
    righe = [r for r in re.split(r"\\\\", corpo) if r.strip()]
    return [[_conv(c).strip() for c in r.split("&")] for r in righe]


def _matrice_inline(m: re.Match) -> str:
    a, b = _PARENTESI[m.group(1)]
    return a + "; ".join(" ".join(r) for r in _celle(m.group(2))) + b


def unicode_math(latex: str) -> str:
    """Formula in riga: lettere greche, apici/pedici Unicode, √, frazioni a/b. Mai eccezioni: al peggio resta il testo."""
    try:
        t = _MATRICE.sub(lambda m: _matrice_inline(m).replace("{", "").replace("}", ""), latex or "")
        return re.sub(r"[ \t]{2,}", " ", _conv(t)).strip()
    except Exception:  # un LaTeX storto non deve mai rompere la scheda
        return (latex or "").replace("\\", "").strip()


def testo_matrici(latex: str) -> list[tuple[str, bool]] | None:
    """Se la formula contiene matrici: righe (testo, a_spaziatura_fissa), in colonna. Altrimenti None."""
    try:
        if not _MATRICE.search(latex or ""):
            return None
        righe: list[tuple[str, bool]] = []
        pos = 0
        for m in _MATRICE.finditer(latex):
            prima = unicode_math(latex[pos:m.start()])
            if prima:
                righe.append((prima, False))
            celle = _celle(m.group(2))
            if celle:
                colonne = max(len(r) for r in celle)
                larghi = [max((len(r[k]) for r in celle if k < len(r)), default=0) for k in range(colonne)]
                a, b = _PARENTESI[m.group(1)]
                for r in celle:
                    r = r + [""] * (colonne - len(r))
                    righe.append((a + " " + "  ".join(c.ljust(w) for c, w in zip(r, larghi)) + " " + b, True))
            pos = m.end()
        dopo = unicode_math(latex[pos:])
        if dopo:
            righe.append((dopo, False))
        return righe
    except Exception:
        return None
