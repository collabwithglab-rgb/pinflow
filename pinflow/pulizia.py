"""pulizia pura del testo dettato e sostituzioni del dizionario."""
import re

__all__ = ["pulisci"]

_RE_URL = re.compile(r"(?:https?://|www\.)\S+|\b[\w.+-]+@[\w-]+\.[\w.-]+\b", re.IGNORECASE)
_RE_ESITAZIONE = re.compile(
    r"(?<!\w)(?:e+h+m+|u+h+m+|m{2,}|e+r+m+)(?!\w)(?:\s*[,;:.…]+)?",
    re.IGNORECASE,
)
_RE_DOPPIA_PAROLA = re.compile(r"\b([A-Za-zÀ-ÖØ-öø-ÿ]{2,})\s+\1\b", re.IGNORECASE)
# Italiano normale, non un inciampo: togliere il doppione cambierebbe il senso o il tono
_DOPPIE_VOLUTE = frozenset({
    "no", "sì", "si", "ma", "ciao", "molto", "piano", "così", "quasi", "via", "bene", "mai", "ora", "poco",
    "tanto", "subito", "forte", "presto", "bravo", "brava", "dai", "su", "pian", "man", "ah", "oh", "ha", "eh",
})


_RE_ESITAZIONE_EN = re.compile(r"(?<!\w)(?:u+m+|u+h+|h+m{2,})(?!\w)(?:\s*[,;:.…]+)?", re.IGNORECASE)  # in portoghese «um» è una parola
_DOPPIE_VOLUTE_EN = _DOPPIE_VOLUTE | {"that", "had", "very", "bye", "so", "really", "many", "yes", "now", "there", "well", "please", "far",
                                     "never", "more", "knock", "night", "hey", "yeah", "okay", "wait", "go", "come", "again"}


def _togli_doppie(testo: str, volute: frozenset) -> str:
    return _RE_DOPPIA_PAROLA.sub(lambda m: m.group(0) if m.group(1).lower() in volute else m.group(1), testo)


_RE_SPAZIO_PUNT = re.compile(r"\s+([,.;:!?])")


def _proteggi_url(testo: str) -> tuple[str, list[str]]:
    salvati: list[str] = []

    def _sost(m: re.Match) -> str:
        idx = len(salvati)
        salvati.append(m.group(0))
        return f"\x00URL{idx}\x00"

    return _RE_URL.sub(_sost, testo), salvati


def _ripristina_url(testo: str, salvati: list[str]) -> str:
    for idx, val in enumerate(salvati):
        testo = testo.replace(f"\x00URL{idx}\x00", val)
    return testo


def _applica_dizionario(testo: str, dizionario: list[dict] | tuple[dict, ...]) -> tuple[str, list[str]]:
    """Sostituisce le voci del dizionario a parole intere (più lunghe prima) proteggendo i rimpiazzi."""
    voci: list[tuple[str, str]] = []
    for v in dizionario or ():
        if not isinstance(v, dict):
            continue
        dico = str(v.get("dico") or "").strip()
        if not dico:
            continue
        scrivi = str(v.get("scrivi") or "").strip() or dico
        voci.append((dico, scrivi))
    voci.sort(key=lambda x: len(x[0]), reverse=True)

    rimpiazzi: list[str] = []
    for dico, scrivi in voci:
        pattern = re.compile(rf"(?<!\w){re.escape(dico)}(?!\w)", re.IGNORECASE)

        def _sub(m: re.Match, target: str = scrivi) -> str:
            i = len(rimpiazzi)
            rimpiazzi.append(target)
            return f"\x00DIZ{i}\x00"

        testo = pattern.sub(_sub, testo)
    return testo, rimpiazzi


def _ripristina_dizionario(testo: str, rimpiazzi: list[str]) -> str:
    for idx, val in enumerate(rimpiazzi):
        testo = testo.replace(f"\x00DIZ{idx}\x00", val)
    return testo


def _maiuscola_iniziale(testo: str) -> str:
    if not testo or testo.startswith("\x00"):
        return testo
    for i, ch in enumerate(testo):
        if ch.isalpha():
            return testo[:i] + ch.upper() + testo[i + 1 :]
        if ch.isdigit():
            return testo
    return testo


def pulisci(testo: str, dizionario: list[dict] | tuple[dict, ...] = (), attiva: bool = True, lingua: str = "it") -> str:
    """Pulisce esitazioni, parole duplicate, spazi e applica il dizionario."""
    t = re.sub(r"[\r\n]+", " ", testo or "").strip()
    if not t:
        return ""
    t, url_salvati = _proteggi_url(t)
    if attiva:
        t = _RE_ESITAZIONE.sub(" ", t)
        if lingua == "en":
            t = _RE_ESITAZIONE_EN.sub(" ", t)
        volute = _DOPPIE_VOLUTE_EN if lingua == "en" else _DOPPIE_VOLUTE
        # Ripetizioni consecutive (es. "che che", ma mai dentro una parola o numeri)
        precedente = None
        while precedente != t:
            precedente = t
            t = _togli_doppie(t, volute)
    t, rimpiazzi_diz = _applica_dizionario(t, dizionario)
    t = _RE_SPAZIO_PUNT.sub(r"\1", t)
    t = re.sub(r"\s{2,}", " ", t).strip()
    t = re.sub(r"^[,;:.]+\s*", "", t).strip()
    if attiva:
        t = _maiuscola_iniziale(t)
    t = _ripristina_dizionario(t, rimpiazzi_diz)
    t = _ripristina_url(t, url_salvati)
    return re.sub(r"\s{2,}", " ", t).strip()
