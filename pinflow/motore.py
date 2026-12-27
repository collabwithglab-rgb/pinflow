"""Il motore visto dall'app: quale modello usare lo dicono le impostazioni, a caricarlo pensa `whisper_locale`.

Un solo Whisper per programma. Si carica alla prima dettatura (o appena premi il tasto) e lascia la scheda video dopo `tieni_s` di riposo.
Mai testi nei log. None = non riuscita (l'audio si conserva per «Riprova»), "" = nessuna parola."""
import logging
import threading
from pathlib import Path

from pinflow import cerca, estensione, impostazioni, modelli
from pinflow.whisper_locale import Motore

__all__ = ["MODELLI", "WHISPER", "esterno", "memoria_gb", "modello_pronto", "pezzo", "prepara", "scalda", "stato", "trascrivi"]

log = logging.getLogger("pinflow")
MODELLI = impostazioni.CARTELLA_DATI / "modelli"
WHISPER = Motore()
_riposo: dict = {"tieni_s": 3600, "giro": None}
_ha_scheda: list[bool] = []
CONTROLLO_S = 30.0


def _scelto() -> tuple[Path, str] | None:
    """(cartella del modello, dispositivo) o None se non ne è ancora stato scelto e scaricato uno."""
    imp = impostazioni.carica()
    repo = imp["modello"]
    return (cerca.cartella_di(repo, MODELLI), imp["dispositivo"]) if repo and cerca.scaricato(repo, MODELLI) else None


def esterno() -> object | None:
    """Il motore di un'aggiunta personale, se c'è: allora il modello di PinFlow non serve (estensione.py)."""
    return estensione.attiva().motore


def modello_pronto() -> bool:
    return esterno() is not None or _scelto() is not None


def memoria_gb() -> float:
    """Stima della memoria video del modello in uso, per l'anello della Panoramica."""
    if m := esterno():
        return float(getattr(m, "memoria_gb", lambda: 2.2)())
    repo = impostazioni.carica()["modello"]
    mb = next((m["mb"] for m in modelli.CATALOGO if m["repo"] == repo), 1600)
    return (mb * 0.65 + 700 if "int8" in WHISPER.dove else mb * 1.1 + 900) / 1024


def _sorveglia() -> None:
    while True:
        threading.Event().wait(CONTROLLO_S)
        if WHISPER.riposa(_riposo["tieni_s"] / 60):
            log.info("whisper: a riposo, scheda video libera")


def _tieni(tieni_s: int) -> None:
    _riposo["tieni_s"] = int(tieni_s or 3600)
    if _riposo["giro"] is None:
        _riposo["giro"] = threading.Thread(target=_sorveglia, name="pinflow-riposo", daemon=True)
        _riposo["giro"].start()


def _sul_processore() -> str:
    """«piena» se la scheda NVIDIA c'è ma Whisper è finito sul processore senza che l'utente l'abbia chiesto."""
    if not WHISPER.dove.startswith("cpu") or impostazioni.carica()["dispositivo"] == "cpu":
        return ""
    if not _ha_scheda:
        from pinflow import hardware
        _ha_scheda.append(bool(hardware.guarda()["scheda"]))
    return "piena" if _ha_scheda[0] else ""


def stato(inizio: bool = False) -> dict:
    if m := esterno():
        return m.stato(inizio=inizio)
    manca = not modello_pronto()
    return {"caldo": WHISPER.caldo, "dove": WHISPER.dove, "cpu": _sul_processore() if WHISPER.caldo else "", "fonte": "locale", "manca": manca}


def scalda(tieni_s: int = 600) -> dict:
    if m := esterno():
        return m.scalda(tieni_s)
    scelto = _scelto()
    if scelto is None:
        return {"caldo": False, "dove": "", "fonte": "manca"}
    try:
        dove = WHISPER.scalda(*scelto)
    except Exception as e:  # noqa: BLE001  la dettatura dirà «Non riuscita»
        log.warning("whisper non parte: %s", type(e).__name__)
        return {"caldo": False, "dove": "", "fonte": "errore"}
    _tieni(tieni_s)
    return {"caldo": True, "dove": dove, "fonte": "locale"}


def prepara(tieni_s: int = 600) -> str:
    """All'avvio: «fatto» o «errore». Senza modello non c'è niente da aspettare."""
    if m := esterno():
        return m.prepara(tieni_s)
    return "fatto" if scalda(tieni_s)["caldo"] else "errore"


def trascrivi(wav: bytes, lingua: str = "it", parole: list[str] | None = None, tieni_s: int = 600) -> str | None:
    if not wav:
        return ""
    if m := esterno():
        return m.trascrivi(wav, lingua, parole or (), tieni_s)
    scelto = _scelto()
    if scelto is None:
        log.info("whisper: nessun modello scelto")
        return None
    try:
        testo = WHISPER.trascrivi(wav, scelto[0], lingua, parole or (), dispositivo=scelto[1])
    except Exception as e:  # noqa: BLE001
        log.warning("whisper: trascrizione non riuscita (%s)", type(e).__name__)
        return None
    _tieni(tieni_s)
    return testo


def pezzo(wav: Path, da_s: float, lingua: str = "it", parole: list[str] | None = None) -> dict | None:
    if m := esterno():
        return m.pezzo(Path(wav), da_s, lingua, parole or ())
    scelto = _scelto()
    if scelto is None:
        return None
    try:
        esito = WHISPER.pezzo(Path(wav), da_s, scelto[0], lingua, parole or (), scelto[1])
    except Exception as e:  # noqa: BLE001
        log.warning("whisper: pezzo non riuscito (%s)", type(e).__name__)
        return None
    _tieni(_riposo["tieni_s"])
    return esito
