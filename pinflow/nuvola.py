"""punto unico verso il cloud/LLM per AppDettatura: audio su Groq sotto sforzo, correzione del testo."""
import logging
import threading
import time
from collections import deque

from pinflow import chiave, correzione, sforzo, uscite

__all__ = ["Nuvola", "groq_ultimo_minuto"]

log = logging.getLogger("pinflow")
_groq: deque = deque(maxlen=64)  # quando sono partite le ultime richieste audio a Groq (pezzi, fumetto, dettature)
_groq_lock = threading.Lock()


def groq_ultimo_minuto(adesso: float | None = None) -> int:
    """Richieste audio a Groq negli ultimi 60 s: il fumetto ci regola il passo (limite Groq ~20 al minuto)."""
    t = time.monotonic() if adesso is None else adesso
    with _groq_lock:
        return sum(1 for q in _groq if t - q < 60.0)


class Nuvola:
    """Ogni metodo non alza mai eccezioni; `privato=True` (domanda al motore locale) vieta ogni uscita verso Groq."""

    def audio(self, wav: bytes, lingua: str, imp: dict, privato: bool, lento: bool = False) -> str | None:
        """Testo da Groq se interruttore acceso + chiave + (PC sotto sforzo o locale lento: CPU/freddo); altrimenti None."""
        if privato or not imp.get("groq", False) or not chiave.chiave_groq() or not (lento or sforzo.sotto_sforzo()):
            return None
        t0 = time.monotonic()
        with _groq_lock:
            _groq.append(t0)
        testo = sforzo.trascrivi_groq(wav, lingua)
        if testo is not None:
            log.info("dettatura: audio su Groq (%sms)", int((time.monotonic() - t0) * 1000))
        return testo

    def nota_locale(self, ms: int, secondi_audio: float) -> None:
        sforzo.nota_locale(ms / 1000.0, secondi_audio)

    def correggi(self, testo: str, imp: dict, privato: bool, stile: str = "appunti") -> tuple[str, tuple[str, str] | None]:
        """(testo, (prima, dopo) | None). Spento da imp['correzione']=False."""
        if stile == "codice" or not imp.get("correzione", False):  # nei terminali e negli editor il testo resta letterale
            return testo, None
        privato = not uscite.testo(imp, privato)
        if stile == "appunti":
            return correzione.correggi(testo, imp.get("dizionario") or (), privato, lingua=str(imp.get("lingua") or "it"))
        return correzione.correggi(testo, imp.get("dizionario") or (), privato, stile=stile, lingua=str(imp.get("lingua") or "it"))
