"""Cerca altri modelli su Hugging Face e scarica quello scelto. Esce verso internet SOLO quando lo chiede l'utente.

Si accettano soltanto modelli già pronti per faster-whisper (formato CTranslate2: `model.bin` + `config.json`): sono numeri, non
programmi, e non eseguono niente. Si fissa la versione esatta vista nella ricerca."""
import json
import re
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

__all__ = ["cartella_di", "cerca", "dettagli", "scarica", "scaricato"]

CASA = "https://huggingface.co"
REPO = re.compile(r"[A-Za-z0-9][\w.-]{0,95}/[A-Za-z0-9][\w.-]{0,95}")
FILE_MODELLO = ("model.bin", "config.json", "tokenizer.json", "preprocessor_config.json", "vocabulary.txt", "vocabulary.json")


NOMI_LINGUE = {nome: sigla for sigla, nomi in {
    "it": "italian italiano", "en": "english inglese", "es": "spanish spagnolo español", "fr": "french francese français",
    "de": "german tedesco deutsch", "pt": "portuguese portoghese português"}.items() for nome in nomi.split()}


def _json(url: str, apri=None):
    richiesta = urllib.request.Request(url, headers={"User-Agent": "dettatura-libera"})
    with (apri or urllib.request.urlopen)(richiesta, timeout=15) as r:
        return json.loads(r.read(4_000_000))


def _e_whisper(m: dict) -> bool:
    """Fra i modelli CTranslate2 ci sono anche traduttori: qui servono quelli che ascoltano."""
    return "whisper" in m["id"].lower() or "automatic-speech-recognition" in (m.get("tags") or [])


def _specializzato(m: dict) -> bool:
    """Fatto per una o due lingue, non per tutte: sono quelli che cerca chi scrive il nome della sua lingua."""
    return 0 < len({t for t in m.get("tags") or [] if len(t) == 2 and t.isalpha()}) <= 2


def cerca(parole: str, massimo: int = 12, apri=None) -> list[dict]:
    """I modelli Whisper pronti per questo motore, i più scaricati per primi. Il nome di una lingua («italian», «tedesco») diventa la sua
    etichetta su Hugging Face, perché quasi nessuno lo scrive nel nome del modello."""
    pezzi = parole.lower().split()
    lingue = [NOMI_LINGUE[p] for p in pezzi if p in NOMI_LINGUE]
    resto = " ".join(p for p in pezzi if p not in NOMI_LINGUE)[:80]
    q = urllib.parse.urlencode({"search": resto or "whisper", "filter": ",".join(["ctranslate2", *lingue[:1]]),
                                "sort": "downloads", "direction": -1, "limit": 100 if lingue else massimo})
    trovati = [m for m in _json(f"{CASA}/api/models?{q}", apri) if isinstance(m, dict) and REPO.fullmatch(str(m.get("id"))) and _e_whisper(m)]
    if lingue:
        trovati.sort(key=lambda m: not _specializzato(m))  # l'ordine per scaricamenti resta dentro ai due gruppi
    return [{"repo": m["id"], "scaricamenti": int(m.get("downloads") or 0)} for m in trovati[:massimo]]


def dettagli(repo: str, apri=None) -> dict | None:
    """Peso, licenza e versione. None se non è un modello pronto per faster-whisper o se chiede un accesso."""
    if not REPO.fullmatch(repo):
        return None
    d = _json(f"{CASA}/api/models/{repo}?blobs=true", apri)
    pesi = {f.get("rfilename"): int(f.get("size") or 0) for f in d.get("siblings") or []}
    if d.get("gated") or not {"model.bin", "config.json"} <= pesi.keys() or not re.fullmatch(r"[0-9a-f]{40}", str(d.get("sha"))):
        return None
    lingue = (d.get("cardData") or {}).get("language") or []
    lingue = [lingue] if isinstance(lingue, str) else lingue
    return {"id": repo.split("/")[1], "repo": repo, "versione": d["sha"], "mb": max(1, round(sum(pesi.get(f, 0) for f in FILE_MODELLO) / 1e6)),
            "licenza": str((d.get("cardData") or {}).get("license") or "non dichiarata"), "solo_en": repo.endswith(".en") or lingue == ["en"],
            "qualita": None, "cpu_s": None, "gpu_s": None}


def cartella_di(repo: str, radice: Path) -> Path:
    if not REPO.fullmatch(repo):
        raise ValueError("nome del modello non valido")
    return radice / repo.replace("/", "--")


def scaricato(repo: str, radice: Path) -> bool:
    try:
        return (cartella_di(repo, radice) / "completo.json").is_file()
    except ValueError:
        return False


def scarica(repo: str, radice: Path, su_avanti: Callable[[int, int], None] | None = None, apri=None) -> Path:
    """Scarica i file del modello, riprendendo da dove si era fermato. `su_avanti(fatti, totale)` in byte."""
    scheda = dettagli(repo, apri)
    if scheda is None:
        raise ValueError("non è un modello pronto per faster-whisper")
    casa, versione = cartella_di(repo, radice), scheda["versione"]
    casa.mkdir(parents=True, exist_ok=True)
    pesi = {f["rfilename"]: int(f.get("size") or 0) for f in _json(f"{CASA}/api/models/{repo}?blobs=true", apri)["siblings"]
            if f.get("rfilename") in FILE_MODELLO}
    totale, prima = sum(pesi.values()), 0
    for nome, peso in pesi.items():
        fine, parte = casa / nome, casa / f"{nome}.{versione[:10]}.parte"
        if not (fine.is_file() and fine.stat().st_size == peso):
            gia = parte.stat().st_size if parte.is_file() else 0
            testate = {"User-Agent": "dettatura-libera", **({"Range": f"bytes={gia}-"} if 0 < gia < peso else {})}
            richiesta = urllib.request.Request(f"{CASA}/{repo}/resolve/{versione}/{nome}", headers=testate)
            with (apri or urllib.request.urlopen)(richiesta, timeout=60) as r:
                riprende = getattr(r, "status", 200) == 206
                fatti = gia if riprende else 0
                with parte.open("ab" if riprende else "wb") as f:
                    while pezzo := r.read(1 << 20):
                        f.write(pezzo)
                        fatti += len(pezzo)
                        if su_avanti:
                            su_avanti(prima + fatti, totale)
            if parte.stat().st_size != peso:
                if parte.stat().st_size > peso:
                    parte.unlink()  # non è il pezzo giusto; se è solo corto si tiene, e la prossima volta riprende da lì
                raise OSError(f"{nome} è arrivato incompleto: riprova")
            parte.replace(fine)
        prima += peso
    (casa / "completo.json").write_text(json.dumps({"repo": repo, "versione": versione, "licenza": scheda["licenza"]}), encoding="utf-8")
    return casa
