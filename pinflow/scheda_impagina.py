"""impaginazione della risposta formattata. Logica pura: la misura arriva da fuori.

`impagina` dà righe di elementi (testo, x, stile, larghezza, extra), la loro posizione verticale (y, altezza) e gli sfondi
dei blocchi (codice, formula). Stile "@" = immagine di formula (extra = (immagine, altezza)). `misura(testo, stile)`:
anche una misura vecchia a un solo argomento va bene (`con_stile`)."""
import inspect
import re

from pinflow import formula_img, testo_ricco
from pinflow.formule_unicode import testo_matrici, unicode_math

__all__ = ["con_stile", "impagina", "limita"]

H_TITOLO, H_CODICE, PAD_BLOCCO, PAD_X = 26.0, 18.0, 8.0, 12.0
GAP_P, GAP_T, IND_LISTA, IND_MARCA = 8.0, 6.0, 16.0, (14.0, 20.0)
_CODICE_RIGA = 3.0  # il fondo del codice in riga esce di 3 px dal testo


def con_stile(fn):
    """Misura che accetta (testo, stile): se `fn` ha un solo argomento lo stile viene ignorato."""
    try:
        par = inspect.signature(fn).parameters.values()
    except (TypeError, ValueError):
        return lambda s, st="": fn(s)
    if len(par) >= 2 or any(p.kind == p.VAR_POSITIONAL for p in par):
        return fn
    return lambda s, st="": fn(s)


def _parole(pezzi) -> list[list[tuple[str, str, int]]]:
    """Ogni parola è una lista di frammenti (testo, stile, id): «**ciao**,» è un'unica parola di due frammenti."""
    out, cur = [], []
    for testo, st, pid in pezzi:
        for m in re.finditer(r"\s+|\S+", testo):
            if m.group().isspace():
                if cur:
                    out.append(cur)
                    cur = []
            else:
                cur.append((m.group(), st, pid))
    if cur:
        out.append(cur)
    return out


def _unisci(blocco):
    out: list[tuple[str, str, int]] = []
    for t, st, pid in blocco:
        if out and out[-1][1] == st and out[-1][2] == pid:
            out[-1] = (out[-1][0] + t, st, pid)
        else:
            out.append((t, st, pid))
    return out


def _spezza(parola, larghezza, m):
    """Parola più larga della riga (link, codice): pezzi che stanno sul bordo."""
    pezzi, cur, w = [], [], 0.0
    for t, st, pid in parola:
        for c in t:
            wc = m(c, st)
            if cur and w + wc > larghezza:
                pezzi.append(_unisci(cur))
                cur, w = [], 0.0
            cur.append((c, st, pid))
            w += wc
    pezzi.append(_unisci(cur))
    return pezzi


def _riga(frammenti, x0, m) -> list[list]:
    out, x = [], x0
    for t, st, pid in frammenti:
        w = m(t, st)
        out.append([t, x, st, w, pid])
        x += w
    return out


def _fine(riga) -> float:
    return riga[-1][1] + riga[-1][3] if riga else 0.0


def _testo(pezzi, x0, larghezza, m, spazio) -> list[list]:
    """Righe di elementi per un paragrafo, a capo con le misure vere; sfondo del codice in riga calcolato a fine riga."""
    righe, cur, x = [], [], 0.0
    spc = max(0.0, m("a b", "c") - m("ab", "c"))  # lo spazio dentro un tratto di codice è quello del font fisso
    elenco = _parole(pezzi)
    parole_dopo = {id(a): b[0][2] for a, b in zip(elenco, elenco[1:])}  # id del tratto della parola che segue
    for parola in elenco:
        w = sum(m(t, st) for t, st, _ in parola)
        if w > larghezza and sum(len(t) for t, _, _ in parola) > 1:
            blocchi = _spezza(parola, larghezza, m)
            for b in blocchi[:-1]:
                if cur:
                    righe.append(cur)
                    cur, x = [], 0.0
                righe.append(_riga(b, x0, m))
            parola = blocchi[-1]
            w = sum(m(t, st) for t, st, _ in parola)
        if cur and x + w > larghezza:
            righe.append(cur)
            cur, x = [], 0.0
        cur.extend(_riga(parola, x0 + x, m))
        x += w + (spc if parola[-1][2] and "c" in parola[-1][1] and parole_dopo.get(id(parola)) == parola[-1][2] else spazio)
    if cur or not righe:
        righe.append(cur)
    for r in righe:
        _sfondo_codice(r, spazio)
    return righe


