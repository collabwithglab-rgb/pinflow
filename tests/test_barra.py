"""barra: molla, onda, stati, pulsanti e disegno vero con GDI+ su bitmap (senza finestra)."""
import sys
from pathlib import Path

import pytest

from pinflow import barra_logica as bl


def _misura(t: str) -> float:
    return len(t) * 6.0


def test_molla_arriva_e_rimbalza_poco():
    m = bl.Molla(44.0)
    m.bersaglio = 120.0
    valori = [m.passo(0.016) for _ in range(90)]
    assert abs(valori[-1] - 120.0) < 0.1 and m.ferma()
    assert max(valori) < 120.0 + (120.0 - 44.0) * 0.08  # l'assestamento alla Apple, non un rimbalzo


def test_molla_regge_un_fotogramma_in_ritardo():
    m = bl.Molla(0.0)
    m.bersaglio = 500.0
    for _ in range(5):
        m.passo(10.0)  # il PC si è fermato per un attimo: la molla non esplode
    assert 0.0 < m.x < 600.0


def test_livello_voce_in_decibel():
    assert bl.livello_voce(0.0) == 0.0
    assert bl.livello_voce(0.001) < 0.2 < bl.livello_voce(0.05) < bl.livello_voce(0.3) <= 1.0


def test_onda_in_attesa_si_stringe_al_centro():
    o = bl.Onda()
    for t in range(60):
        barre = o.passo("attesa", 0.0, t * 16.0)
    assert barre[6][1] > 0.9 and barre[0][1] < 0.1
    assert len(barre) == bl.N_BARRETTE


def test_stati_e_larghezze_come_anteprima():
    assert bl.configura("ascolto", "", _misura)["w"] == 120.0
    assert bl.configura("bloccato", "", _misura)["w"] == 214.0
    assert bl.configura("attesa", "", _misura)["w"] == 76.0
    assert bl.configura("scritto", "", _misura)["w"] == 52.0
    avvio = bl.configura("freddo", "", _misura)
    assert avvio["testo"] == "Avvio" and avvio["w"] == 30.0 + 62.0 and avvio["punti_x"] == 30.0 + 25.0
    assert avvio["onda"] is False and avvio["pezzi"] == ("m", "d")
    assert bl.configura("muto", "", _misura)["testo"] == "Non ti sento"
    assert bl.configura("vuoto", "", _misura)["testo"] == "Nessuna parola"
    assert bl.configura("gpu", "", _misura)["testo"] == "Prova in corso, uso il processore"
    assert bl.configura("appunti", "", _misura)["testo"] == "Testo negli appunti"
    for stato in bl.STATI_BARRA:
        assert bl.configura(stato, "", _misura)["w"] > 0


def test_modello_si_spegne_dopo_la_dissolvenza():
    m = bl.Modello(_misura)
    assert m.spenta() and not m.cliccabile()
    m.imposta("bloccato")
    assert m.cliccabile()
    for i in range(60):
        f = m.passo(0.016, i * 16.0, 0.1, 215.0)
    assert f["alfa"] > 0.9 and f["limite"] is True and f["timer"] == "3:35"
    m.imposta("off")
    for i in range(60):
        m.passo(0.016, i * 16.0)
    assert m.spenta()


def test_larghezza_sempre_pari_e_intera_con_le_scritte():
    for largo in (192.74, 206.06, 131.59, 106.29, 121.1, 66.32, 100.0, 101.0):
        for stato in ("muto", "gpu", "freddo", "appunti", "vuoto", "fallita"):
            w = bl.configura(stato, "scritta", lambda _t, n=largo: n)["w"]
            assert w == int(w) and int(w) % 2 == 0 and w >= largo + 36.0


@pytest.mark.skipif(sys.platform != "win32", reason="GDI+ c'è solo su Windows")
def test_disegno_vero_su_bitmap_e_png(tmp_path: Path):
    from pinflow import barra_disegno as bd

    assert 50.0 < bd.misura_testo("Avvio del motore") < 200.0
    tela = bd.Tela(bd.LARGHEZZA_TELA, bd.ALTEZZA_TELA)
    for stato in bl.STATI_BARRA:
        m = bl.Modello(bd.misura_testo)
        m.imposta(stato)
        for i in range(50):
            f = m.passo(0.016, i * 16.0, 0.08, 12.0)
        bd.disegna(tela, f)
        tela.salva_png(tmp_path / f"{stato}.png")
        assert (tmp_path / f"{stato}.png").read_bytes().startswith(b"\x89PNG")
    tela.chiudi()


@pytest.mark.skipif(sys.platform != "win32", reason="GDI+ c'è solo su Windows")
def test_pulsanti_e_icona():
    from pinflow import barra_disegno as bd

    assert bd.elemento_a(-214 / 2 + 19, 0, "bloccato", 214.0) == "x"
    assert bd.elemento_a(214 / 2 - 19, 0, "bloccato", 214.0) == "s"
    assert bd.elemento_a(0, 0, "bloccato", 214.0) == ""
    assert bd.elemento_a(170 / 2 - 30, 0, "fallita", 170.0) == "r"
    assert bd.elemento_a(0, 0, "ascolto", 120.0) == ""
    assert bd.icona_vassoio("pronta") != 0
