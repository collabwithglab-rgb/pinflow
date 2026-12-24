"""A2: chip del cervello, stato «Penso» e passaggio dagli stati dell'app a quelli della barra."""
import sys
from pathlib import Path

import pytest

from pinflow import barra_agente as ba
from pinflow import barra_logica as bl


def _misura(t: str) -> float:
    return len(t) * 6.0


def _frame(m: bl.Modello, n: int = 60, rms: float = 0.1) -> dict:
    f = {}
    for i in range(n):
        f = m.passo(0.016, i * 16.0, rms, 12.0)
    return f


def test_larghezze_ancorate_al_chip():
    assert "agente" in bl.STATI_BARRA and "pensa" in bl.STATI_BARRA
    c = ba.larghezza_chip("g", _misura)
    assert c == int(c) and int(c) % 2 == 0 and c == 2 * -(-(7 + 16 + 6 + len("Locale") * 6 + 10) // 2)
    ag = bl.configura("agente", "", _misura, "g")
    assert ag["w"] == c + 148.0 and ag["onda"] is True and ag["onda_x"] == c + 54.0 and ag["tm_dx"] == 44.0
    assert set(ag["pezzi"]) == {"chip", "tm"}
    pe = bl.configura("pensa", "", _misura, "g")
    assert pe["testo"] == "Penso" and pe["w"] == c + 63.0 + 30.0 and pe["onda"] is False
    assert pe["punti_x"] == c + 18.0 and pe["msg_x"] == c + 45.0
    assert bl.configura("pensa", "Cerco nel vault", _misura, "p")["testo"] == "Cerco nel vault"
    assert bl.configura("bloccato", "", _misura)["tm_dx"] == 67.0  # la dettatura di sempre non cambia


def test_modello_agente_con_onda_e_chip():
    m = bl.Modello(_misura)
    m.imposta("agente", "", "", "c")
    assert not m.cliccabile()
    f = _frame(m)
    assert f["chip"]["nome"] == "Claude" and f["chip"]["glifo"] == ba.GLIFI["c"] and f["chip"]["alfa"] == 1.0
    assert f["pezzi"]["chip"] > 0.9 and f["pezzi"]["onda"] > 0.9 and f["pezzi"]["tm"] > 0.9
    assert max(h for h, _ in f["barre"]) > 5.0  # la voce muove l'onda come in ascolto
    assert abs(f["chip"]["w"] - ba.larghezza_chip("c", _misura)) < 0.5
    m.imposta("pensa")  # senza cervello resta quello di prima
    f = _frame(m)
    assert f["chip"]["nome"] == "Claude" and f["pezzi"]["d"] > 0.9 and f["pezzi"]["onda"] < 0.05


def test_chip_scivola_dal_lato_della_freccia():
    ch = ba.Chip()
    ch.imposta("g")
    assert ch.passo(0.016, 80)["nome"] == "Locale"
    ch.imposta("p", 1)
    f = ch.passo(0.08, 80)
    assert f["nome"] == "Locale" and f["dx"] < 0 and 0 < f["alfa"] < 1  # esce a sinistra con Shift+→
    f = ch.passo(0.1, 80)
    assert f["nome"] == "Pi" and f["dx"] > 0  # entra da destra
    for _ in range(30):
        f = ch.passo(0.016, 80)
    assert f["nome"] == "Pi" and f["dx"] == 0.0 and f["alfa"] == 1.0
    ch.imposta("c", -1)
    ch.passo(0.05, 80)
    ch.imposta("g", -1)  # frecce premute in fretta: esce sempre il nome visibile, vince l'ultimo
    f = ch.passo(0.05, 80)
    assert f["nome"] == "Pi" and f["dx"] > 0
    for _ in range(40):
        f = ch.passo(0.016, 80)
    assert f["nome"] == "Locale"
    ch.imposta("x", 1)  # cervello sconosciuto: ignorato
    assert ch.cervello == "g"


class _Barra:
    def __init__(self) -> None:
        self.visti: list[tuple] = []

    def __call__(self, *a) -> None:
        self.visti.append(a)


def test_vista_dettatura_normale_invariata():
    b = _Barra()
    v = ba.VistaAgente(b)
    for s in ("ascolto", "muto", "ascolto", "attesa", "scritto", "off"):
        v.su_stato(s)
    assert [x[0] for x in b.visti] == ["ascolto", "muto", "ascolto", "attesa", "scritto", "off"]
    assert all(x[3] == "" and x[4] == 0 for x in b.visti)


def test_vista_domanda_all_agente():
    b = _Barra()
    v = ba.VistaAgente(b)
    v.su_stato("ascolto")
    v.su_agente({"fase": "agente", "cervello": "g"})
    v.su_stato("ascolto")  # il microfono continua a mandare «ascolto»
    v.su_agente({"fase": "cervello", "cervello": "p", "verso": 1})
    v.su_stato("muto", "Non ti sento")
    v.su_stato("bloccato")
    v.su_stato("attesa")
    v.su_agente({"fase": "pensa", "cervello": "p", "domanda": "ciao"})
    v.su_agente({"fase": "pensa", "cervello": "p", "etichetta": "Cerco nel vault"})
    v.su_agente({"fase": "risposta", "cervello": "p", "testo": "..."})
    v.su_stato("off")
    v.su_stato("ascolto")
    assert b.visti == [
        ("ascolto", "", "", "", 0), ("agente", "", "", "g", 0), ("agente", "", "", "g", 0), ("agente", "", "", "p", 1),
        ("muto", "Non ti sento", "", "", 0), ("agente", "bloccato", "", "p", 0), ("pensa", "", "", "p", 0),
        ("pensa", "", "", "p", 0), ("pensa", "Cerco nel vault", "", "p", 0),
        ("scheda", "", "", "p", 0, {"fase": "risposta", "cervello": "p", "testo": "..."}),  # «off» resta dietro la scheda
        ("ascolto", "", "", "", 0)]


def test_vista_annullata_o_dettatura_nuova_mentre_pensa():
    b = _Barra()
    v = ba.VistaAgente(b)
    v.su_agente({"fase": "agente", "cervello": "c"})
    v.su_stato("off")  # X o Esc: la domanda non c'è più
    v.su_stato("ascolto")
    assert b.visti[-1] == ("ascolto", "", "", "", 0) and v.modo == ""
    v.su_agente({"fase": "agente", "cervello": "c"})
    v.su_stato("freddo", "Avvio")  # motore freddo: si vede «Avvio», poi «Penso»
    v.su_stato("attesa")
    assert b.visti[-2][0] == "freddo" and b.visti[-1][0] == "pensa"
    v.su_stato("ascolto")  # dettatura normale mentre l'agente pensa: niente chip
    v.su_agente({"fase": "cervello", "cervello": "g", "verso": 1})  # frecce fuori dal modo agente: la barra non cambia
    assert b.visti[-1] == ("ascolto", "", "", "", 0)
    v.su_agente({"fase": "errore", "cervello": "c"})
    v.su_stato("fallita", "Domanda negli appunti")
    assert b.visti[-1] == ("fallita", "Domanda negli appunti", "", "", 0)


def test_vista_fumetto_solo_mentre_registra():
    b, testi = _Barra(), []
    v = ba.VistaAgente(b, testi.append)
    v.su_agente({"fase": "fumetto", "testo": "prima della P"})  # senza P: niente fumetto
    v.su_agente({"fase": "agente", "cervello": "g"})
    v.su_agente({"fase": "fumetto", "testo": "ciao come"})
    n = len(b.visti)
    v.su_agente({"fase": "pensa", "cervello": "g", "domanda": "ciao come"})
    v.su_agente({"fase": "fumetto", "testo": "in ritardo"})  # arrivato dopo il rilascio: ignorato
    v.su_agente({"fase": "passo", "cervello": "g", "nome": "Cerco nel vault"})
    assert [t["fase"] for t in testi] == ["fumetto", "pensa", "passo"] and testi[0]["testo"] == "ciao come"
    assert len(b.visti) == n + 1  # i passi non cambiano la pillola
    ba.VistaAgente(b).su_agente({"fase": "fumetto", "testo": "x"})  # senza barra del fumetto: nessun errore


def test_modello_eventi_passi_e_fumetto():
    m = bl.Modello(_misura)
    m.imposta("pensa", "", "", "g")
    m.evento({"fase": "pensa", "cervello": "g", "domanda": "quando ho l'esame?"})
    m.evento({"fase": "passo", "nome": "Leggo il calendario"})
    m.evento({"fase": "pensa", "cervello": "c", "etichetta": "Cerco"})
    m.evento({"fase": "pensa", "cervello": "c", "etichetta": "Cerco"})  # ripetuta: un passo solo
    m.evento({"fase": "pensa", "cervello": "c", "etichetta": "Penso"})
    m.evento({"fase": "fumetto", "testo": "x"})  # senza FumettoBarra: nessun errore
    assert [p[0] for p in m.passi.passi] == ["Leggo il calendario", "Cerco"]
    assert _frame(m, 30)["passi"] is None  # mouse lontano: niente riquadro
    m.sopra = True
    assert _frame(m, 30)["passi"] is not None
    m.imposta("scheda", "", "", "g", 0, {"testo": "ok"})
    assert _frame(m, 60)["passi"] is None  # la scheda prende il suo posto


@pytest.mark.skipif(sys.platform != "win32", reason="GDI+ c'è solo su Windows")
def test_disegno_chip_vero(tmp_path: Path):
    from pinflow import barra_disegno as bd

    tela = bd.Tela(bd.LARGHEZZA_TELA, bd.ALTEZZA_TELA)
    for stato, cervello, verso in (("agente", "g", 0), ("agente", "p", 1), ("pensa", "c", 0), ("pensa", "", 0)):
        m = bl.Modello(bd.misura_testo)
        m.imposta(stato, "", "", cervello, verso)
        bd.disegna(tela, _frame(m, 20))
        tela.salva_png(tmp_path / f"{stato}_{cervello}.png")
        assert (tmp_path / f"{stato}_{cervello}.png").stat().st_size > 500
    tela.chiudi()


def test_agente_bloccato_tiene_x_stop_e_tempo():
    """Bug bloccata + P perdeva ✕ e stop, e senza tasti non si poteva né chiudere né inviare."""
    b = _Barra()
    v = ba.VistaAgente(b)
    v.su_stato("bloccato")
    v.su_agente({"fase": "agente", "cervello": "g"})
    v.su_stato("bloccato")
    v.su_agente({"fase": "cervello", "cervello": "p", "verso": 1})
    assert [x[:2] for x in b.visti] == [("bloccato", ""), ("agente", "bloccato"), ("agente", "bloccato"), ("agente", "bloccato")]
    c = ba.larghezza_chip("g", _misura)
    cfg = bl.configura("agente", "bloccato", _misura, "g")
    assert set(cfg["pezzi"]) == {"chip", "tm", "x", "s"} and cfg["w"] == c + 201.0 and cfg["tm_dx"] == 67.0
    assert cfg["onda_x"] + 36.0 < cfg["w"] - 67.0  # l'onda non tocca il tempo
    assert 6.0 + 26.0 < 36.0 and 36.0 + c < cfg["onda_x"] - 36.0  # ✕, chip e onda non si sovrappongono
    assert set(bl.configura("agente", "", _misura, "g")["pezzi"]) == {"chip", "tm"}  # senza blocco come prima


def test_modello_agente_bloccato_cliccabile():
    from pinflow.barra_disegno import elemento_a

    m = bl.Modello(_misura)
    m.imposta("agente", "", "", "g")
    assert not m.cliccabile() and m.stato_clic() == "agente"
    m.imposta("agente", ba.BLOCCATO, "", "g")
    f = _frame(m, 120)
    assert m.cliccabile() and m.stato_clic() == "bloccato"
    assert f["pezzi"]["x"] > 0.9 and f["pezzi"]["s"] > 0.9 and f["pezzi"]["chip"] > 0.9 and f["pezzi"]["tm"] > 0.9
    assert abs(f["chip"]["x"] - 36.0) < 0.5 and abs(f["w"] - m.cfg["w"]) < 0.5
    w = f["w"]
    assert elemento_a(-w / 2 + 19.0, 0.0, m.stato_clic(), w) == "x"
    assert elemento_a(w / 2 - 19.0, 0.0, m.stato_clic(), w) == "s"
    m.imposta("agente", "", "", "g")  # senza blocco niente più clic
    assert not m.cliccabile() and f["chip"]["x"] > 30.0
