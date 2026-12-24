"""trascrizione a pezzi mentre parli (scelta dell'utente).

A ogni pausa naturale (≥ PAUSA_S di quiete dopo almeno MIN_PEZZO_S di audio) il pezzo già detto parte subito verso Whisper
in un thread suo; al rilascio resta da trascrivere solo la coda. Una dettatura di un minuto costa così quanto l'ultima frase
(≈ 0,5 s) invece di 1,5-2 s. Se un pezzo fallisce `chiudi()` torna None e si rifà tutto l'audio come prima: mai peggio di
prima. Zero costo a riposo (il thread vive solo durante la dettatura), mai testi nei log.
"""
import logging
import queue
import threading
from collections.abc import Callable

from pinflow import microfono

__all__ = ["MAX_PEZZO_S", "MIN_PEZZO_S", "PAUSA_S", "Pezzi"]

log = logging.getLogger("pinflow")
BYTE_SEC = microfono.BYTE_SEC
MIN_PEZZO_S = 6.0   # pezzi più corti: poco guadagno e Whisper perde contesto
MAX_PEZZO_S = 25.0  # chi parla senza pause: taglio nel punto più quieto degli ultimi FINESTRA_TAGLIO_S
PAUSA_S = 0.4
FINESTRA_TAGLIO_S = 2.0
FINESTRA_PAVIMENTO, FINESTRA_PICCO = 200, 60  # blocchi da 50 ms: rumore di fondo sugli ultimi 10 s, voce sugli ultimi 3 s
ATTESA_MAX_S = 60.0


