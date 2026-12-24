"""V2: risposta formattata (Markdown, formule Unicode, matrici, ripiego senza matplotlib, impaginazione)."""
import pytest

from pinflow import barra_scheda as bs
from pinflow import formula_img
from pinflow import formule_unicode as fu
from pinflow import scheda_impagina as si
from pinflow import testo_ricco as tr


def _m(t: str, st: str = "") -> float:
    return len(t) * (7.0 if ("c" in st or "k" in st) else 6.0)


def _solo(blocchi):
    return [(b["t"], "".join(p[0] for p in b.get("pezzi", []))) for b in blocchi]


def test_markdown_in_blocchi_senza_simboli():
    b = tr.analizza("# Titolo\n\nUn **forte** e *corsivo* e _altro_ con `codice` e [link](http://x.it).\n- uno\n  - due\n1. tre")
    assert [x["t"] for x in b] == ["h", "vuoto", "p", "li", "li", "li"]
    assert b[0]["pezzi"] == [("Titolo", "bh", 0)]
    stili = {p[0]: p[1] for p in b[2]["pezzi"]}
    assert stili["forte"] == "b" and stili["corsivo"] == "i" and stili["altro"] == "i" and stili["codice"] == "c"
    assert "link" in stili and "http" not in "".join(stili)
    assert "*" not in "".join(stili) and "`" not in "".join(stili)
    assert [(x["marca"], x["liv"]) for x in b[3:]] == [("•", 0), ("•", 1), ("1.", 0)]


def test_blocco_di_codice_e_formule_a_blocco():
    b = tr.analizza("```py\nx = 1\n  y = 2\n```\n$$\\frac{a}{b}$$\ntesto\n\\[\n x^2\n\\]")
    assert b[0] == {"t": "cod", "righe": ["x = 1", "  y = 2"]}
    assert b[1] == {"t": "f", "latex": "\\frac{a}{b}"} and b[2]["t"] == "p" and b[3] == {"t": "f", "latex": "x^2"}
    assert tr.analizza("```\nnon chiuso")[0]["righe"] == ["non chiuso"]  # fence aperta: niente crash
    assert tr.analizza("$$ non chiusa mai")[0]["t"] == "p"


def test_malformato_resta_com_e():
    for t in ("a ** b", "`aperto", "[x](", "**", "_", "$", "\\(","**a *b"):
        assert "".join(p[0] for b in tr.analizza(t) for p in b.get("pezzi", [])).strip()  # niente crash, il testo resta
    assert _solo(tr.analizza("2 * 3 * 4")) == [("p", "2 * 3 * 4")]
    assert _solo(tr.analizza("costa $5 e $6")) == [("p", "costa $5 e $6")]
    assert _solo(tr.analizza("un * spaiato")) == [("p", "un * spaiato")]
    assert _solo(tr.analizza("snake_case_name")) == [("p", "snake_case_name")]
    assert tr.analizza("") == [{"t": "vuoto"}]


def test_formule_in_riga_unicode():
    assert fu.unicode_math("\\alpha + \\beta \\cdot \\lambda") == "α + β · λ"
    assert fu.unicode_math("x^2 + y^{n} + a_i") == "x² + yⁿ + aᵢ"
    assert fu.unicode_math("\\sqrt{x}") == "√x" and fu.unicode_math("\\sqrt{x+1}") == "√(x+1)"
    assert fu.unicode_math("\\frac{a}{b}") == "a/b" and fu.unicode_math("\\frac{a+b}{2a}") == "(a+b)/(2a)"
    assert fu.unicode_math("a \\le b \\ge c \\ne d \\approx e \\pm f \\times g") == "a ≤ b ≥ c ≠ d ≈ e ± f × g"
    assert fu.unicode_math("\\infty \\sum \\int \\to \\in") == "∞ ∑ ∫ → ∈"
    assert fu.unicode_math("\\det(A-\\lambda I)=0") == "det(A-λ I)=0"
    assert fu.unicode_math("\\Delta \\Omega \\omega") == "Δ Ω ω"
    assert fu.unicode_math("\\comandoignoto{x}") == "comandoignotox"  # backslash tolto, niente crash
    assert fu.unicode_math("x^{a+q}") == "x^(a+q)"  # senza apice Unicode per la q: ripiego leggibile
    assert fu.unicode_math("\\frac{1") != "" and fu.unicode_math("\\") == "" and fu.unicode_math("{{{") == ""
    assert tr.analizza("vale $x^2$ e \\(\\alpha\\)")[0]["pezzi"][1][0] == "x²"


def test_matrici_in_colonna_e_in_riga():
    righe = fu.testo_matrici("A = \\begin{pmatrix} 1 & 2 \\\\ 30 & 4 \\end{pmatrix}")
    assert righe == [("A =", False), ("( 1   2 )", True), ("( 30  4 )", True)]
    assert fu.testo_matrici("x^2") is None
    assert fu.unicode_math("\\begin{bmatrix}1&2\\\\3&4\\end{bmatrix}") == "[1 2; 3 4]"


