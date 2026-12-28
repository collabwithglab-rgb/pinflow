"""vetro della barra (cattura, leggibilità, intensità, modalità leggera) e grandezze di barra e risposta."""
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from pinflow import barra, barra_vetro, impostazioni, temi

CASA = Path(temi.__file__).parent
solo_windows = pytest.mark.skipif(sys.platform != "win32", reason="GDI c'è solo su Windows")
COMBINAZIONI = [(p, m) for p in temi.PALETTE_VALIDE for m in ("chiaro", "scuro")]


def _luce(rgb) -> float:
    c = [v / 255.0 for v in rgb]
    r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrasto(a, b) -> float:
    alta, bassa = sorted((_luce(a), _luce(b)), reverse=True)
    return (alta + 0.05) / (bassa + 0.05)


def _rgb(n: int) -> tuple[int, int, int]:
    return (n >> 16) & 255, (n >> 8) & 255, n & 255


def _css(selettore: str, nome: str) -> tuple[int, int, int]:
    css = (CASA / "pannello.css").read_text(encoding="utf-8")
    m = re.search(re.escape(selettore) + r"\{[^}]*--" + nome + r":#([0-9a-fA-F]{6})", css)
    assert m, f"manca --{nome} in {selettore}"
    return _rgb(int(m.group(1), 16))


# ---- impostazioni ----
def test_impostazioni_nuove_e_valori_sporchi():
    base = impostazioni.predefiniti()
    assert base["vetro_intensita"] == 50 and base["leggera"] is False
    assert [base[k] for k in ("dimensione", "dimensione_1080", "risposta", "risposta_1080")] == [0, 0, 0, 0]
    norm = impostazioni.normalizza
    ok = norm({"vetro_intensita": 0, "leggera": True, "risposta": 200, "risposta_1080": 70})
    assert (ok["vetro_intensita"], ok["leggera"], ok["risposta"], ok["risposta_1080"]) == (0, True, 200, 70)
    for sporco in (-1, 101, "80", True, None, 55.5):
        assert norm({"vetro_intensita": sporco})["vetro_intensita"] == 50
    for sporco in (69, 201, "130", True, None):
        assert norm({"risposta": sporco})["risposta"] == 0
    assert norm({"leggera": 1})["leggera"] is False


def test_grandezze_di_un_file_vecchio():
    vecchio = impostazioni.normalizza({"dimensione": 120, "dimensione_1080": 115})
    assert vecchio["dimensione"] == 120  # scelta a mano: resta
    assert vecchio["dimensione_1080"] == 0  # 115 era il valore di fabbrica: ora la trova da sola
    scelto = impostazioni.normalizza({**vecchio, "dimensione_1080": 115})
    assert scelto["dimensione_1080"] == 115  # scelto adesso dal cursore: vale


def test_grandezze_automatiche_e_a_mano():
    g = impostazioni.grandezze
    assert g({}, 1080) == (1.3, 1.3) and g({}, 1440) == (1.2, 1.2)
    assert g({}, 1080)[0] > g({}, 1440)[0] > g({}, 2160, 1.5)[0]  # più pixel ha una lettera, meno serve ingrandire
    imp = {"dimensione": 90, "risposta": 160, "risposta_1080": 200}
    assert g(imp, 1440) == (0.9, 1.6)
    assert g(imp, 1080) == (1.3, 2.0)


# ---- leggibilità ----
@pytest.mark.parametrize(("palette", "modo"), COMBINAZIONI)
@pytest.mark.parametrize("intensita", [0, 50, 100])
def test_testo_leggibile_sul_vetro_con_qualsiasi_sfondo(palette, modo, intensita):
    s = temi.stile_barra({"palette": palette, "tema": modo, "vetro_intensita": intensita})
    col = temi.PALETTE[palette][modo]["barra"]
    for livello in (0, 128, 255):
        sotto = barra_vetro.sfoca(np.full((32, 32, 4), livello, np.uint8), chiaro=s["chiaro"])[4, 4, :3].astype(float)
        for tinta, a in zip((col["vetro_alto"], col["vetro_basso"]), barra_vetro.opacita_vetro(s, True)):
            fondo = [t * a + v * (1 - a) for t, v in zip(_rgb(tinta), sotto)]
            assert _contrasto(_rgb(s["testo"]), fondo) >= 4.5, (livello, fondo)


@pytest.mark.parametrize(("palette", "modo"), COMBINAZIONI)
def test_testo_secondario_del_pannello_leggibile(palette, modo):
    sel = ":root" + ("" if palette == "carta" else f'[data-palette="{palette}"]') + (".dark" if modo == "scuro" else "")
    assert _contrasto(_css(sel, "mu"), _css(sel, "bg")) >= 4.5


