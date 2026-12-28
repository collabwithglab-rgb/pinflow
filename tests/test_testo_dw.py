"""testo della barra col motore di Windows (DirectWrite) a riposo, GDI+ altrimenti."""
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="solo Windows")


def _tela_scritta(hint: int, alfa_fondo: float = 1.0):
    import ctypes

    import numpy as np

    from pinflow import barra_disegno as bd
    from pinflow import testo_dw
    from pinflow.barra_scheda_disegno import testo

    g = bd.gdip()
    t = bd.Tela(300, 40)
    g.d.GdipGraphicsClear(t.gr, bd._argb(0x0A0A0A, alfa_fondo))
    g.d.GdipSetTextRenderingHint(t.gr, hint)
    testo(g, t.gr, "Il prossimo esame è giovedì", 10, 8, bd._argb(0xFFFFFF, 1.0), 13.5)
    g.d.GdipFlush(t.gr, 1)
    punt = testo_dw._s.tele[testo_dw._k(t.gr)][0]
    arr = np.ctypeslib.as_array((ctypes.c_ubyte * (300 * 40 * 4)).from_address(punt)).reshape(40, 300, 4).copy()
    t.chiudi()
    return arr


def test_cleartype_usa_directwrite_e_tiene_alfa(monkeypatch):
    from pinflow import testo_dw

    monkeypatch.setattr(testo_dw._s, "attivo", True)
    nuovo = _tela_scritta(5)
    assert not testo_dw._s.guasto
    assert (nuovo[..., 3] == 255).all()  # fondo pieno: l'alfa non si tocca
    assert (nuovo[..., :3].max(-1) > 200).sum() > 80  # le lettere ci sono
    testo_dw.attivo(False)
    try:
        vecchio = _tela_scritta(5)
    finally:
        testo_dw.attivo(True)
    assert (abs(nuovo.astype(int) - vecchio.astype(int)).sum(-1) > 0).sum() > 200  # motore diverso davvero


def test_fondo_trasparente_resta_premoltiplicato():
    nuovo = _tela_scritta(5, alfa_fondo=0.5)
    assert (nuovo[..., :3].max(-1) <= nuovo[..., 3]).all()  # mai colori sopra l'alfa: niente aloni sul desktop


def test_animazione_resta_gdiplus():
    from pinflow import testo_dw

    _tela_scritta(4)
    assert not testo_dw._s.code  # suggerimento 4: niente coda DirectWrite


def test_sul_vetro_lettere_nitide_senza_colori():
    from pinflow import testo_dw

    grigio = _tela_scritta(testo_dw.GRIGIO)
    assert (grigio[..., :3].max(-1) > 200).sum() > 80
    assert (grigio[..., :3].max(-1).astype(int) - grigio[..., :3].min(-1)).max() <= 2  # nessun alone colorato
    colori = _tela_scritta(testo_dw.CLEARTYPE)
    assert (colori[..., :3].max(-1).astype(int) - colori[..., :3].min(-1)).max() > 20


def test_impostazioni_dimensione_per_monitor():
    from pinflow import impostazioni as imp

    norm = imp.normalizza
    out = norm({"dimensione": 120, "dimensione_1080": 130})
    assert out["dimensione"] == 120 and out["dimensione_1080"] == 130
    assert norm({"dimensione_1080": 999})["dimensione_1080"] == 0  # fuori misura: automatica
