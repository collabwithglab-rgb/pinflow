"""icona «/» e menu dei comandi nella scheda (logica pura, senza disegno)."""
from pinflow import barra_scheda as bs


def _misura(t: str, *_a) -> float:
    return len(t) * 6.0


def _scheda(cervello: str) -> bs.Scheda:
    return bs.Scheda({"testo": "Ciao, come va oggi?", "domanda": "Ciao", "cervello": cervello, "piede": {"conv": 20}}, _misura)


def _pos(s: bs.Scheda, dx: float, dy: float) -> tuple[float, float, float, float]:
    """Punto a (dx dal bordo destro, dy dalla cima) della scheda → (x, y, w, h) rispetto al centro."""
    return bs.LARGO + dx - bs.LARGO / 2.0, dy - s.h / 2.0, bs.LARGO, s.h


def _el(s: bs.Scheda, dx: float, dy: float, visibile: bool = True) -> str:
    x, y, w, h = _pos(s, dx, dy)
    return s.elemento(x, y, w, h, visibile)


def test_slash_a_sinistra_del_microfono_e_icone_invariate():
    s = _scheda("g")
    yp = s.y_piede + 8.0
    assert _el(s, -bs.PAD - 14, yp) == "cp" and _el(s, -bs.PAD - 41, yp) == "rs"
    assert _el(s, -bs.PAD - 28 - bs.LARGO_RISPONDI - 12, yp) == "sl"
    assert _el(s, -bs.PAD - 28 - bs.LARGO_RISPONDI - 12, yp, visibile=False) == ""  # solo a risposta finita
    assert _el(s, -27, 27) == "xa"


def test_menu_chiuso_nessuna_voce_poi_clic_sl_lo_apre_e_lo_chiude():
    s = _scheda("c")
    x0, y0, mw, mh = s.cmd.rett(bs.LARGO, s.y_piede)
    assert not s.menu_aperto and not _el(s, x0 + 20 - bs.LARGO, y0 + 10).startswith("k:")
    assert s.clic("sl") == "" and s.menu_aperto
    assert s.clic("sl") == "" and not s.menu_aperto


def test_voci_aperte_danno_k_new_e_il_clic_chiude():
    s = _scheda("g")
    s.clic("sl")
    x0, y0, mw, mh = s.cmd.rett(bs.LARGO, s.y_piede)
    assert [c for c, _ in s.cmd.voci] == ["new"]
    assert _el(s, x0 + 30 - bs.LARGO, y0 + 12) == "k:new"
    assert s.clic("k:new") == "k:new" and not s.menu_aperto
    s.clic("sl")
    assert s.clic("cp") == "cp" and not s.menu_aperto  # un clic fuori chiude e passa al suo elemento
    s.clic("sl")
    assert s.clic("") == "" and not s.menu_aperto


def test_hover_sulla_voce_e_il_menu_chiuso_non_la_segue():
    s = _scheda("g")
    x, y, w, h = _pos(s, -100, 0)
    s.mouse(x, y, w, h, True)
    assert s.cmd.sotto == -1
    s.clic("sl")
    x0, y0, mw, mh = s.cmd.rett(bs.LARGO, s.y_piede)
    x, y, w, h = _pos(s, x0 + 30 - bs.LARGO, y0 + mh - 8)
    s.mouse(x, y, w, h, True)
    assert s.cmd.sotto == 0
