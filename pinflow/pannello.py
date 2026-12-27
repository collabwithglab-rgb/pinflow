"""mini dashboard: pagina locale nella finestra di PinFlow (finestra.py). Il server vive solo a pannello aperto."""
import json
import logging
import secrets
import subprocess
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from pinflow import (
    chiamate,
    chiamate_elenco,
    chiave,
    collega_agenti,
    collegamenti,
    estensione,
    finestra,
    impara,
    lingua,
    locale_ai,
    microfono,
    modelli_vista,
    parole_vista,
    rifai,
    ritratto,
    statistiche,
    stile_app,
)
from pinflow import motore as motore_whisper

__all__ = ["BATTITO_MAX_S", "Pannello", "vram", "voce_stato"]

log = logging.getLogger("pinflow")
CARTELLA = Path(__file__).resolve().parent
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
RITORNO_S = 2.5  # una pagina ricaricata torna in meno di un secondo
BATTITO_MAX_S = 90  # una finestra in secondo piano rallenta i timer: non chiudere troppo in fretta
TIPI = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8"}
FILE_PAGINA = {"/app": "pannello.html", "/pannello.css": "pannello.css", "/pannello.js": "pannello.js",
               "/lingua.js": "lingua.js", "/pannello_finestra.js": "pannello_finestra.js", "/pannello_agente.js": "pannello_agente.js", "/pannello_impara.js": "pannello_impara.js",
               "/pannello_modelli.js": "pannello_modelli.js", "/pannello_parole.js": "pannello_parole.js", "/pannello_rifai.js": "pannello_rifai.js", "/pannello_snippet.js": "pannello_snippet.js",
               "/pannello_stili.js": "pannello_stili.js"}


def vram(caldo: bool, dove: str, locale: bool, whisper_gb: float = 2.2) -> dict:
    """Memoria video in GB. Whisper è una stima dal modello in uso: Windows non dà il dato per processo."""
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=5, check=False, creationflags=NOWIN)
        usata, tetto = (int(x) / 1024.0 for x in r.stdout.splitlines()[0].split(","))
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return {"ok": False}
    whisper = whisper_gb if caldo and dove.startswith("cuda") else 0.0
    return {"ok": True, "usata": round(usata, 1), "tetto": round(tetto, 1), "whisper": round(whisper, 1),
            "altro": round(max(0.0, usata - whisper), 1), "nome_altro": "Modello locale e altre" if locale else "Altre app",
            "libera": round(max(0.0, tetto - usata), 1)}


def _cervelli() -> bytes:
    """Quello che la pagina deve sapere di un'aggiunta personale: i nomi dei cervelli, e se il motore è suo (allora la scheda Modelli non serve)."""
    suoi = {k: {"etichetta": c.etichetta, "descrizione": c.descrizione, "riservato": c.riservato} for k, c in estensione.attiva().cervelli.items()}
    return f"const CHIAVE_TUA={json.dumps(estensione.attiva().chiave_groq is not None)};const CERVELLI={json.dumps(suoi)},MOTORE_TUO={json.dumps(motore_whisper.esterno() is not None)};\n".encode()


def _nella_lingua(f: Path) -> bytes:
    """La pagina parte già nella lingua giusta: `lang` nell'HTML e la tabella davanti a lingua.js (vuota in italiano)."""
    corpo, ora = f.read_bytes(), lingua.corrente()
    if f.name == "pannello.html":
        return corpo.replace(b'<html lang="it"', f'<html lang="{ora}"'.encode(), 1)
    if f.name == "lingua.js":
        diz = lingua.tabella() if ora == "en" else {}
        return f"const LINGUA={json.dumps(ora)},DIZ={json.dumps(diz, ensure_ascii=False)};\n".encode() + _cervelli() + corpo
    return corpo


_MEMO: dict = {}  # (funzione, argomenti) ➜ (istante, valore): nvidia-smi e tasklist non vanno lanciati a ogni /stato (ogni 5 s)
MEMO_S = 30.0


def _memo(fn, *args):
    ora = time.monotonic()
    voce = _MEMO.get((fn, args))
    if voce is not None and ora - voce[0] < MEMO_S:
        return voce[1]
    valore = fn(*args)
    if len(_MEMO) > 16:
        _MEMO.clear()
    _MEMO[(fn, args)] = (ora, valore)
    return valore


