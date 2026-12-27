"""il chip del cervello nella pillola e il passaggio dagli stati dell'app a quelli della barra.

Logica pura, niente Windows: il disegno sta in `barra_agente_disegno.py`. Stessi numeri di `anteprima_agente.html`:
chip a 6 px dal bordo, alto 26, glifo + nome; quando il cervello cambia il nome vecchio esce dal lato della freccia
(160 ms) e il nuovo entra dall'altro.
"""
import math
import threading
from collections.abc import Callable

from pinflow.lingua import t

__all__ = ["BLOCCATO", "CHIP_ALTO", "CHIP_RISCRIVI", "CHIP_X", "GLIFI", "NOMI", "Chip", "VistaAgente", "configura_agente", "larghezza_chip", "rinomina"]

NOMI = {"g": "Locale", "p": "Pi", "c": "Claude", "m": "Domanda"}
GLIFI = {"g": "\uE7F8", "p": "\uE943", "c": "\uE99A", "m": "\uE9CE"}  # Segoe MDL2 Assets: DeviceLaptopNoPic, Code, Robot, Unknown
CHIP_RISCRIVI = "r"  # dopo la R il chip è «Riscrivi» (glifo Edit), stesso aspetto dei cervelli e niente frecce
NOMI[CHIP_RISCRIVI], GLIFI[CHIP_RISCRIVI] = "Riscrivi", ""
CHIP_X, CHIP_ALTO, CHIP_SX, CHIP_DX, GLIFO_W, SPAZIO = 6.0, 26.0, 7.0, 10.0, 16.0, 6.0
USCITA, ENTRATA, SCIVOLA = 0.16, 0.30, 9.0
BLOCCATO = "bloccato"  # messaggio di «agente» quando la registrazione è bloccata: ✕ a sinistra, stop a destra
_REGISTRA = ("ascolto", "bloccato")
_ATTESE = ("attesa", "freddo", "gpu")
_TENUTI = _REGISTRA + _ATTESE + ("muto",)  # stati in cui la domanda per l'agente è ancora in viaggio
_IN_REGISTRAZIONE = _REGISTRA + ("muto",)


def rinomina(cervelli: dict) -> None:
    """I cervelli di un'aggiunta personale (estensione.py) si vedono col loro nome e la loro icona."""
    for k, c in cervelli.items():
        NOMI[k], GLIFI[k] = c.nome, c.glifo


def larghezza_chip(cervello: str, misura: Callable[[str], float]) -> float:
    nome = t(NOMI.get(cervello, ""))
    return 2.0 * math.ceil((CHIP_SX + GLIFO_W + SPAZIO + (misura(nome) if nome else 0.0) + CHIP_DX) / 2.0)


def configura_agente(stato: str, cervello: str, lt: float, misura: Callable[[str], float], blocco: bool = False) -> dict:
    """Pillola per «agente» (chip, onda, tempo) e «pensa» (chip, pallini, «Penso»). Tutto ancorato a destra del chip.

    Bloccata: ✕ a sinistra (il chip scorre di 30), stop a destra (il tempo gli si ferma a 67 dal bordo, come in «bloccato»)."""
    c = larghezza_chip(cervello, misura)
    if stato == "agente" and blocco:
        return {"w": c + 201.0, "onda_x": c + 84.0, "tm_dx": 67.0, "chip": c, "pezzi": ("chip", "tm", "x", "s")}
    if stato == "agente":
        return {"w": c + 148.0, "onda_x": c + 54.0, "tm_dx": 44.0, "chip": c, "pezzi": ("chip", "tm")}
    return {"w": c + 63.0 + lt, "onda": False, "punti_x": c + 18.0, "msg_x": c + 45.0, "chip": c, "pezzi": ("chip", "d", "m")}


