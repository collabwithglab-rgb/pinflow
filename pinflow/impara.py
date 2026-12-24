"""il dizionario impara dalle correzioni, ma solo con l'ok dell'utente.

Due fonti di proposte: (1) Ctrl+Alt+Z dopo una correzione AI ➜ le parole che l'AI aveva cambiato diventano «non toccare»;
(2) una voce della cronologia del pannello corretta a mano ➜ il diff parola per parola diventa «dico ➜ scrivi».
Le proposte stanno in un file JSON con SOLO coppie di parole (mai frasi, mai testi interi) e non entrano da sole nel
dizionario: il pannello le mostra con ✓/✗. Questo modulo non scrive le impostazioni: restituisce il nuovo dizionario."""
import difflib
import json
import logging
import re
import secrets
import threading
from pathlib import Path

from pinflow import parole

__all__ = ["FILE_PROPOSTE", "MAX_PAROLE_LATO", "MAX_PROPOSTE", "accetta", "aggiungi", "da_annulla", "da_modifica", "elenco", "rifiuta"]

log = logging.getLogger("pinflow")
FILE_PROPOSTE = parole.CARTELLA_DATI / "parole_proposte.json"
MAX_PAROLE_LATO = 2     # solo parole singole o coppie brevi
MAX_PROPOSTE = 40
MAX_RIFIUTATE = 200
MAX_LUNGHEZZA = 32      # caratteri per lato
_RE_PAROLA = re.compile(r"\w+")
_lock = threading.Lock()


def _toks(testo: str) -> list[str]:
    """Parole con le maiuscole originali (i nomi propri contano); l'apostrofo separa, niente punteggiatura."""
    return _RE_PAROLA.findall(str(testo or "").replace("’", "'").replace("'", " "))


def _id(tipo: str, dico: str, scrivi: str = "") -> str:
    return f"{tipo}|{dico.lower()}|{scrivi.lower()}"


def _valido(lato: list[str]) -> bool:
    t = " ".join(lato)
    return 0 < len(lato) <= MAX_PAROLE_LATO and len(t) <= MAX_LUNGHEZZA and any(c.isalpha() for c in t)


def _sostituzioni(prima: str, dopo: str, lato_nuovo: bool = True) -> list[tuple[list[str], list[str]]]:
    """Blocchi 'replace' del diff parola per parola (confronto senza maiuscole), solo se brevi (nuovo lato: se lato_nuovo)."""
    a, b = _toks(prima), _toks(dopo)
    ka, kb = [x.lower() for x in a], [x.lower() for x in b]
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=ka, b=kb, autojunk=False).get_opcodes():
        if tag == "replace" and _valido(a[i1:i2]) and (not lato_nuovo or _valido(b[j1:j2])):
            out.append((a[i1:i2], b[j1:j2]))
    return out


def da_annulla(grezzo: str, finale: str) -> list[dict]:
    """Ctrl+Alt+Z: la correzione AI ha sbagliato. Le parole del grezzo che aveva cambiato ➜ «non toccare»."""
    out: dict[str, dict] = {}
    for vecchio, _nuovo in _sostituzioni(grezzo, finale, lato_nuovo=False):  # l'AI può aver scritto cifre: conta solo la parola tolta
        for w in vecchio:
            if len(w) < 3 or w.lower() in parole.STOPWORD or w.isdigit():
                continue  # «che», «di»… non hanno senso come parola da proteggere
            out[_id("n", w)] = {"id": _id("n", w), "tipo": "non_toccare", "dico": w, "scrivi": ""}
    return list(out.values())


def da_modifica(dettato: str, corretto: str) -> list[dict]:
    """Voce della cronologia corretta a mano: ogni parola (o coppia) cambiata ➜ proposta «dico ➜ scrivi»."""
    out: dict[str, dict] = {}
    for vecchio, nuovo in _sostituzioni(dettato, corretto):
        dico, scrivi = " ".join(vecchio), " ".join(nuovo)
        out[_id("s", dico, scrivi)] = {"id": _id("s", dico, scrivi), "tipo": "sostituisci", "dico": dico, "scrivi": scrivi}
    return list(out.values())