def test_opacita_segue_l_intensita():
    for modo in ("chiaro", "scuro"):
        for sfocato in (True, False):
            for compatto in (True, False):
                valori = [barra_vetro.opacita_vetro({"chiaro": modo == "chiaro", "intensita": i / 10}, sfocato, compatto) for i in range(11)]
                alti, bassi, riflessi = zip(*valori)
                assert list(alti) == sorted(alti, reverse=True) and list(bassi) == sorted(bassi, reverse=True)
                assert list(riflessi) == sorted(riflessi) and 0 < min(bassi) and max(alti) <= 0.97
                assert sfocato or min(bassi) >= 0.86  # senza sfocatura le righe sotto non devono leggersi
    fuori = barra_vetro.opacita_vetro({"chiaro": True, "intensita": 9}, True)
    assert fuori == barra_vetro.opacita_vetro({"chiaro": True, "intensita": 1}, True)


# ---- cattura ----
def _finta_cattura(monkeypatch, livelli):
    s = barra_vetro.SfondoVetro()
    vero = barra_vetro.sfoca
    monkeypatch.setattr(barra_vetro, "sfoca", lambda g, **k: vero(np.full(g.shape, livelli[0], np.uint8), **k))
    return s


@solo_windows
def test_cattura_dice_se_lo_sfondo_e_cambiato_e_rispetta_il_ritmo(monkeypatch):
    livelli = [100]
    s = _finta_cattura(monkeypatch, livelli)
    try:
        prima = s.cattura(0, 0, 64, 40, 1.0)
        if prima is None:
            pytest.skip("schermo non disponibile")
        assert s.cambiato
        assert s.cattura(0, 0, 64, 40, 9.0) is prima and not s.cambiato  # stesso sfondo: stessa bitmap
        livelli[0] = 200
        assert s.cattura(0, 0, 64, 40, 9.001) is prima and not s.cambiato  # troppo presto
        assert s.cattura(0, 0, 64, 40, 20.0) is not prima and s.cambiato
        assert barra_vetro._PERIODO_S <= s._periodo <= barra_vetro._PERIODO_MAX_S
    finally:
        s.chiudi()
    assert s.bmp is None and s._hbm is None and s._dc is None


@solo_windows
def test_bitmap_non_creata_poi_si_riprende(monkeypatch):
    s = _finta_cattura(monkeypatch, [100])
    vera = s._g.CreateDIBSection
    try:
        monkeypatch.setattr(s._g, "CreateDIBSection", lambda *a: None)
        assert s.cattura(0, 0, 64, 40, 1.0) is None and s._dim == (0, 0)
        monkeypatch.setattr(s._g, "CreateDIBSection", vera)
        if s.cattura(0, 0, 64, 40, 9.0) is None:
            pytest.skip("schermo non disponibile")
        assert s._dim == (16, 10)
    finally:
        s.chiudi()


@solo_windows
def test_nessun_handle_perso_cambiando_misura(monkeypatch):
    import ctypes
    import ctypes.wintypes as wt

    u, k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    k.GetCurrentProcess.restype, u.GetGuiResources.argtypes = wt.HANDLE, [wt.HANDLE, wt.DWORD]
    s = _finta_cattura(monkeypatch, [100])
    try:
        s.cattura(0, 0, 64, 40, 0.0)
        prima = u.GetGuiResources(k.GetCurrentProcess(), 0)
        for i in range(60):
            s.cattura(0, 0, 64 + 4 * (i % 7), 40 + 4 * (i % 5), float(i + 1))
        assert u.GetGuiResources(k.GetCurrentProcess(), 0) <= prima + 2
    finally:
        s.chiudi()


# ---- barra ----
def test_esclusa_dalle_catture_solo_col_vetro_sfocato(monkeypatch):
    chiamate = []
    monkeypatch.setattr(barra, "escludi_dalla_cattura", lambda h, si: chiamate.append(si) or si)
    b = barra.Barra()
    b._regola_esclusione(True)
    assert not b._esclusa and not chiamate  # senza cattura pronta non serve sparire dalle schermate
    b._sfondo = object()
    for si in (True, True, False, False):
        b._regola_esclusione(si)
        assert b._esclusa is si
    assert chiamate == [True, False]


def test_windows_vecchio_non_esclude(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "getwindowsversion", lambda: SimpleNamespace(build=18363), raising=False)
    assert barra_vetro.escludi_dalla_cattura(1, True) is False


