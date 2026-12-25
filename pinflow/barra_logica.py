"""logica pura della barra: molla, onda, stati e movimenti. Stessi numeri di anteprima.html."""
import math
from collections.abc import Callable

from pinflow.barra_agente import BLOCCATO, CHIP_X, Chip, configura_agente, larghezza_chip
from pinflow.barra_passi import Passi
from pinflow.barra_scheda import LARGO, Scheda
from pinflow.lingua import t

__all__ = ["STATI_CHIAMATA", "ALTEZZA", "ALTEZZA_CHIAMATA", "LARGO_SI", "MARGINE_SI", "TEL_X", "K_MOLLA", "C_MOLLA", "N_BARRETTE", "STATI_BARRA", "Modello", "Molla", "Onda", "livello_voce",
           "configura"]

K_MOLLA, C_MOLLA = 220.0, 22.0
ATTACCO, RILASCIO = 0.38, 0.13
N_BARRETTE, ALTEZZA = 13, 38
ALTEZZA_CHIAMATA, LARGO_SI, MARGINE_SI, TEL_X = ALTEZZA, 44.0, 4.0, 68.0  # è la barra di sempre, stessa altezza
STATI_BARRA = ("off", "ascolto", "bloccato", "muto", "attesa", "freddo", "gpu", "scritto", "appunti", "vuoto", "fallita",
               "chiamata", "registro", "trascrivo", "salvato", "agente", "pensa", "scheda")
STATI_CHIAMATA = ("chiamata", "registro", "trascrivo", "salvato")
_ATTESE = ("attesa", "freddo", "gpu", "muto")
_TESTI = {
    "muto": "Non ti sento",
    "freddo": "Avvio",
    "gpu": "Prova in corso, uso il processore",
    "appunti": "Testo negli appunti",
    "vuoto": "Nessuna parola",
    "fallita": "Non riuscita",
    "chiamata": "Registro?",
    "trascrivo": "Trascrivo",
    "salvato": "Salvato",
    "pensa": "Penso",
}
_TAU_ALFA = 0.07  # come le dissolvenze da 0,22 s della preview
_H60, _DT_MAX = 1.0 / 60.0, 0.1  # G2: un fotogramma dell'anteprima; oltre 0,1 s (PC fermo un attimo) l'onda non recupera


class Molla:
    """Molla fisica del secondo ordine. Passi piccoli: resta stabile anche se un fotogramma arriva in ritardo."""

    def __init__(self, valore: float = 0.0, k: float = K_MOLLA, c: float = C_MOLLA) -> None:
        self.x = self.bersaglio = float(valore)
        self.v = 0.0
        self.k, self.c = float(k), float(c)

    def passo(self, dt: float) -> float:
        dt = min(0.05, max(0.001, float(dt)))
        n = max(1, math.ceil(dt / 0.004))
        h = dt / n
        for _ in range(n):
            self.v += (self.k * (self.bersaglio - self.x) - self.c * self.v) * h
            self.x += self.v * h
        return self.x

    def ferma(self, eps: float = 0.05) -> bool:
        return abs(self.bersaglio - self.x) <= eps and abs(self.v) <= eps


def livello_voce(rms: float) -> float:
    """Da RMS a 0..1 in scala di decibel, come sente l'orecchio: da -50 dB (silenzio) a -15 dB (voce forte)."""
    if rms <= 0.0:
        return 0.0
    return max(0.0, min(1.0, (20.0 * math.log10(rms) + 50.0) / 35.0))


def _per_tempo(f: float, h: float) -> float:
    """Il fattore `f` di un fotogramma a 60 al secondo, per un passo di `h` secondi: stessa costante di tempo."""
    return f if h == _H60 else 1.0 - (1.0 - f) ** (h * 60.0)


