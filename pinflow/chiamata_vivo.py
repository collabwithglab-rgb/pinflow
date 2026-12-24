"""trascrive la chiamata mentre dura: quando finisce resta solo l'ultimo minuto, anche dopo ore.

L'audio arriva da ffmpeg in RAM (16 kHz mono). Ogni minuto i pezzi nuovi vanno a Whisper, tagliati nel punto più silenzioso
perché non spezzino una parola; poi si buttano. Se la scheda video è occupata (un gioco, un modello locale) o si sta dettando, aspetta.
Una traccia che non torna vale None: chi chiude la rifà dal FLAC, che resta su disco fino all'ultimo. Nei log solo numeri.
"""
import array
import logging
import secrets
import subprocess
import threading
import time
import wave
from collections.abc import Callable
from pathlib import Path

from pinflow import motore
from pinflow.chiamata_audio import CARTELLA

__all__ = ["OGNI_S", "TrascrittoVivo", "gpu_occupata", "punto_di_taglio", "secondi_di_voce"]

log = logging.getLogger("pinflow")
HZ, BYTE_S = 16000, 32000
OGNI_S = 60  # all'ultimo restano al massimo 2 minuti di audio tra le due tracce: pochi secondi di lavoro
PEZZO_MAX_S, CERCA_S, FINESTRA = 110, 8, 800  # 800 campioni = 50 ms
RAM_MAX_S = 1800  # oltre mezz'ora arretrata (scheda sempre occupata) quella traccia si rifà dal FLAC
SOGLIA_VOCE, SOGLIA_GPU, VOCE_MINIMA_S = 0.001, 60, 2.0
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def gpu_occupata(run=subprocess.run) -> bool:
    """Un gioco o un modello locale stanno lavorando: Whisper non deve rubare loro la scheda."""
    try:
        r = run(["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"], capture_output=True, text=True,
                timeout=5, check=False, creationflags=NOWIN)
        return int(r.stdout.strip()) >= SOGLIA_GPU
    except (OSError, subprocess.SubprocessError, ValueError):
        return False