def _sfondo_codice(riga, spazio) -> None:
    """extra = (x_da, x_a) per i frammenti di codice in riga; i frammenti dello stesso tratto si uniscono."""
    pid = [e[4] for e in riga]  # gli id si leggono prima di sostituirli con gli sfondi
    for k, e in enumerate(riga):
        if "c" in e[2]:
            primo = k == 0 or pid[k - 1] != pid[k] or "c" not in riga[k - 1][2]
            ultimo = k == len(riga) - 1 or pid[k + 1] != pid[k] or "c" not in riga[k + 1][2]
            prec = riga[k - 1][1] + riga[k - 1][3] if k else 0.0
            e[4] = (e[1] - (_CODICE_RIGA if primo else e[1] - prec), e[1] + e[3] + (_CODICE_RIGA if ultimo else 0.0))
        else:
            e[4] = None


def _fisse(righe: list[list]) -> list[list[tuple]]:
    return [[tuple(e) for e in r] for r in righe]


def impagina(testo: str, larghezza: float, misura, riga: float = 21.0):
    """(righe, meta, sfondi): meta[i] = (y, altezza) della riga i; sfondi = [(tipo, y0, y1, prima_riga)]."""
    m = con_stile(misura)
    spazio = max(0.0, m("a b") - m("ab"))
    righe: list[list[tuple]] = []
    meta: list[tuple[float, float]] = []
    sfondi: list[tuple] = []
    y, prec, vuoto = 0.0, "", False

    def metti(rr, h, dy=0.0):
        nonlocal y
        for r in rr:
            righe.append(r)
            meta.append((y + dy, h))
            y += h

    for b in testo_ricco.analizza(testo):
        t = b["t"]
        if t == "vuoto":
            vuoto = True
            continue
        if righe:
            y += GAP_P if vuoto else (GAP_T if t in ("h", "cod", "f") or prec in ("h", "cod", "f") else 0.0)
        vuoto, prec = False, t
        if t in ("p", "h"):
            metti(_fisse(_testo(b["pezzi"], 0.0, larghezza, m, spazio)), H_TITOLO if t == "h" else riga)
        elif t == "li":
            ind = b["liv"] * IND_LISTA
            lr = IND_MARCA[0 if b["marca"] == "•" else 1]
            rr = _testo(b["pezzi"], ind + lr, larghezza - ind - lr, m, spazio)
            rr[0].insert(0, [b["marca"], ind, "", m(b["marca"], ""), None])
            metti(_fisse(rr), riga)
        elif t == "cod":
            y = _blocco_codice(b["righe"], larghezza, m, "cod", y, righe, meta, sfondi)
        elif t == "f":
            y = _formula(b["latex"], larghezza, m, spazio, riga, y, righe, meta, sfondi)
    if not righe:
        righe, meta = [[]], [(0.0, riga)]
    return righe, meta, sfondi


