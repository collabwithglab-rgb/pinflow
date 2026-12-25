"""il riquadro dei passi che appare col mouse sopra la pillola «Penso». Logica pura.

Stessi numeri di `anteprima_correzioni.html` (`.hv`): largo 330, raggio 16, padding 12/14, domanda inviata in grigio (al
massimo 2 righe), un passo per riga (✓ fatti, ● in corso in verde), in fondo cervello e secondi. Entra in 0,25 s salendo
di 6 px. I passi arrivano da `{"fase":"passo","nome":…,"dettaglio":…}`: massimo 20, se ne mostrano gli ultimi 6.
Il disegno sta in `barra_passi_disegno.py`; le misure sono quelle del testo della barra (12,5 px).
"""
from collections.abc import Callable

from pinflow.barra_scheda import a_capo, taglia
from pinflow.lingua import t

__all__ = ["ALTEZZA_TELA_PASSI", "CY_TELA_PASSI_ALTO", "CY_TELA_PASSI_BASSO", "LARGO", "MAX_PASSI", "Passi", "ancora_riquadro"]

LARGO, PAD_X, PAD_Y, RAGGIO, SALE, ENTRA, GAP = 330.0, 14.0, 12.0, 16.0, 6.0, 0.25, 10.0
RIGA_Q, RIGA_P, RIGA_F, MARCA = 17.0, 22.0, 16.0, 22.0
MAX_PASSI, VISIBILI = 20, 6
# Tela per «Penso» con il riquadro: il riquadro più alto (2 righe di domanda, 6 passi + «+N prima») sta in ~245 px
ALTEZZA_TELA_PASSI, CY_TELA_PASSI_BASSO, CY_TELA_PASSI_ALTO = 360, 295, 45
NOMI = {"g": "Locale", "p": "Pi", "c": "Claude", "m": "Domanda"}
Misura = Callable[[str], float]


def ancora_riquadro(h_pillola: float, ancora: float, h: float) -> float:
    """Y del bordo alto del riquadro, dal centro della pillola. ancora -1 = barra in basso ➜ sopra; +1 = barra in alto ➜ sotto."""
    return -h_pillola / 2.0 - GAP - h if ancora < 0 else h_pillola / 2.0 + GAP


class Passi:
    def __init__(self, misura: Misura) -> None:
        self.misura = misura
        self.domanda, self.cervello = "", ""
        self.passi: list[tuple[str, str]] = []
        self.alfa = 0.0
        self._secondi = 0.0
        self._layout: dict | None = None

    def nuovo(self, domanda: str = "", cervello: str = "") -> None:
        """Una domanda nuova: i passi ripartono da zero."""
        self.domanda, self.cervello, self.passi, self._secondi, self._layout = str(domanda or ""), cervello, [], 0.0, None

    def aggiungi(self, nome: str, dettaglio: str = "") -> None:
        if nome:
            self.passi.append((t(str(nome)), str(dettaglio or "")))
            del self.passi[:-MAX_PASSI]
            self._layout = None

    def imposta(self, cervello: str) -> None:
        if cervello != self.cervello:
            self.cervello, self._layout = cervello, None

    def _domanda(self) -> list[str]:
        if not self.domanda:
            return []
        dentro = LARGO - 2 * PAD_X
        righe = [" ".join(p for p, _ in r) for r in a_capo(self.domanda, dentro, self.misura)]
        righe = [r for r in righe if r]
        if len(righe) > 2:
            return [righe[0], taglia(righe[1] + "…", dentro, self.misura)]
        return righe

    def _impagina(self) -> dict:
        dentro = LARGO - 2 * PAD_X
        ops, y = [], PAD_Y
        for riga in self._domanda():
            ops.append({"k": "q", "y": y, "t": riga})
            y += RIGA_Q
        if ops:
            y += 4.0
        visibili = self.passi[-VISIBILI:]
        prima = len(self.passi) - len(visibili)
        if prima:
            ops.append({"k": "piu", "y": y, "t": t(f"+{prima} prima")})
            y += RIGA_P
        for i, (nome, det) in enumerate(visibili):
            x = PAD_X + MARCA
            resto = dentro - MARCA - self.misura(nome)
            testo = taglia(f" · {det}", resto, self.misura) if det and resto > 24.0 else ""
            ops.append({"k": "p", "y": y, "ora": i == len(visibili) - 1, "nome": nome, "dett": testo,
                        "x": x, "x_dett": x + self.misura(nome)})
            y += RIGA_P
        if ops:
            y += 4.0
        ops.append({"k": "f", "y": y, "sx": t(NOMI.get(self.cervello, ""))})
        return {"w": LARGO, "h": y + RIGA_F + PAD_Y, "ops": ops, "raggio": RAGGIO}

    def passo(self, dt: float, sopra: bool, secondi: float | None = None) -> dict | None:
        """Un fotogramma. None = niente da disegnare (mouse non sopra e dissolvenza finita, o nulla da dire).

        `secondi`: tempo di attesa, se la barra lo sa già; altrimenti lo conta da sé. Dict: layout pronto
        ({w, h, ops, raggio}), `alfa` 0..1, `dy` (px che mancano alla posizione finale) e `tempo` («12 s»)."""
        self._secondi = self._secondi + dt if secondi is None else float(secondi)
        self.alfa = max(0.0, min(1.0, self.alfa + (dt / ENTRA if sopra else -dt / ENTRA)))
        if self.alfa <= 0.0 or (not self.domanda and not self.passi):
            return None
        if self._layout is None:
            self._layout = self._impagina()
        e = 1.0 - (1.0 - self.alfa) ** 3
        lay = self._layout
        ops = [dict(o, dx=self.misura(f"{int(self._secondi)} s")) if o["k"] == "f" else o for o in lay["ops"]]
        return {**lay, "ops": ops, "alfa": e, "dy": SALE * (1.0 - e), "tempo": f"{int(self._secondi)} s"}

    def fermo(self) -> bool:
        """Niente si muove: nessuna dissolvenza in corso (ma i secondi del piè di pagina vogliono un fotogramma al secondo)."""
        return self.alfa <= 0.0
