"""Claude Code e Pi da riga di comando: la domanda va su stdin, la risposta arriva a eventi JSON, la conversazione continua.

Di base leggono e rispondono; solo con «Lasciali agire» possono cambiare file e lanciare comandi. Mai testi nei log."""
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import uuid
from pathlib import Path

from pinflow import impostazioni

__all__ = ["NOMI", "chiedi", "chiudi", "dimentica", "trova"]

log = logging.getLogger("pinflow")
NOMI = {"c": "Claude Code", "p": "Pi"}
PROGRAMMI = {"c": "claude", "p": "pi"}
TEMPO_S = 900
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
INVITO = ("La persona ti parla a voce e legge la risposta in una scheda piccola: rispondi nella sua lingua, breve e concreto, senza premesse. "
          "Le parole possono avere errori di trascrizione.")
STRUMENTI_VAULT = "mcp__pinflow__vault_search,mcp__pinflow__vault_read"
_sessioni: dict[tuple[str, str], str] = {}
_vivi: set = set()
_lock = threading.Lock()


def trova(cervello: str) -> str | None:
    return shutil.which(PROGRAMMI[cervello])


def dimentica(cervello: str) -> None:
    with _lock:
        for k in [k for k in _sessioni if k[0] == cervello]:
            del _sessioni[k]


def _cartella(ag: dict) -> Path:
    c = Path(ag.get("cartella") or Path.home()).expanduser()
    return c if c.is_dir() else Path.home()


def comando(cervello: str, programma: str, ag: dict, sessione: str | None) -> list[str]:
    """Solo argomenti fissi e identificativi nostri: la domanda non passa mai dalla riga di comando."""
    if cervello == "c":
        c = [programma, "-p", "--output-format", "stream-json", "--verbose", "--append-system-prompt", INVITO]
        c += ["--permission-mode", "acceptEdits"] if ag.get("agire") else ["--disallowedTools", "Bash,PowerShell,Edit,Write,NotebookEdit"]
        c += ["--allowedTools", STRUMENTI_VAULT] if ag.get("vault") else []
        return c + (["--resume", sessione] if sessione else [])
    c = [programma, "--mode", "json", "--append-system-prompt", INVITO, "--session-id", sessione or str(uuid.uuid4())]
    return c if ag.get("agire") else [*c, "--tools", "read,grep,find,ls"]


def _ammazza(proc) -> None:
    """Il nostro figlio e i suoi discendenti, per numero: mai altri programmi."""
    if proc.poll() is None and sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=30, check=False, creationflags=NOWIN)
    if proc.poll() is None:
        proc.kill()