class Chip:
    """Il nome del cervello che scivola via quando le frecce lo cambiano. Senza verso (accensione) appare e basta."""

    def __init__(self) -> None:
        self.cervello = self.vecchio = ""
        self.verso = 0
        self.t = 1.0

    def imposta(self, cervello: str, verso: int = 0) -> None:
        if not cervello or cervello not in NOMI:
            return
        if self.cervello and cervello != self.cervello and verso:
            in_uscita = self.vecchio and self.t < USCITA
            self.vecchio = self.vecchio if in_uscita else self.cervello  # frecce premute in fretta: vince l'ultima
            self.verso = 1 if verso > 0 else -1
            self.t = self.t if in_uscita else 0.0
        elif cervello != self.cervello:
            self.vecchio, self.verso, self.t = "", 0, 1.0
        self.cervello = cervello

    def passo(self, dt: float, larghezza: float) -> dict:
        self.t += dt
        if self.vecchio and self.t < USCITA:
            q = self.t / USCITA
            nome, dx, alfa = self.vecchio, -self.verso * SCIVOLA * q, 1.0 - q
        elif self.vecchio:
            q = min(1.0, (self.t - USCITA) / ENTRATA)
            e = 1.0 - (1.0 - q) ** 3
            nome, dx, alfa = self.cervello, self.verso * SCIVOLA * (1.0 - e), e
            if q >= 1.0:
                self.vecchio = ""
        else:
            nome, dx, alfa = self.cervello, 0.0, 1.0
        return {"w": max(CHIP_ALTO, larghezza), "glifo": GLIFI.get(nome, ""), "nome": t(NOMI.get(nome, "")), "dx": dx, "alfa": alfa}


