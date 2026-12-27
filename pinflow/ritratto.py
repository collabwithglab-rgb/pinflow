"""chiede il ritratto al modello locale (mai al cloud), lo controlla e lo salva sul
PC, con una nota nel vault se c'è. Un lavoro alla volta in un thread a parte; il modello non viene mai acceso da qui.

Automatico: dopo una dettatura, se l'ultimo ritratto ha 7 giorni o più e il modello locale è già acceso (controllo al massimo ogni ora)."""
import json
import logging
import threading
import time
import urllib.request
from datetime import date, datetime
from pathlib import Path

from pinflow import chiave, frasi, locale_ai, parole, ritratto_dati, vault
from pinflow.lingua import t

__all__ = ["apri", "avvia", "forse_automatico", "modello_acceso", "stato", "ultimi", "valida"]

log = logging.getLogger("pinflow")
TIMEOUT_MODELLO_S, TIMEOUT_CONTROLLO_S = 300.0, 0.4
GIORNI_AUTO, CONTROLLO_AUTO_S, TENUTI = 7, 3600.0, 26
MIN_FRASI = 15
_lock = threading.Lock()
_stato: dict = {"in_corso": False, "fase": "", "inizio": 0.0, "errore": ""}
_ultimo_controllo: float | None = None


def stato() -> dict:
    with _lock:
        s = dict(_stato)
    s["secondi"] = round(time.monotonic() - s["inizio"]) if s["in_corso"] else 0
    return s


def _fase(f: str) -> None:
    with _lock:
        _stato["fase"] = f


def modello_acceso(opener=None) -> bool:
    try:
        with (opener or urllib.request.urlopen)(urllib.request.Request(locale_ai.url() + "/models"), timeout=TIMEOUT_CONTROLLO_S) as r:
            return 200 <= int(getattr(r, "status", 200)) < 300
    except Exception:
        return False


def _testo(v, n: int) -> str:
    return " ".join(str(v or "").split())[:n]


def valida(d) -> dict:
    """Tiene solo i campi attesi, taglia le lunghezze, porta i tratti in 0-100 e i temi a 100. ValueError se è vuoto."""
    if not isinstance(d, dict) or not _testo(d.get("titolo"), 60):
        raise ValueError("ritratto senza titolo")
    oss = [{"titolo": _testo(o.get("titolo"), 70), "fatto": _testo(o.get("fatto"), 240), "consiglio": _testo(o.get("consiglio"), 200)}
           for o in (d.get("osservazioni") or []) if isinstance(o, dict) and _testo(o.get("titolo"), 70)][:5]
    if len(oss) < 2:
        raise ValueError("troppe poche osservazioni")
    tr = d.get("tratti") if isinstance(d.get("tratti"), dict) else {}
    tratti = {}
    for k in ritratto_dati.TRATTI:
        try:
            tratti[k] = max(0, min(100, round(float(tr.get(k)))))
        except (TypeError, ValueError):
            tratti[k] = 50
    temi = [{"nome": _testo(t.get("nome"), 24), "pct": max(0.0, float(t.get("pct") or 0))}
            for t in (d.get("temi") or []) if isinstance(t, dict) and _testo(t.get("nome"), 24)][:5]
    tot = sum(t["pct"] for t in temi) or 1
    temi = [{"nome": t["nome"], "pct": round(t["pct"] * 100 / tot)} for t in temi if t["pct"] > 0]
    return {"titolo": _testo(d["titolo"], 60), "sintesi": _testo(d.get("sintesi"), 320), "osservazioni": oss, "tratti": tratti,
            "temi": temi}


def ultimi(cartella: Path, n: int = 2) -> list[dict]:
    """Gli ultimi n ritratti salvati, dal più recente."""
    out = []
    for f in sorted((cartella / "ritratti").glob("*.json"), reverse=True)[:n] if (cartella / "ritratti").is_dir() else ():
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return out


def _cartella_note() -> Path:
    return vault.cartella_note("Ritratti")


def _nota_vault(r: dict) -> str:
    righe = ["---", f"data: {r['data']}", "fonte: " + t("dettatura sul PC, scritto dal modello locale"), "---", f"# {r['titolo']}", "",
             r["sintesi"], "", "## " + t("Osservazioni")]
    righe += [f"- **{o['titolo']}**: {o['fatto']} ➜ {o['consiglio']}" for o in r["osservazioni"]]
    righe += ["", "## " + t("Tratti"), " · ".join(f"{t(k)} {v}" for k, v in r["tratti"].items()), "", "## " + t("Temi della settimana"),
              " · ".join(f"{v['nome']} {v['pct']}%" for v in r["temi"]), "",
              t(f"Dati: {r['numeri'].get('frasi', 0)} frasi, {r['numeri'].get('parole', 0)} parole, "
                f"{r['numeri'].get('giorni_attivi', 0)} giorni.")]
    return "\n".join(righe) + "\n"


