"""registra una chiamata su file separati: il tuo microfono e l'audio dell'app di chiamata, così il testo distingue Tu e Altri.

L'audio dell'app arriva qualunque uscita usi e senza Spotify né giochi. Quello di tutto il PC si registra lo stesso, di riserva:
se l'app risultasse muta o Windows rifiutasse l'ascolto del programma, gli altri non vanno persi.

Ogni traccia passa da ffmpeg verso un FLAC a 16 kHz mono: pochi MB all'ora, e se il PC si spegne il file resta leggibile.
I file stanno nella cartella locale dell'app e li cancella chi trascrive. Nei log nessun contenuto.
"""
import ctypes
import ctypes.wintypes as wt
import logging
import os
import secrets
import shutil
import struct
import subprocess
import threading
import time
from pathlib import Path

from pinflow import cattura_processo as cp
from pinflow import chiamate_win as cw
from pinflow import microfono as mic

__all__ = ["CARTELLA", "Registrazione", "silenzio_da_aggiungere"]

log = logging.getLogger("pinflow")
CARTELLA = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PinFlow" / "chiamate"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_LOOPBACK, _SILENZIOSO, _IID_CLIENT, _IID_CATTURA = 0x00020000, 2, "1CB9AD4C-DBFA-4c32-B178-C2F568A703B2", "C8ADBD64-E71E-48a0-A4DE-185C395CD317"
_SOGLIA_BUCO_S = 0.2


def silenzio_da_aggiungere(trascorsi_s: float, scritti: int, hz: int, soglia_s: float = _SOGLIA_BUCO_S) -> int:
    """Windows non manda niente quando il PC tace: senza riempire i buchi le due tracce non sarebbero più allineate."""
    manca = int(trascorsi_s * hz) - scritti
    return manca if manca > soglia_s * hz else 0


def _ffmpeg(formato: str, hz: int, canali: int, uscita: Path, popen, vivo: bool = False) -> subprocess.Popen:
    """Il FLAC su disco e, per chi trascrive mentre dura, lo stesso audio a 16 kHz sull'uscita del processo."""
    copia = ["-ac", "1", "-ar", "16000", "-f", "s16le", "-flush_packets", "1", "pipe:1"] if vivo else []
    return popen(["ffmpeg", "-y", "-v", "error", "-f", formato, "-ar", str(hz), "-ac", str(canali), "-i", "pipe:0",
                  "-ac", "1", "-ar", "16000", "-c:a", "flac", str(uscita), *copia],
                 stdin=subprocess.PIPE, stdout=subprocess.PIPE if vivo else subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                 creationflags=NOWIN)