class Onda:
    """Le 13 barrette. Attacco veloce e rilascio lento; in attesa diventano un'onda piccola che scorre al centro.

    G2 (): i numeri sono quelli di un fotogramma a 60 al secondo (anteprima.html). Con fotogrammi più lunghi
    (20 al secondo in «Registro») il passo si divide in sottopassi da 1/60 s, con l'orologio dell'onda al loro istante:
    a parità di tempo e di voce le barrette sono le stesse a 60 e a 20."""

    def __init__(self) -> None:
        self.h = [0.0] * N_BARRETTE
        self.op = [1.0] * N_BARRETTE
        self.lv = 0.0

    def passo(self, stato: str, rms: float, ts_ms: float, dt: float = _H60) -> list[tuple[float, float]]:
        dt = min(_DT_MAX, max(0.0, float(dt)))
        n = max(1, math.ceil(dt / _H60 - 1e-6))
        h = dt / n
        for j in range(n - 1, -1, -1):  # la voce si legge una volta a fotogramma: vale per tutti i sottopassi
            self._sottopasso(stato, rms, ts_ms - j * h * 1000.0, h)
        return [(3.0 + 23.0 * min(1.0, a * 1.5), max(0.0, min(1.0, o))) for a, o in zip(self.h, self.op, strict=True)]

    def _sottopasso(self, stato: str, rms: float, ts_ms: float, h: float) -> None:
        attiva = stato in ("ascolto", "bloccato", "registro", "agente")
        attesa = stato in _ATTESE
        su, giu, fo = _per_tempo(ATTACCO, h), _per_tempo(RILASCIO, h), _per_tempo(0.16, h)
        self.lv += ((livello_voce(rms) if attiva else 0.0) - self.lv) * _per_tempo(0.3, h)
        for i in range(N_BARRETTE):
            c = abs(i - (N_BARRETTE - 1) / 2.0)
            inv = math.exp(-(c * c) / 18.0)
            osc = 0.55 + 0.45 * math.sin(ts_ms / 95.0 + i * 1.9) * math.sin(ts_ms / 230.0 - i * 0.8)
            t = 0.1 + 0.26 * math.sin(ts_ms / 190.0 - i * 0.75) ** 2 if attesa else self.lv * inv * osc
            self.h[i] += (t - self.h[i]) * (su if t > self.h[i] else giu)
            self.op[i] += ((0.0 if attesa and c > 2 else 1.0) - self.op[i]) * fo


def configura(stato: str, messaggio: str, misura: Callable[[str], float], cervello: str = "") -> dict:
    """Larghezza della pillola, posizione dell'onda e pezzi visibili per ogni stato."""
    testo = "" if stato == "agente" else t(messaggio or _TESTI.get(stato, ""))
    lt = 2.0 * math.ceil(misura(testo) / 2.0) if testo else 0.0  # pari: il bordo cade su un pixel intero e le lettere non si sfocano
    cfg = {"w": 44.0, "onda": True, "onda_x": None, "msg_x": 18.0, "punti_x": 0.0, "h": float(ALTEZZA), "testo": testo, "pezzi": (),
           "tm_dx": 67.0, "chip": 0.0}
    if stato == "ascolto":
        cfg["w"] = 120.0
    elif stato == "bloccato":
        cfg.update(w=214.0, onda_x=94.0, pezzi=("x", "s", "tm"))
    elif stato == "attesa":
        cfg["w"] = 76.0
    elif stato == "muto":
        cfg.update(w=lt + 70.0, onda_x=27.0, msg_x=52.0, pezzi=("m",))
    elif stato == "freddo":  # testo e tre pallini che aspettano con te, senza promettere un tempo
        cfg.update(w=lt + 62.0, onda=False, punti_x=lt + 25.0, pezzi=("m", "d"))
    elif stato == "gpu":
        cfg.update(w=lt + 72.0, onda_x=30.0, msg_x=56.0, pezzi=("m",))
    elif stato in ("appunti", "vuoto"):
        cfg.update(w=lt + 36.0, onda=False, pezzi=("m",))
    elif stato == "fallita":  # Riprova solo col messaggio vuoto, cioè quando l'app ha un audio da rifare (app._imposta_stato)
        cfg.update(w=lt + (36.0 if messaggio else 106.0), onda=False, pezzi=("m",) if messaggio else ("m", "r"))
    elif stato == "chiamata":  # icona, pallini, cornetta, scritta e Sì
        cfg.update(w=94.0 + lt + 10.0 + LARGO_SI + MARGINE_SI, onda=False, msg_x=94.0, punti_x=46.0,
                   h=float(ALTEZZA_CHIAMATA), pezzi=("m", "d", "c", "ic", "xc"))
    elif stato == "registro":  # icona, onda, tempo e stop: la X butta via tutto
        cfg.update(w=190.0, onda_x=82.0, h=float(ALTEZZA_CHIAMATA), pezzi=("ic", "xc", "s", "tm"))
    elif stato == "trascrivo":
        cfg.update(w=48.0 + lt + 44.0, onda=False, msg_x=48.0, punti_x=48.0 + lt + 7.0, h=float(ALTEZZA_CHIAMATA),
                   pezzi=("m", "d", "ic"))
    elif stato == "salvato":
        apri = 2.0 * math.ceil(misura("Apri") / 2.0)
        cfg.update(w=68.0 + lt + 14.0 + apri + 16.0, onda=False, msg_x=68.0, h=float(ALTEZZA_CHIAMATA), pezzi=("m", "ic", "ap"))
    elif stato == "scritto":
        cfg.update(w=52.0, onda=False, pezzi=("k",))
    elif stato in ("agente", "pensa"):  # chip del cervello, poi onda e tempo oppure «Penso»
        cfg.update(configura_agente(stato, cervello, lt, misura, messaggio == BLOCCATO))
    return cfg


