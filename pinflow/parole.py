"""statistiche di parlato. Solo conteggi di parole e coppie di correzione, mai frasi."""
import difflib
import json
import os
import re
import secrets
from datetime import date, datetime, timedelta
from pathlib import Path

from pinflow import lingua

__all__ = [
    "FILE_PAROLE",
    "MAX_CORREZIONI",
    "MAX_DISTINTE",
    "RIEMPITIVI",
    "STOPWORD",
    "profilo",
    "registra_correzione",
    "registra_parole",
    "tokenizza",
]

CARTELLA_DATI = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PinFlow"
FILE_PAROLE = CARTELLA_DATI / "parole.json"
MAX_DISTINTE = 5000
MAX_CORREZIONI = 500
GIORNI_TENUTI = 90
MAX_PAROLE_LATO = 3
RIEMPITIVI = ("cioè", "tipo", "praticamente", "allora", "quindi", "ecco", "insomma", "diciamo", "comunque", "boh")
RIEMPITIVI_EN = ("like", "basically", "actually", "literally", "honestly", "anyway", "well", "okay", "right", "so")

STOPWORD = frozenset(
    "il lo la i gli le un uno una l un'"  # noqa: SIM905
    " di a da in con su per tra fra del dello della dei degli delle al allo alla ai agli alle dal dallo dalla dai dagli"
    " dalle nel nello nella nei negli nelle sul sullo sulla sui sugli sulle col"
    " e ed o od ma se che chi cui non né anche come più quando dove perché perchè mentre però"
    " è sono sei siamo siete era ero eri erano sarà sarò essere stato stata stati state sta sto stai stanno"
    " ho hai ha abbiamo avete hanno avere avuto aveva avevo avevano avrà ci mi ti si vi lo ne"
    " questo questa questi queste quello quella quelli quelle mio mia tuo tua suo sua"
    " io tu lui lei noi voi loro già poi ora così molto poco tutto tutti ancora"
    " the an and or but of to at on for from with by as is are was were be been am do does did have has had will would can could should"
    " i you he she it we they me him her us them my your his its our their this that these those there here what which who when where"
    " why how not if then than just very also about into out up down over all some any no s t re ll ve m d don isn didn doesn".split()
)

_RE_PAROLA = re.compile(r"[^\W_]+")


def tokenizza(testo: str) -> list[str]:
    """Minuscole; "l'acqua" ➜ "acqua" (l'apostrofo separa); niente punteggiatura. Solo lettere/numeri."""
    t = str(testo or "").lower().replace("’", "'").replace("'", " ")
    return [p for p in _RE_PAROLA.findall(t) if p]


def _vuoto() -> dict:
    return {"totale": 0, "caratteri": 0, "parole": {}, "giorni": {}, "correzioni": {}}


def _intero(v) -> int:
    return max(0, int(v)) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def carica(percorso: Path | None = None) -> dict:
    f = percorso or FILE_PAROLE
    try:
        g = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        g = {}
    if not isinstance(g, dict):
        g = {}
    out = _vuoto()
    out["totale"], out["caratteri"] = _intero(g.get("totale")), _intero(g.get("caratteri"))
    if isinstance(g.get("parole"), dict):
        out["parole"] = {str(k): _intero(v) for k, v in g["parole"].items() if _intero(v) > 0}
    if isinstance(g.get("giorni"), dict):
        for k, v in g["giorni"].items():
            if isinstance(v, dict):
                out["giorni"][str(k)] = {"parole": _intero(v.get("parole")), "caratteri": _intero(v.get("caratteri"))}
    if isinstance(g.get("correzioni"), dict):
        for k, v in g["correzioni"].items():
            if isinstance(v, dict) and "➜" in str(k):
                out["correzioni"][str(k)] = {"n": max(1, _intero(v.get("n"))), "ultima": str(v.get("ultima") or "")}
    return out


