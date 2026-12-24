"""Il pulsante «Collega»: aggiunge PinFlow agli strumenti MCP di Claude Code o di Pi col loro comando ufficiale. Solo quando lo premi."""
import json
import logging
import subprocess
import sys
from pathlib import Path

from pinflow import agente_cli, locale_ai, vault

__all__ = ["collega", "configurazione", "stato"]

log = logging.getLogger("pinflow")
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _server() -> list[str]:
    python = Path(sys.executable)
    if python.name.lower() == "pythonw.exe":  # pythonw non ha stdin e stdout: il server MCP vive di quelli
        python = python.with_name("python.exe")
    return [str(python), "-m", "pinflow", "mcp"]


def configurazione() -> str:
    """Il blocco da incollare nei programmi che leggono `mcpServers` (Claude Desktop, Cursor e simili)."""
    c = _server()
    return json.dumps({"mcpServers": {"pinflow": {"command": c[0], "args": c[1:]}}}, indent=2)


def stato() -> dict:
    return {"claude": bool(agente_cli.trova("c")), "pi": bool(agente_cli.trova("p")), "vault": vault.conta(),
            "locale": locale_ai.modello().rsplit("/", 1)[-1] if locale_ai.acceso() else ""}


def collega(chi: str, run=subprocess.run) -> dict:
    if chi == "altri":
        return {"ok": True, "testo": "Copiato", "config": configurazione()}
    cervello = {"claude": "c", "pi": "p"}.get(chi)
    programma = agente_cli.trova(cervello) if cervello else None
    if programma is None:
        return {"ok": False, "testo": "Non installato"}
    nome = agente_cli.NOMI[cervello]
    ambito = ["--scope", "user"] if chi == "claude" else []
    try:
        if chi == "claude":  # `add` rifiuta un nome già presente: prima si toglie il nostro, e solo il nostro
            run([programma, "mcp", "remove", *ambito, "pinflow"], capture_output=True, timeout=60, check=False, creationflags=NOWIN)
        r = run([programma, "mcp", "add", *ambito, "pinflow", "--", *_server()], capture_output=True, timeout=60, check=False, creationflags=NOWIN)
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("collega: %s non riuscito (%s)", chi, type(e).__name__)
        return {"ok": False, "testo": f"{nome} non ha risposto"}
    if r.returncode != 0:
        return {"ok": False, "testo": f"{nome} non ha accettato il collegamento"}
    return {"ok": True, "testo": f"Collegato a {nome}: vale dalla prossima conversazione"}
