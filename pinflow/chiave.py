"""chiave Groq e piccole chiamate HTTP verso il cloud, senza librerie nuove e senza mai loggare chiavi o testi.

interruttore automatico di Groq. Dopo 2 errori di rete, timeout, 429 o 5xx di fila Groq viene saltato per 60 s
(ConnectionError subito: chi chiama passa al locale come sempre), poi si riprova; un successo azzera. Gli altri 4xx (richiesta
sbagliata) non contano. Vale solo per gli indirizzi di Groq e solo col vero urlopen: un opener finto (test) non conta."""
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from pinflow import estensione, uscite
from pinflow.impostazioni import CARTELLA_DATI

__all__ = ["ERRORI_GROQ", "GROQ_CHAT", "GROQ_TRASCRIZIONE", "PAUSA_GROQ_S", "azzera_groq", "chiave_groq", "groq_disponibile", "post_json", "presente",
           "post_multipart", "salva_groq"]

GROQ_CHAT = "https://api.groq.com/openai/v1/chat/completions"
GROQ_TRASCRIZIONE = "https://api.groq.com/openai/v1/audio/transcriptions"
FILE_CHIAVE = CARTELLA_DATI / "groq.chiave"
ERRORI_GROQ, PAUSA_GROQ_S = 2, 60.0
_groq: dict = {"errori": 0, "fino": 0.0}
_groq_lock = threading.Lock()
_ora = time.monotonic


def azzera_groq() -> None:
    with _groq_lock:
        _groq.update(errori=0, fino=0.0)


def groq_disponibile() -> bool:
    """False nei 60 s dopo 2 errori di rete di fila: si salta Groq senza aspettare il suo timeout."""
    with _groq_lock:
        return _ora() >= _groq["fino"]


def _conta(errore: BaseException) -> bool:
    """Rete giù, timeout, troppo traffico (429) o Groq guasto (5xx) contano; una richiesta sbagliata (altri 4xx) no."""
    if isinstance(errore, urllib.error.HTTPError):
        return errore.code == 429 or errore.code >= 500
    return isinstance(errore, (OSError, TimeoutError))


def _manda(url: str, req, timeout: float, opener):
    """La chiamata vera, con l'interruttore se è Groq e se l'opener è quello vero."""
    if opener is not None or not url.startswith("https://api.groq.com/"):
        with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace") or "{}")
    if not groq_disponibile():
        raise ConnectionError("Groq in pausa dopo errori di rete")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            dati = r.read()
    except Exception as e:
        if _conta(e):
            with _groq_lock:
                _groq["errori"] += 1
                if _groq["errori"] >= ERRORI_GROQ:
                    _groq["fino"] = _ora() + PAUSA_GROQ_S
        raise
    azzera_groq()
    return json.loads(dati.decode("utf-8", "replace") or "{}")


def _cifra(dati: bytes, apri: bool = False) -> bytes:
    """DPAPI: solo questo utente di Windows, su questo PC, può rileggere la chiave."""
    import win32crypt
    return win32crypt.CryptUnprotectData(dati, None, None, None, 0)[1] if apri else win32crypt.CryptProtectData(dati, "PinFlow", None, None, None, 0)


def chiave_groq(file: Path | None = None) -> str:
    """GROQ_API_KEY dall'ambiente, o quella salvata dalla finestra; '' se manca (le funzioni online restano spente in silenzio).
    Con «Tutto sul PC» è come non averla: nessuna strada verso Groq può dimenticarsene."""
    if uscite.solo_pc():
        return ""
    return _chiave(file)


def presente() -> bool:
    """C'è una chiave, anche se adesso «Tutto sul PC» la tiene ferma (per la finestra)."""
    return bool(_chiave(None))


def _chiave(file: Path | None) -> str:
    if valore := os.environ.get("GROQ_API_KEY", "").strip():
        return valore
    if file is None and (tua := estensione.attiva().chiave_groq):
        return tua()
    try:
        return _cifra((file or FILE_CHIAVE).read_bytes(), apri=True).decode("utf-8").strip()
    except Exception:  # noqa: BLE001  manca, è di un altro utente o è rovinata: come non averla
        return ""


def salva_groq(valore: str, file: Path | None = None) -> bool:
    """Vuota = toglila. Mai nei log e mai restituita alla pagina."""
    f, pulita = file or FILE_CHIAVE, "".join(str(valore or "").split())
    if not pulita:
        f.unlink(missing_ok=True)
        return True
    if not pulita.startswith("gsk_") or len(pulita) > 200:
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(_cifra(pulita.encode("utf-8")))
    return True


def post_json(url: str, dati: dict, timeout: float, chiave: str = "", opener=None) -> dict:
    """POST JSON (compatibile OpenAI). Alza l'eccezione di rete: chi chiama decide il ripiego."""
    intestazioni = {"Content-Type": "application/json", "User-Agent": "pinflow-pc/1.0"}
    if chiave:
        intestazioni["Authorization"] = "Bearer " + chiave
    req = urllib.request.Request(url, data=json.dumps(dati).encode("utf-8"), headers=intestazioni, method="POST")
    return _manda(url, req, timeout, opener)


def post_multipart(url: str, campi: dict[str, str], file: tuple[str, bytes], timeout: float, chiave: str, opener=None) -> dict:
    """POST multipart/form-data con un solo file (nome campo 'file')."""
    confine = "pinflow" + secrets.token_hex(8)
    corpo = b"".join(f'--{confine}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in campi.items())
    corpo += (f'--{confine}\r\nContent-Disposition: form-data; name="file"; filename="{file[0]}"\r\n'
              "Content-Type: application/octet-stream\r\n\r\n").encode() + file[1] + f"\r\n--{confine}--\r\n".encode()
    req = urllib.request.Request(url, data=corpo, method="POST", headers={
        "Authorization": "Bearer " + chiave, "Content-Type": f"multipart/form-data; boundary={confine}",
        "User-Agent": "pinflow-pc/1.0"})
    return _manda(url, req, timeout, opener)
