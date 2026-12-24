"""menu dei comandi dentro la scheda (icona «/» in fondo a destra). Logica pura.

Si apre sopra il piè di pagina, a destra, coprendo le ultime righe; non sposta niente. Una voce = clic `k:<comando>`.
Il disegno sta in `barra_comandi_disegno.py`."""
__all__ = ["LARGO_MENU", "LARGO_SLASH", "Comandi", "voci_comandi"]

LARGO_SLASH, LARGO_MENU, RIGA_M, PAD_M, SOPRA_PIEDE, MINIMO_Y = 23.0, 120.0, 26.0, 5.0, 6.0, 46.0
# (comando, descrizione, cervelli)
VOCI = (("new", "", "gpc"),)


def voci_comandi(cervello: str) -> list[tuple[str, str]]:
    return [(c, d) for c, d, cv in VOCI if cervello in cv]


class Comandi:
    """Stato del menu: aperto o chiuso, voce sotto il mouse. Coordinate in px dalla scheda (angolo in alto a sinistra)."""

    def __init__(self, cervello: str) -> None:
        self.voci = voci_comandi(cervello)
        self.aperto, self.sotto = False, -1

    @property
    def alto(self) -> float:
        return 2 * PAD_M + RIGA_M * len(self.voci)

    def rett(self, w: float, y_piede: float) -> tuple[float, float, float, float]:
        y0 = max(MINIMO_Y, y_piede - SOPRA_PIEDE - self.alto)
        return w - 18.0 - LARGO_MENU, y0, LARGO_MENU, self.alto

    def alterna(self) -> None:
        self.aperto, self.sotto = not self.aperto, -1

    def chiudi(self) -> None:
        self.aperto, self.sotto = False, -1

    def voce_a(self, sx: float, sy: float, w: float, y_piede: float) -> int:
        """Indice della voce sotto (sx, sy) in px dalla scheda; -1 fuori dal menu (le voci coprono anche il bordo)."""
        x0, y0, mw, mh = self.rett(w, y_piede)
        if not self.aperto or not (x0 <= sx < x0 + mw and y0 <= sy < y0 + mh):
            return -1
        return min(len(self.voci) - 1, max(0, int((sy - y0 - PAD_M) // RIGA_M)))

    def clic(self, nome: str) -> str:
        """Dal nome dell'elemento cliccato a quello da mandare all'app (vuoto = gestito qui). «sl» apre/chiude; altro lo chiude."""
        if nome == "sl":
            self.alterna()
            return ""
        self.chiudi()
        return nome
