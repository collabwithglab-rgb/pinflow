"""Il connettore del vault: una cartella di note Markdown (Obsidian o altro), scelta nelle impostazioni.

Si cerca e si legge soltanto; le uniche note scritte da qui sono i trascritti delle chiamate e i ritratti, nella cartella «PinFlow».
Mai: file nascosti (.obsidian, .git), note fuori dal vault, e tutto ciò che nel percorso parla di password o segreti."""
import re
from pathlib import Path

from pinflow import estensione, impostazioni
from pinflow.lingua import t

__all__ = ["cartella_note", "cerca", "conta", "contiene", "leggi", "radice"]

VIETATE = re.compile(r"cassaforte|password|passwd|segret|secret|credenzial|credential|token|api.?key|keychain|recovery|2fa", re.I)
MASSIMO_NOTA, MASSIMO_FILE, MASSIMO_NOTE = 20_000, 1_000_000, 20_000
_PAROLA = re.compile(r"\w{2,}")


def radice() -> Path | None:
    grezza = impostazioni.carica()["vault"]
    try:
        r = Path(grezza).expanduser().resolve() if grezza else None
        return r if r and r.is_dir() else None
    except (OSError, RuntimeError):
        return None


def _ammessa(nota: Path, casa: Path) -> bool:
    try:
        parti = nota.resolve().relative_to(casa).parts  # `resolve`: un collegamento che porta fuori non passa
    except (OSError, ValueError):
        return False
    return nota.suffix.lower() == ".md" and not any(p.startswith(".") or VIETATE.search(p) for p in parti)


def _note(casa: Path):
    for i, f in enumerate(casa.rglob("*.md")):
        if i >= MASSIMO_NOTE:
            return
        if _ammessa(f, casa):
            yield f


def conta() -> int:
    """Quante note si possono leggere; -1 se la cartella non c'è."""
    casa = radice()
    return sum(1 for _ in _note(casa)) if casa else -1


def contiene(nota: Path) -> bool:
    casa = radice()
    try:
        return casa is not None and Path(nota).resolve().is_relative_to(casa)
    except OSError:
        return False


def cerca(parole: str, massimo: int = 8) -> list[dict]:
    """[{"nota", "righe"}] dalle più pertinenti: contano quante parole diverse ci sono, il titolo vale di più."""
    casa, cercate = radice(), {p.lower() for p in _PAROLA.findall(parole)}
    if casa is None or not cercate:
        return []
    trovate = []
    for f in _note(casa):
        try:
            if f.stat().st_size > MASSIMO_FILE:
                continue
            testo = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        basso, titolo = testo.lower(), f.stem.lower()
        nel_testo, nel_titolo = {p for p in cercate if p in basso}, {p for p in cercate if p in titolo}
        if not nel_testo | nel_titolo:
            continue
        righe = [" ".join(r.split())[:240] for r in testo.splitlines() if any(p in r.lower() for p in cercate)]
        righe.sort(key=lambda r: -sum(p in r.lower() for p in cercate))
        punti = len(nel_testo | nel_titolo) * 10 + len(nel_titolo) * 5 + min(5, len(righe))
        trovate.append((punti, f.stat().st_mtime, {"nota": f.relative_to(casa).as_posix(), "righe": righe[:3]}))
    trovate.sort(key=lambda t: (-t[0], -t[1]))
    return [t[2] for t in trovate[:max(1, min(massimo, 20))]]


def leggi(nota: str) -> dict:
    """{"ok", "nota", "testo"}: il nome arriva da un modello, quindi non è mai fidato."""
    casa = radice()
    if casa is None:
        return {"ok": False, "errore": "nessun vault collegato"}
    try:
        f = (casa / str(nota)).resolve()
        if not _ammessa(f, casa) or not f.is_file():
            return {"ok": False, "errore": "nota non trovata"}
        testo = f.read_text(encoding="utf-8", errors="replace")
    except (OSError, ValueError):
        return {"ok": False, "errore": "nota non leggibile"}
    return {"ok": True, "nota": f.relative_to(casa).as_posix(), "testo": testo[:MASSIMO_NOTA], "tagliata": len(testo) > MASSIMO_NOTA}


def _nome(casa: Path, sotto: str) -> str:
    """Nella lingua dell'app; se la cartella italiana c'è già, si continua lì."""
    return sotto if (casa / sotto).is_dir() else t(sotto)


def cartella_note(sotto: str) -> Path:
    """Dove PinFlow scrive le sue note: nel vault se c'è, altrimenti in Documenti."""
    if (dove := estensione.attiva().cartella_note) and (tua := dove(sotto)):
        return tua
    casa = (radice() or Path.home() / "Documents") / "PinFlow"
    return casa / _nome(casa, sotto)