def _carica(percorso: Path) -> dict:
    try:
        d = json.loads(percorso.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        d = {}
    d = d if isinstance(d, dict) else {}
    prop = []
    for p in d.get("proposte") or ():
        if isinstance(p, dict) and p.get("tipo") in ("non_toccare", "sostituisci") and str(p.get("dico") or "").strip():
            prop.append({"id": str(p.get("id") or ""), "tipo": p["tipo"], "dico": str(p["dico"]),
                         "scrivi": str(p.get("scrivi") or ""), "n": max(1, int(p.get("n") or 1))})
    rif = [str(x) for x in (d.get("rifiutate") or ()) if isinstance(x, str)]
    return {"proposte": prop, "rifiutate": rif}


def _salva(d: dict, percorso: Path) -> None:
    percorso.parent.mkdir(parents=True, exist_ok=True)
    tmp = percorso.with_name(f"{percorso.name}.{secrets.token_hex(4)}.tmp")
    try:
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(percorso)
    finally:
        tmp.unlink(missing_ok=True)


def _gia_nel_dizionario(p: dict, dizionario) -> bool:
    for v in dizionario or ():
        if not isinstance(v, dict):
            continue
        dico, scrivi = str(v.get("dico") or "").lower(), str(v.get("scrivi") or "").lower()
        if p["tipo"] == "non_toccare" and dico == p["dico"].lower() and scrivi in ("", dico):
            return True
        if p["tipo"] == "sostituisci" and dico == p["dico"].lower() and scrivi == p["scrivi"].lower():
            return True
    return False


def aggiungi(nuove: list[dict], dizionario=(), percorso: Path | None = None) -> int:
    """Mette in lista le proposte nuove (le ripetute aumentano `n`). Ritorna quante voci nuove sono comparse."""
    f = percorso or FILE_PROPOSTE
    if not nuove:
        return 0
    try:
        with _lock:
            d = _carica(f)
            per_id = {p["id"]: p for p in d["proposte"]}
            comparse = 0
            for p in nuove:
                if p["id"] in d["rifiutate"] or _gia_nel_dizionario(p, dizionario):
                    continue
                if p["id"] in per_id:
                    per_id[p["id"]]["n"] += 1
                else:
                    per_id[p["id"]] = {**p, "n": 1}
                    comparse += 1
            d["proposte"] = list(per_id.values())[-MAX_PROPOSTE:]
            _salva(d, f)
        return comparse
    except Exception:  # noqa: BLE001 - imparare non deve mai rompere la dettatura
        log.warning("impara: proposte non salvate")
        return 0


def elenco(percorso: Path | None = None) -> list[dict]:
    with _lock:
        d = _carica(percorso or FILE_PROPOSTE)
    return sorted(d["proposte"], key=lambda p: (-p["n"], p["id"]))


def _togli(id_: str, percorso: Path, rifiuta_per_sempre: bool) -> dict | None:
    with _lock:
        d = _carica(percorso)
        trovata = next((p for p in d["proposte"] if p["id"] == id_), None)
        if trovata is None:
            return None
        d["proposte"] = [p for p in d["proposte"] if p["id"] != id_]
        if rifiuta_per_sempre:
            d["rifiutate"] = (d["rifiutate"] + [id_])[-MAX_RIFIUTATE:]
        _salva(d, percorso)
    return trovata


def rifiuta(id_: str, percorso: Path | None = None) -> bool:
    """✗: la proposta sparisce e non torna più."""
    return _togli(id_, percorso or FILE_PROPOSTE, True) is not None


def accetta(id_: str, dizionario, percorso: Path | None = None) -> list[dict] | None:
    """✓: toglie la proposta e restituisce il dizionario con la voce in più (None se la proposta non esiste).
    Chi chiama lo salva con la funzione delle impostazioni, lo stesso salvataggio del campo «dizionario»."""
    p = _togli(id_, percorso or FILE_PROPOSTE, False)
    if p is None:
        return None
    base = [dict(v) for v in (dizionario or ()) if isinstance(v, dict)]
    if not _gia_nel_dizionario(p, base):
        base.append({"dico": p["dico"], "scrivi": p["scrivi"]})
    return base