def _salva(dati: dict, percorso: Path | None = None) -> None:
    f = percorso or FILE_PAROLE
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f"{f.name}.{secrets.token_hex(4)}.tmp")
    try:
        tmp.write_text(json.dumps(dati, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(f)
    finally:
        tmp.unlink(missing_ok=True)


def _oggi(oggi) -> date:
    if isinstance(oggi, datetime):
        return oggi.date()
    if isinstance(oggi, date):
        return oggi
    return date.fromisoformat(oggi) if isinstance(oggi, str) else date.today()


def registra_parole(testo: str, percorso: Path | None = None, oggi: date | str | None = None) -> int:
    """Aggiorna i conteggi per parola e i totali del giorno. Ritorna le parole contate. Non salva ordine né frasi."""
    toks = tokenizza(testo)
    if not toks:
        return 0
    rif = _oggi(oggi)
    d = carica(percorso)
    for t in toks:
        d["parole"][t] = d["parole"].get(t, 0) + 1
    if len(d["parole"]) > MAX_DISTINTE:
        # scarta le meno usate (a parità, le più corte e poi alfabetiche: ordine deterministico)
        tenute = sorted(d["parole"].items(), key=lambda kv: (-kv[1], kv[0]))[:MAX_DISTINTE]
        d["parole"] = dict(tenute)
    car = sum(len(t) for t in toks)
    d["totale"] += len(toks)
    d["caratteri"] += car
    g = d["giorni"].setdefault(rif.isoformat(), {"parole": 0, "caratteri": 0})
    g["parole"] += len(toks)
    g["caratteri"] += car
    soglia = (rif - timedelta(days=GIORNI_TENUTI - 1)).isoformat()
    d["giorni"] = {k: v for k, v in sorted(d["giorni"].items()) if k >= soglia}
    _salva(d, percorso)
    return len(toks)


def registra_correzione(prima: str, dopo: str, percorso: Path | None = None, oggi: date | str | None = None) -> int:
    """Salva solo le parole cambiate ("prima ➜ dopo", max 3 parole per lato). Ritorna le coppie registrate."""
    a, b = tokenizza(prima), tokenizza(dopo)
    coppie: list[str] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag != "replace":
            continue
        lp, ld = a[i1:i2], b[j1:j2]
        if len(lp) > MAX_PAROLE_LATO or len(ld) > MAX_PAROLE_LATO:
            continue
        coppie.append(f"{' '.join(lp)} ➜ {' '.join(ld)}")
    if not coppie:
        return 0
    data = _oggi(oggi).isoformat()
    d = carica(percorso)
    for c in coppie:
        v = d["correzioni"].get(c) or {"n": 0, "ultima": data}
        d["correzioni"][c] = {"n": v["n"] + 1, "ultima": data}
    if len(d["correzioni"]) > MAX_CORREZIONI:
        ordinate = sorted(d["correzioni"].items(), key=lambda kv: (kv[1]["ultima"], kv[1]["n"]), reverse=True)
        d["correzioni"] = dict(ordinate[:MAX_CORREZIONI])
    _salva(d, percorso)
    return len(coppie)


def profilo(percorso: Path | None = None, file_statistiche: Path | None = None) -> dict:
    """Dati per la vista statistiche: top parole, varietà, riempitivi, correzioni, velocità."""
    d = carica(percorso)
    util = sorted(((p, n) for p, n in d["parole"].items() if p not in STOPWORD), key=lambda kv: (-kv[1], kv[0]))
    totale = d["totale"]
    distinte = len(d["parole"])
    try:
        from pinflow import statistiche

        ritmo = statistiche.riepilogo(file_statistiche)
    except Exception:  # noqa: BLE001 - la vista non deve mai rompersi per le statistiche numeriche
        ritmo = {}
    corr = sorted(d["correzioni"].items(), key=lambda kv: (-kv[1]["n"], kv[0]))[:20]
    return {
        "top_parole": [{"parola": p, "n": n} for p, n in util[:30]],
        "parole_distinte": distinte,
        "totale_parole": totale,
        "lunghezza_media": round(d["caratteri"] / totale, 2) if totale else 0.0,
        "varieta": round(distinte / totale, 3) if totale else 0.0,
        "riempitivi": [{"parola": r, "n": d["parole"][r]} for r in sorted(RIEMPITIVI_EN if lingua.corrente() == "en" else RIEMPITIVI, key=lambda x: -d["parole"].get(x, 0)) if d["parole"].get(r)],
        "correzioni": [{"prima": k.split(" ➜ ")[0], "dopo": k.split(" ➜ ")[1], "n": v["n"], "ultima": v["ultima"]} for k, v in corr],
        "wpm_oggi": ritmo.get("wpm_oggi", 0),
        "parole_oggi": ritmo.get("parole_oggi", 0),
        "min_risparmiati": ritmo.get("min_risparmiati", 0),
    }
