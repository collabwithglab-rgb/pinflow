"""la scheda con la risposta. Logica pura: a capo, piè di pagina, tempi, pulsanti.

Stessi numeri di `anteprima_agente.html`: larga 440, angoli 24, chip e X a 14 px dal bordo, domanda a 52 px,
risposta 13,5 px con righe da 21, piè di pagina 11,5 px con anellini (giallo da 70%, rosso da 90%) e copia in basso a
destra. Le parole entrano una dopo l'altra; il piè di pagina arriva alla fine. Il disegno sta in `barra_scheda_disegno.py`.
"""
from collections.abc import Callable

from pinflow.barra_comandi import LARGO_SLASH, Comandi
from pinflow.barra_conferma import Conferme
from pinflow.barra_token import StatoToken, costruisci
from pinflow.lingua import t
from pinflow.scheda_impagina import impagina, limita

__all__ = ["LARGO", "LARGO_RISPONDI", "MAX_RIGHE", "Scheda", "a_capo", "colore_anello", "taglia", "voci_piede"]

LARGO, PAD, ALTO_TESTA, RIGA, RIGA_Q, RIGA_PIEDE, MAX_RIGHE = 440.0, 18.0, 52.0, 21.0, 17.0, 16.0, 12
INTERNO = LARGO - 2 * PAD
ANELLO, SPAZIO_VOCI, LARGO_COPIA, LARGO_RISPONDI = 19.0, 12.0, 28.0, 26.0  # in basso a destra: [/][rispondi][copia]
ENTRA, PER_PAROLA, TETTO_PAROLE, FADE_PAROLA, FADE_PIEDE, ANELLI = 0.38, 0.055, 2.5, 0.45, 0.4, 1.1
CHIUDI_DOPO = 60.0  # senza mouse sopra, a risposta finita e senza un ✅ in sospeso
Misura = Callable[..., float]  # misura(testo) oppure misura(testo, stile): la risposta usa lo stile (V2, 16/11)


def _mil(n: int) -> str:
    return f"{int(n):,}".replace(",", ".")


def taglia(testo: str, larghezza: float, misura: Misura) -> str:
    """Una riga sola: se non ci sta finisce con «…»."""
    if misura(testo) <= larghezza:
        return testo
    while testo and misura(testo + "…") > larghezza:
        testo = testo[:-1]
    return testo.rstrip() + "…"


def a_capo(testo: str, larghezza: float, misura: Misura) -> list[list[tuple[str, float]]]:
    """Righe di (parola, x). Rispetta gli a capo del testo; una parola più lunga della riga viene spezzata."""
    spazio = max(0.0, misura("a b") - misura("ab"))
    righe: list[list[tuple[str, float]]] = []
    for paragrafo in (testo or "").replace("\r", "").split("\n"):
        riga: list[tuple[str, float]] = []
        x = 0.0
        for parola in paragrafo.split():
            while misura(parola) > larghezza and len(parola) > 1:  # link lunghi: si spezzano sul bordo
                if riga:
                    righe.append(riga)
                    riga, x = [], 0.0
                n = len(parola) - 1
                while n > 1 and misura(parola[:n]) > larghezza:
                    n -= 1
                righe.append([(parola[:n], 0.0)])
                parola = parola[n:]
            w = misura(parola)
            if riga and x + w > larghezza:
                righe.append(riga)
                riga, x = [], 0.0
            riga.append((parola, x))
            x += w + spazio
        righe.append(riga)
    while righe and not righe[-1]:
        righe.pop()
    return righe or [[]]


def colore_anello(p: float) -> str:
    return "rosso" if p >= 90 else "ambra" if p >= 70 else "bianco"


def voci_piede(piede: dict | None) -> list[dict]:
    """Dal piè di pagina dell'agente alle voci da disegnare. Pezzi (testo, forte): «forte» è più chiaro.

    Gli spazi stanno all'inizio dei pezzi: GDI+ non misura quelli in fondo."""
    piede = piede or {}
    voci: list[dict] = []
    conv = piede.get("conv")
    if conv is not None:
        tok = piede.get("token")
        seg = [(_mil(tok), True), (t(" token"), False)] if tok else [(t("conversazione"), False), (f" {int(conv)}%", True)]
        voci.append({"anello": float(conv), "seg": seg})
        if conv >= 70:
            voci.append({"anello": None, "seg": [(t("conviene /nuovo"), False)], "avviso": True})
    elif piede.get("token"):
        voci.append({"anello": None, "seg": [(_mil(piede["token"]), True), (t(" token"), False)]})
    for nome, valore in piede.get("limiti") or []:
        voci.append({"anello": float(valore), "seg": [(str(nome), False), (f" {int(valore)}%", True)]})
    esterno = t(str(piede.get("modello") or ""))
    if piede.get("oggi") is not None:
        voci.append({"anello": None, "seg": [(f"{esterno} ·" if esterno else "", False), (f" {piede['oggi']}", True), (t(" oggi"), False)]})
    if piede.get("toks") is not None:
        voci.append({"anello": None, "seg": [(f"{esterno} ·" if esterno else "", False), (f" {round(piede['toks'])}", True),
                                             (" tok/s", False)]})
    return voci


