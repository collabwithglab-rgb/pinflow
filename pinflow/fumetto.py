"""fumetto: le parole già trascritte mentre parli, solo in modo agente (dopo la P).

Un thread vive solo tra la P e la fine della registrazione. Si appoggia ai pezzi (pezzi.py): le parole dei pezzi già
trascritti le ha gratis e ritrascrive solo l'audio dopo (pezzi ancora in volo + coda, ≤ FINESTRA_S), così non aspetta mai
un pezzo appena tagliato. 17/11 (misure in `prove/registro/2026-11-16-dettatura-agente.md`): non più un timer fisso ma
un giro ogni 50 ms che parte appena c'è voce nuova e una pausa (fine frase, parole intere), al più tardi dopo PASSO_S;
mai il silenzio. Sotto sforzo l'audio va a Groq: passo minimo, gettoni e tetto al minuto contando anche i pezzi.
Mai testi nei log, zero costo a riposo.
"""
import logging
import threading
import time
from collections.abc import Callable

from pinflow import microfono, nuvola

__all__ = ["FINESTRA_S", "LIMITE_GROQ_MIN", "MAX_PAROLE", "PASSO_S", "PASSO_SFORZO_S", "PAUSA_S", "Fumetto", "ultime_parole"]

log = logging.getLogger("pinflow")
GIRO_S = 0.05                  # quanto spesso guarda il microfono (un blocco da 50 ms): costa solo una lettura sotto lock
PAUSA_S = 0.15                 # quiete dopo la voce: la frase (o la parola) è finita, si trascrive subito
PASSO_S, RIPOSO_S = 0.6, 0.1   # locale: parlando senza pause al più ogni 0,6 s; 0,1 s di respiro alla GPU tra due richieste
PASSO_SFORZO_S, MIN_SFORZO_S = 4.0, 1.2  # Groq: senza pause al più ogni 4 s, mai più spesso di 1,2 s
GETTONI, RICARICA_S = 3.0, 4.0  # Groq: in media una richiesta ogni 4 s, fino a 3 di fila alle pause
LENTA_S = 1.0                  # Whisper lento (CPU, ~7 s): riposo = durata - 1 s, così i pezzi (testo finale) non restano in fila
LIMITE_GROQ_MIN = 14           # Groq Whisper ~20 al minuto: sopra 14 (pezzi e dettature compresi) il fumetto aspetta
FINESTRA_S, MIN_S, MAX_PAROLE = 30.0, 0.8, 40  # 40 parole riempiono le 4 righe del fumetto (barra_fumetto)
BYTE_SEC = 32000  # 16 kHz mono 16 bit, come microfono


def ultime_parole(testo: str, n: int = MAX_PAROLE) -> str:
    parole = (testo or "").split()
    return ("… " if len(parole) > n else "") + " ".join(parole[-n:])


class Fumetto:
    """`trascrivi(wav) -> str | None` sceglie da sé locale o Groq; `sforzo() -> bool` (= va a Groq) cambia solo il ritmo."""

    def __init__(self, trascrivi: Callable[[bytes], str | None], su_testo: Callable[[str], None],
                 sforzo: Callable[[], bool] = lambda: False, dormi: Callable[[float], None] = time.sleep,
                 ora: Callable[[], float] = time.monotonic, groq_minuto: Callable[[], int] = nuvola.groq_ultimo_minuto) -> None:
        self._trascrivi, self._su_testo, self._sforzo, self._dormi = trascrivi, su_testo, sforzo, dormi
        self._ora, self._groq_minuto = ora, groq_minuto
        self._sessione: dict | None = None
        self._thread: threading.Thread | None = None
        self._gettoni, self._t_gettoni = GETTONI, ora()  # tra una dettatura e l'altra si ricaricano

    def avvia(self, sessione: dict) -> None:
        """Dalla P in poi. Senza `pezzi` nella sessione (interruttore spento) il fumetto non parte."""
        if self._sessione is sessione or sessione.get("pezzi") is None:
            return
        self._sessione = sessione
        self._thread = threading.Thread(target=self._gira, args=(sessione,), name="voce_fumetto", daemon=True)
        self._thread.start()

    def ferma(self) -> None:
        self._sessione = None

    def _viva(self, sessione: dict) -> bool:
        return self._sessione is sessione and sessione.get("stato") in ("ascolto", "bloccato")

    def _pronto(self, da_inizio: float, da_fine: float, quiete: float, sforzo: bool, adesso: float, durata: float = 0.0) -> bool:
        """È il momento di ritrascrivere? (c'è già voce nuova). Pausa = subito, sennò al più tardi dopo il passo."""
        if da_fine < durata - LENTA_S:
            return False
        if not sforzo:
            return da_fine >= RIPOSO_S and (quiete >= PAUSA_S or da_inizio >= PASSO_S)
        if da_inizio < MIN_SFORZO_S or not (quiete >= PAUSA_S or da_inizio >= PASSO_SFORZO_S):
            return False
        self._gettoni = min(GETTONI, self._gettoni + (adesso - self._t_gettoni) / RICARICA_S)
        self._t_gettoni = adesso
        return self._gettoni >= 1.0 and self._groq_minuto() < LIMITE_GROQ_MIN

    def _gira(self, sessione: dict) -> None:
        pezzi = sessione["pezzi"]
        ultimo, fine_mandata, mostrato, n_fatti, t_inizio, t_fine = "", -1, -1, 0, -1e9, -1e9
        durata = 0.0
        try:
            while True:
                self._dormi(GIRO_S)
                if not self._viva(sessione):
                    return
                voce_fine, quiete, fatti = pezzi.voce()
                if fatti != n_fatti:  # un pezzo appena trascritto è più avanti del fumetto: parole nuove senza richieste
                    n_fatti = fatti
                    fatto, _, inizio = pezzi.per_fumetto()
                    if inizio > mostrato and fatto:
                        mostrato, ultimo = inizio, ultime_parole(fatto)
                        self._su_testo(ultimo)
                if voce_fine <= fine_mandata:  # niente voce dopo l'ultima richiesta: il fumetto è già aggiornato
                    continue
                adesso, sforzo = self._ora(), self._sforzo()
                if not self._pronto(adesso - t_inizio, adesso - t_fine, quiete, sforzo, adesso, durata):
                    continue
                fatto, pcm, inizio = pezzi.per_fumetto()
                if len(pcm) < MIN_S * BYTE_SEC:  # appena dopo un taglio: due sillabe non bastano a Whisper
                    continue
                t_inizio, fine_mandata = adesso, inizio + len(pcm)
                if sforzo:
                    self._gettoni -= 1.0
                coda = self._trascrivi(microfono.costruisci_wav(pcm[-int(FINESTRA_S * BYTE_SEC):]))
                t_fine = self._ora()
                durata = t_fine - adesso
                if not self._viva(sessione):
                    return
                if coda is None:  # guasto: resta il testo di prima, mai parole che spariscono
                    continue
                testo = ultime_parole(" ".join(t for t in (fatto, coda) if t))
                if testo and testo != ultimo and fine_mandata > mostrato:
                    ultimo, mostrato = testo, fine_mandata
                    self._su_testo(testo)
        except Exception:
            log.info("fumetto: pezzo non trascritto", exc_info=False)
        finally:
            if self._sessione is sessione:
                self._sessione = None
