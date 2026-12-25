"""dai due audio alla nota (nel vault se c'è, altrimenti in Documenti): trascrive a pezzi, unisce Tu e Altri, salva, poi cancella l'audio.

La cartella sta in Privato/_assistente: fuori da GitHub, e le ricerche di 📚 e 💻 mettono queste note dopo quelle dell'utente.
Se qualcosa va storto l'audio resta, e al prossimo avvio si riprova. Passati 7 giorni si cancella comunque.
"""
import logging
import os
import re
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from pinflow import motore, vault
from pinflow.chiamata_audio import CARTELLA as CARTELLA_AUDIO
from pinflow.lingua import corrente, t

__all__ = ["GIORNI_AUDIO", "NESSUN_ALTRO", "apri", "riprendi_rimasti", "salva_nota", "senza_eco", "testo_nota", "traccia",
           "trascrivi_e_salva", "unisci"]

log = logging.getLogger("pinflow")
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
GIORNI_AUDIO, UNISCI_ENTRO_S = 7, 3.0
ECO_PAROLE_MIN, ECO_QUOTA, ECO_ENTRO_S, NESSUN_ALTRO_DA_S = 4, 0.6, 1.5, 30.0
NESSUN_ALTRO = "> ⚠️ Qui non si sente nessun altro: o non ha parlato, o il suo audio non è arrivato.\n\n"


def traccia(wav: Path, fn_pezzo: Callable[..., dict | None], lingua: str, parole: list[str]) -> list[dict]:
    """Tutti i segmenti di una traccia. RuntimeError se un pezzo non riesce."""
    out: list[dict] = []
    da_s = 0.0
    while True:
        esito = fn_pezzo(wav, da_s, lingua, parole)
        if esito is None:
            raise RuntimeError("pezzo non trascritto")
        out.extend(esito.get("segmenti") or ())
        if esito.get("finito") or float(esito.get("fine_s") or 0.0) <= da_s:
            return out
        da_s = float(esito["fine_s"])


def _parole(testo: str) -> set[str]:
    return set(re.findall(r"\w+", testo.lower()))


def senza_eco(tu: list[dict], altri: list[dict]) -> list[dict]:
    """Con le casse il microfono risente gli altri: una frase di Tu uguale a una di Altri nello stesso momento è la loro.

    Le frasi corte («sì», «ok, va bene») restano: quelle le ripetono le persone vere.
    """
    out = []
    for s in tu:
        mie = _parole(s["t"])
        vicine = _parole(" ".join(a["t"] for a in altri if a["i"] - ECO_ENTRO_S <= s["f"] and s["i"] <= a["f"] + ECO_ENTRO_S))
        if len(mie) < ECO_PAROLE_MIN or len(mie & vicine) / len(mie) < ECO_QUOTA:
            out.append(s)
    return out


def unisci(tu: list[dict], altri: list[dict]) -> list[dict]:
    """In ordine di tempo; le frasi vicine della stessa voce diventano una riga sola."""
    voci = [{**s, "chi": "Tu"} for s in senza_eco(tu, altri)] + [{**s, "chi": "Altri"} for s in altri]
    righe: list[dict] = []
    for s in sorted(voci, key=lambda v: v["i"]):
        if righe and righe[-1]["chi"] == s["chi"] and s["i"] - righe[-1]["f"] <= UNISCI_ENTRO_S:
            righe[-1]["t"] += " " + s["t"]
            righe[-1]["f"] = s["f"]
        else:
            righe.append(dict(s))
    return righe


def _orologio(secondi: float) -> str:
    s = int(secondi)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def testo_nota(app: str, quando: float, secondi: float, righe: list[dict]) -> str:
    ora = time.localtime(quando)
    testa = (f"---\ntipo: trascritto chiamata\napp: {app}\ndata: {time.strftime('%Y-%m-%d', ora)}\n"
             f"ora: \"{time.strftime('%H:%M', ora)}\"\ndurata: \"{_orologio(secondi)}\"\n---\n\n"
             "# " + t(f"Chiamata {app} del {time.strftime('%d/%m/%Y, %H:%M' if corrente() == 'it' else '%Y-%m-%d, %H:%M', ora)}") + "\n\n")
    if secondi >= NESSUN_ALTRO_DA_S and righe and not any(r["chi"] == "Altri" for r in righe):
        testa += "> " + t(NESSUN_ALTRO[2:].strip()) + "\n\n"
    return testa + "\n\n".join(f"**[{_orologio(r['i'])}] {t(r['chi'])}:** {r['t']}" for r in righe) + "\n"