def voce_stato(app) -> dict:
    """Tutto quello che serve alla pagina, senza i testi dettati."""
    motore = app._fn_stato_motore()
    audio = app.ultimo_audio
    return {
        "stato": app.stato,
        "motore": motore,
        "vram": _memo(vram, bool(motore.get("caldo")), str(motore.get("dove") or ""), _memo(locale_ai.acceso), motore_whisper.memoria_gb()),
        "statistiche": statistiche.riepilogo(app.file_statistiche),
        "riprova_secondi": round(float(audio["secondi"]), 1) if audio else 0,
    }


class Pannello:
    def __init__(self, app, percorso_edge: Path | None = None, popen=subprocess.Popen, fn_avvio=collegamenti.imposta_avvio) -> None:
        self.app, self.edge, self._popen, self.fn_avvio = app, percorso_edge, popen, fn_avvio
        self._finestra: subprocess.Popen | None = None  # il processo della nostra finestra; None se l'ha aperta un browser
        self.srv: ThreadingHTTPServer | None = None
        self.token, self.cookie = "", ""
        self.ultimo_battito = 0.0
        self.in_uscita = False  # la pagina se n'è andata: chiusa, o solo ricaricata?
        self._lock = threading.Lock()
        self.modelli = modelli_vista.ModelliVista(app)
        self.su_impostazioni = lambda: None  # avvia.py: accende o spegne il collegamento per gli agenti

    def apri(self) -> None:
        if self.in_uscita:  # riaperta un attimo dopo averla chiusa: la finestra di prima non c'è più
            self.chiudi()
        with self._lock:
            if self.srv is not None:
                self._davanti()
                return
            self.token, self.cookie = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
            self.srv = ThreadingHTTPServer(("127.0.0.1", 0), _crea_gestore(self))
            self.ultimo_battito = time.monotonic()
            threading.Thread(target=self.srv.serve_forever, name="pinflow-pannello", daemon=True).start()
            threading.Thread(target=self._guardia, name="pinflow-battito", daemon=True).start()
            url = f"http://127.0.0.1:{self.srv.server_address[1]}/?t={self.token}"
        cmd = finestra.comando_browser(url, self.edge) if self.edge else finestra.comando(url)
        try:
            proc = self._popen(cmd, creationflags=NOWIN, cwd=str(CARTELLA.parent))
            self._finestra = proc if "pinflow.finestra" in cmd else None
        except OSError:
            log.warning("pannello: finestra non partita", exc_info=True)
            self.chiudi()

    def _davanti(self) -> None:
        try:
            import win32gui

            nostra = win32gui.FindWindow(None, "PinFlow")
            if nostra:
                if win32gui.IsIconic(nostra):
                    win32gui.ShowWindow(nostra, 9)  # SW_RESTORE
                win32gui.SetForegroundWindow(nostra)
        except Exception:
            log.debug("pannello: non portato davanti", exc_info=True)

    def _guardia(self) -> None:
        with self._lock:
            srv = self.srv
            if srv is None:
                return
            ferma = self._ferma = threading.Event()
        while self.srv is srv and not ferma.wait(5):
            if time.monotonic() - self.ultimo_battito > BATTITO_MAX_S:
                self.chiudi()

    def congeda(self) -> None:
        """La pagina saluta anche quando viene ricaricata (F5, cambio di lingua): si chiude solo se non torna subito."""
        srv, self.in_uscita = self.srv, True

        def _verifica() -> None:
            if self.in_uscita and self.srv is srv:
                self.chiudi()

        t = threading.Timer(RITORNO_S, _verifica)
        t.daemon = True
        t.start()

    def chiudi(self) -> None:
        with self._lock:
            srv, self.srv, self.in_uscita = self.srv, None, False
            aperta, self._finestra = self._finestra, None
            ferma = getattr(self, "_ferma", None)
        if ferma is not None:
            ferma.set()
        if aperta is not None and aperta.poll() is None:  # senza l'app la finestra non serve a niente
            aperta.terminate()
        if srv is not None:
            self.app.prova_microfono(False)
            self.app.pausa_tasti = False
            threading.Thread(target=srv.shutdown, daemon=True).start()
            srv.server_close()


