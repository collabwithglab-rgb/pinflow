"""A3: la scheda della risposta (a capo, piè di pagina, tempi, pulsanti, modello e vista)."""
import sys
from pathlib import Path

import pytest

from pinflow import barra_agente as ba
from pinflow import barra_logica as bl
from pinflow import barra_scheda as bs


def _misura(t: str) -> float:
    return len(t) * 6.0


PIEDE = {"conv": 75, "token": 2340, "limiti": [["5 h", 34], ["sett.", 92]], "modello": "Locale", "toks": 38.4}


def test_a_capo_taglia_e_spezza():
    righe = bs.a_capo("uno due tre\n\nquattro " + "x" * 30, 60, _misura)
    assert righe[0] == [("uno", 0.0), ("due", 24.0)] and righe[1] == [("tre", 0.0)] and righe[2] == []
    assert all(_misura(p) <= 60 for r in righe for p, _ in r)  # la parola lunga è spezzata sul bordo
    assert "".join(p for r in righe[4:] for p, _ in r) == "x" * 30
    assert bs.a_capo("", 60, _misura) == [[]]
    assert bs.taglia("corto", 60, _misura) == "corto"
    assert bs.taglia("una frase lunghissima", 60, _misura).endswith("…") and _misura(bs.taglia("una frase lunghissima", 60, _misura)) <= 60


def test_voci_del_piede_con_gli_spazi_in_testa():
    voci = bs.voci_piede(PIEDE)
    testi = ["".join(s for s, _ in v["seg"]) for v in voci]
    assert testi == ["2.340 token", "conviene /nuovo", "5 h 34%", "sett. 92%", "Locale · 38 tok/s"]
    assert [v["anello"] for v in voci] == [75.0, None, 34.0, 92.0, None] and voci[1]["avviso"]
    assert all(not s.endswith(" ") for v in voci for s, _ in v["seg"])  # GDI+ non misura gli spazi in fondo
    assert ["".join(s for s, _ in v["seg"]) for v in bs.voci_piede({"conv": 20})] == ["conversazione 20%"]
    assert bs.voci_piede(None) == []
    assert [bs.colore_anello(p) for p in (10, 70, 89, 90)] == ["bianco", "ambra", "ambra", "rosso"]


def test_scheda_altezza_tempi_e_tetto_righe():
    s = bs.Scheda({"domanda": "ciao", "testo": "uno due tre", "piede": PIEDE}, _misura)
    assert s.domanda == "«ciao»" and len(s.righe) == 1 and s.righe_piede == 2  # cinque voci non stanno in una riga
    assert s.h == 52 + 17 + 8 + 21 + 12 + 16 * 2 + 6 + 14
    assert s.passo(0.0)["parole"] == [0.0, 0.0, 0.0] and s.passo(0.0)["piede"] == 0.0
    f = s.passo(s.t_piede + 2.0)
    assert f["parole"] == [1.0, 1.0, 1.0] and f["piede"] == 1.0 and f["anelli"] == 1.0 and s.finita(s.t_piede)
    assert s.fermo(s.t_piede + 2.0) and not s.fermo(0.5)
    lunga = bs.Scheda({"testo": "parola " * 400}, _misura)
    assert len(lunga.righe) == bs.MAX_RIGHE and lunga.righe[-1][-1][0].endswith("…")
    assert lunga.t_piede <= bs.ENTRA + bs.TETTO_PAROLE + 0.01  # le risposte lunghe non entrano per 20 secondi
    assert lunga.domanda == "" and lunga.y_risposta == bs.ALTO_TESTA


def test_copia_e_pulsanti():
    s = bs.Scheda({"testo": "ok"}, _misura)
    t = s.t_piede + 3.0
    s.copiata(t)
    assert s.passo(t + 0.05)["verde"] is False and s.passo(t + 0.5)["verde"] is True
    assert s.passo(t + 1.6)["verde"] is True and s.passo(t + 1.7)["verde"] is False and s.passo(t + 2.0)["icona"] == 1.0
    assert not s.fermo(t + 1.0) and s.fermo(t + 2.0)
    w, h = bs.LARGO, s.h
    assert s.elemento(w / 2 - 27, -h / 2 + 27, w, h, True) == "xa"
    assert s.elemento(w / 2 - 25, -h / 2 + s.y_piede + 8, w, h, True) == "cp"
    assert s.elemento(w / 2 - 25, -h / 2 + s.y_piede + 8, w, h, False) == ""  # copia solo a risposta finita
    assert s.elemento(0, 0, w, h, True) == ""
    yr = -h / 2 + s.y_piede + 8
    assert s.elemento(w / 2 - bs.PAD - bs.LARGO_COPIA - 10, yr, w, h, True) == "rs"  # microfono «Rispondi» a sinistra della copia
    assert s.elemento(w / 2 - bs.PAD - bs.LARGO_COPIA - 10, yr, w, h, False) == ""
    assert s.elemento(w / 2 - bs.PAD - bs.LARGO_COPIA - bs.LARGO_RISPONDI - 4, yr, w, h, True) == "sl"  # a sinistra del microfono c'è la barra «/»


