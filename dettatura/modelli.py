"""Il consigliere: quale modello Whisper conviene su QUESTO PC, e perché, in parole semplici.

I pesi in MB sono quelli veri dei file (Hugging Face, dicembre 2026). La memoria si stima dal peso, con formule tarate sui numeri
pubblicati da faster-whisper: large-v2 4,5 GB a metà precisione e 2,9 GB a int8 sulla scheda, small a int8 1,5 GB di RAM.
L'attesa è il tempo per una finestra di 30 secondi, perché Whisper lavora sempre a finestre intere: una frase di 5 secondi costa
quanto una di 30. `cpu_s` è su 8 fili di un i7-12700K, `gpu_s` su una scheda della classe RTX 3070 Ti: STIME, che la prova sul PC
(`motore.prova`) sostituisce."""

__all__ = ["CATALOGO", "COMODA_S", "consiglia", "valuta"]

COMODA_S = 1.5   # oltre, l'attesa dopo aver parlato si sente
PAZIENTE_S = 8.0  # oltre, si perde il filo
PESO_ATTESA = 0.8  # punti di qualità tolti da ogni secondo oltre il primo

# qualita: da 1 a 10 sulla dettatura in lingue diverse dall'inglese
CATALOGO = (
    {"id": "tiny", "repo": "Systran/faster-whisper-tiny", "mb": 78, "qualita": 1, "cpu_s": 0.6, "gpu_s": 0.1, "solo_en": False},
    {"id": "base", "repo": "Systran/faster-whisper-base", "mb": 148, "qualita": 2.5, "cpu_s": 1.1, "gpu_s": 0.15, "solo_en": False},
    {"id": "small", "repo": "Systran/faster-whisper-small", "mb": 486, "qualita": 5, "cpu_s": 3.9, "gpu_s": 0.35, "solo_en": False},
    {"id": "medium", "repo": "Systran/faster-whisper-medium", "mb": 1531, "qualita": 7, "cpu_s": 11.0, "gpu_s": 0.9, "solo_en": False},
    {"id": "large-v3-turbo", "repo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo", "mb": 1622, "qualita": 9, "cpu_s": 9.0, "gpu_s": 0.5, "solo_en": False},
    {"id": "large-v3", "repo": "Systran/faster-whisper-large-v3", "mb": 3091, "qualita": 10, "cpu_s": 24.0, "gpu_s": 2.4, "solo_en": False},
    {"id": "small.en", "repo": "Systran/faster-whisper-small.en", "mb": 486, "qualita": 6, "cpu_s": 3.9, "gpu_s": 0.35, "solo_en": True},
    {"id": "distil-large-v3.5", "repo": "distil-whisper/distil-large-v3.5-ct2", "mb": 1516, "qualita": 9, "cpu_s": 8.0, "gpu_s": 0.4, "solo_en": True},
)


def _attesa(modello: dict, dove: str, pc: dict, misure: dict) -> tuple[float | None, bool]:
    """(secondi, misurata). Una prova fatta su questo PC vince sulla stima."""
    vera = misure.get(f"{modello['repo']}|{dove}")
    if isinstance(vera, (int, float)) and vera > 0:
        return round(float(vera), 2), True
    base = modello.get("gpu_s" if dove == "cuda" else "cpu_s")
    if base is None:
        return None, False
    return round(base if dove == "cuda" else base * 8 / max(1, min(pc["fili"], 8)), 2), False


def valuta(modello: dict, pc: dict, misure: dict | None = None) -> dict:
    """Dove gira quel modello su questo PC, quanto si aspetta, e il giudizio: `ottimo`, `ok`, `lento`, `no`."""
    mb, scheda = modello["mb"], pc.get("scheda")
    dove, tipo, serve = "cpu", "int8", round(mb * 0.5 + 1200)
    if scheda:
        for prova, mem in (("float16", mb * 1.1 + 900), ("int8_float16", mb * 0.65 + 700)):
            if mem <= scheda["mb"] * 0.85:  # il resto lo usa già Windows
                dove, tipo, serve = "cuda", prova, round(mem)
                break
    attesa, misurata = _attesa(modello, dove, pc, misure or {})
    esito = {**modello, "dove": dove, "tipo": tipo, "serve_mb": serve, "attesa_s": attesa, "misurata": misurata, "avvisi": []}
    if pc.get("disco_mb") is not None and pc["disco_mb"] < mb * 1.1 + 500:
        return {**esito, "giudizio": "no", "perche": "disco"}
    if dove == "cpu" and pc.get("ram_mb") and serve > pc["ram_mb"] * 0.6:
        return {**esito, "giudizio": "no", "perche": "memoria"}
    if dove == "cuda" and serve > scheda["libera_mb"]:
        esito["avvisi"].append("scheda_occupata")  # ci sta, ma adesso un altro programma la usa
    if attesa is None:
        return {**esito, "giudizio": "ok", "perche": "da_provare"}
    if attesa <= COMODA_S:
        return {**esito, "giudizio": "ottimo", "perche": "scheda" if dove == "cuda" else "processore"}
    return {**esito, "giudizio": "ok" if attesa <= PAZIENTE_S else "lento", "perche": "attesa"}


def consiglia(pc: dict, lingua: str = "it", misure: dict | None = None) -> dict:
    """{"scelto": id, "modelli": [...]}. Una parola sbagliata costa più di un secondo d'attesa, ma non all'infinito: ogni secondo oltre
    il primo toglie PESO_ATTESA punti di qualità. Oltre PAZIENTE_S si sceglie solo se non c'è altro, e allora vince il più veloce.
    I modelli solo inglesi si vedono solo a chi detta in inglese."""
    visti = [valuta(m, pc, misure) for m in CATALOGO if lingua == "en" or not m["solo_en"]]
    comodi = [m for m in visti if m["giudizio"] in ("ottimo", "ok")]
    lenti = [m for m in visti if m["giudizio"] == "lento"]
    if comodi:
        scelto = max(comodi, key=lambda m: (m["qualita"] - PESO_ATTESA * max(0.0, m["attesa_s"] - 1), -m["attesa_s"]))
    else:
        scelto = min(lenti, key=lambda m: m["attesa_s"]) if lenti else None
    return {"scelto": scelto["id"] if scelto else None, "modelli": visti}
