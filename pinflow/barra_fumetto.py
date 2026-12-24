"""il fumetto con le ultime parole sopra (o sotto) la pillola. Qui solo la logica, senza Windows.

Il motore manda le ultime parole trascritte a ogni pausa (al più ogni 0,6 s). `FumettoBarra` le dispone a capo, fa nascere
in dissolvenza solo quelle davvero nuove (la finestra scorre: le parole già viste non rinascono, nemmeno se Whisper cambia
solo punteggiatura o maiuscole) e dice cosa disegnare a ogni fotogramma."""
import math
from collections.abc import Callable

__all__ = ["ALTEZZA_FUMETTO", "CORPO", "FumettoBarra", "LARGO_MAX", "MAX_RIGHE", "PAD_X", "PAD_Y", "RAGGIO", "RIGA", "STACCO", "ancoraggio"]

LARGO_MAX, PAD_X, PAD_Y = 480.0, 14.0, 8.0  # più largo e 4 righe, col ritmo dell'utente 3 righe da 420 non bastavano
RIGA, CORPO, STACCO, MAX_RIGHE, RAGGIO = 19.0, 13.0, 8.0, 4, 16.0
ALTEZZA_FUMETTO = 215  # tela logica nel modo agente: pillola a y = 215 - 65 = 150, sopra restano 150 - 19 - 8 - 92 = 31 px per l'ombra
PUNTINI = "…"
ALFA_PUNTINI, ALFA_VECCHIA, ULTIME_VIVE = 0.55, 0.55, 8
DURATA_NASCITA, SFASAMENTO, SALTO_NASCITA = 0.2, 0.05, 3.0  # entrata più svelta (era 0,3 s, sfasate 0,08)
MAX_SFASATURA = 0.15
TAU_BOX, DURATA_BOX = 0.08, 0.2


def _chiave(parola: str) -> str:
    """«nove,» e «Nove.» sono la stessa parola: cambia solo la punteggiatura di Whisper, non deve rinascere."""
    return parola.strip(".,;:!?…\"'«»()").lower() or parola


def ancoraggio(h_box: float, h_pillola: float, ancora: float) -> float:
    """Cima del box rispetto al centro della pillola: ancora -1 = barra in basso, box sopra; +1 = box sotto."""
    if ancora < 0:
        return -h_pillola / 2.0 - STACCO - h_box
    return h_pillola / 2.0 + STACCO


class _Parola:
    __slots__ = ("att", "fissa", "nasce", "testo")

    def __init__(self, testo: str, nasce: float, fissa: float | None = None) -> None:
        self.testo, self.nasce, self.fissa = testo, nasce, fissa
        self.att = 1.0  # 1 = piena, ALFA_VECCHIA = scolorita (si muove piano verso il bersaglio)