def _stessa_voce(voce: dict, quando) -> bool:
    """La riga vista dall'utente (per `quando`) è ancora quella in quella posizione? Senza `quando`: come prima (sì)."""
    if quando is None:
        return True
    try:
        return abs(float(voce.get("quando")) - float(quando)) <= 0.001
    except (TypeError, ValueError):
        return False


def _copia(app, dati: dict) -> bool:
    """«Copia» dalla cronologia: se è arrivata una dettatura nuova, la posizione non basta e non si copia la riga sbagliata."""
    try:
        i = int(dati.get("indice", -1))
    except (TypeError, ValueError):
        return False
    if dati.get("quando") is not None:
        with app._lock:
            elenco = list(app.dettature)
        if not 0 <= i < len(elenco) or not _stessa_voce(elenco[i], dati.get("quando")):
            return False
    return bool(app.copia(i, grezzo=True) if dati.get("grezzo") else app.copia(i))


def _modifica_dettatura(app, dati: dict) -> bool:
    try:
        i, nuovo = int(dati.get("indice", -1)), " ".join(str(dati.get("testo") or "").split())
    except (TypeError, ValueError):
        return False
    with app._lock:
        elenco = list(app.dettature)
        if not nuovo or len(nuovo) > 4000 or not 0 <= i < len(elenco) or not _stessa_voce(elenco[i], dati.get("quando")):
            return False
        vecchio = elenco[i]["testo"]
        elenco[i]["testo"] = nuovo
    impara.aggiungi(impara.da_modifica(vecchio, nuovo), app.impostazioni.get("dizionario") or ())
    return True


def _rifai(app, dati) -> dict:
    d = dati if isinstance(dati, dict) else {}
    try:
        return rifai.rifai(app, int(d.get("indice", -1)), float(d.get("quando")), d.get("motore") or None, d.get("stile") or None)
    except (TypeError, ValueError):
        return {"ok": False, "errore": "La cronologia è cambiata, riprova."}


def _decidi_parola(app, dati: dict) -> dict:
    id_ = str(dati.get("id") or "")
    if dati.get("azione") == "accetta":
        diz = impara.accetta(id_, app.impostazioni.get("dizionario") or ())
        if diz is None:
            return {"ok": False}
        return {"ok": True, "impostazioni": app.aggiorna_impostazioni({"dizionario": diz})}
    return {"ok": impara.rifiuta(id_), "impostazioni": app.impostazioni}


