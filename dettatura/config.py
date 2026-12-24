"""Le impostazioni, in un solo file JSON nella cartella dati dell'utente. Un valore sbagliato torna al predefinito."""
import copy
import json
import os
import secrets
from pathlib import Path

__all__ = ["CARTELLA", "FILE", "MODELLI", "PREDEFINITE", "carica", "normalizza", "salva"]

CARTELLA = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "DettaturaLibera"
FILE = CARTELLA / "impostazioni.json"
MODELLI = CARTELLA / "modelli"
MODI = ("tenuto", "tocco", "entrambi")
LINGUE = ("it", "en", "es", "fr", "de", "pt")

PREDEFINITE: dict = {
    "tasto": [0xA2, 0xA4],   # Ctrl sinistro + Alt sinistro
    "modo": "entrambi",       # tieni premuto, oppure un tocco per partire e uno per fermare
    "microfono": -1,          # -1 = quello scelto in Windows
    "lingua": "it",
    "modello": "",            # vuoto = non ancora scelto: si apre il pannello col consiglio
    "dispositivo": "auto",    # auto, cuda, cpu
    "pulizia": True,          # toglie «ehm» e parole ripetute
    "taglia_silenzi": False,
    "dizionario": [],         # [{"dico": "...", "scrivi": "..."}]
    "snippet": [],            # [{"dico": "...", "testo": "..."}]
    "spegni_dopo_min": 10,    # libera la scheda video dopo tanti minuti fermi; 0 = mai
}


def _voci(valore, a: str, b: str, massimo: int, lungo: int) -> list[dict]:
    fuori, visti = [], set()
    for v in valore if isinstance(valore, list) else []:
        dico = " ".join(str(v.get(a) or "").split())[:60] if isinstance(v, dict) else ""
        if dico and dico.lower() not in visti:
            visti.add(dico.lower())
            fuori.append({a: dico, b: str(v.get(b) or "").strip()[:lungo]})
    return fuori[:massimo]


def normalizza(dati) -> dict:
    imp = copy.deepcopy(PREDEFINITE)
    if not isinstance(dati, dict):
        return imp
    tasti = dati.get("tasto")
    if isinstance(tasti, list) and 0 < len(tasti) <= 4 and all(type(t) is int and 1 <= t <= 0xFE for t in tasti):
        imp["tasto"] = tasti
    for chiave, validi in (("modo", MODI), ("lingua", LINGUE), ("dispositivo", ("auto", "cuda", "cpu"))):
        if dati.get(chiave) in validi:
            imp[chiave] = dati[chiave]
    for chiave in ("pulizia", "taglia_silenzi"):
        if isinstance(dati.get(chiave), bool):
            imp[chiave] = dati[chiave]
    if type(dati.get("microfono")) is int and dati["microfono"] >= -1:
        imp["microfono"] = dati["microfono"]
    if type(dati.get("spegni_dopo_min")) is int and 0 <= dati["spegni_dopo_min"] <= 1440:
        imp["spegni_dopo_min"] = dati["spegni_dopo_min"]
    if isinstance(dati.get("modello"), str):
        imp["modello"] = dati["modello"][:120]
    imp["dizionario"] = _voci(dati.get("dizionario"), "dico", "scrivi", 200, 200)
    imp["snippet"] = [v for v in _voci(dati.get("snippet"), "dico", "testo", 50, 4000) if v["testo"]]
    return imp


def carica(file: Path | None = None) -> dict:
    try:
        return normalizza(json.loads((file or FILE).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return normalizza(None)


def salva(dati: dict, file: Path | None = None) -> dict:
    casa, imp = file or FILE, normalizza(dati)
    casa.parent.mkdir(parents=True, exist_ok=True)
    provvisorio = casa.with_name(f"{casa.name}.{secrets.token_hex(3)}.tmp")
    provvisorio.write_text(json.dumps(imp, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(provvisorio, casa)
    return imp