def test_modello_scheda_cresce_verso_l_alto():
    m = bl.Modello(_misura)
    m.imposta("pensa", "", "", "p")
    m.imposta("scheda", "", "", "p", 0, {"domanda": "d", "testo": "risposta", "piede": PIEDE})
    assert m.cliccabile() and "scheda" in bl.STATI_BARRA
    for i in range(300):
        f = m.passo(0.016, i * 16.0)
    assert abs(f["w"] - bs.LARGO) < 0.5 and abs(f["h"] - m.scheda.h) < 0.5 and f["raggio"] == 24.0
    assert f["cy_off"] < 0 and abs(f["cy_off"] + (m.scheda.h - bl.ALTEZZA) / 2) < 0.5
    assert abs(f["chip"]["x"] - 14.0) < 0.05 and f["chip"]["nome"] == "Pi" and f["scheda"]["piede"] == 1.0
    assert m.fermo()
    vecchia = m.scheda
    m.imposta("scheda", "", "", "c", 1)  # frecce a scheda aperta: cambia il chip, non la risposta
    assert m.scheda is vecchia and not m.fermo()
    m.imposta("off")
    for i in range(60):
        f = m.passo(0.016, i * 16.0)
    assert m.spenta() and f["scheda"] is None
    p = bl.Modello(_misura)
    p.imposta("ascolto")
    f = p.passo(0.016, 0.0)
    assert f["raggio"] is None and f["cy_off"] == 0.0  # la pillola di sempre non cambia


class _Barra:
    def __init__(self) -> None:
        self.visti: list[tuple] = []

    def __call__(self, *a) -> None:
        self.visti.append(a)


def test_vista_scheda_tiene_dietro_gli_stati_e_li_restituisce():
    b = _Barra()
    v = ba.VistaAgente(b)
    v.su_stato("registro")
    v.su_agente({"fase": "agente", "cervello": "g"})
    v.su_agente({"fase": "pensa", "cervello": "g"})
    dati = {"fase": "risposta", "cervello": "g", "testo": "ciao"}
    v.su_agente(dati)
    assert b.visti[-1] == ("scheda", "", "", "g", 0, dati)
    v.su_stato("off")  # l'app dopo la risposta: resta dietro
    v.su_stato("registro")  # in chiamata l'app torna a «registro»: resta dietro anche quello
    v.su_agente({"fase": "cervello", "cervello": "c", "verso": 1})
    assert b.visti[-1] == ("scheda", "", "", "c", 1, None)
    v.su_agente({"fase": "chiusa"})
    assert b.visti[-1] == ("registro", "", "", "", 0)
    v.su_agente({"fase": "risposta", "cervello": "c", "testo": "di nuovo"})
    v.su_stato("ascolto")  # dettatura nuova: la scheda lascia il posto
    v.su_agente({"fase": "chiusa"})  # l'app la chiude subito dopo: niente doppioni
    assert b.visti[-1] == ("ascolto", "", "", "", 0) and v.scheda is None


@pytest.mark.skipif(sys.platform != "win32", reason="GDI+ c'è solo su Windows")
def test_disegno_scheda_vero(tmp_path: Path):
    from pinflow import barra_disegno as bd
    from pinflow.barra_scheda_disegno import misure_scheda

    tela = bd.Tela(bd.LARGHEZZA_TELA, 520)
    tela.cy = 455
    m = bl.Modello(bd.misura_testo)
    m.misure = misure_scheda()
    assert 20.0 < m.misure[0]("parola") < 60.0 and m.misure[1]("parola") < m.misure[0]("parola")
    m.imposta("scheda", "", "", "c", 0, {"domanda": "d", "testo": "risposta " * 80, "piede": PIEDE})
    for i in range(200):
        m.passo(0.016, i * 16.0)
    m.scheda.copiata(m.t_stato - 0.5)
    bd.disegna(tela, m.passo(0.016, 0.0))
    tela.salva_png(tmp_path / "scheda.png")
    assert (tmp_path / "scheda.png").stat().st_size > 2000
    tela.chiudi()
