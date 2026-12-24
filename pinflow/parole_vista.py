"""dati della scheda «Parole» del pannello. Si calcola solo quando la scheda si apre (mai nel giro
dei 5 secondi della Panoramica): conteggi, 90 giorni, ultimi due ritratti, stato del modello locale."""
from datetime import date, timedelta
from pathlib import Path

from pinflow import frasi, parole, ritratto, statistiche

__all__ = ["base", "vista"]


def base(app) -> Path:
    """La cartella dei dati dell'app (quella di statistiche.json); nei test una cartella temporanea."""
    f = getattr(app, "file_statistiche", None)
    return Path(f).parent if f else parole.CARTELLA_DATI


def _novanta(cartella: Path, oggi: date) -> list[dict]:
    giorni = statistiche.carica(cartella / "statistiche.json", oggi=oggi)["giorni"]
    out = []
    for delta in range(statistiche.GIORNI_TENUTI - 1, -1, -1):
        d = (oggi - timedelta(days=delta)).isoformat()
        out.append({"data": d, "parole": int((giorni.get(d) or {}).get("parole") or 0)})
    return out


def vista(cartella: Path, oggi: date | None = None, opener=None) -> dict:
    rif = oggi or date.today()
    prof = parole.profilo(cartella / "parole.json", cartella / "statistiche.json")
    for k in ("wpm_oggi", "parole_oggi", "min_risparmiati"):  # già nella card «Oggi»: niente doppioni
        prof.pop(k, None)
    prof["top_parole"] = [p for p in prof["top_parole"] if p["parola"] not in parole.RIEMPITIVI and len(p["parola"]) > 1]  # riempitivi: ciambella; «c» di «c'è»: niente
    ritratti = ritratto.ultimi(cartella, 2)
    return {
        **prof,
        "riempitivi_tot": sum(r["n"] for r in prof["riempitivi"]),
        "novanta": _novanta(cartella, rif),
        "ritratto": ritratti[0] if ritratti else None,
        "precedente": ritratti[1] if len(ritratti) > 1 else None,
        "frasi_settimana": len(frasi.carica(cartella / "frasi", rif)),
        "min_frasi": ritratto.MIN_FRASI,
        "modello": ritratto.modello_acceso(opener),
        "lavoro": ritratto.stato(),
    }
