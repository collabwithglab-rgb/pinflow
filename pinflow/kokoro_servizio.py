"""worker Kokoro (voce neurale locale), gira nell'ambiente a parte creato da `python -m pinflow voci`, mai nel processo dell'app.

Carica `KPipeline` UNA volta, poi legge da stdin una richiesta JSON per riga: {"testo": ..., "voce": "im_nicola"} oppure
{"ferma": true}. Sintetizza frase per frase (24 kHz, float32) e manda i campioni a ffplay (PCM su stdin): la prima frase suona
mentre le altre si calcolano. Ogni riga in arrivo interrompe la lettura in corso (numero di «generazione» + kill di ffplay).
Il lettore di stdin parte dopo il caricamento del modello (vedi `main`).
Su stdout scrive "pronto", "inizio", "fine" (mai testi). Esce da solo dopo `INATTIVO_S` senza richieste o con stdin chiuso.
"""
import json
import queue
import subprocess
import sys
import threading

__all__ = ["INATTIVO_S", "analizza_riga", "comando_player"]

INATTIVO_S = 600
HZ = 24000
_stato = {"gen": 0, "proc": None}
_lock = threading.Lock()


def analizza_riga(riga: str) -> tuple[str, dict] | None:
    """Una riga del protocollo ➜ ("ferma", {}) | ("parla", {"testo", "voce"}) | None se non valida."""
    try:
        d = json.loads(riga)
    except ValueError:
        return None
    if not isinstance(d, dict):
        return None
    if d.get("ferma") is True:
        return "ferma", {}
    testo, voce = d.get("testo"), d.get("voce")
    if isinstance(testo, str) and testo.strip() and isinstance(voce, str) and voce.strip():
        return "parla", {"testo": testo, "voce": voce.strip()}
    return None


def comando_player() -> list[str]:
    return ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", "-f", "f32le", "-ar", str(HZ), "-ch_layout", "mono", "-i", "pipe:0"]


def _interrompi() -> int:
    with _lock:
        _stato["gen"] += 1
        proc, _stato["proc"] = _stato["proc"], None
        gen = _stato["gen"]
    if proc is not None and proc.poll() is None:
        try:
            proc.kill()
        except OSError:
            pass
    return gen


def _lettore(coda: queue.Queue) -> None:
    for riga in sys.stdin:
        azione = analizza_riga(riga)
        if azione is None:
            continue
        gen = _interrompi()
        if azione[0] == "parla":
            coda.put((gen, azione[1]))
    coda.put(None)  # stdin chiuso: l'app è uscita
    _interrompi()


def _legge(pipeline, gen: int, testo: str, voce: str) -> None:
    proc = subprocess.Popen(comando_player(), stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    with _lock:
        if _stato["gen"] != gen:  # una nuova riga è già arrivata
            proc.kill()
            return
        _stato["proc"] = proc
    print("inizio", flush=True)
    try:
        for _g, _p, audio in pipeline(testo, voice=voce, speed=1.0):
            if _stato["gen"] != gen:
                return
            campioni = audio.numpy() if hasattr(audio, "numpy") else audio
            proc.stdin.write(campioni.astype("float32").tobytes())
            proc.stdin.flush()
        proc.stdin.close()
        proc.wait()
    except (OSError, ValueError):  # ffplay ucciso da una nuova riga
        pass
    finally:
        print("fine", flush=True)


def main() -> None:
    coda: queue.Queue = queue.Queue()
    from kokoro import KPipeline

    linee = {"i": KPipeline(lang_code="i", repo_id="hexgrad/Kokoro-82M")}

    def linea(voce: str):  # la prima lettera della voce è la lingua: i italiano, a inglese americano
        if voce[0] not in linee:
            linee[voce[0]] = KPipeline(lang_code=voce[0], repo_id="hexgrad/Kokoro-82M", model=linee["i"].model)
        return linee[voce[0]]

    # il lettore parte DOPO il caricamento: un thread fermo su sys.stdin durante l'import di torch lo rallenta da 15 s a oltre
    # 90 s (misurato 17/11). Le righe arrivate nel frattempo restano nella pipe; vale l'ultima (numero di generazione).
    threading.Thread(target=_lettore, args=(coda,), daemon=True).start()
    print("pronto", flush=True)
    while True:
        try:
            voce = coda.get(timeout=INATTIVO_S)
        except queue.Empty:
            break
        if voce is None:
            break
        gen, richiesta = voce
        if gen == _stato["gen"]:
            _legge(linea(richiesta["voce"]), gen, richiesta["testo"], richiesta["voce"])
    _interrompi()


if __name__ == "__main__":
    main()