def _blocco_codice(testi, larghezza, m, tipo, y, righe, meta, sfondi, centra=False) -> float:
    """Righe a spaziatura fissa dentro uno sfondo. `testi` = [str] oppure [(str, fissa)] (matrici, ripiego). Ritorna la nuova y."""
    voci = [(t, True) if isinstance(t, str) else t for t in testi] or [("", True)]
    cw = max(1.0, m("MMMM", "k") / 4.0)
    prima, y0 = len(righe), y
    y += PAD_BLOCCO
    rientro = [(len(t) - len(t.lstrip())) * cw for t, _ in voci]
    larghi = [m(t.strip(), "k" if fissa else "") + ri for (t, fissa), ri in zip(voci, rientro)]
    max_fissa = max([w for (_, f), w in zip(voci, larghi) if f] or [0.0])
    for (t, fissa), w, ri in zip(voci, larghi, rientro):
        st = "k" if fissa else ""
        x = (larghezza - (max_fissa if fissa else w)) / 2.0 if centra else PAD_X
        parti = [t.strip()]
        if not centra and w > larghezza - 2 * PAD_X:  # riga di codice troppo lunga: a capo sul bordo
            parti = _tronca(t.strip(), larghezza - 2 * PAD_X - ri, m, st)
        for k, p in enumerate(parti):
            righe.append([(p, x + (ri if k == 0 else 0.0), st, m(p, st), None)] if p else [])
            meta.append((y, H_CODICE))
            y += H_CODICE
    sfondi.append((tipo, y0, y + PAD_BLOCCO, prima))
    return y + PAD_BLOCCO


def _tronca(t, larghezza, m, st) -> list[str]:
    out, cur = [], ""
    for c in t:
        if cur and m(cur + c, st) > larghezza:
            out.append(cur)
            cur = ""
        cur += c
    return out + [cur]


def _formula(latex, larghezza, m, spazio, riga, y, righe, meta, sfondi) -> float:
    """Formula a blocco: matrice in colonna, immagine mathtext, oppure testo Unicode centrato. Ritorna la nuova y."""
    mat = testo_matrici(latex)
    if mat:
        return _blocco_codice(mat, larghezza, m, "f", y, righe, meta, sfondi, centra=True)
    img = formula_img.immagine(latex)
    if img:
        w, h = img["w"], img["h"]
        if w > larghezza - 2 * PAD_X:
            w, h = larghezza - 2 * PAD_X, h * (larghezza - 2 * PAD_X) / w
        hb = h + 2 * PAD_BLOCCO
        sfondi.append(("f", y, y + hb, len(righe)))
        righe.append([("", (larghezza - w) / 2.0, "@", w, (img, h))])
        meta.append((y, hb))
        return y + hb
    uni = unicode_math(latex)
    rr = _testo([(uni, "", 0)], 0.0, larghezza - 2 * PAD_X, m, spazio)
    prima, y0 = len(righe), y
    y += PAD_BLOCCO
    for r in rr:
        dx = (larghezza - (_fine(r) - (r[0][1] if r else 0.0))) / 2.0 - (r[0][1] if r else 0.0)
        righe.append([(e[0], e[1] + dx, e[2], e[3], None) for e in r])
        meta.append((y, riga))
        y += riga
    sfondi.append(("f", y0, y + PAD_BLOCCO, prima))
    return y + PAD_BLOCCO


def limita(righe, meta, sfondi, tetto: float, larghezza: float, misura, riga: float = 21.0):
    """Tiene le righe che entrano in `tetto`; la prima c'è sempre. Il taglio finisce con «…» (il resto è in chat e nella copia)."""
    m = con_stile(misura)
    n = 0
    for k, (y, h) in enumerate(meta):
        if k and y + h > tetto + 0.5:
            break
        n = k + 1
    if n >= len(righe):
        return righe, meta, sfondi
    righe, meta = [list(r) for r in righe[:n]], list(meta[:n])
    fine = meta[-1][0] + meta[-1][1]
    ultima = righe[-1]
    if ultima and ultima[-1][2] != "@":
        while ultima and ultima[-1][1] + m(ultima[-1][0] + "…", ultima[-1][2]) > larghezza:
            ultima.pop()
        if ultima:
            t, x, st, _, _ = ultima[-1]
            bg = ultima[-1][4]
            w = m(t + "…", st)
            ultima[-1] = (t + "…", x, st, w, (bg[0], x + w + _CODICE_RIGA) if bg else None)
        else:
            ultima.append(("…", 0.0, "", m("…", ""), None))
    else:
        righe.append([("…", 0.0, "", m("…", ""), None)])
        meta.append((fine, riga))
    fondo = meta[-1][0] + meta[-1][1]
    sfondi = [(t, y0, min(y1, fondo), r0) for t, y0, y1, r0 in sfondi if r0 < n]
    return righe, meta, sfondi