def punto_di_taglio(pcm: bytes) -> int:
    """Byte del punto più silenzioso negli ultimi secondi: sempre a campione intero."""
    n = len(pcm) // 2
    campioni = array.array("h", pcm[: n * 2])
    inizio = max(0, n - CERCA_S * HZ)
    finestre = (n - inizio) // FINESTRA
    if finestre == 0:
        return n * 2
    energie = [sum(map(abs, campioni[inizio + i * FINESTRA: inizio + (i + 1) * FINESTRA])) for i in range(finestre)]
    return (inizio + energie.index(min(energie)) * FINESTRA + FINESTRA // 2) * 2


def secondi_di_voce(pcm: bytes) -> float:
    """Quanti secondi superano il silenzio, a tratti di 0,4 s: dice se la traccia ha preso qualcosa, senza ascoltarla."""
    campioni = array.array("h", pcm[: len(pcm) // 2 * 2])
    passo = 8 * FINESTRA
    soglia = SOGLIA_VOCE * 32768
    tratti = sum(1 for i in range(0, len(campioni) - passo + 1, passo) if sum(map(abs, campioni[i: i + passo])) / passo > soglia)
    return tratti * passo / HZ


class _Traccia:
    def __init__(self) -> None:
        self.attesa = bytearray()
        self.base_s = 0.0
        self.ricevuti = 0
        self.segmenti: list[dict] = []
        self.voce_s = 0.0
        self.rinuncia = False


class TrascrittoVivo:
    def __init__(self, lingua: str = "it", parole: list[str] | None = None, cartella: Path = CARTELLA,
                 fn_pezzo: Callable[..., dict | None] = motore.pezzo, libero: Callable[[], bool] = lambda: True,
                 ogni_s: float = OGNI_S) -> None:
        self.lingua, self.parole, self.cartella, self._fn_pezzo, self._libero = lingua, parole or [], cartella, fn_pezzo, libero
        self.ogni_s = ogni_s
        self._tracce = {"tu": _Traccia(), "altri": _Traccia()}
        self._lock = threading.Lock()
        self._ferma = threading.Event()
        self._sigla = secrets.token_hex(3)
        self._pc = bytearray()  # l'audio di tutto il PC, di riserva: si misura e si butta
        self._pc_voce_s = 0.0
        self._thread = threading.Thread(target=self._gira, name="pinflow-vivo", daemon=True)

    def avvia(self) -> None:
        self._thread.start()

    def aggiungi(self, chi: str, blocco: bytes) -> None:
        """Da ffmpeg: non deve mai bloccarsi, o si ferma anche la registrazione."""
        if chi == "pc":
            self._pc += blocco
            if len(self._pc) >= 2 * BYTE_S:
                self._pc_voce_s += secondi_di_voce(bytes(self._pc))
                self._pc = bytearray()
            return
        t = self._tracce[chi]
        with self._lock:
            t.ricevuti += len(blocco)
            if t.rinuncia:
                return
            t.attesa += blocco
            if len(t.attesa) > RAM_MAX_S * BYTE_S:
                t.rinuncia = True
                t.attesa = bytearray()
                log.info("chiamata: %s troppo indietro, si rifà a fine chiamata", chi)

    def _gira(self) -> None:
        while not self._ferma.wait(self.ogni_s):
            try:
                self._giro(finale=False)
            except Exception:
                log.warning("chiamata: giro di trascrizione non riuscito, riprovo", exc_info=True)

    def _giro(self, finale: bool) -> bool:
        """True se le tracce sono in pari. Si ferma al primo guasto: l'audio resta e si riprova."""
        for chi, t in self._tracce.items():
            while not t.rinuncia:
                with self._lock:
                    pronti = len(t.attesa)
                if pronti == 0 or (not finale and pronti < self.ogni_s * BYTE_S):
                    break
                if not finale and (self._ferma.is_set() or not self._libero()):
                    return False
                if not self._un_pezzo(chi, t, pronti, finale):
                    return False
        return True

    def _un_pezzo(self, chi: str, t: _Traccia, pronti: int, finale: bool) -> bool:
        tieni = min(pronti, PEZZO_MAX_S * BYTE_S) // 2 * 2
        with self._lock:
            pcm = bytes(t.attesa[:tieni])
        if not (finale and tieni >= pronti - 1):  # l'ultimo pezzo va preso tutto; gli altri continuano dopo il silenzio
            pcm = pcm[: punto_di_taglio(pcm)]
        wav = self.cartella / f"vivo_{self._sigla}_{chi}.wav"
        try:
            self.cartella.mkdir(parents=True, exist_ok=True)
            with wave.open(str(wav), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(HZ)
                w.writeframes(pcm)
            esito = self._fn_pezzo(wav, 0.0, self.lingua, self.parole)
        except Exception:
            log.warning("chiamata: pezzo non trascritto", exc_info=True)
            esito = None
        finally:
            wav.unlink(missing_ok=True)
        if esito is None:
            return False
        for s in esito.get("segmenti") or ():
            t.segmenti.append({**s, "i": round(s["i"] + t.base_s, 1), "f": round(s["f"] + t.base_s, 1)})
        t.voce_s += secondi_di_voce(pcm)
        t.base_s += len(pcm) / BYTE_S
        with self._lock:
            del t.attesa[: len(pcm)]
        return True

    def chiudi(self, secondi: float) -> dict:
        """Finisce quel che manca. Dopo `Registrazione.ferma`, così ffmpeg ha già consegnato tutto."""
        inizio = time.monotonic()
        self._ferma.set()
        if self._thread.is_alive():
            self._thread.join(timeout=300)
        rimasti = sum(len(t.attesa) for t in self._tracce.values()) / BYTE_S
        try:
            self._giro(finale=True)
        except Exception:
            log.warning("chiamata: ultimo pezzo non riuscito", exc_info=True)
        esito: dict = {}
        for chi, t in self._tracce.items():
            sano = not t.rinuncia and not t.attesa and t.ricevuti > 0 and t.ricevuti >= 0.8 * secondi * BYTE_S
            esito[chi] = t.segmenti if sano else None
        tr = self._tracce
        if tr["altri"].voce_s < VOCE_MINIMA_S and self._pc_voce_s > 5 * VOCE_MINIMA_S:  # l'app muta, il PC no: vale la riserva
            esito["altri"] = None
            esito["usa_pc"] = True
            log.warning("chiamata: audio dell'app muto, uso quello di tutto il PC")
        log.info("chiamata: voce Tu %.0f s, Altri %.0f s su %.0f; a fine chiamata %.0f s di audio in %.1f s",
                 tr["tu"].voce_s, tr["altri"].voce_s, secondi, rimasti, time.monotonic() - inizio)
        return esito

    def annulla(self) -> None:
        self._ferma.set()
        with self._lock:
            for t in self._tracce.values():
                t.rinuncia = True
                t.attesa = bytearray()
                t.segmenti = []