def _salva(r: dict, cartella: Path) -> None:
    c = cartella / "ritratti"
    c.mkdir(parents=True, exist_ok=True)
    (c / f"{r['data']}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    for vecchio in sorted(c.glob("*.json"))[:-TENUTI]:
        vecchio.unlink(missing_ok=True)
    if d := _cartella_note():
        d.mkdir(parents=True, exist_ok=True)
        (d / (t(f"Ritratto {r['data']}") + ".md")).write_text(_nota_vault(r), encoding="utf-8", newline="\n")


def _lavora(cartella: Path, opener) -> None:
    try:
        _fase("frasi")
        tutte = frasi.carica(cartella / "frasi")
        if len(tutte) < MIN_FRASI:
            raise LookupError("poche_frasi")
        prof = parole.profilo(cartella / "parole.json", cartella / "statistiche.json")
        scelte, numeri = ritratto_dati.scegli_frasi(tutte), ritratto_dati.conti(tutte, prof)
        _fase("vault")
        note = ritratto_dati.note_vault()
        prima = (ultimi(cartella, 1) or [None])[0]
        _fase("modello")
        corpo = {"model": locale_ai.modello(), "messages": ritratto_dati.messaggi(scelte, numeri, note, prima), "temperature": 0.5,
                 "max_tokens": 1800, "stream": False, "response_format": {"type": "json_object"},
                 "chat_template_kwargs": {"enable_thinking": False}}  # senza ragionamento: ~1 minuto invece di 3-4
        risposta = chiave.post_json(locale_ai.url() + "/chat/completions", corpo, TIMEOUT_MODELLO_S, opener=opener)
        testo = str(risposta["choices"][0]["message"]["content"] or "")
        r = valida(json.loads(testo[testo.find("{"): testo.rfind("}") + 1]))
        _fase("salvo")
        r.update(data=date.today().isoformat(), ora=datetime.now().strftime("%H:%M"), numeri=numeri, frasi_lette=len(scelte))
        _salva(r, cartella)
        log.info("ritratto: fatto (%s frasi lette)", len(scelte))
        errore = ""
    except LookupError:
        errore = "poche_frasi"
    except Exception as e:  # noqa: BLE001 - mai testi nei log, solo il tipo d'errore
        log.info("ritratto: non riuscito (%s)", type(e).__name__)
        errore = "modello" if isinstance(e, (OSError, TimeoutError)) else "risposta"
    with _lock:
        _stato.update(in_corso=False, fase="", errore=errore)


def avvia(cartella: Path, opener=None, attendi: bool = False) -> dict:
    """{"ok": True} se è partito; altrimenti {"ok": False, "errore": "in_corso" | "modello_spento"}."""
    with _lock:
        if _stato["in_corso"]:
            return {"ok": False, "errore": "in_corso"}
        if not modello_acceso(opener):
            return {"ok": False, "errore": "modello_spento"}
        _stato.update(in_corso=True, fase="frasi", inizio=time.monotonic(), errore="")
    t = threading.Thread(target=_lavora, args=(cartella, opener), name="ritratto", daemon=True)
    t.start()
    if attendi:
        t.join()
    return {"ok": True}


def forse_automatico(cartella: Path, opener=None) -> bool:
    """Dopo una dettatura: costa un confronto in RAM; al massimo una volta l'ora guarda le date e se il modello è acceso."""
    global _ultimo_controllo
    adesso = time.monotonic()
    if (_ultimo_controllo is not None and adesso - _ultimo_controllo < CONTROLLO_AUTO_S) or stato()["in_corso"]:
        return False
    _ultimo_controllo = adesso
    ultimo = sorted((cartella / "ritratti").glob("*.json"))[-1:] if (cartella / "ritratti").is_dir() else []
    if ultimo and (date.today() - date.fromisoformat(ultimo[0].stem)).days < GIORNI_AUTO:
        return False
    if len(frasi.carica(cartella / "frasi")) < MIN_FRASI:
        return False
    return bool(avvia(cartella, opener).get("ok"))


def apri(cartella: Path, fn_apri=None) -> bool:
    """Apre la nota dell'ultimo ritratto (solo quella: il percorso non arriva dalla pagina)."""
    r = (ultimi(cartella, 1) or [None])[0]
    nota = _cartella_note() / (t(f"Ritratto {r['data']}") + ".md") if r else None
    if nota is None or not nota.is_file():
        return False
    if fn_apri is None:
        from pinflow.chiamata_nota import apri as fn_apri
    return bool(fn_apri(nota))
