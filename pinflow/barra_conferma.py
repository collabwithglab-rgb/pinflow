"""✅/❌ nella scheda sulle azioni 🟡 dell'agente. Logica pura, disegno a parte.

Come nell'anteprima approvata (`anteprima_agente.html`, «Azione con ✅»): riquadro chiaro sotto la risposta con il testo
dell'azione, «No» a sinistra e «Conferma» a destra che si riempie di bianco in 1 s e solo allora si può premere. Solo
il clic conferma: Invio e Spazio no (la barra non li riceve). Dopo il clic: «Lo faccio…», poi l'esito del telefono.
Con una conferma in sospeso la scheda non si chiude da sola (`in_sospeso`).
"""
import re
from collections.abc import Callable

from pinflow.lingua import t

__all__ = ["ARMA", "Conferme", "ALTO_BOT"]

PAD_IN, RIGA_C, MAX_RIGHE_C, ALTO_BOT, GAP, SPAZIO = 12.0, 17.0, 2, 30.0, 8.0, 10.0
LARGO_NO, LARGO_SI = 52.0, 104.0
ARMA, RITARDO, FADE = 1.0, 0.25, 0.3
_SIMBOLI = re.compile(r"^[^\w«(]+")  # ✅ ❌ ⚠️ in testa: GDI+ non disegna emoji, la spunta la disegna la scheda


def _righe(testo: str, larghezza: float, misura: Callable[[str], float]) -> list[str]:
    """Al massimo 2 righe; l'ultima finisce con «…» se il testo non ci sta."""
    righe: list[str] = []
    for p in " ".join((testo or "").split()).split(" "):
        if righe and misura(f"{righe[-1]} {p}") <= larghezza:
            righe[-1] = f"{righe[-1]} {p}"
        else:
            righe.append(p)
    if len(righe) > MAX_RIGHE_C:
        ultima = " ".join(righe[MAX_RIGHE_C - 1:])
        while ultima and misura(ultima + "…") > larghezza:
            ultima = ultima[:-1]
        righe = [*righe[:MAX_RIGHE_C - 1], ultima.rstrip() + "…"]
    return righe or [""]


class Conferme:
    """Le azioni da confermare di una risposta (di solito una). Coordinate dal bordo sinistro del riquadro."""

    def __init__(self, voci: list[dict], misura: Callable[[str], float], larghezza: float) -> None:
        self.larghezza = larghezza
        self.voci: list[dict] = []
        y = 0.0
        for v in voci[:3]:
            righe = _righe(_SIMBOLI.sub("", str(v.get("testo") or "")) or t("Azione da confermare"), larghezza - 2 * PAD_IN, misura)
            h = PAD_IN + len(righe) * RIGA_C + SPAZIO + ALTO_BOT + PAD_IN
            self.voci.append({"chiave": str(v.get("chiave") or ""), "righe": righe, "y": y, "h": h,
                              "stato": "attesa", "esito": "", "ok": True, "t": -10.0})
            y += h + GAP
        self.h = max(0.0, y - GAP)
        self.t0: float | None = None  # quando la risposta ha finito di entrare: da lì 0,25 s e poi 1 s di carica

    def parti(self, t: float) -> None:
        if self.t0 is None:
            self.t0 = t

    def carica(self, t: float) -> float:
        """0 ➜ 1 mentre «Conferma» si riempie; 1 = si può premere."""
        if self.t0 is None:
            return 0.0
        return min(1.0, max(0.0, (t - self.t0 - RITARDO) / ARMA))

    def in_sospeso(self) -> bool:
        return any(v["stato"] in ("attesa", "faccio") for v in self.voci)

    def fermo(self, t: float) -> bool:
        if self.t0 is None or self.carica(t) < 1.0:
            return not self.voci
        return all(t - v["t"] >= FADE for v in self.voci)

    def bottoni(self, v: dict) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
        """((x, y, w) di «No», (x, y, w) di «Conferma»), a destra come nell'anteprima."""
        yb = v["y"] + v["h"] - PAD_IN - ALTO_BOT
        x_si = self.larghezza - PAD_IN - LARGO_SI
        return (x_si - 8.0 - LARGO_NO, yb, LARGO_NO), (x_si, yb, LARGO_SI)

    def elemento(self, x: float, y: float, t: float) -> str:
        """«cs0»/«cn0» sul pulsante della voce 0 (solo in attesa; «Conferma» solo carica), altrimenti ''."""
        for i, v in enumerate(self.voci):
            if v["stato"] != "attesa":
                continue
            (xn, yb, wn), (xs, _, ws) = self.bottoni(v)
            if yb <= y <= yb + ALTO_BOT:
                if xn <= x <= xn + wn:
                    return f"cn{i}"
                if xs <= x <= xs + ws and self.carica(t) >= 1.0:
                    return f"cs{i}"
        return ""

    def chiave(self, i: int) -> str:
        return self.voci[i]["chiave"] if 0 <= i < len(self.voci) else ""

    def evento(self, d: dict, t: float) -> bool:
        """{"chiave", "stato": "faccio"|"fatto", "ok", "testo"} dall'app. True se qualcosa è cambiato."""
        for v in self.voci:
            if v["chiave"] and v["chiave"] == d.get("chiave"):
                nuovo = "faccio" if d.get("stato") == "faccio" else "fatto"
                if v["stato"] == "fatto" or (v["stato"] == nuovo):
                    return False
                v.update(stato=nuovo, t=t, ok=bool(d.get("ok", True)), esito=_SIMBOLI.sub("", str(d.get("testo") or ""))[:200])
                return True
        return False

    def passo(self, t: float) -> list[dict]:
        c = self.carica(t)
        return [{"carica": c, "stato": v["stato"], "fade": min(1.0, max(0.0, (t - v["t"]) / FADE))} for v in self.voci]