class _Lettura:
    """Raccoglie dagli eventi testo, passi, conversazione e numeri; i due programmi parlano formati diversi."""

    def __init__(self, su_evento) -> None:
        self.su_evento, self.testo, self.errore, self.sessione, self.piede = su_evento, "", "", "", {}

    def _passo(self, nome: str, argomenti) -> None:
        a = argomenti if isinstance(argomenti, dict) else {}
        dettaglio = next((str(a[k]) for k in ("file_path", "path", "pattern", "query", "command", "url", "description") if a.get(k)), "")
        self.su_evento({"fase": "passo", "nome": nome.rsplit("__", 1)[-1], "dettaglio": dettaglio.replace("\\", "/").rsplit("/", 1)[-1][:60]})

    def claude(self, d: dict) -> None:
        self.sessione = str(d.get("session_id") or self.sessione)
        if d.get("type") == "assistant" and not d.get("parent_tool_use_id"):
            for b in (d.get("message") or {}).get("content") or []:
                if b.get("type") == "tool_use":
                    self._passo(str(b.get("name") or ""), b.get("input"))
                elif b.get("type") == "text":
                    self.testo = str(b.get("text") or "")
            uso = (d.get("message") or {}).get("usage") or {}
            self.piede["token"] = sum(int(uso.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens"))
        elif d.get("type") == "result":
            if d.get("is_error") or d.get("subtype") != "success":
                self.errore = str(d.get("result") or d.get("subtype") or "errore")
            self.testo = str(d.get("result") or self.testo)
            nome, dati = next(iter((d.get("modelUsage") or {}).items()), ("", {}))
            self.piede["modello"] = nome.replace("claude-", "")[:24]
            if finestra := int((dati or {}).get("contextWindow") or 0):
                self.piede["conv"] = min(100, round(self.piede.get("token", 0) * 100 / finestra))

    def pi(self, d: dict) -> None:
        if d.get("type") == "session":
            self.sessione = str(d.get("id") or "")
        elif d.get("type") == "message_end" and (m := d.get("message") or {}).get("role") == "assistant":
            pezzi = m.get("content") if isinstance(m.get("content"), list) else []
            for b in pezzi:
                if b.get("type") == "toolCall":
                    self._passo(str(b.get("name") or ""), b.get("arguments"))
            self.testo = "".join(str(b.get("text") or "") for b in pezzi if b.get("type") == "text") or self.testo
            self.errore = str(m.get("errorMessage") or "errore") if m.get("stopReason") == "error" else ""
            self.piede = {"modello": str(m.get("model") or "").rsplit("/", 1)[-1][:24], "token": int((m.get("usage") or {}).get("totalTokens") or 0)}


def _ambiente() -> dict:
    """Se PinFlow è partito da dentro un agente, il figlio non deve credersi annidato."""
    return {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT")}


def _gira(cmd: list[str], cwd: Path, testo: str, leggi, popen) -> tuple[int, bool]:
    proc = popen(cmd, cwd=str(cwd), env=_ambiente(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NOWIN)
    with _lock:
        _vivi.add(proc)
    scaduto = threading.Event()
    timer = threading.Timer(TEMPO_S, lambda: (scaduto.set(), _ammazza(proc)))
    timer.daemon = True
    timer.start()
    try:
        proc.stdin.write(testo.encode("utf-8"))
        proc.stdin.close()
        for riga in proc.stdout:
            try:
                d = json.loads(riga)
            except ValueError:
                continue
            if isinstance(d, dict):
                leggi(d)
        return proc.wait(), scaduto.is_set()
    finally:
        timer.cancel()
        _ammazza(proc)
        with _lock:
            _vivi.discard(proc)


def chiedi(testo: str, cervello: str, su_evento, popen=subprocess.Popen, programma: str | None = None) -> dict:
    programma = programma or trova(cervello)
    if not programma:
        return {"ok": False, "errore": f"{NOMI[cervello]} non è installato"}
    ag = impostazioni.carica()["agente"]
    cwd = _cartella(ag)
    chiave = (cervello, str(cwd))
    for sessione in dict.fromkeys((_sessioni.get(chiave), None)):  # se la conversazione vecchia non c'è più se ne apre una nuova
        lettura = _Lettura(su_evento)
        try:
            codice, scaduto = _gira(comando(cervello, programma, ag, sessione), cwd, testo, lettura.claude if cervello == "c" else lettura.pi, popen)
        except OSError as e:
            log.warning("agente: %s non parte (%s)", PROGRAMMI[cervello], type(e).__name__)
            return {"ok": False, "errore": f"{NOMI[cervello]} non parte"}
        if scaduto:
            return {"ok": False, "errore": f"{NOMI[cervello]} ci mette troppo"}
        if codice == 0 and lettura.testo and not lettura.errore:
            with _lock:
                _sessioni[chiave] = lettura.sessione
            return {"ok": True, "testo": lettura.testo, "piede": lettura.piede}
        log.info("agente: %s non ha risposto (codice %s)", PROGRAMMI[cervello], codice)
    motivo = " ".join(lettura.errore.split())[:80]
    if "ECONNREFUSED" in motivo:
        motivo = f"{NOMI[cervello]} non raggiunge il suo modello"
    return {"ok": False, "errore": motivo or f"{NOMI[cervello]} non ha risposto"}


def chiudi() -> None:
    """Chiusura dell'app: nessun agente resta acceso da solo."""
    with _lock:
        vivi = list(_vivi)
    for p in vivi:
        _ammazza(p)
