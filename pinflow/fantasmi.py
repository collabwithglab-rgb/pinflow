"""toglie le «parole fantasma» che Whisper mette in fondo alla dettatura.

Con gli hotwords faster-whisper mette nel prompt «testo precedente» del modello le parole del dizionario e poi il prompt
iniziale (`<|startofprev|> Acme Kafka Python Obsidian Ciao, controlla il documento…`). Su un finale debole (fiato,
borbottio, voce che si spegne) il modello a volte ripete quel prompt: «… in orario? Acme Kafka Python Obsidian» (dal
vivo, 13/12), «Kafka Python Obsidian», «Acme, la punteggiatura corretta.» (banco sul processore, 13/12).
Si toglie SOLO in fondo:
  1. i segmenti finali fatti solo di parole del prompt (calde anche storpiate: «Kafca», «Pyton») quando il segmento è
     debole (avg_logprob <= -0,7: il parlato vero misurato sta sopra -0,51) o ricalca il prompt (2+ parole calde di fila
     nel loro ordine, o 4+ parole del prompt di fila);
  2. dentro l'ultimo segmento, una coda di 2+ parole calde nel loro ordine dopo un punto, un «?» o un «!».
Una parola calda detta davvero (nella frase, o sola ma con segnale buono) resta. Solo libreria standard.
"""
import difflib
import re
import unicodedata
from types import SimpleNamespace

__all__ = ["MIN_ECO", "MIN_SIMILE", "SOGLIA_LOGPROB", "SOGLIA_NO_SPEECH", "solo_calde", "togli"]

SOGLIA_NO_SPEECH = 0.5  # difesa: col VAD e il prompt vale 0,000 su tutti i 478 segmenti misurati, veri e inventati
SOGLIA_LOGPROB = -0.7   # parlato vero da -0,508 a -0,012; invenzioni sui finali mediana -0,640, fantasmi -0,85…-0,92
MIN_SIMILE = 0.75       # «Pyton»/«Python» 0,75, «quel»/«Python» 0,5
MIN_ECO = 4             # parole del prompt di fila che bastano da sole («Il documento e scrivi con…»)
_PAROLA = re.compile(r"\w+")
_FINE_FRASE = ".?!…"
_CAMPI = ("id", "seek", "start", "end", "tokens", "avg_logprob", "compression_ratio", "no_speech_prob", "temperature")


def _norm(testo: str) -> str:
    return unicodedata.normalize("NFKD", str(testo or "")).encode("ascii", "ignore").decode().lower()


def _sequenza(calde, prompt: str = "") -> list[tuple[str, bool]]:
    """Il prompt come lo vede il modello: (parola, è calda), prima le calde e poi il prompt iniziale."""
    out = [(_norm(c).strip(), True) for c in (calde or ()) if str(c).strip()]
    return out + [(p, False) for p in _PAROLA.findall(_norm(prompt))]


def _posizioni(parola: str, seq: list[tuple[str, bool]]) -> set[int]:
    p = _norm(parola)
    return {j for j, (v, calda) in enumerate(seq)
            if p == v or (calda and len(p) >= 4 and difflib.SequenceMatcher(None, p, v).ratio() >= MIN_SIMILE)}


def _ricalca(parole: list[str], seq: list[tuple[str, bool]]) -> bool:
    """Le parole ripetono un tratto del prompt di fila: 2+ tutte calde, oppure MIN_ECO+ qualsiasi."""
    pos = [_posizioni(w, seq) for w in parole]
    if len(parole) < 2 or not all(pos):
        return False
    for j in pos[0]:
        if all(j + k in pos[k] for k in range(len(parole))):
            if len(parole) >= MIN_ECO or all(seq[j + k][1] for k in range(len(parole))):
                return True
    return False


def solo_calde(testo: str, calde) -> bool:
    """Il testo è fatto solo di parole calde (più punteggiatura e spazi)."""
    seq, parole = _sequenza(calde), _PAROLA.findall(str(testo or ""))
    return bool(parole) and all(_posizioni(w, seq) for w in parole)


def _debole(s) -> bool:
    return (float(getattr(s, "no_speech_prob", 0.0) or 0.0) >= SOGLIA_NO_SPEECH
            or float(getattr(s, "avg_logprob", 0.0) or 0.0) <= SOGLIA_LOGPROB)


def _senza_coda(s, calde: list[tuple[str, bool]]):
    """L'ultimo segmento senza la coda di parole calde che ricalca il dizionario, o None se non ce n'è una."""
    testo = str(getattr(s, "text", "") or "")
    trovate = list(_PAROLA.finditer(testo))
    k = len(trovate)
    while k > 0 and _posizioni(trovate[k - 1].group(), calde):
        k -= 1
    coda = trovate[k:]
    if k == 0 or not _ricalca([m.group() for m in coda], calde):
        return None
    resta = testo[: coda[0].start()].rstrip()
    if not resta or resta[-1] not in _FINE_FRASE:
        return None
    parole = list(getattr(s, "words", None) or [])
    tolte = 0
    while parole and tolte < len(coda) and solo_calde(getattr(parole[-1], "word", ""), [c for c, _ in calde]):
        tolte += len(_PAROLA.findall(parole.pop().word))
    fine = parole[-1].end if parole else getattr(s, "end", 0.0)
    campi = {c: getattr(s, c, None) for c in _CAMPI}
    return SimpleNamespace(**{**campi, "text": resta, "words": parole or None, "end": fine})


def togli(segmenti, calde, prompt: str = "") -> list:
    """I segmenti di Whisper senza le parole fantasma in fondo. Senza parole calde né prompt: invariati."""
    segs, seq = list(segmenti), _sequenza(calde, prompt)
    if not seq:
        return segs
    while segs:
        s = segs[-1]
        parole = _PAROLA.findall(str(getattr(s, "text", "") or ""))
        if parole and all(_posizioni(w, seq) for w in parole):
            if _debole(s) or _ricalca(parole, seq):
                segs.pop()
                continue
            break
        nuovo = _senza_coda(s, [v for v in seq if v[1]])
        if nuovo is not None:
            segs[-1] = nuovo
        break
    return segs