def _crea_gestore(p: Pannello):
    class Gestore(BaseHTTPRequestHandler):
        def log_message(self, *_):  # niente percorsi né testi nel log
            pass

        def _invia(self, codice: int, corpo: bytes, tipo: str = "application/json; charset=utf-8", extra=()) -> None:
            self.send_response(codice)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(corpo)

        def _json(self, dati, codice: int = 200) -> None:
            self._invia(codice, json.dumps(dati, ensure_ascii=False).encode("utf-8"))

        def _host_ok(self) -> bool:
            # Una pagina web qualsiasi può puntare a 127.0.0.1 tramite un dominio suo: l'Host lo smaschera
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_address[1]}"

        def _autorizzato(self) -> bool:
            c = SimpleCookie(self.headers.get("Cookie") or "").get("sessione")
            return self._host_ok() and c is not None and secrets.compare_digest(c.value, p.cookie)

        def do_GET(self):
            u = urlparse(self.path)
            if not self._host_ok():
                return self._json({"errore": "host"}, 403)
            if u.path == "/":  # il token dell'URL vale una volta sola e diventa un cookie
                t = parse_qs(u.query).get("t", [""])[0]
                if not p.token or not secrets.compare_digest(t, p.token):
                    return self._json({"errore": "token"}, 403)
                p.token = ""
                cookie = f"sessione={p.cookie}; HttpOnly; SameSite=Strict; Path=/"
                return self._invia(302, b"", extra=(("Set-Cookie", cookie), ("Location", "/app")))
            if not self._autorizzato():
                return self._json({"errore": "sessione"}, 403)
            p.ultimo_battito, p.in_uscita = time.monotonic(), False
            if u.path in FILE_PAGINA:
                f = CARTELLA / FILE_PAGINA[u.path]
                return self._invia(200, _nella_lingua(f), TIPI[f.suffix])
            if u.path == "/stato":
                return self._json(voce_stato(p.app))
            if u.path == "/impostazioni":
                return self._json(p.app.impostazioni)
            if u.path == "/app-chiamata":
                return self._json(chiamate.NOMI_APP)
            if u.path == "/stili-app":  # app viste in questa sessione + scelte dell'utente
                return self._json(stile_app.viste(p.app.impostazioni.get("stili_per_app")))
            if u.path == "/trascritti":
                return self._json(chiamate_elenco.elenco())
            if u.path == "/dettature":
                return self._json(rifai.elenco(p.app))
            if u.path == "/parole-imparate":
                return self._json(impara.elenco())
            if u.path == "/microfoni":
                return self._json(microfono.elenco_microfoni())
            if u.path == "/voci":  # voci installate per il menu dell'agente
                return self._json(p.app.voce.elenco())
            if u.path == "/parole":  # solo quando si apre la scheda «Parole»
                return self._json(parole_vista.vista(parole_vista.base(p.app)))
            if u.path == "/modelli":
                return self._json(p.modelli.stato())
            if u.path == "/agenti":
                return self._json({**collega_agenti.stato(), "groq": chiave.presente()})
            if u.path == "/ritratto":
                return self._json(ritratto.stato())
            if u.path == "/livello":
                return self._json({"rms": p.app.rms})
            return self._json({}, 404)

        def do_POST(self):
            if not self._autorizzato():
                return self._json({"errore": "sessione"}, 403)
            p.ultimo_battito, p.in_uscita = time.monotonic(), False
            try:
                n = min(int(self.headers.get("Content-Length") or 0), 256_000)
                dati = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self._json({"errore": "json"}, 400)
            if self.path == "/impostazioni":
                prima = p.app.impostazioni.get("avvio")
                salvate = p.app.aggiorna_impostazioni(dati if isinstance(dati, dict) else {})
                if salvate.get("avvio") != prima:  # l'interruttore mostra sempre come stanno davvero le cose
                    vero = p.fn_avvio(bool(salvate.get("avvio")))
                    if vero != salvate.get("avvio"):
                        salvate = p.app.aggiorna_impostazioni({"avvio": vero})
                p.su_impostazioni()
                return self._json(salvate)
            if self.path.startswith("/modelli/"):
                return self._json(p.modelli.azione(self.path.rsplit("/", 1)[1], dati if isinstance(dati, dict) else {}))
            if self.path == "/agenti/collega":
                return self._json(collega_agenti.collega(str(dati.get("chi") or "")))
            if self.path == "/groq-chiave":
                return self._json({"ok": chiave.salva_groq(dati.get("valore") or ""), "presente": chiave.presente()})
            if self.path == "/trascritti/apri":
                return self._json({"ok": chiamate_elenco.apri(dati.get("nome"))})
            if self.path == "/riprova":
                return self._json({"ok": p.app.riprova(da_pannello=True)})
            if self.path == "/copia":
                return self._json({"ok": _copia(p.app, dati)})
            if self.path == "/microfono":
                p.app.prova_microfono(bool(dati.get("accendi")))
                return self._json({"ok": True})
            if self.path == "/voce-prova":  # pulsante «Prova»
                return self._json({"ok": p.app.voce.prova(str(dati.get("nome") or "") or None)})
            if self.path == "/cattura":
                p.app.pausa_tasti = bool(dati.get("attiva"))
                if not p.app.pausa_tasti:  # il tasto riparte pulito, anche se la cattura è stata annullata
                    p.app.tasto.imposta(p.app.impostazioni["tasto"], p.app.impostazioni["modo"])
                return self._json({"ok": True})
            if self.path == "/dettature/modifica":  # voce della cronologia corretta a mano ➜ proposte, mai testi nei log
                return self._json({"ok": _modifica_dettatura(p.app, dati)})
            if self.path == "/dettature/rifai":  # altro motore o altro stile; il risultato va negli appunti
                return self._json(_rifai(p.app, dati))
            if self.path == "/parole-imparate":  # ✓ entra nel dizionario con lo stesso salvataggio, ✗ la scarta per sempre
                return self._json(_decidi_parola(p.app, dati))
            if self.path == "/ritratto":  # modello locale, mai acceso da qui
                return self._json(ritratto.avvia(parole_vista.base(p.app)))
            if self.path == "/ritratto/apri":
                return self._json({"ok": ritratto.apri(parole_vista.base(p.app))})
            if self.path == "/chiudi":
                self._json({"ok": True})
                return p.congeda()
            return self._json({}, 404)

    return Gestore