def salva_nota(testo: str, app: str, quando: float, cartella: Path | None = None) -> Path:
    cartella = cartella or vault.cartella_note("Chiamate")
    cartella.mkdir(parents=True, exist_ok=True)
    base = time.strftime("%Y-%m-%d %H.%M ", time.localtime(quando)) + re.sub(r"[^\w -]", "", app)
    nota, n = cartella / f"{base}.md", 2
    while nota.exists():
        nota, n = cartella / f"{base} ({n}).md", n + 1
    temporaneo = nota.with_name(nota.name + ".tmp")
    temporaneo.write_text(testo, encoding="utf-8")
    temporaneo.replace(nota)
    return nota


def _a_wav(flac: Path, run=subprocess.run) -> Path:
    wav = flac.with_suffix(".wav")
    run(["ffmpeg", "-y", "-v", "error", "-i", str(flac), "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)],
        check=True, timeout=600, creationflags=NOWIN)
    return wav


def trascrivi_e_salva(esito: dict, app: str, quando: float, lingua: str = "it", parole: list[str] | None = None,
                      fn_pezzo: Callable[..., dict | None] = motore.pezzo, cartella: Path | None = None,
                      run=subprocess.run) -> Path | str | None:
    """La nota; '' se non c'erano parole; None se è fallita: in quel caso l'audio resta per riprovare."""
    parole = parole or []
    wav: list[Path] = []
    try:
        segmenti = []
        pronti = esito.get("segmenti") or {}
        for chiave in ("tu", "altri"):
            if pronti.get(chiave) is not None:  # già trascritta mentre durava la chiamata
                segmenti.append(pronti[chiave])
                continue
            flac = esito[chiave]
            if not flac.exists() or flac.stat().st_size == 0:  # una traccia può mancare: l'altra vale lo stesso
                segmenti.append([])
                continue
            wav.append(_a_wav(flac, run))
            segmenti.append(traccia(wav[-1], fn_pezzo, lingua, parole))
        righe = unisci(segmenti[0], segmenti[1])
        nota = salva_nota(testo_nota(app, quando, float(esito.get("secondi") or 0.0), righe), app, quando, cartella) if righe else ""
    except Exception:
        log.warning("chiamata: trascritto non riuscito, audio conservato per riprovare", exc_info=True)
        return None
    finally:
        for f in wav:
            f.unlink(missing_ok=True)
    for chiave in ("tu", "altri", "pc"):
        if esito.get(chiave):
            esito[chiave].unlink(missing_ok=True)
    log.info("chiamata: %s, %s righe", "trascritto salvato" if nota else "nessuna parola", len(righe))
    return nota


def riprendi_rimasti(cartella_audio: Path = CARTELLA_AUDIO, fn=trascrivi_e_salva, ora: Callable[[], float] = time.time) -> int:
    """All'avvio: riprova i trascritti rimasti a metà e cancella quelli troppo vecchi. Restituisce quanti ne ha chiusi."""
    fatti = 0
    if not cartella_audio.is_dir():
        return 0
    for f in cartella_audio.glob("*.wav"):
        f.unlink(missing_ok=True)  # solo di passaggio: si rifanno dai FLAC
    for tu in sorted(cartella_audio.glob("*_tu.flac")):
        altri = tu.with_name(tu.name[: -len("_tu.flac")] + "_altri.flac")
        dell_app = tu.with_name(tu.name[: -len("_tu.flac")] + "_app.flac")
        ha_app = dell_app.exists() and dell_app.stat().st_size > 0
        ultima = tu.stat().st_mtime
        if ora() - ultima > GIORNI_AUDIO * 86_400:
            tu.unlink(missing_ok=True)
            altri.unlink(missing_ok=True)
            dell_app.unlink(missing_ok=True)
            continue
        parti = tu.stem.split("_")
        app = parti[3] if len(parti) >= 5 else "Chiamata"
        try:  # l'ora vera è nel nome: quella del file dice solo quando si è fermato
            quando = time.mktime(time.strptime(parti[0] + parti[1], "%Y%m%d%H%M%S"))
        except (IndexError, ValueError, OverflowError):
            quando = ultima
        tracce = {"tu": tu, "altri": dell_app if ha_app else altri, "pc": altri if ha_app else None}
        if fn({**tracce, "secondi": max(0.0, ultima - quando)}, app, quando) is not None:
            fatti += 1
    return fatti


def apri(nota: Path, avvia=None) -> bool:
    """In Obsidian se la nota sta nel vault; se non risponde, o se sta altrove, col programma predefinito."""
    from urllib.parse import quote

    apri_con = avvia or os.startfile
    for bersaglio in (["obsidian://open?path=" + quote(str(nota))] if vault.contiene(nota) else []) + [str(nota)]:
        try:
            apri_con(bersaglio)
            return True
        except OSError:
            continue
    log.warning("chiamata: nota non aperta")
    return False