def test_formula_img_ripiego_senza_matplotlib(monkeypatch):
    formula_img.svuota()
    formula_img._parser.clear()

    def manca():
        raise ImportError("niente matplotlib")

    monkeypatch.setattr(formula_img, "_carica", manca)
    assert formula_img.immagine("x^2") is None
    righe, meta, sfondi = si.impagina("prima\n$$\\frac{a}{b}$$\ndopo", 404, _m)
    f = [r for r in righe if r and r[0][0] == "a/b"]  # ripiego Unicode, centrato
    assert f and f[0][0][1] > 100 and sfondi and sfondi[0][0] == "f"
    formula_img.svuota()
    assert formula_img.immagine("") is None and formula_img.immagine("x" * 500) is None


def test_formula_img_render_e_cache():
    pytest.importorskip("matplotlib")
    formula_img.svuota()
    img = formula_img.immagine("x = \\frac{-b \\pm \\sqrt{b^2-4ac}}{2a}")
    assert img and img["w"] > 40 and img["h"] > 10 and len(img["buf"]) == img["pw"] * img["ph"] * 4
    assert formula_img.immagine("x = \\frac{-b \\pm \\sqrt{b^2-4ac}}{2a}") is img  # cache
    assert formula_img.immagine("\\begin{boh}") is None or True
    for k in range(40):
        formula_img.immagine(f"x_{k}")
    assert len(formula_img._cache) <= formula_img.CACHE_MAX


def test_impagina_stili_elenchi_codice_e_misura_vecchia():
    righe, meta, sfondi = si.impagina("**ciao**, mondo\n- punto `a b c`\n```\nx\n```", 404, _m)
    assert righe[0][0][2] == "b" and righe[0][1][0] == ","  # «**ciao**,» è una parola sola, senza spazio in mezzo
    assert righe[0][1][1] == righe[0][0][3]
    assert righe[1][0][0] == "•" and righe[1][1][1] >= 14  # rientro dell'elenco
    cod = [e for e in righe[1] if "c" in e[2]]
    assert len(cod) == 3 and cod[0][4][1] >= cod[0][1] + cod[0][3] and cod[1][4][0] < cod[1][1]  # lo sfondo unisce le parole
    assert sfondi[-1][0] == "cod" and meta[-1][1] == si.H_CODICE
    v = si.impagina("uno due", 404, lambda t: len(t) * 6.0)  # misura a un solo argomento
    assert [e[0] for e in v[0][0]] == ["uno", "due"]


def test_limite_righe_e_testo_originale_nella_scheda():
    lunga = "parola " * 400
    s = bs.Scheda({"testo": lunga}, lambda t: len(t) * 6.0)
    assert len(s.righe) == bs.MAX_RIGHE and s.righe[-1][-1][0].endswith("…") and s.testo == lunga
    md = "## Titolo\n**forte** e `codice`\n- uno"
    s = bs.Scheda({"testo": md}, lambda t: len(t) * 6.0)
    assert s.testo == md and "*" not in "".join(p[0] for p in s.parole) and "#" not in "".join(p[0] for p in s.parole)
    assert s.meta[0][1] == si.H_TITOLO and s.h > bs.ALTO_TESTA
    assert len(s.elem) == len(s.parole) and all(len(e) == 3 for e in s.elem)
    vuota = bs.Scheda({"testo": ""}, lambda t: len(t) * 6.0)
    assert vuota.righe == [[]] and vuota.h == 52 + 21 + 12 + 16 + 14


def test_formula_a_blocco_conta_nel_limite(monkeypatch):
    img = {"w": 100.0, "h": 60.0, "pw": 200, "ph": 120, "buf": None}
    monkeypatch.setattr(formula_img, "immagine", lambda latex: img)
    s = bs.Scheda({"testo": "ciao\n$$x$$\nfine"}, lambda t: len(t) * 6.0)
    assert any(e[0] == "@" for e in s.elem) and s.sfondi_t[0][0] == "f" and s.sfondi_t[0][2] - s.sfondi_t[0][1] == 60 + 16
    tre = bs.Scheda({"testo": "\n".join(f"$$x_{k}$$" for k in range(6))}, lambda t: len(t) * 6.0)
    assert len(tre.righe) < 6 and tre.righe[-1][-1][0] == "…"  # le formule alte entrano nel tetto delle 12 righe


def test_modulo_importa_senza_matplotlib():
    import inspect

    assert "matplotlib" not in inspect.getsource(formula_img).split("def _carica")[0].split('"""', 2)[0]  # niente import in testa
    assert "import matplotlib" not in inspect.getsource(si) and "matplotlib" not in inspect.getsource(bs)
