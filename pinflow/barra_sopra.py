"""quello che sta fuori dalla pillola e il mouse che lo apre.

➜ `disegna_sopra`: fumetto (V4, parole mentre parli) e riquadro dei passi (V3, mouse sopra «Penso»), in coordinate
  centrate sulla pillola, dopo il ritaglio. Lo chiama `barra_disegno.disegna`.
➜ `segui_mouse`: ogni fotogramma, a scheda aperta (chiusura dopo 60 s, pannellino dei token V7) e mentre pensa (V3).
  La finestra resta trasparente ai clic: il cursore si legge con `GetCursorPos`, il fuoco non si tocca mai.
  mentre la voce legge la risposta la scheda non si chiude da sola (X ed Esc la fermano come prima).
➜ `regola_ritmo`: 20 fotogrammi al secondo negli stati quasi fermi (`Modello.quasi_fermo`), 60 nelle transizioni.
"""
import threading

from pinflow import domande_agenti, temi, voce_risposta
from pinflow.barra_logica import ALTEZZA
from pinflow.barra_scheda import CHIUDI_DOPO

__all__ = ["MS_LENTO", "RICONTROLLA_VOCE_S", "disegna_sopra", "regola_ritmo", "segui_mouse"]

MS_LENTO = 50  # 20 fotogrammi al secondo
RICONTROLLA_VOCE_S = 5.0  # finita la lettura, la scheda si chiude entro 5 s


def disegna_sopra(g, gr, f: dict, h_pillola: float, stile: dict | None = None, tela=None) -> None:
    """Nitidezza: il motore di Windows (`testo_dw`) solo a riposo; ClearType sul fondo pieno, grigio sul vetro."""
    s = stile or temi.STILE_PREDEFINITO_SOLIDO
    from pinflow.barra_disegno import resa_testo  # qui: quel modulo si serve di questo

    ancora, riposo = f.get("ancora", -1.0), f.get("scala", 1.0) >= 0.999
    if f.get("fumetto") is not None:
        from pinflow.barra_fumetto_disegno import disegna_fumetto
        g.d.GdipSetTextRenderingHint(gr, resa_testo(s, riposo and f["fumetto"]["alfa"] >= 0.999))
        disegna_fumetto(g, gr, f["fumetto"], h_pillola, ancora, stile=s, tela=tela)
    if f.get("passi") is not None:
        from pinflow.barra_passi_disegno import disegna_passi
        g.d.GdipSetTextRenderingHint(gr, resa_testo(s, riposo and f["passi"]["alfa"] >= 0.999))
        disegna_passi(g, gr, f["passi"], h_pillola, ancora, 1.0, stile=s, tela=tela)


def segui_mouse(barra, ora: float, f: dict) -> None:
    """`barra` è la `Barra`: usa `_punto`, `_cy_off`, `_t_sopra`, `su_clic`."""
    m = barra.modello
    if m.stato == "pensa":
        x, y = barra._punto()
        m.sopra = abs(x) <= m.w.x / 2.0 and abs(y) <= ALTEZZA / 2.0
        return
    m.sopra = False
    if f["scheda"] is None:
        return
    x, y = barra._punto()  # 60 s senza mouse sopra, a risposta finita e senza un ✅ in sospeso: si chiude da sola
    finita = m.scheda.finita(m.t_stato)
    m.scheda.mouse(x, y - barra._cy_off(), m.w.x, m.h.x, finita)  # hover sull'anellino dei token
    if not finita or (abs(x) <= m.w.x / 2.0 and abs(y - barra._cy_off()) <= m.h.x / 2.0):
        barra._t_sopra = ora
    elif not m.scheda.tiene and ora - barra._t_sopra >= CHIUDI_DOPO and barra.su_clic is not None:
        if voce_risposta.parla_qualcuno() or domande_agenti.in_attesa():  # chiudi_scheda fermerebbe la voce a metà: si aspetta che finisca
            barra._t_sopra = ora - CHIUDI_DOPO + RICONTROLLA_VOCE_S
            return
        barra._t_sopra = ora + 3600.0  # una volta sola: la chiusura arriva dall'app
        threading.Thread(target=barra.su_clic, args=("xa",), daemon=True).start()


def regola_ritmo(barra, ms_veloce: int, veloce: bool = False) -> None:
    """Il timer dei fotogrammi: lento negli stati quasi fermi (domanda e registrazione della chiamata, «Penso»), veloce
    subito a ogni stato nuovo (`veloce=True`). SetTimer con lo stesso id sostituisce il periodo, niente timer in più."""
    ms = ms_veloce if veloce or not barra.modello.quasi_fermo() else MS_LENTO
    if ms != barra._ms:
        barra._ms = ms
        barra._u.SetTimer(barra.hwnd, 1, ms, None)