class FumettoBarra:
    def __init__(self, misura: Callable[[str], float]) -> None:
        self._misura = misura
        self._cache: dict[str, float] = {}
        self._spazio: float | None = None
        self._parole: list[_Parola] = []  # solo parole vere, senza i puntini
        self._puntini = False
        self._righe: list[list[_Parola]] = []
        self._larghe: list[float] = []
        self._sporco = False
        self._t = 0.0
        self._attivo = False
        self._alfa = 0.0
        self._w = self._h = 0.0

    def _larg(self, parola: str) -> float:
        if parola not in self._cache:
            self._cache[parola] = self._misura(parola)
        return self._cache[parola]

    def _largo_spazio(self) -> float:
        if self._spazio is None:
            self._spazio = max(1.0, self._misura("a a") - 2.0 * self._misura("a"))
        return self._spazio

    def imposta(self, testo: str) -> None:
        """Testo nuovo dal motore (ultime parole, a volte con «… » davanti). Da fermo (barra non in agente) si ignora."""
        if not self._attivo:
            return
        nuove = testo.split()
        puntini = bool(nuove) and nuove[0] == PUNTINI
        if puntini:
            nuove = nuove[1:]
        vecchie = [p.testo for p in self._parole]
        kv, kn = [_chiave(t) for t in vecchie], [_chiave(t) for t in nuove]
        migliore, lung = 0, 0
        for s in range(len(vecchie) + 1):  # spostamento che tiene più parole in comune
            n = 0
            while s + n < len(kv) and n < len(kn) and kv[s + n] == kn[n]:
                n += 1
            if n > lung:
                migliore, lung = s, n
        tenute = self._parole[migliore:migliore + lung]
        for p, t in zip(tenute, nuove):
            p.testo = t  # stessa parola, scritta come l'ultima volta (il disegno si rifà con `_sporco`)
        nuovi = nuove[lung:]
        passo = min(SFASAMENTO, MAX_SFASATURA / max(1, len(nuovi)))  # un blocco lungo si accende tutto entro MAX_SFASATURA
        for k, t in enumerate(nuovi):
            tenute.append(_Parola(t, self._t + k * passo))
        if [p.testo for p in tenute] == vecchie and puntini == self._puntini:
            return
        self._parole, self._puntini, self._sporco = tenute, puntini, True

    def _disponi(self) -> None:
        sp = self._largo_spazio()
        massimo = LARGO_MAX - 2.0 * PAD_X
        righe: list[list[_Parola]] = [[]]
        larghe = [0.0]
        elenco = ([_Parola(PUNTINI, 0.0, ALFA_PUNTINI)] if self._puntini else []) + self._parole
        for p in elenco:
            w = self._larg(p.testo)
            if righe[-1] and larghe[-1] + sp + w > massimo:
                righe.append([])
                larghe.append(0.0)
            larghe[-1] += (sp if righe[-1] else 0.0) + w
            righe[-1].append(p)
        self._righe, self._larghe = righe[-MAX_RIGHE:], larghe[-MAX_RIGHE:]
        if not self._parole:
            self._righe, self._larghe = [], []
        self._sporco = False

    def passo(self, dt: float, attivo: bool) -> dict | None:
        if attivo and not self._attivo:  # nuova pressione: mai far rivedere la domanda precedente
            self._parole, self._puntini, self._righe, self._larghe = [], False, [], []
            self._alfa = 0.0
        self._attivo = attivo
        self._t += dt
        if self._sporco:
            self._disponi()
        voglio = 1.0 if (attivo and self._righe) else 0.0
        self._alfa = max(0.0, min(1.0, self._alfa + (dt / DURATA_BOX if voglio else -dt / DURATA_BOX)))
        if self._alfa < 0.01 and not voglio:
            if not attivo:
                self._parole, self._puntini, self._righe, self._larghe = [], False, [], []
            self._w = self._h = 0.0
            return None
        if not self._righe:
            return None
        bw = max(self._larghe) + 2.0 * PAD_X
        bh = len(self._righe) * RIGA + 2.0 * PAD_Y
        if self._w <= 0.0:  # prima apparizione: nessuna crescita da zero
            self._w, self._h = bw, bh
        else:
            k = 1.0 - math.exp(-dt / TAU_BOX)
            self._w += (bw - self._w) * k
            self._h += (bh - self._h) * k
        sp = self._largo_spazio()
        n_tot = len(self._parole)
        vive_da = n_tot - ULTIME_VIVE
        out: list[list[tuple[str, float, float, float]]] = []
        idx = 0
        for i, riga in enumerate(self._righe):
            x = (self._w - self._larghe[i]) / 2.0
            y0 = PAD_Y + i * RIGA
            parole = []
            for p in riga:
                if p.fissa is not None:
                    a, dy = p.fissa, 0.0
                else:
                    bers = ALFA_VECCHIA if idx < vive_da else 1.0
                    p.att += (bers - p.att) * (1.0 - math.exp(-dt / 0.15))
                    e = max(0.0, min(1.0, (self._t - p.nasce) / DURATA_NASCITA))
                    e = 1.0 - (1.0 - e) ** 2
                    a, dy = e * p.att, (1.0 - e) * SALTO_NASCITA
                    idx += 1
                parole.append((p.testo, x, y0 + dy, a))
                x += self._larg(p.testo) + sp
            out.append(parole)
        return {"alfa": self._alfa, "w": self._w, "h": self._h, "righe": out}
