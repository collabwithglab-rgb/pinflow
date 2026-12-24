"""statistiche giornaliere solo numeriche (zero testi dettati, retention 90 giorni)."""
import json
import os
import secrets
from datetime import date, datetime, timedelta
from pathlib import Path

__all__ = [
    "FILE_STATISTICHE",
    "GIORNI_TENUTI",
    "MAX_LATENZE",
    "WPM_TASTIERA",
    "carica",
    "registra",
    "riepilogo",
]

CARTELLA_DATI = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PinFlow"
FILE_STATISTICHE = CARTELLA_DATI / "statistiche.json"
GIORNI_TENUTI = 90
MAX_LATENZE = 20
WPM_TASTIERA = 40
_NOMI_GIORNI = ("Lunedì", "Martedì", "Mercoledì", "Giovedì", "Venerdì", "Sabato", "Domenica")


def _oggi_data(oggi: date | str | None = None) -> date:
    if isinstance(oggi, date) and not isinstance(oggi, datetime):
        return oggi
    if isinstance(oggi, datetime):
        return oggi.date()
    if isinstance(oggi, str):
        return date.fromisoformat(oggi)
    return date.today()


def _pota_giorni(giorni: dict, rif: date) -> dict[str, dict]:
    soglia = rif - timedelta(days=GIORNI_TENUTI - 1)
    out: dict[str, dict] = {}
    if not isinstance(giorni, dict):
        return out
    for k, v in sorted(giorni.items()):
        if not isinstance(v, dict):
            continue
        try:
            d = date.fromisoformat(str(k))
        except ValueError:
            continue
        if d < soglia:
            continue
        out[d.isoformat()] = {
            "parole": max(0, int(v.get("parole") or 0)),
            "secondi": round(max(0.0, float(v.get("secondi") or 0.0)), 2),
            "risposte": max(0, int(v.get("risposte") or 0)),
        }
    return out


def carica(percorso: Path | None = None, oggi: date | str | None = None) -> dict:
    """Legge statistiche.json potando i giorni oltre i 90 giorni e scartando qualsiasi campo estraneo."""
    f = percorso or FILE_STATISTICHE
    rif = _oggi_data(oggi)
    try:
        grezzo = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        grezzo = {}
    if not isinstance(grezzo, dict):
        grezzo = {}
    latenze = [
        max(0, int(x))
        for x in (grezzo.get("latenze_ms") if isinstance(grezzo.get("latenze_ms"), list) else [])
        if isinstance(x, (int, float)) and not isinstance(x, bool)
    ][-MAX_LATENZE:]
    return {"giorni": _pota_giorni(grezzo.get("giorni") or {}, rif), "latenze_ms": latenze}


def _salva(dati: dict, percorso: Path | None = None) -> None:
    f = percorso or FILE_STATISTICHE
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f"{f.name}.{secrets.token_hex(4)}.tmp")
    try:
        tmp.write_text(json.dumps(dati, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(f)
    finally:
        tmp.unlink(missing_ok=True)


def registra(
    parole: int,
    secondi: float,
    latenza_ms: int,
    percorso: Path | None = None,
    oggi: date | str | None = None,
) -> dict:
    """Aggiorna i contatori numerici del giorno e le ultime 20 latenze (mai testi)."""
    if not isinstance(parole, int) or isinstance(parole, bool):
        raise TypeError("parole deve essere un intero")
    rif = _oggi_data(oggi)
    stato = carica(percorso, oggi=rif)
    chiave = rif.isoformat()
    g = stato["giorni"].get(chiave, {"parole": 0, "secondi": 0.0, "risposte": 0})
    g["parole"] = max(0, g["parole"] + max(0, int(parole)))
    g["secondi"] = round(max(0.0, g["secondi"] + max(0.0, float(secondi))), 2)
    g["risposte"] = g["risposte"] + 1
    stato["giorni"][chiave] = g
    if latenza_ms >= 0:
        stato["latenze_ms"] = (stato["latenze_ms"] + [int(latenza_ms)])[-MAX_LATENZE:]
    _salva(stato, percorso)
    return stato


def riepilogo(percorso: Path | None = None, oggi: date | str | None = None) -> dict:
    """Calcola metriche di oggi, ultimi 7 giorni, parole/min e minuti risparmiati a 40 WPM."""
    rif = _oggi_data(oggi)
    stato = carica(percorso, oggi=rif)
    chiave_oggi = rif.isoformat()
    g_oggi = stato["giorni"].get(chiave_oggi, {"parole": 0, "secondi": 0.0, "risposte": 0})
    parole_oggi = g_oggi["parole"]
    sec_oggi = g_oggi["secondi"]
    wpm_oggi = round(parole_oggi / (sec_oggi / 60.0)) if sec_oggi > 0 else 0
    min_tastiera = parole_oggi / float(WPM_TASTIERA)
    min_parlati = sec_oggi / 60.0
    min_risparmiati = max(0, round(min_tastiera - min_parlati)) if parole_oggi > 0 else 0

    settimana: list[dict] = []
    for delta in range(6, -1, -1):
        d = rif - timedelta(days=delta)
        voce = stato["giorni"].get(d.isoformat(), {"parole": 0, "secondi": 0.0, "risposte": 0})
        settimana.append(
            {
                "data": d.isoformat(),
                "nome": "Oggi" if delta == 0 else _NOMI_GIORNI[d.weekday()],
                "parole": voce["parole"],
                "oggi": delta == 0,
            }
        )
    lat = stato["latenze_ms"]
    media_s = round((sum(lat) / len(lat)) / 1000.0, 2) if lat else 0.0
    return {
        "parole_oggi": parole_oggi,
        "secondi_oggi": sec_oggi,
        "risposte_oggi": g_oggi["risposte"],
        "wpm_oggi": wpm_oggi,
        "min_risparmiati": min_risparmiati,
        "settimana": settimana,
        "latenze_ms": lat,
        "latenza_media_s": media_s,
    }
