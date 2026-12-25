"""«Rifai» dalla cronologia con un altro motore o un altro stile. Gli audio restano solo in RAM."""
import contextlib
import logging
import threading
from collections import OrderedDict

from pinflow import chiave, impostazioni, pulizia, sforzo, stile_app

__all__ = ["MAX_AUDIO", "MAX_BYTE", "MOTORI", "STILI", "elenco", "ricorda", "rifai"]

log = logging.getLogger("pinflow")
MAX_AUDIO = 5  # solo le ultime dettature normali
MAX_BYTE = 40 * 1024 * 1024  # tetto totale degli audio in RAM
MOTORI = ("locale", "groq")
STILI = ("chat", "mail", "appunti", "codice")
_creazione = threading.Lock()  # protegge solo la creazione dello stato sull'app


def _stato(app) -> dict:
    """Stato sull'app, creato al primo uso: audio per «quando», dettature private, lock dei rifacimenti."""
    with _creazione:
        st = getattr(app, "_rifai_stato", None)
        if st is None:
            st = {"audio": OrderedDict(), "privato": [], "lavoro": threading.Lock()}
            app._rifai_stato = st
        return st


def _blocco(app):
    return getattr(app, "_lock", None) or contextlib.nullcontext()


def ricorda(app, quando: float, wav: bytes | None, privato: bool = False) -> None:
    """Tiene l'audio di una dettatura normale riuscita: ultime 5, ~40 MB in tutto, mai su disco."""
    if not wav:
        return
    st = _stato(app)
    with _blocco(app):
        audio = st["audio"]
        audio[quando] = bytes(wav)
        if privato:
            st["privato"] = (st["privato"] + [quando])[-50:]
        while len(audio) > MAX_AUDIO or (len(audio) > 1 and sum(len(v) for v in audio.values()) > MAX_BYTE):
            audio.popitem(last=False)


def _vicini(a, b) -> bool:
    try:
        return abs(float(a) - float(b)) < 1e-3
    except (TypeError, ValueError):
        return False


def elenco(app) -> list[dict]:
    """Per il pannello: copie delle voci con «audio»: c'è ancora l'audio per rifare col motore?"""
    st = _stato(app)
    with _blocco(app):
        voci, chiavi = [dict(v) for v in app.dettature], list(st["audio"])
    for v in voci:
        v["audio"] = any(_vicini(v.get("quando"), k) for k in chiavi)
    return voci


def _audio_di(app, quando: float) -> bytes | None:
    with _blocco(app):
        for k, v in _stato(app)["audio"].items():
            if _vicini(k, quando):
                return v
    return None


def _privata(app, quando: float) -> bool:
    with _blocco(app):
        return any(_vicini(k, quando) for k in _stato(app)["privato"])


def _riconosci(app, motore: str, wav: bytes, imp: dict) -> tuple[str | None, str]:
    """(grezzo, errore): trascrizione con il motore scelto, già dopo i silenzi se l'utente li taglia."""
    from pinflow.app_lavoro import senza_silenzi, tieni_secondi

    lingua, audio = str(imp.get("lingua") or "it"), senza_silenzi(wav, imp)
    if motore == "groq":
        if not chiave.chiave_groq():
            return None, "Manca la chiave di Groq: non posso usarlo."
        testo = sforzo.trascrivi_groq(audio, lingua)
        return testo, "" if testo is not None else "Groq non ha risposto, riprova tra poco."
    testo = app._fn_trascrivi(audio, lingua, impostazioni.parole_calde(imp), tieni_secondi(imp))
    return testo, "" if testo is not None else "Whisper del PC non ha risposto, riprova."


