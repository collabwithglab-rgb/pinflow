"""le frasi dettate restano 7 giorni sul PC (un file per giorno), poi si cancellano.

Solo locale: mai nei log, mai in rete; le legge soltanto `ritratto.py` per il modello locale. Un'aggiunta in coda a file per ogni
dettatura (nessuna lettura), la pulizia dei giorni vecchi al massimo una volta al giorno."""
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path

__all__ = ["CARTELLA_FRASI", "GIORNI_TENUTI", "MAX_CARATTERI_FRASE", "carica", "pota", "registra"]

CARTELLA_FRASI = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PinFlow" / "frasi"
GIORNI_TENUTI = 7
MAX_CARATTERI_FRASE = 4000
TIPI = ("d", "a")  # d = dettatura scritta, a = domanda all'agente (P)
_potata: dict[str, str] = {}  # cartella ➜ giorno dell'ultima pulizia (in RAM: niente I/O a ogni dettatura)


def _cartella(c: Path | None) -> Path:
    return Path(c) if c else CARTELLA_FRASI


def pota(cartella: Path | None = None, oggi: date | None = None) -> int:
    """Cancella i file oltre i 7 giorni. Ritorna quanti ne ha tolti."""
    c, rif = _cartella(cartella), oggi or date.today()
    soglia = (rif - timedelta(days=GIORNI_TENUTI - 1)).isoformat()
    tolti = 0
    for f in c.glob("*.jsonl") if c.is_dir() else ():
        if f.stem < soglia:
            f.unlink(missing_ok=True)
            tolti += 1
    _potata[str(c)] = rif.isoformat()
    return tolti


def registra(testo: str, tipo: str = "d", cartella: Path | None = None, adesso: datetime | None = None) -> bool:
    """Aggiunge una frase al file del giorno. Mai eccezioni: la dettatura non deve mai fermarsi per questo."""
    t = " ".join(str(testo or "").split())[:MAX_CARATTERI_FRASE]
    if not t:
        return False
    c, ora = _cartella(cartella), adesso or datetime.now()
    try:
        c.mkdir(parents=True, exist_ok=True)
        if _potata.get(str(c)) != ora.date().isoformat():
            pota(c, ora.date())
        riga = json.dumps({"o": ora.strftime("%H:%M"), "k": tipo if tipo in TIPI else "d", "x": t}, ensure_ascii=False)
        with open(c / f"{ora.date().isoformat()}.jsonl", "a", encoding="utf-8") as f:
            f.write(riga + "\n")
        return True
    except OSError:
        return False


def carica(cartella: Path | None = None, oggi: date | None = None) -> list[dict]:
    """Le frasi degli ultimi 7 giorni, dalla più vecchia: [{giorno, ora, tipo, testo}]. Righe rotte saltate."""
    c, rif = _cartella(cartella), oggi or date.today()
    soglia = (rif - timedelta(days=GIORNI_TENUTI - 1)).isoformat()
    out: list[dict] = []
    for f in sorted(c.glob("*.jsonl")) if c.is_dir() else ():
        if not soglia <= f.stem <= rif.isoformat():
            continue
        try:
            righe = f.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for r in righe:
            try:
                d = json.loads(r)
            except ValueError:
                continue
            if isinstance(d, dict) and str(d.get("x") or "").strip():
                out.append({"giorno": f.stem, "ora": str(d.get("o") or ""), "tipo": "agente" if d.get("k") == "a" else "dettatura",
                            "testo": str(d["x"])})
    return out