class Pezzi:
    """Una sessione di dettatura. `trascrivi(wav) -> str | None` sceglie da sé locale o Groq (None = guasto)."""

    def __init__(self, trascrivi: Callable[[bytes], str | None]) -> None:
        self._trascrivi = trascrivi
        self._lock = threading.Lock()
        self._pcm = bytearray()
        self._taglio = 0          # byte dell'ultimo taglio
        self._quiete = 0          # blocchi quieti di fila
        self._parlato = False     # c'è voce dopo l'ultimo taglio
        self._ultimi: list[tuple[int, float]] = []  # (fine del blocco in byte, rms) degli ultimi blocchi
        self._testi: list[str | None] = []
        self._inizi: list[int] = []  # byte d'inizio di ogni pezzo (il fumetto riparte dal primo non ancora trascritto)
        self._voce_fine = 0       # byte di fine dell'ultimo blocco con voce (il fumetto non ritrascrive il silenzio)
        self._coda: queue.Queue = queue.Queue()
        self._thread: threading.Thread | None = None
        self._chiuso = False

    # ---- dal microfono (ogni 50 ms: deve costare poco) ----
    def aggiungi(self, blocco: bytes) -> None:
        if self._chiuso or not blocco:
            return
        rms = microfono.calcola_rms(blocco)
        with self._lock:
            self._pcm += blocco
            fine = len(self._pcm)
            self._ultimi.append((fine, rms))
            del self._ultimi[:-FINESTRA_PAVIMENTO]
            pavimento = min(r for _, r in self._ultimi)
            picco = max(r for _, r in self._ultimi[-FINESTRA_PICCO:])
            # quiete = vicino al rumore di fondo E molto sotto la voce recente (sennò un parlato fitto sembrerebbe silenzio)
            soglia = max(microfono.SOGLIA_MUTO_RMS * 1.5, min(pavimento * 2.0, picco * 0.5), picco * 0.15)
            quieto = rms < soglia
            self._quiete = self._quiete + 1 if quieto else 0
            if not quieto and rms >= microfono.SOGLIA_MUTO_RMS:
                self._parlato, self._voce_fine = True, fine
            durata = (fine - self._taglio) / BYTE_SEC
            punto = None
            if self._parlato and durata >= MIN_PEZZO_S and self._quiete * 0.05 >= PAUSA_S:
                punto = fine - int(PAUSA_S / 2 * BYTE_SEC)  # a metà della pausa: margine di quiete per tutti e due i pezzi
            elif durata >= MAX_PEZZO_S:
                recenti = [x for x in self._ultimi if x[0] > fine - FINESTRA_TAGLIO_S * BYTE_SEC]
                punto = min(reversed(recenti), key=lambda x: x[1])[0]  # a pari quiete il più recente: coda corta
            if punto is not None:
                self._taglia(punto - punto % 2)

    def _taglia(self, punto: int) -> None:
        """Con il lock preso: manda in coda il pezzo [taglio, punto)."""
        pezzo = bytes(self._pcm[self._taglio:punto])
        self._inizi.append(self._taglio)
        self._taglio, self._quiete, self._parlato = punto, 0, False
        self._testi.append(None)
        self._coda.put((len(self._testi) - 1, pezzo))
        if self._thread is None:
            self._thread = threading.Thread(target=self._lavora, name="voce_pezzi", daemon=True)
            self._thread.start()

    def _lavora(self) -> None:
        while True:
            voce = self._coda.get()
            try:
                if voce is None:
                    return
                indice, pcm = voce
                try:
                    testo = self._trascrivi(microfono.costruisci_wav(pcm))
                except Exception:
                    testo = None
                    log.info("pezzi: pezzo %s non trascritto", indice)
                with self._lock:
                    self._testi[indice] = testo
            finally:
                self._coda.task_done()

    # ---- per il fumetto ----
    def testo_fatto(self) -> str:
        """Le parole dei pezzi già trascritti, in ordine, fermandosi al primo che manca."""
        with self._lock:
            fatti = []
            for t in self._testi:
                if t is None:
                    break
                fatti.append(t)
        return " ".join(t for t in fatti if t)

    def per_fumetto(self) -> tuple[str, bytes, int]:
        """(testo dei pezzi pronti, audio dal primo pezzo non trascritto in poi, byte d'inizio di quell'audio), in un colpo
        solo: un pezzo che finisce nel frattempo non fa mai comparire due volte le stesse parole. Così il fumetto non
        aspetta più i pezzi in volo: li ritrascrive lui insieme alla coda."""
        with self._lock:
            k = next((i for i, t in enumerate(self._testi) if t is None), len(self._testi))
            inizio = self._inizi[k] if k < len(self._inizi) else self._taglio
            testo = " ".join(t for t in self._testi[:k] if t)
            return testo, bytes(self._pcm[inizio:]), inizio

    def voce(self) -> tuple[int, float, int]:
        """(byte di fine dell'ultima voce, secondi di quiete di fila, pezzi pronti di fila): costa poco, il fumetto lo
        guarda ogni 50 ms."""
        with self._lock:
            k = next((i for i, t in enumerate(self._testi) if t is None), len(self._testi))
            return self._voce_fine, self._quiete * 0.05, k

    def coda_pcm(self) -> bytes:
        with self._lock:
            return bytes(self._pcm[self._taglio:])

    @property
    def n_pezzi(self) -> int:
        return len(self._testi)

    @property
    def pronti(self) -> bool:
        """Tutti i pezzi tagliati sono già trascritti (il fumetto aspetta questo, sennò le parole sparirebbero un attimo)."""
        with self._lock:
            return all(t is not None for t in self._testi)

    # ---- alla fine ----
    def scarta(self) -> None:
        """Dettatura annullata o muta: il thread si chiude senza trascrivere altro."""
        self._chiuso = True
        while True:
            try:
                self._coda.get_nowait()
                self._coda.task_done()
            except queue.Empty:
                break
        if self._thread is not None:
            self._coda.put(None)

    def chiudi(self, attesa_s: float = ATTESA_MAX_S) -> str | None:
        """Testo completo, o None (nessun pezzo tagliato, un pezzo guasto, troppa attesa): chi chiama rifà tutto l'audio."""
        self._chiuso = True
        with self._lock:
            if not self._testi:
                return None
            coda, parlato = bytes(self._pcm[self._taglio:]), self._parlato
        fine = ""
        if parlato and len(coda) >= microfono.MIN_SECONDI * BYTE_SEC:
            fine = self._trascrivi(microfono.costruisci_wav(coda))  # intanto il thread finisce i pezzi
            if fine is None:
                self.scarta()
                return None
        fatto = threading.Event()
        threading.Thread(target=lambda: (self._coda.join(), fatto.set()), name="voce_pezzi_attesa", daemon=True).start()
        if not fatto.wait(attesa_s):
            log.info("pezzi: troppa attesa, rifaccio tutto l'audio")
            self.scarta()
            return None
        self._coda.put(None)
        with self._lock:
            testi = list(self._testi)
        if any(t is None for t in testi):
            return None
        return " ".join(t for t in testi + [fine] if t)