def test_la_scala_scivola_fra_barra_e_risposta():
    b = barra.Barra()
    b.modello = SimpleNamespace(stato="bloccato")
    b._scale, b._dpi = (1.0, 1.6), 1.0
    assert b._scivola(0.016) is False
    b.modello.stato = "scheda"
    passi = []
    while b._scivola(0.016):
        passi.append(b._dpi)
        assert len(passi) < 200
    assert passi == sorted(passi) and passi[0] < 1.4 and b._dpi == 1.6
    b.modello.stato = "off"
    assert b._scivola(0.016) is False and b._dpi == 1.6  # mentre svanisce non cambia misura


def test_stile_leggero():
    assert temi.stile_barra({"leggera": True})["leggero"] is True and temi.stile_barra({})["leggero"] is False
    assert barra.MS_LEGGERO > barra.MS_FOTOGRAMMA


@solo_windows
def test_testo_mosso_o_fermo():
    from pinflow import barra_disegno, testo_dw

    r = barra_disegno.resa_testo
    assert r({"vetro": True}, False) == r({"vetro": False}, False) == 4
    assert r({"vetro": True}, True) == testo_dw.GRIGIO and r({"vetro": False}, True) == testo_dw.CLEARTYPE


@solo_windows
def test_conferma_non_perde_il_ritaglio_della_scheda():
    import ctypes

    from pinflow import barra_disegno as bd
    from pinflow.barra_conferma import Conferme
    from pinflow.barra_conferma_disegno import _prepara, disegna_conferme

    g, t = bd.gdip(), bd.Tela(320, 120)
    try:
        _prepara(g.d)
        g.d.GdipSetClipRect(t.gr, 0.0, 0.0, 160.0, 120.0, 0)
        conf = Conferme([{"chiave": "a", "testo": "Fai"}], lambda s: len(s) * 6.0, 300.0)
        disegna_conferme(g, t.gr, conf, [{"carica": 0.5, "stato": "attesa", "fade": 1.0}], 10.0, 10.0, 1.0,
                         lambda *a: None, lambda s: len(s) * 6.0)
        g.d.GdipGraphicsClear(t.gr, 0xFFFFFFFF)  # colora solo dentro al ritaglio in vigore
        g.d.GdipFlush(t.gr, 1)
        arr = np.ctypeslib.as_array(ctypes.cast(t._buf, ctypes.POINTER(ctypes.c_ubyte)), (120, 320, 4)).copy()
    finally:
        t.chiudi()
    assert (arr[:, :158] == 255).all() and (arr[:, 162:] == 0).all()


# ---- pannello ----
def test_controlli_nuovi_nel_pannello():
    html, js, css = ((CASA / f"pannello.{e}").read_text(encoding="utf-8") for e in ("html", "js", "css"))
    for k in ("vetro_intensita", "dimensione", "dimensione_1080", "risposta", "risposta_1080"):
        m = re.search(rf'<input type="range" id="{k}" min="(\d+)" max="(\d+)"', html)
        assert m and f'id="{k}_v"' in html, k
        attesi = (0, 100) if k == "vetro_intensita" else (impostazioni.GRANDEZZA_MIN, impostazioni.GRANDEZZA_MAX)
        assert (int(m[1]), int(m[2])) == attesi
    assert 'id="leggera"' in html and js.count("'leggera'") >= 2
    auto = dict(re.findall(r"(\w+):(\d+)", re.search(r"AUTO=\{([^}]*)\}", js)[1]))
    for k in ("dimensione", "risposta"):  # il cursore in automatico sta dove la barra lo mette davvero
        i = 0 if k == "dimensione" else 1
        assert int(auto[k]) == round(100 * impostazioni.grandezze({}, 1440)[i])
        assert int(auto[k + "_1080"]) == round(100 * impostazioni.grandezze({}, 1080)[i])
    # la scorciatoia `background` cancellerebbe la freccetta dei menu a tendina
    for regola in re.findall(r"([^{}]*)\{([^}]*)\}", css):
        if ":root.vetro" in regola[0] and re.search(r"\bselect\b|\.kc\b", regola[0]):
            assert not re.search(r"(?:^|;)\s*background:", regola[1]), regola
    # un antenato con backdrop-filter toglierebbe la sfocatura al menu dei canali, che abita nel piede
    for sel, corpo in re.findall(r"([^{}]*)\{([^}]*)\}", css):
        if "backdrop-filter:blur" in corpo:
            assert not any(s.strip().endswith(".fondo") for s in sel.split(",")), sel