class Registrazione:
    """avvia() subito, ferma() a fine chiamata: restituisce i due file. annulla() non lascia niente su disco."""

    def __init__(self, cartella: Path = CARTELLA, microfono: int = -1, popen=subprocess.Popen, nome_app: str = "Chiamata",
                 su_pcm=None, percorso_app: str = "") -> None:
        self.cartella, self.microfono, self._popen, self.su_pcm, self.percorso_app = cartella, microfono, popen, su_pcm, percorso_app
        self.rms = 0.0
        pulito = "".join(c for c in nome_app if c.isalnum()) or "Chiamata"
        nome = time.strftime("%Y%m%d_%H%M%S_") + secrets.token_hex(2) + "_" + pulito
        self.file_mic, self.file_sistema = cartella / f"{nome}_tu.flac", cartella / f"{nome}_altri.flac"
        self.file_app = cartella / f"{nome}_app.flac"
        self.app_ok = False
        self._deciso = threading.Event()
        self._ferma = threading.Event()
        self._thread: list[threading.Thread] = []
        self._proc: list[subprocess.Popen] = []
        self._lettori: list[threading.Thread] = []
        self.t0 = 0.0

    def avvia(self) -> None:
        if shutil.which("ffmpeg") is None and self._popen is subprocess.Popen:
            raise OSError("ffmpeg non trovato")
        self.cartella.mkdir(parents=True, exist_ok=True)
        self.t0 = time.monotonic()
        self._thread = [threading.Thread(target=self._sicuro, args=(self._gira_mic, "microfono"), daemon=True),
                        threading.Thread(target=self._sicuro, args=(self._gira_sistema, "audio del PC"), daemon=True),
                        threading.Thread(target=self._sicuro, args=(self._gira_app, "audio dell'app"), daemon=True)]
        for t in self._thread:
            t.start()

    def _sicuro(self, fn, nome: str) -> None:
        try:
            fn()
        except Exception:
            log.warning("registrazione chiamata: %s non riuscito", nome, exc_info=True)

    def _ffmpeg_traccia(self, chi: str, formato: str, hz: int, canali: int, uscita: Path) -> subprocess.Popen:
        p = _ffmpeg(formato, hz, canali, uscita, self._popen, self.su_pcm is not None)
        self._proc.append(p)
        if self.su_pcm is not None:
            t = threading.Thread(target=self._sicuro, args=(lambda: self._leggi_pcm(chi, p), "copia per il trascritto"), daemon=True)
            self._lettori.append(t)
            t.start()
        return p

    def _leggi_pcm(self, chi: str, p: subprocess.Popen) -> None:
        while blocco := p.stdout.read1(65536):
            self.su_pcm(chi, blocco)

    def _chiudi_tutto(self) -> None:
        self._ferma.set()
        for t in self._thread:
            t.join(timeout=5.0)
        for p in self._proc:
            try:
                p.stdin.close()
                p.wait(timeout=30)
            except (OSError, subprocess.SubprocessError, ValueError):
                p.kill()
        for t in self._lettori:
            t.join(timeout=5.0)

    def ferma(self) -> dict:
        self._chiudi_tutto()
        return {"tu": self.file_mic, "altri": self.file_app if self.app_ok else self.file_sistema,
                "pc": self.file_sistema if self.app_ok else None, "secondi": time.monotonic() - self.t0}

    def annulla(self) -> None:
        self._chiudi_tutto()
        self.file_mic.unlink(missing_ok=True)
        self.file_sistema.unlink(missing_ok=True)
        self.file_app.unlink(missing_ok=True)

    # ---- Il tuo microfono: stesso formato della dettatura ----
    def _gira_mic(self) -> None:
        lib = mic._winmm
        p = self._ffmpeg_traccia("tu", "s16le", mic.CAMPIONI_SEC, 1, self.file_mic)
        wfx = mic.WAVEFORMATEX(wFormatTag=1, nChannels=1, nSamplesPerSec=mic.CAMPIONI_SEC, nAvgBytesPerSec=mic.BYTE_SEC,
                               nBlockAlign=2, wBitsPerSample=16, cbSize=0)
        hw = mic.HWAVEIN()
        dev = mic.WAVE_MAPPER if self.microfono < 0 else int(self.microfono)
        if lib.waveInOpen(ctypes.byref(hw), dev, ctypes.byref(wfx), 0, 0, mic.CALLBACK_NULL) != mic.MMSYSERR_NOERROR:
            raise OSError("microfono non disponibile")
        buffers = [ctypes.create_string_buffer(mic.BYTES_BLOCCO) for _ in range(mic.NUM_BUFFER)]
        headers = [mic.WAVEHDR() for _ in range(mic.NUM_BUFFER)]
        dim = ctypes.sizeof(mic.WAVEHDR)
        try:
            for b, h in zip(buffers, headers, strict=True):
                h.lpData, h.dwBufferLength = ctypes.addressof(b), mic.BYTES_BLOCCO
                lib.waveInPrepareHeader(hw, ctypes.byref(h), dim)
                lib.waveInAddBuffer(hw, ctypes.byref(h), dim)
            lib.waveInStart(hw)
            i = 0
            while not self._ferma.is_set():
                h = headers[i % mic.NUM_BUFFER]
                if not h.dwFlags & mic.WHDR_DONE:
                    time.sleep(0.02)
                    continue
                blocco = buffers[i % mic.NUM_BUFFER].raw[:h.dwBytesRecorded]
                p.stdin.write(blocco)
                self.rms = mic.calcola_rms(blocco)
                h.dwBytesRecorded = 0
                h.dwFlags &= ~mic.WHDR_DONE
                lib.waveInAddBuffer(hw, ctypes.byref(h), dim)
                i += 1
        finally:
            lib.waveInReset(hw)
            for h in headers:
                lib.waveInUnprepareHeader(hw, ctypes.byref(h), dim)
            lib.waveInClose(hw)

    # ---- L'audio dell'app di chiamata, e di lei sola ----
    def _gira_app(self) -> None:
        try:
            enum = cw.avvia_com()
            pid = cw.pid_audio(enum, self.percorso_app) if self.percorso_app else 0
            cw._rilascia(enum)
            client = cp.apri(pid) if pid else None
            self.app_ok = client is not None
        finally:
            self._deciso.set()  # qualunque cosa succeda, l'audio del PC non resta ad aspettare
        if client is None:
            return
        p = self._ffmpeg_traccia("altri", "s16le", cp.HZ, cp.CANALI, self.file_app)
        cp.gira(client, p.stdin.write, self._ferma, lambda: time.monotonic() - self.t0, silenzio_da_aggiungere)

    # ---- L'audio del PC: quello che esce dalle casse o dalle cuffie ----
    def _gira_sistema(self) -> None:
        self._deciso.wait(timeout=7.0)
        enum = cw.avvia_com()
        m, H, P = cw._metodo, cw._H, cw._P
        disp, client, cattura, formato = P(), P(), P(), P()
        if m(enum, 4, H, ctypes.c_int, ctypes.c_int, P)(enum, 0, 0, ctypes.byref(disp)):
            raise OSError("nessuna uscita audio")
        m(disp, 3, H, P, wt.DWORD, P, P)(disp, ctypes.byref(cw._guid(_IID_CLIENT)), cw._CTX_TUTTI, None, ctypes.byref(client))
        m(client, 8, H, P)(client, ctypes.byref(formato))
        canali, hz, _, allineamento, bit = struct.unpack("<HIIHH", ctypes.string_at(formato.value + 2, 14))
        if bit != 32:
            raise OSError(f"formato audio inatteso: {bit} bit")
        esito = m(client, 3, H, ctypes.c_int, wt.DWORD, ctypes.c_longlong, ctypes.c_longlong, P, P)(
            client, 0, _LOOPBACK, 10_000_000, 0, formato, None)
        if esito:
            raise OSError(f"ascolto dell'audio non riuscito: {esito}")
        m(client, 14, H, P, P)(client, ctypes.byref(cw._guid(_IID_CATTURA)), ctypes.byref(cattura))
        p = self._ffmpeg_traccia("pc" if self.app_ok else "altri", "f32le", hz, canali, self.file_sistema)
        m(client, 10, H)(client)
        scritti, zero = 0, bytes(allineamento)
        try:
            while not self._ferma.is_set():
                time.sleep(0.05)
                buco = silenzio_da_aggiungere(time.monotonic() - self.t0, scritti, hz)
                pacchetto = ctypes.c_uint32()
                m(cattura, 5, H, P)(cattura, ctypes.byref(pacchetto))
                if buco and not pacchetto.value:
                    p.stdin.write(zero * buco)
                    scritti += buco
                while pacchetto.value:
                    dati, cornici, stato = P(), ctypes.c_uint32(), wt.DWORD()
                    m(cattura, 3, H, P, P, P, P, P)(cattura, ctypes.byref(dati), ctypes.byref(cornici), ctypes.byref(stato), None, None)
                    n = cornici.value * allineamento
                    p.stdin.write(zero * cornici.value if stato.value & _SILENZIOSO else ctypes.string_at(dati.value, n))
                    scritti += cornici.value
                    m(cattura, 4, H, ctypes.c_uint32)(cattura, cornici.value)
                    m(cattura, 5, H, P)(cattura, ctypes.byref(pacchetto))
        finally:
            m(client, 11, H)(client)
            cw._rilascia(cattura, client, disp)