def _correggi(app, testo: str, stile: str, imp: dict, privato: bool) -> tuple[str, tuple[str, str] | None]:
    """Stessa strada della dettatura: correzione AI (se serve) e poi la regola fissa dello stile."""
    nuvola, corr = getattr(app, "_nuvola", None), None
    if testo and nuvola and stile != "codice" and len(testo.split()) >= 3:
        testo, corr = (nuvola.correggi(testo, imp, privato) if stile == "appunti"
                       else nuvola.correggi(testo, imp, privato, stile=stile))
    return stile_app.rifinisci(testo, stile), corr


def _trova(app, indice: int, quando) -> dict | None:
    with _blocco(app):
        voci = list(app.dettature)
        if not 0 <= indice < len(voci) or not _vicini(voci[indice].get("quando"), quando):
            return None
        return voci[indice]


def rifai(app, indice: int, quando: float, motore: str | None = None, stile: str | None = None) -> dict:
    """Rifà una voce con un altro motore e/o stile. {"ok", "testo"} oppure {"ok": False, "errore"}; mai eccezioni, mai testi nei log."""
    lavoro = _stato(app)["lavoro"]
    if not lavoro.acquire(blocking=False):
        return {"ok": False, "errore": "Sto già rifacendo un'altra frase, aspetta un attimo."}
    try:
        return _rifai(app, indice, quando, motore, stile)
    except Exception:  # noqa: BLE001
        log.warning("rifai: errore imprevisto", exc_info=True)
        return {"ok": False, "errore": "Non sono riuscito a rifarla, riprova."}
    finally:
        lavoro.release()


def _rifai(app, indice, quando, motore, stile) -> dict:
    if motore not in (None, *MOTORI) or stile not in (None, *STILI) or (motore is None and stile is None):
        return {"ok": False, "errore": "Scegli un motore o uno stile."}
    try:
        indice = int(indice)
    except (TypeError, ValueError):
        return {"ok": False, "errore": "La cronologia è cambiata, riprova."}
    voce = _trova(app, indice, quando)
    if voce is None:
        return {"ok": False, "errore": "La cronologia è cambiata, riprova."}
    if voce.get("snippet") or voce.get("tipo") == "riscrivi":
        return {"ok": False, "errore": "Questa voce non si può rifare."}
    imp, privato = dict(app.impostazioni), _privata(app, voce["quando"])
    nuovo_stile = stile or voce.get("stile") or "appunti"
    if motore:
        wav = _audio_di(app, voce["quando"])
        if not wav:
            return {"ok": False, "errore": "L'audio di questa frase non c'è più: puoi cambiare solo lo stile."}
        grezzo, errore = _riconosci(app, motore, wav, imp)
        if grezzo is None:
            return {"ok": False, "errore": errore}
        partenza = pulizia.pulisci(grezzo, imp.get("dizionario") or (), bool(imp.get("pulizia", True)), str(imp.get("lingua") or "it"))
        if not partenza:
            return {"ok": False, "errore": "Non ho sentito nessuna parola."}
    else:
        partenza = voce.get("grezzo") or voce.get("testo") or ""
    testo, corr = _correggi(app, partenza, nuovo_stile, imp, privato)
    if (not motore and corr is None and voce.get("grezzo") and nuovo_stile != "codice" and imp.get("correzione", True)
            and getattr(app, "_nuvola", None) and len(partenza.split()) >= 3):
        # si ripartiva dal testo grezzo e la correzione non l'ha toccato: quasi sempre non ha risposto. La voce resta com'è,
        # altrimenti il testo già corretto verrebbe sostituito da quello grezzo
        return {"ok": False, "errore": "La correzione non ha risposto, riprova tra poco."}
    nuovo_grezzo = corr[0] if corr else (None if motore else voce.get("grezzo"))
    with _blocco(app):
        voce.update(testo=testo, grezzo=nuovo_grezzo, stile=nuovo_stile)
    copiato = bool(app._fn_copia(testo))
    log.info("rifai: motore=%s stile=%s parole=%s", motore or "-", nuovo_stile, len(testo.split()))
    return {"ok": True, "testo": testo, "stile": nuovo_stile, "copiato": copiato}