class Scheda:
    """Impaginata una volta quando arriva la risposta; `passo(t)` dà le opacità di ogni pezzo a t secondi."""

    def __init__(self, dati: dict, misura: Misura, misura_r: Misura | None = None, misura_p: Misura | None = None) -> None:
        misura_r = misura_r or (lambda s, st="": misura(s) * 13.5 / 12.5)
        misura_p = misura_p or (lambda s: misura(s) * 11.5 / 12.5)
        self.testo = str(dati.get("testo") or "")
        domanda = str(dati.get("domanda") or "")
        self.domanda = taglia(f"«{domanda}»", INTERNO, misura) if domanda else ""
        # la risposta è Markdown (titoli, grassetto, elenchi, codice, formule); il testo ORIGINALE resta in self.testo
        righe, meta, sfondi = limita(*impagina(self.testo, INTERNO, misura_r, RIGA), MAX_RIGHE * RIGA, INTERNO, misura_r, RIGA)
        self.righe, self.meta = righe, meta
        self.parole = [(e[0], e[1], i) for i, r in enumerate(righe) for e in r]
        self.elem = [(e[2], e[3], e[4]) for r in righe for e in r]  # (stile, larghezza, extra) di ogni parola
        self.sfondi_t = [(t, y0, y1, next((k for k, p in enumerate(self.parole) if p[2] >= r0), len(self.parole)))
                         for t, y0, y1, r0 in sfondi]
        alto = meta[-1][0] + meta[-1][1] if self.parole else RIGA
        self.voci = voci_piede(dati.get("piede"))
        self._impagina_piede(misura_p)
        self.y_risposta = ALTO_TESTA + (RIGA_Q + 8.0 if self.domanda else 0.0)
        self.misura, self.y_conf = misura, self.y_risposta + alto + 12.0
        self.conf = Conferme(dati["conferme"], misura, INTERNO) if dati.get("conferme") else None  # ✅/❌
        self.y_piede = self.y_conf + (self.conf.h + 12.0 if self.conf else 0.0)
        self.h = self.y_piede + RIGA_PIEDE * self.righe_piede + 6.0 * (self.righe_piede - 1) + 14.0
        passo = min(PER_PAROLA, TETTO_PAROLE / max(1, len(self.parole)))
        self.t_parole = [ENTRA + i * passo for i in range(len(self.parole))]
        self.t_piede = ENTRA + len(self.parole) * passo
        self.t_copia, self._t = -10.0, 0.0
        self.cmd, self._sotto_disegnata = Comandi(str(dati.get("cervello") or "")), -1  # menu «/» dei comandi
        if self.conf:
            self.conf.t0 = self.t_piede  # «Conferma» si carica quando la risposta è entrata tutta
        self._token(dati.get("piede"), misura_p)

    def _token(self, piede: dict | None, misura_p: Misura) -> None:
        """V7: pannellino dei token dentro la scheda, sopra il piè di pagina; l'area sensibile è la prima voce (anello)."""
        panno = costruisci(piede, misura_p, self.y_piede - 8.0 - (self.y_risposta - 4.0))  # mai sulla testata né sulla domanda
        v = self.voci[0] if self.voci else None
        rett = (PAD + v["x"] - 4.0, self.y_piede - 2.0, v["w"] + 8.0, RIGA_PIEDE + 4.0) if v and v["anello"] is not None else None
        self.pannello, self.tk = panno, StatoToken(panno, rett, self.y_piede - 8.0)

    @property
    def menu_aperto(self) -> bool:
        return self.cmd.aperto

    def clic(self, nome: str) -> str:
        """Clic su un elemento: «sl» apre/chiude il menu dei comandi, ogni altro clic lo chiude. Ritorna cosa mandare all'app."""
        return self.cmd.clic(nome)

    def mouse(self, x: float, y: float, w: float, h: float, finita: bool) -> bool:
        """Posizione del mouse (dal centro della scheda), ogni fotogramma: apre e chiude il pannellino dei token."""
        if self.cmd.aperto:
            self.cmd.sotto = self.cmd.voce_a(x + w / 2.0, y + h / 2.0, w, self.y_piede)
        return self.tk.mouse(x, y, w, h, finita)

    def _impagina_piede(self, misura_p: Misura) -> None:
        x, riga = 0.0, 0
        for v in self.voci:
            w = (ANELLO if v["anello"] is not None else 0.0) + sum(misura_p(s) for s, _ in v["seg"])
            if x and x + w > INTERNO - LARGO_COPIA - LARGO_RISPONDI - LARGO_SLASH:
                x, riga = 0.0, riga + 1
            v.update(x=x, riga=riga, w=w, xs=[])
            xs = x + (ANELLO if v["anello"] is not None else 0.0)
            for s, _ in v["seg"]:
                v["xs"].append(xs)
                xs += misura_p(s)
            x += w + SPAZIO_VOCI
        self.righe_piede = riga + 1

    @property
    def tiene(self) -> bool:
        """✅ in sospeso (A7): la scheda non si chiude da sola."""
        return self.conf is not None and self.conf.in_sospeso()

    def evento_conferma(self, d: dict, t: float) -> bool:
        return self.conf is not None and self.conf.evento(d, t)

    def copiata(self, t: float) -> None:
        self.t_copia = t

    def finita(self, t: float) -> bool:
        return t >= self.t_piede

    def fermo(self, t: float) -> bool:
        """Niente si muove più: la barra smette di ridisegnare (CPU zero a scheda aperta)."""
        return (t >= self.t_piede + ANELLI + 0.2 and t - self.t_copia >= 1.9 and self.tk.fermo() and self.cmd.sotto == self._sotto_disegnata
                and (self.conf is None or self.conf.fermo(t)))

    def passo(self, t: float) -> dict:
        self._t, self._sotto_disegnata = t, self.cmd.sotto
        q = min(1.0, max(0.0, (t - 0.1) / 0.35))
        parole = [min(1.0, max(0.0, (t - t0) / FADE_PAROLA)) for t0 in self.t_parole]
        piede = min(1.0, max(0.0, (t - self.t_piede) / FADE_PIEDE))
        a = min(1.0, max(0.0, (t - self.t_piede) / ANELLI))
        anelli = 1.0 - (1.0 - a) ** 3
        dc = t - self.t_copia  # copia ➜ spunta verde per 1,5 s, ogni cambio d'icona in 160 ms
        if dc < 0.0 or dc >= 1.82:
            verde, icona = False, 1.0
        elif dc < 0.16:
            verde, icona = False, 1.0 - dc / 0.16
        elif dc < 1.5:
            verde, icona = True, min(1.0, (dc - 0.16) / 0.16)
        elif dc < 1.66:
            verde, icona = True, 1.0 - (dc - 1.5) / 0.16
        else:
            verde, icona = False, (dc - 1.66) / 0.16
        return {"q": q, "parole": parole, "piede": piede, "anelli": anelli, "verde": verde, "icona": icona, "tk": self.tk.passo(t),
                "conf": self.conf.passo(t) if self.conf else []}

    def tocca_token(self) -> None:
        self.tk.tocca()

    def elemento(self, x: float, y: float, w: float, h: float, piede_visibile: bool) -> str:
        """x, y rispetto al centro della scheda: X in alto a destra, copia in fondo a destra, «Rispondi» (rs) e «/» (sl) a sinistra."""
        top = -h / 2.0
        if piede_visibile and (i := self.cmd.voce_a(x + w / 2.0, y - top, w, self.y_piede)) >= 0:
            return f"k:{self.cmd.voci[i][0]}"  # menu comandi aperto: sta sopra a tutto il resto
        if (x - (w / 2.0 - 27.0)) ** 2 + (y - (top + 27.0)) ** 2 <= 15.0**2:
            return "xa"
        if self.conf and piede_visibile and (c := self.conf.elemento(x + w / 2.0 - PAD, y - top - self.y_conf, self._t)):
            return c  # «cs0» / «cn0» (A7)
        if self.tk.mouse(x, y, w, h, piede_visibile):  # anellino dei token (V7): manina; il clic lo gestisce la barra (tocca_token)
            return "tk"
        if piede_visibile and x >= w / 2.0 - PAD - LARGO_COPIA and abs(y - (top + self.y_piede + 8.0)) <= 13.0:
            return "cp"
        if piede_visibile and abs(y - (top + self.y_piede + 8.0)) <= 13.0 and (
                w / 2.0 - PAD - LARGO_COPIA - LARGO_RISPONDI <= x < w / 2.0 - PAD - LARGO_COPIA):
            return "rs"  # microfono «Rispondi»: l'app apre la dettatura verso l'agente
        if piede_visibile and abs(y - (top + self.y_piede + 8.0)) <= 13.0 and (
                w / 2.0 - PAD - LARGO_COPIA - LARGO_RISPONDI - LARGO_SLASH <= x < w / 2.0 - PAD - LARGO_COPIA - LARGO_RISPONDI):
            return "sl"  # barra «/»: la barra apre il menu dei comandi, l'app non c'entra
        return ""
