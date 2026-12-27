"""La porta per gli altri programmi: un server su 127.0.0.1, spento di base, che il server MCP (`mcp.py`) usa per parlare con l'app accesa.

Porta a caso e gettone nuovo a ogni accensione, scritti in un file della cartella dati dell'utente. Mai testi nei log."""
import json
import logging
import os
import secrets
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pinflow import impostazioni, motore, uscite
from pinflow.lingua import t

__all__ = ["FILE", "Collegamento", "trascrivi_file"]

log = logging.getLogger("pinflow")
FILE = impostazioni.CARTELLA_DATI / "collegamento.json"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FILE_MASSIMO = 2_000_000_000


def trascrivi_file(percorso: str, lingua: str, parole: list[str]) -> dict:
    """Qualsiasi audio o video che ffmpeg sa leggere. Il file originale non si tocca."""
    f = Path(str(percorso)).expanduser()
    if not f.is_file():
        return {"ok": False, "motivo": "file non trovato"}
    if f.stat().st_size > FILE_MASSIMO:
        return {"ok": False, "motivo": "file troppo grande"}
    if not motore.modello_pronto():
        return {"ok": False, "motivo": "nessun modello Whisper scelto"}
    with tempfile.TemporaryDirectory(prefix="pinflow_") as casa:
        wav = Path(casa) / "audio.wav"
        try:
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-nostdin", "-i", str(f.resolve()), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)],
                           check=True, capture_output=True, timeout=1800, creationflags=NOWIN)
        except FileNotFoundError:
            return {"ok": False, "motivo": "ffmpeg non installato"}
        except subprocess.SubprocessError:
            return {"ok": False, "motivo": "audio non leggibile"}
        righe, da_s = [], 0.0
        while True:
            esito = motore.pezzo(wav, da_s, lingua, parole)
            if esito is None:
                return {"ok": False, "motivo": "trascrizione non riuscita"}
            righe += [s["t"] for s in esito["segmenti"]]
            if esito["finito"] or esito["fine_s"] <= da_s:
                return {"ok": True, "testo": " ".join(righe)}
            da_s = esito["fine_s"]


class Collegamento:
    def __init__(self, app, domande, file: Path | None = None) -> None:
        self.app, self.domande, self.file = app, domande, file or FILE
        self.srv: ThreadingHTTPServer | None = None
        self.gettone = ""
        self._lock = threading.Lock()

    def regola(self) -> None:
        """Acceso o spento come dicono le impostazioni; si può chiamare quante volte si vuole."""
        acceso = bool((self.app.impostazioni.get("agente") or {}).get("mcp")) and not uscite.solo_pc(self.app.impostazioni)  # quel che dici tornerebbe a un agente online
        with self._lock:
            if acceso and self.srv is None:
                self._accendi()
            elif not acceso and self.srv is not None:
                self._spegni()

    def _accendi(self) -> None:
        self.gettone = secrets.token_urlsafe(32)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), _gestore(self))
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, name="pinflow-collegamento", daemon=True).start()
        self.file.parent.mkdir(parents=True, exist_ok=True)
        provvisorio = self.file.with_name(self.file.name + ".tmp")
        provvisorio.write_text(json.dumps({"porta": self.srv.server_address[1], "gettone": self.gettone, "pid": os.getpid()}), encoding="utf-8")
        provvisorio.replace(self.file)
        log.info("collegamento per gli agenti acceso")

    def _spegni(self) -> None:
        srv, self.srv = self.srv, None
        self.file.unlink(missing_ok=True)
        threading.Thread(target=srv.shutdown, daemon=True).start()
        srv.server_close()

    def chiudi(self) -> None:
        with self._lock:
            if self.srv is not None:
                self._spegni()

    # ---- richieste ----
    def domanda(self, d: dict) -> dict:
        testo = str(d.get("domanda") or "").strip()[:2000]
        if not testo:
            return {"ok": False, "motivo": "domanda vuota"}
        if not self.app.impostazioni.get("acceso", True):
            return {"ok": False, "motivo": "dettatura spenta"}
        try:
            attesa = float(d.get("attesa_s") or 180)
        except (TypeError, ValueError):
            attesa = 180.0
        return self.domande.chiedi(testo, " ".join(str(d.get("chi") or t("Un agente")).split())[:30], attesa)

    def trascrivi(self, d: dict) -> dict:
        imp = self.app.impostazioni
        lingua = d.get("lingua") if d.get("lingua") in impostazioni.LINGUE_VALIDE else imp.get("lingua") or "it"
        return trascrivi_file(str(d.get("file") or ""), lingua, impostazioni.parole_calde(imp))

    def parla(self, d: dict) -> dict:
        testo = str(d.get("testo") or "").strip()[:4000]
        if self.app._sessione is not None:
            return {"ok": False, "motivo": "la persona sta dettando"}
        return {"ok": bool(testo) and bool(self.app.voce.parla(testo))}

    def stato(self, _d: dict) -> dict:
        return {"ok": True, "acceso": bool(self.app.impostazioni.get("acceso", True)), "modello": self.app.impostazioni.get("modello") or None,
                "lingua": self.app.impostazioni.get("lingua")}


def _gestore(c: Collegamento):
    rotte = {"/domanda": c.domanda, "/trascrivi": c.trascrivi, "/parla": c.parla, "/stato": c.stato}

    class Gestore(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def _json(self, dati: dict, codice: int = 200) -> None:
            corpo = json.dumps(dati, ensure_ascii=False).encode("utf-8")
            self.send_response(codice)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def do_POST(self):
            # Una pagina web può mandare richieste a 127.0.0.1: senza gettone, e con un Host o un'origine suoi, non passa
            giusto = secrets.compare_digest((self.headers.get("Authorization") or "").encode("latin-1", "replace"), f"Bearer {c.gettone}".encode())
            if not giusto or self.headers.get("Host") != f"127.0.0.1:{self.server.server_address[1]}" or self.headers.get("Origin"):
                return self._json({"ok": False, "motivo": "non autorizzato"}, 403)
            fn = rotte.get(self.path)
            if fn is None:
                return self._json({"ok": False, "motivo": "sconosciuta"}, 404)
            try:
                dati = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 64_000)) or b"{}")
            except ValueError:
                return self._json({"ok": False, "motivo": "json"}, 400)
            try:
                return self._json(fn(dati if isinstance(dati, dict) else {}))
            except ConnectionError:  # chi aspettava se n'è andato
                return None
            except Exception as e:  # noqa: BLE001
                log.warning("collegamento: %s non riuscita (%s)", self.path, type(e).__name__)
                return self._json({"ok": False, "motivo": "errore interno"}, 500)
    return Gestore