# G2 (): anche «Registro» e «Penso», ora che barrette, pallini e dissolvenze seguono il tempo e non i fotogrammi
STATI_QUASI_FERMI = ("chiamata", "registro", "pensa")


class Modello:
    """Tutto ciò che si muove nella barra. Non sa nulla di Windows: dà i numeri di ogni fotogramma."""

    def __init__(self, misura: Callable[[str], float]) -> None:
        self.misura = misura
        self.stato, self.testo = "off", ""
        self.w, self.vis, self.h = Molla(44.0), Molla(0.0), Molla(float(ALTEZZA))
        self.icona = ""
        self.blocco = False  # «agente» con la registrazione bloccata: ✕ e stop cliccabili
        self.onda_x = Molla(22.0)
        self.chip = Chip()
        self.chip_m = Molla(CHIP_X)  # 6 px nella pillola, 14 nella scheda
        self.chip_dx = Molla(0.0)  # quanto il chip scorre a destra per far posto alla ✕ (registrazione bloccata)
        self.scheda: Scheda | None = None
        self.misure: tuple = (None, None)  # misure vere di risposta e piè di pagina: le mette la barra
        self.ancora = -1.0  # -1 la scheda cresce verso l'alto (barra in basso), +1 verso il basso
        self.fumetto = None  # barra_fumetto.FumettoBarra, lo mette la barra (serve il font vero per l'a capo)
        self.passi = Passi(misura)  # domanda e passi, si vedono col mouse sopra «Penso»
        self.sopra = False  # il mouse è sulla pillola: lo scrive la barra ogni fotogramma
        self.onda = Onda()
        self.alfa = 0.0
        self.pezzi = dict.fromkeys(("onda", "x", "s", "tm", "m", "r", "k", "d", "c", "ic", "xc", "ap", "chip", "sc"), 0.0)
        self.cfg = configura("off", "", misura)
        self.t_stato = 0.0

    def imposta(self, stato: str, messaggio: str = "", icona: str = "", cervello: str = "", verso: int = 0,
                dati: dict | None = None) -> None:
        self.stato = stato
        if icona:
            self.icona = icona
        self.chip.imposta(cervello, verso)
        self.cfg = configura(stato, messaggio, self.misura, self.chip.cervello)
        if stato == "scheda":  # la risposta; senza dati nuovi (frecce a scheda aperta) resta quella di prima
            if dati is not None or self.scheda is None:
                self.scheda = Scheda({**(dati or {}), "cervello": self.chip.cervello}, self.misura, *self.misure)
            self.cfg.update(w=LARGO, h=self.scheda.h, onda=False, chip=larghezza_chip(self.chip.cervello, self.misura),
                            pezzi=("chip", "sc"))
        self.blocco = stato == "agente" and messaggio == BLOCCATO
        self.chip_m.bersaglio = 14.0 if stato == "scheda" else CHIP_X
        self.chip_dx.bersaglio = 30.0 if self.blocco else 0.0  # ✕ a sinistra del chip
        self.w.bersaglio, self.h.bersaglio = self.cfg["w"], self.cfg["h"]
        self.vis.bersaglio = 0.0 if stato == "off" else 1.0
        if self.cfg["testo"]:
            self.testo = self.cfg["testo"]  # durante la dissolvenza in uscita resta il testo di prima
        self.t_stato = 0.0

    def evento(self, d: dict) -> None:
        """Dall'app tra un fotogramma e l'altro: parole del fumetto (V4), domanda e passi del pensiero (V3)."""
        fase, etichetta = d.get("fase"), str(d.get("etichetta") or "")
        if fase == "fumetto" and self.fumetto is not None:
            self.fumetto.imposta(str(d.get("testo") or ""))
        elif fase == "pensa" and "domanda" in d:
            self.passi.nuovo(str(d.get("domanda") or ""), str(d.get("cervello") or ""))
        elif fase == "pensa" and etichetta not in ("", "Penso") and (not self.passi.passi or self.passi.passi[-1][0] != etichetta):
            self.passi.aggiungi(etichetta)  # le fasi dell'agente diventano passi
        elif fase == "conferma" and self.scheda is not None:  # «Lo faccio…» e poi l'esito
            self.scheda.evento_conferma(d, self.t_stato)
        elif fase == "passo":
            self.passi.aggiungi(str(d.get("nome") or ""), str(d.get("dettaglio") or ""))

    def cliccabile(self) -> bool:
        return self.blocco or self.stato in ("bloccato", "chiamata", "registro", "salvato", "scheda") or self.stato_clic() == "fallita"

    def stato_clic(self) -> str:
        if self.stato == "fallita" and "r" not in self.cfg["pezzi"]:
            return ""  # senza Riprova non c'è niente da cliccare
        return "bloccato" if self.blocco else self.stato  # ✕ e stop stanno dove stanno in «bloccato»

    def quasi_fermo(self) -> bool:
        """F2: domanda e registrazione della chiamata, «Penso»: a molle ferme bastano 20 fotogrammi al secondo."""
        return (self.stato in STATI_QUASI_FERMI and not self.sopra and self.alfa > 0.995 and self.w.ferma(0.01)
                and self.h.ferma(0.01) and self.chip_m.ferma(0.01) and self.onda_x.ferma(0.01) and self.chip_dx.ferma(0.01)
                and not self.chip.vecchio
                and all(abs(v - round(v)) < 0.005 for v in self.pezzi.values()))

    def fermo(self) -> bool:
        """Scheda aperta e niente che si muove: la barra può smettere di ridisegnare."""
        return (self.stato == "scheda" and self.scheda is not None and self.scheda.fermo(self.t_stato) and self.alfa > 0.995
                and self.w.ferma(0.01) and self.h.ferma(0.01) and self.chip_m.ferma(0.01) and not self.chip.vecchio
                and all(abs(v - (1.0 if n in ("chip", "sc") else 0.0)) < 0.005 for n, v in self.pezzi.items()))

    def spenta(self) -> bool:
        return self.stato == "off" and self.alfa < 0.01

    def passo(self, dt: float, ts_ms: float, rms: float = 0.0, secondi: float = 0.0) -> dict:
        self.t_stato += dt
        w, vis = self.w.passo(dt), self.vis.passo(dt)
        k = 1.0 - math.exp(-dt / _TAU_ALFA)
        self.alfa += ((0.0 if self.stato == "off" else 1.0) - self.alfa) * k
        cfg = self.cfg
        accesi = set(cfg["pezzi"]) | ({"onda"} if cfg["onda"] else set())
        for nome in self.pezzi:
            self.pezzi[nome] += ((1.0 if nome in accesi else 0.0) - self.pezzi[nome]) * k
        self.onda_x.bersaglio = cfg["onda_x"] if cfg["onda_x"] is not None else w / 2.0
        onda_x = self.onda_x.passo(dt)
        if cfg["onda_x"] is None:  # al centro segue la pillola che cambia misura, senza ritardo
            onda_x = self.onda_x.x = w / 2.0
        sec = int(secondi)
        sposta = w - cfg["w"] if cfg["chip"] and self.stato != "scheda" else 0.0  # col chip tutto è ancorato al suo bordo destro, che segue la molla
        h, m = self.h.passo(dt), self.chip_m.passo(dt)
        return {
            "w": w,
            "h": h,
            "raggio": None if h <= ALTEZZA + 0.5 else 19.0 + 5.0 * min(1.0, (h - ALTEZZA) / 40.0),
            "cy_off": self.ancora * (h - ALTEZZA) / 2.0,
            "ancora": self.ancora,
            "fumetto": self.fumetto.passo(dt, self.stato == "agente") if self.fumetto is not None else None,
            "passi": self.passi.passo(dt, self.sopra and self.stato == "pensa"),
            "scheda": self.scheda.passo(self.t_stato) if self.scheda is not None and self.stato == "scheda" else None,
            "layout": self.scheda,
            "icona": self.icona,
            "scala": 0.72 + 0.28 * vis,
            "dy": 16.0 * (1.0 - vis),
            "alfa": self.alfa,
            "barre": self.onda.passo(self.stato, rms, ts_ms, dt),
            "onda_x": onda_x,
            "msg_x": cfg["msg_x"] + sposta,
            "punti_x": cfg["punti_x"] + sposta,
            "tm_dx": cfg["tm_dx"],
            "chip": {**self.chip.passo(dt, cfg["chip"] + sposta), "x": m + self.chip_dx.passo(dt), "top": -h / 2.0 + m},
            "ms": ts_ms,
            "testo": self.testo,
            "pezzi": dict(self.pezzi),
            "timer": f"{sec // 60}:{sec % 60:02d}",
            "limite": sec >= 210 and self.stato != "registro",  # il tetto dei 4 minuti vale solo per la dettatura
            "spunta": max(0.0, min(1.0, (self.t_stato - 0.1) / 0.36)) if self.stato == "scritto" else 0.0,
        }