class VistaAgente:
    """Tra l'app e la barra. Con P premuta «ascolto» diventa il chip col cervello e l'attesa diventa «Penso».

    `aggiorna(stato, messaggio, icona, cervello, verso, dati)` è `Barra.aggiorna`. Una dettatura normale che parte mentre
    l'agente pensa resta normale: il chip vale solo per la registrazione che ha ricevuto la P. A scheda aperta (A3) gli
    stati dell'app aspettano dietro la scheda (anche «chiamata» e «registro»); una dettatura nuova la chiude.
    Audit coda (): mentre l'agente pensa, un'altra dettatura si vede tutta (ascolto, attesa, scritto) e poi torna
    «Penso»; la risposta arrivata durante una registrazione aspetta la fine della dettatura, non le passa sopra.
    """

    def __init__(self, aggiorna: Callable[..., None], evento: Callable[[dict], None] | None = None) -> None:
        self._aggiorna, self._evento = aggiorna, evento  # evento = Barra.evento: fumetto (V4), passi (V3)
        self.cervello = ""
        self.modo = ""  # "" | "registra" (P premuta) | "attende" (domanda partita)
        self._ultimo = ("off", "", "")
        self.scheda: dict | None = None  # i dati della risposta mostrata
        self._volo: tuple[str, str] | None = None  # (cervello, etichetta) della domanda in viaggio: da «pensa» a risposta/errore
        self._dietro = False  # un'altra dettatura sulla barra mentre l'agente pensa: «Penso» torna quando l'app va «off»
        self._rinviata: dict | None = None  # risposta arrivata durante una registrazione: esce a dettatura finita
        self._lock = threading.RLock()  # lavoratore, corsia dell'agente, microfono e timer chiamano insieme

    def su_stato(self, stato: str, messaggio: str = "", icona: str = "") -> None:
        with self._lock:
            self._su_stato(stato, messaggio, icona)

    def su_agente(self, dati: dict) -> None:
        with self._lock:
            self._su_agente(dati)

    def _su_stato(self, stato: str, messaggio: str, icona: str) -> None:
        self._ultimo = (stato, messaggio, icona)
        if self.scheda is not None:
            if stato not in _REGISTRA:
                return  # resta dietro la scheda: torna fuori quando si chiude
            self.scheda = None
        if self.modo == "attende" and not self._dietro and stato in _TENUTI:  # un'altra dettatura mentre si aspetta
            if self._volo is not None:
                self._dietro = True
            elif stato in _REGISTRA:
                self.modo = ""  # riscrittura: niente «Penso» da rimettere, il suo esito arriva da sé
        if stato == "off" and (self._dietro or self._rinviata is not None or self._volo is not None):
            return self._riposo(stato, messaggio, icona)
        if self._dietro:
            return self._aggiorna(stato, messaggio, icona, "", 0)
        if self.modo == "registra" and stato in _REGISTRA:
            return self._manda("agente", stato if stato == "bloccato" else "", icona)
        if self.modo == "registra" and stato in _ATTESE:
            self.modo = "attende"
        if self.modo == "attende" and stato == "attesa":
            return self._manda("pensa", "", icona)
        if stato not in _TENUTI:  # annullata, vuota, fallita, scritta: la domanda non c'è più
            self.modo = ""
        self._aggiorna(stato, messaggio, icona, "", 0)  # il chip resta nel modello: serve solo ad «agente» e «pensa»

    def _su_agente(self, dati: dict) -> None:
        fase, cervello = dati.get("fase"), dati.get("cervello") or self.cervello
        if self._evento is not None and (fase in ("pensa", "passo", "conferma") or (fase == "fumetto" and self.modo == "registra")):
            self._evento(dict(dati))  # il fumetto arrivato dopo il rilascio non si vede più
        if fase == "agente":
            self.cervello, self.modo, self._dietro = cervello, "registra", False
            self._manda("agente", self._blocco(), self._ultimo[2])
        elif fase == "cervello":
            self.cervello = cervello
            if self.scheda is not None:  # il chip della scheda cambia; la risposta resta quella
                self._aggiorna("scheda", "", self._ultimo[2], cervello, int(dati.get("verso") or 0), None)
            elif self.modo == "registra" and self._ultimo[0] in _REGISTRA:
                self._manda("agente", self._blocco(), self._ultimo[2], int(dati.get("verso") or 0))
        elif fase == "pensa":
            self._volo = (cervello, str(dati.get("etichetta") or ""))
            if "domanda" in dati:
                self._rinviata = None  # una domanda nuova prende il posto della risposta rinviata
            if self._dietro or self._ultimo[0] in _IN_REGISTRAZIONE:  # mai sopra una registrazione in corso
                self._dietro = self._dietro or self.modo != "registra"
                return
            self.cervello, self.modo = cervello, "attende"
            self._manda("pensa", self._volo[1], self._ultimo[2])
        elif fase == "risposta":
            self._volo = None
            if self._dietro or self._ultimo[0] in _IN_REGISTRAZIONE:
                self._rinviata = dict(dati)  # esce quando l'app torna «off» (_riposo)
                self._dietro = self._dietro or self.modo != "registra"
                return
            self.cervello, self.modo, self.scheda = cervello, "", dict(dati)
            self._aggiorna("scheda", "", self._ultimo[2], cervello, 0, self.scheda)
        elif fase == "chiusa":
            self._rinviata = None
            if self.scheda is not None:
                self.scheda = None
                self.su_stato(*self._ultimo)  # quello che l'app voleva mostrare intanto (di solito «off»)
        elif fase == "errore":
            self._volo = None
            if self.modo != "registra":  # una P già premuta per la domanda dopo resta sua
                self.modo = ""  # lo stato dopo («fallita» con la domanda negli appunti) lo manda l'app

    def _riposo(self, stato: str, messaggio: str, icona: str) -> None:
        """L'app torna «off» con l'agente di mezzo: la risposta rinviata, altrimenti di nuovo «Penso», altrimenti «off»."""
        self._dietro = False
        if self._rinviata is not None:
            self.scheda, self._rinviata = self._rinviata, None
            self.cervello, self.modo = str(self.scheda.get("cervello") or self.cervello), ""
            return self._aggiorna("scheda", "", icona, self.cervello, 0, self.scheda)
        if self._volo is not None:
            (self.cervello, etichetta), self.modo = self._volo, "attende"
            return self._manda("pensa", etichetta, icona)
        self.modo = ""
        self._aggiorna(stato, messaggio, icona, "", 0)

    def _blocco(self) -> str:
        return BLOCCATO if self._ultimo[0] == "bloccato" else ""

    def _manda(self, stato: str, messaggio: str, icona: str, verso: int = 0) -> None:
        self._aggiorna(stato, messaggio, icona, self.cervello, verso)
