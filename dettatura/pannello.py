"""Il pannello nel browser: un server che ascolta solo su questo PC, con una chiave nuova a ogni apertura."""
import json
import logging
import secrets
import threading
import webbrowser
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dettatura import cerca, config, hardware, microfono, modelli
from dettatura.motore import prova

__all__ = ["Pannello"]

log = logging.getLogger("dettatura")
PAGINA = Path(__file__).with_name("pannello.html")
MISURE = "misure.json"


class Pannello:
    def __init__(self, app, apri=webbrowser.open) -> None:
        self.app, self._apri = app, apri
        self.biscotto, self.chiave, self.srv = secrets.token_urlsafe(24), "", None
        self.scarico: dict = {"repo": None, "fatti": 0, "totale": 0, "errore": ""}
        self.provando, self.ultima_prova = False, None
        self._lock = threading.Lock()

    # ---------- dati ----------
    def _misure(self) -> dict:
        try:
            d = json.loads((config.CARTELLA / MISURE).read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def stato(self) -> dict:
        pc, imp = hardware.guarda(config.MODELLI), self.app.imp
        consiglio = modelli.consiglia(pc, imp["lingua"], self._misure())
        for m in consiglio["modelli"]:
            m["scaricato"] = cerca.scaricato(m["repo"], config.MODELLI)
        return {"ok": True, "imp": imp, "pc": pc, **consiglio, "microfoni": microfono.elenco_microfoni(), "scarico": dict(self.scarico),
                "provando": self.provando, "prova": self.ultima_prova}

    # ---------- azioni ----------
    def cerca(self, dati: dict) -> dict:
        parole = str(dati.get("parole") or "").strip()
        if not parole:
            return {"ok": False, "motivo": "vuota"}
        pc, misure, trovati = hardware.guarda(config.MODELLI), self._misure(), []
        try:
            for m in cerca.cerca(parole):
                scheda = cerca.dettagli(m["repo"])
                if scheda and not (scheda["solo_en"] and self.app.imp["lingua"] != "en"):
                    trovati.append({**modelli.valuta(scheda, pc, misure), "scaricamenti": m["scaricamenti"],
                                    "scaricato": cerca.scaricato(m["repo"], config.MODELLI)})
        except (OSError, ValueError):
            return {"ok": False, "motivo": "rete"}
        return {"ok": True, "trovati": trovati}

    def scarica(self, dati: dict) -> dict:
        repo = str(dati.get("repo") or "")
        if not cerca.REPO.fullmatch(repo):
            return {"ok": False, "motivo": "repo"}
        with self._lock:
            if self.scarico["repo"]:
                return {"ok": False, "motivo": "occupato"}
            self.scarico = {"repo": repo, "fatti": 0, "totale": 0, "errore": ""}

        def lavora():
            errore = ""
            try:
                cerca.scarica(repo, config.MODELLI, lambda f, t: self.scarico.update(fatti=f, totale=t))
                if not self.app.modello_pronto():
                    self.app.aggiorna({"modello": repo})  # il primo modello scaricato è subito quello in uso
            except (OSError, ValueError) as e:
                log.warning("scaricamento non riuscito: %s", type(e).__name__)
                errore = "scarico"
            self.scarico = {"repo": None, "fatti": 0, "totale": 0, "errore": errore}
        threading.Thread(target=lavora, name="dettatura-scarica", daemon=True).start()
        return {"ok": True}

    def usa(self, dati: dict) -> dict:
        repo = str(dati.get("repo") or "")
        if not cerca.scaricato(repo, config.MODELLI):
            return {"ok": False, "motivo": "manca"}
        self.app.aggiorna({"modello": repo})
        return {"ok": True}

    def prova(self, dati: dict) -> dict:
        """Registra 5 secondi dal microfono e misura l'attesa vera; da lì in poi il consiglio usa quel numero."""
        if not self.app.modello_pronto():
            return {"ok": False, "motivo": "manca"}
        with self._lock:
            if self.provando:
                return {"ok": False, "motivo": "occupato"}
            self.provando = True

        def lavora():
            try:
                import time
                fine, imp = time.monotonic() + 5, dict(self.app.imp)
                audio = microfono.registra_sessione(lambda: "ascolto" if time.monotonic() < fine else "ferma", None, imp["microfono"])
                if audio["esito"] != "ok":
                    self.ultima_prova = {"errore": "muto"}
                    return
                r = prova(self.app.motore, audio["wav"], cerca.cartella_di(imp["modello"], config.MODELLI), imp["lingua"], imp["dispositivo"])
                misure = {**self._misure(), f"{imp['modello']}|{r['dove']}": r["attesa_s"]}
                (config.CARTELLA / MISURE).write_text(json.dumps(misure), encoding="utf-8")
                self.ultima_prova = r
            except Exception as e:  # noqa: BLE001 — la pagina dice che non è riuscita
                log.warning("prova non riuscita: %s", type(e).__name__)
                self.ultima_prova = {"errore": "motore"}
            finally:
                self.provando = False
        threading.Thread(target=lavora, name="dettatura-prova", daemon=True).start()
        return {"ok": True}

    # ---------- server ----------
    def apri(self) -> str:
        with self._lock:
            if self.srv is None:
                self.srv = ThreadingHTTPServer(("127.0.0.1", 0), _gestore(self))
                self.srv.daemon_threads = True
                threading.Thread(target=self.srv.serve_forever, name="dettatura-pannello", daemon=True).start()
            self.chiave = secrets.token_urlsafe(24)
            indirizzo = f"http://127.0.0.1:{self.srv.server_address[1]}/?t={self.chiave}"
        self._apri(indirizzo)
        return indirizzo

    def chiudi(self) -> None:
        if self.srv is not None:
            self.srv.shutdown()
            self.srv.server_close()


def _gestore(p: Pannello):
    azioni = {"/imposta": lambda d: {"ok": True, "imp": p.app.aggiorna(d)}, "/cerca": p.cerca, "/scarica": p.scarica, "/usa": p.usa, "/prova": p.prova}

    class Gestore(BaseHTTPRequestHandler):
        def log_message(self, *a) -> None:
            pass

        def _manda(self, codice: int, corpo: bytes = b"", tipo: str = "application/json", extra=()) -> None:
            self.send_response(codice)
            for k, v in (("Content-Type", f"{tipo}; charset=utf-8"), ("Content-Length", str(len(corpo))), ("Cache-Control", "no-store"),
                         ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                         ("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                          "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"), *extra):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(corpo)

        def _json(self, dati: dict, codice: int = 200) -> None:
            self._manda(codice, json.dumps(dati, ensure_ascii=False).encode())

        def _dentro(self) -> bool:
            """L'Host giusto (un dominio esterno può puntare a 127.0.0.1) e il biscotto di questa sessione."""
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_address[1]}":
                return False
            b = SimpleCookie(self.headers.get("Cookie", "")).get("dettatura")
            return b is not None and secrets.compare_digest(b.value, p.biscotto)

        def do_GET(self) -> None:
            u = urlparse(self.path)
            if u.path == "/" and "t" in parse_qs(u.query):  # la chiave nell'indirizzo vale una volta sola
                chiave, p.chiave = p.chiave, ""
                if chiave and secrets.compare_digest(parse_qs(u.query)["t"][0].encode(), chiave.encode()):
                    return self._manda(302, extra=(("Location", "/"), ("Set-Cookie", f"dettatura={p.biscotto}; HttpOnly; SameSite=Strict; Path=/")))
            if not self._dentro():
                return self._json({"ok": False, "motivo": "accesso"}, 403)
            if u.path == "/":
                return self._manda(200, PAGINA.read_bytes(), "text/html")
            if u.path == "/stato":
                return self._json(p.stato())
            return self._json({"ok": False}, 404)

        def do_POST(self) -> None:
            if not self._dentro() or self.headers.get("Origin") != f"http://127.0.0.1:{self.server.server_address[1]}":
                return self._json({"ok": False, "motivo": "accesso"}, 403)
            try:
                lungo = int(self.headers.get("Content-Length") or 0)
                dati = json.loads(self.rfile.read(lungo)) if 0 < lungo <= 400_000 else None
            except ValueError:
                dati = None
            azione = azioni.get(urlparse(self.path).path)
            if azione is None or not isinstance(dati, dict):
                return self._json({"ok": False, "motivo": "richiesta"}, 400)
            try:
                return self._json(azione(dati))
            except Exception as e:  # noqa: BLE001 — la pagina riceve sempre una risposta
                log.warning("pannello: %s", type(e).__name__)
                return self._json({"ok": False, "motivo": "errore"}, 500)

    return Gestore
